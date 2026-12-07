import json
import re
import sys
import threading
import time
import uuid
from typing import Callable

from browser import Browser, BrowserError, describe
from control import StopControl
from llm import chat
from sandbox import Sandbox

MAX_STEPS = 10
MAX_REPEATS = 3          # the same action this many times in a row stops the run
MAX_INVALID = 3          # invalid or refused replies in a row stop the run
MAX_FAILURES = 3         # failed actions (shell or browser) in a row stop the run
MAX_OUTPUT = 3000        # characters of command output sent back to the model
EVENT_OUTPUT = 4000      # characters of output sent to viewers
WAIT_BEAT = 5            # seconds between "still waiting" updates

# Words that mark an action as hard to undo. A click on such an element is refused
# unless the task itself uses the word.
DESTRUCTIVE_WORDS = ["clear", "delete", "remove", "reset", "sign out", "log out", "logout",
                     "unsubscribe", "purchase", "pay", "discard", "cancel"]

SYSTEM_PROMPT = """You complete tasks on a Linux computer and in a web browser, one action per turn.
Reply with ONLY one JSON object. These are the only actions.

Shell and answer:
{"action": "exec", "command": "<bash command>"}
{"action": "done", "answer": "<final answer for the user>"}

Browser. Pages are shown to you as numbered elements. Use those numbers:
{"action": "browser_open", "url": "https://example.com/"}
{"action": "browser_click", "ref": 10}
{"action": "browser_type", "ref": 3, "text": "words", "submit": true}
{"action": "browser_close"}

Rules:
- One action per reply.
- Use browser actions for web pages. Use exec for everything else.
- Only open URLs that appear in the task or in the links on the page. Never make up a URL.
- A page may already be open from an earlier task. Read it before you act.
- Only use numbers from the latest page. Numbers from older pages are not valid.
- If a dialog is open, only its elements are numbered. Work inside it.
- Do not click buttons that clear, delete, remove, reset or sign out, unless the task asks for that.
- Do not close the browser unless the task asks you to.
- browser_type needs the number of a field. "submit": true presses Enter after typing.
- You are root. To install software: apt-get update && apt-get install -y <package>
- Before done, check that the latest page shows the result. If something failed, say so. Never invent results.

Example.
Task: "Open https://docs.tai.ga/ and tell me the title of the page."
{"action": "browser_open", "url": "https://docs.tai.ga/"}
Result: Page title: Taiga documentation | Taiga Docs
{"action": "done", "answer": "The title is Taiga documentation | Taiga Docs."}"""

ACTION_WORDS = r"\b(click|press|select|type|enter|fill|search|follow|navigate|submit|use|tap|choose|go)\b"


BROWSER_WORDS = r"\b(browser|page|site|website|web|url|open|click|search|type|link|close|tab|title|form|field|button)\b|https?://"

Emit = Callable[..., object]


def print_event(kind: str, **data) -> None:
    print(f"[{kind}] {json.dumps(data, default=str)[:300]}", flush=True)


def as_number(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse(reply: str) -> dict:
    """Check the shape of one action. Each error message tells the model how to fix its reply."""
    start, end = reply.find("{"), reply.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("the reply was not a JSON object")
    action = json.loads(reply[start : end + 1])
    if not isinstance(action, dict):
        raise ValueError("the reply must be a single JSON object")

    kind = action.get("action")
    if kind == "exec":
        command = str(action.get("command", "")).strip()
        if not command:
            raise ValueError("exec needs a non-empty 'command' field")
        return {"action": "exec", "command": command}
    if kind == "done":
        answer = str(action.get("answer", "")).strip()
        if not answer:
            raise ValueError("done needs a non-empty 'answer' field")
        return {"action": "done", "answer": answer}
    if kind == "browser_open":
        url = str(action.get("url", "")).strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("browser_open needs a full 'url' starting with http:// or https://")
        return {"action": kind, "url": url}
    if kind == "browser_close":
        return {"action": kind}
    if kind in ("browser_click", "browser_type"):
        ref = as_number(action.get("ref"))
        if ref is None:
            raise ValueError(f"{kind} needs a 'ref' field with the element number")
        if kind == "browser_click":
            return {"action": kind, "ref": ref}
        text = str(action.get("text", ""))
        if not text:
            raise ValueError("browser_type needs a non-empty 'text' field")
        return {"action": kind, "ref": ref, "text": text, "submit": action.get("submit") is True}
    raise ValueError(
        f"unknown action {kind!r}. Use exec, done, browser_open, browser_click, browser_type or browser_close"
    )




def segments(task: str) -> list[str]:
    """Split the task into short parts: full stops, commas and semicolons end a part."""
    parts = re.split(r"(?:[.!?;,](?=\s|$))|[;,]", task)
    return [part.strip().lower() for part in parts if part.strip()]


def policy_problem(action: dict, task: str, elements: list[dict]) -> str | None:
    """Rules the model cannot argue its way past. Each refusal names the exact reply to send."""
    task_lower = task.lower()
    parts = segments(task)
    last_part = parts[-1] if parts else ""
    kind = action["action"]
    done_hint = 'Reply with exactly: {"action": "done", "answer": "<the answer from the latest page>"}'

    if kind.startswith("browser_") and not re.search(BROWSER_WORDS, task_lower):
        return "this task does not involve the browser. Use exec for it, or reply with done"

    if kind == "browser_close" and not re.search(r"\b(close|quit|shut)\b", last_part):
        return f"do not close the browser unless closing is the final step of the task. {done_hint}"

    if kind == "browser_open":
        wanted = action["url"].rstrip("/").lower()
        on_page = any(str(e.get("url", "")).rstrip("/").lower() == wanted for e in elements)
        in_task = wanted in task_lower
        asked_to_go = re.search(r"\b(open|visit|go|navigate|follow|click)\b", task_lower)
        if not in_task and not (on_page and asked_to_go):
            return f"that URL is not in the task, so do not open it. {done_hint}"

    if kind in ("browser_click", "browser_type") and not re.search(ACTION_WORDS, task_lower):
        return f"the task only asks a question, so do not click or type. {done_hint}"

    if kind == "browser_click":
        label = next((e["label"] for e in elements if e["ref"] == action["ref"]), "")
        for word in DESTRUCTIVE_WORDS:
            pattern = rf"\b{re.escape(word)}\b"
            if re.search(pattern, label.lower()) and not re.search(pattern, task_lower):
                return (f"'{label}' is destructive and the task did not ask for it. "
                        "Choose another element, or reply with done if the task is complete")
    return None


def clip(text: str, limit: int = MAX_OUTPUT) -> str:
    return text[-limit:]


class PageMemory:
    """Keeps only the latest page in the conversation, so the context window stays small."""

    def __init__(self, messages: list[dict]) -> None:
        self.messages = messages
        self.index: int | None = None

    def add(self, text: str) -> None:
        if self.index is not None:
            self.messages[self.index]["content"] = "(an earlier page was removed; the latest one follows)"
        self.messages.append({"role": "user", "content": text})
        self.index = len(self.messages) - 1


def ask_model(messages: list[dict], step: int, emit: Emit,
              control: StopControl | None) -> tuple[str | None, str | None]:
    """Ask the model in a background thread, so 'stop now' still works while it thinks."""
    box: dict = {}
    finished = threading.Event()

    def call():
        try:
            box["reply"] = chat(messages)
        except Exception as error:
            box["error"] = error
        finally:
            finished.set()

    threading.Thread(target=call, daemon=True).start()
    started = time.monotonic()
    last_beat = -WAIT_BEAT

    while not finished.wait(timeout=1):
        elapsed = int(time.monotonic() - started)
        if control is not None and control.mode == "now":
            return None, "stopped now while waiting for the model. Its reply was discarded"
        if elapsed - last_beat >= WAIT_BEAT:
            emit("waiting", step=step, seconds=elapsed)
            last_beat = elapsed

    if "error" in box:
        return None, f"model call failed: {box['error']}"
    return box["reply"], None


def run_shell(command: str, sandbox: Sandbox, messages: list[dict], emit: Emit,
              control: StopControl | None, command_id: str) -> tuple[bool, bool]:
    """Run one shell command. Returns (ran, cancelled)."""
    emit("command", command=command)
    try:
        result = sandbox.exec(command, exec_id=command_id)
    except OSError as error:
        emit("error", message=f"sandbox error: {error}")
        messages.append({"role": "user", "content": f"The sandbox could not run the command: {error}. Choose another action."})
        return False, False
    finally:
        if control is not None:
            control.end_command()

    emit("result", exit_code=result["exit_code"], timed_out=result["timed_out"],
         cancelled=result["cancelled"],
         stdout=clip(result["stdout"], EVENT_OUTPUT), stderr=clip(result["stderr"], EVENT_OUTPUT))
    messages.append({"role": "user", "content": (
        f"Command finished. exit_code={result['exit_code']} timed_out={result['timed_out']} "
        f"cancelled={result['cancelled']}\n"
        f"stdout:\n{clip(result['stdout'])}\nstderr:\n{clip(result['stderr'])}"
    )})
    return True, result["cancelled"]


def run_browser(action: dict, browser: Browser, pages: PageMemory,
                messages: list[dict], emit: Emit) -> bool:
    """Perform one browser action. Returns True if it succeeded."""
    kind = action["action"]
    try:
        if kind == "browser_close":
            emit("command", command="close the browser")
            browser.close()
            pages.add("Browser closed. No page is open now.")
            emit("page", title="", url="", summary="browser closed")
            return True
        if kind == "browser_open":
            emit("command", command=f"open {action['url']}")
            snapshot = browser.open(action["url"])
        elif kind == "browser_click":
            emit("command", command=f"click element [{action['ref']}]")
            snapshot = browser.click(action["ref"])
        else:
            suffix = " then press Enter" if action["submit"] else ""
            emit("command", command=f"type {action['text']!r} into element [{action['ref']}]{suffix}")
            snapshot = browser.type(action["ref"], action["text"], action["submit"])
    except BrowserError as error:
        emit("error", message=f"browser: {error}")
        messages.append({"role": "user", "content": f"The browser action failed: {error}. Choose a different action."})
        return False

    text = describe(snapshot)
    emit("page", title=snapshot["title"], url=snapshot["url"], summary=text[:EVENT_OUTPUT])
    pages.add(f"Browser action finished. Here is the page now:\n{text}")
    return True


def stop_message(mode: str, cancelled: bool) -> str:
    if mode == "after_step":
        return "stopped after this step"
    return "stopped now; the running command was cancelled" if cancelled else "stopped now"


def run(task: str, emit: Emit = print_event, control: StopControl | None = None) -> tuple[bool, str]:
    sandbox = Sandbox()
    browser = Browser()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Task: {task}"},
    ]
    pages = PageMemory(messages)

 # Only tasks that involve the browser get the browser's state. Otherwise an old page
    # left open by an earlier task distracts the model from the task in front of it.
    if re.search(BROWSER_WORDS, task.lower()):
        try:
            current = browser.current()
            if current.get("open"):
                text = describe(current)
                emit("page", title=current["title"], url=current["url"], summary=text[:EVENT_OUTPUT])
                pages.add(f"A browser page is already open from an earlier task. Here it is:\n{text}")
            else:
                pages.add("No browser page is open.")
        except BrowserError as error:
            pages.add(f"The browser is not available right now: {error}")

    invalid = 0
    failures = 0
    last_signature, repeats = None, 0

    for step in range(1, MAX_STEPS + 1):
        if control is not None and control.mode is not None:
            return False, "stopped before the next step"

        emit("step", step=step, max_steps=MAX_STEPS)
        started = time.monotonic()
        reply, problem = ask_model(messages, step, emit, control)
        if problem:
            emit("error", message=problem)
            return False, problem
        emit("model", text=reply, seconds=round(time.monotonic() - started, 1))
        messages.append({"role": "assistant", "content": reply})

        try:
            action = parse(reply)
            refusal = policy_problem(action, task, browser.elements)
            if refusal:
                raise ValueError(f"refused by policy: {refusal}")
        except ValueError as error:
            invalid += 1
            emit("invalid", error=str(error))
            if invalid >= MAX_INVALID:
                return False, f"stopped after {invalid} invalid or refused replies. Last error: {error}"
            messages.append({"role": "user", "content": f"Invalid reply: {error}. Reply with exactly one JSON action."})
            continue
        invalid = 0

        if action["action"] == "done":
            return True, action["answer"]

        signature = json.dumps(action, sort_keys=True)
        repeats = repeats + 1 if signature == last_signature else 1
        last_signature = signature
        if repeats >= 2 and action["action"].startswith("browser_"):
            messages.append({"role": "user", "content": (
                "You repeated the same browser action. Its result is already on the latest page. "
                "Read that page and reply with done if the task is complete.")})
            continue
        if repeats >= MAX_REPEATS:
            message = f"stopped: the same action ran {repeats} times in a row: {signature}"
            emit("error", message=message)
            return False, message

        if action["action"] == "exec":
            command_id = uuid.uuid4().hex
            if control is not None and not control.begin_command(command_id):
                return False, "stopped now before the command started"
            ok, cancelled = run_shell(action["command"], sandbox, messages, emit, control, command_id)
        else:
            ok = run_browser(action, browser, pages, messages, emit)
            cancelled = False

        failures = 0 if ok else failures + 1
        if failures >= MAX_FAILURES:
            return False, f"stopped after {failures} failed actions in a row"

        # Checked after the step is complete, so its result is always recorded first.
        if control is not None and control.mode is not None:
            return False, stop_message(control.mode, cancelled)

    message = f"stopped after {MAX_STEPS} steps without an answer"
    emit("error", message=message)
    return False, message


if __name__ == "__main__":
    task_text = " ".join(sys.argv[1:]) or input("task> ").strip()
    ok, result = run(task_text)
    print("\n=== RESULT ===", flush=True)
    print(("" if ok else "[not completed] ") + result, flush=True)