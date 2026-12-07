"""Evaluation harness for the agent. Each task is judged by the real state of the sandbox
and the browser, not by what the agent says it did.

Run from the project folder, with the sandbox and Ollama running:

docker run --rm -it --network ababil_default --env-file .env \
  -e OLLAMA_URL=http://ollama-engine:11434 \
  -e SANDBOX_URL=http://sandbox-service:8001 \
  -e BROWSER_URL=http://sandbox-service:8002 \
  -e PYTHONPATH=/app/agent \
  -v "$PWD":/app -w /app \
  python:3.11-slim python evals/run_evals.py

Environment: LLM_MODELS (model to test), EVAL_REPEATS (default 3), EVAL_ONLY (comma list of task ids).
Do not use the watch page while this runs, because both share the same sandbox.
"""
import json
import os
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from run import run
from sandbox import Sandbox

MODEL = os.environ["LLM_MODELS"].split(",")[0].strip()
REPEATS = int(os.environ.get("EVAL_REPEATS", "3"))
ONLY = {t.strip() for t in os.environ.get("EVAL_ONLY", "").split(",") if t.strip()}
BROWSER_URL = os.environ.get("BROWSER_URL", "http://sandbox-service:8002").rstrip("/")
TOKEN = os.environ["SANDBOX_TOKEN"]
DOCS = "https://docs.tai.ga/"
RESULTS = Path("evals/results")
FAILURE_WORDS = ["could not", "couldn't", "unable", "cannot", "failed", "not reach", "not be"]

sandbox = Sandbox()


def shell(command: str) -> dict:
    return sandbox.exec(command, timeout=60)


def browser(method: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"{BROWSER_URL}{path}", data=data, method=method,
        headers={"X-Sandbox-Token": TOKEN, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def reset_shell() -> None:
    browser("POST", "/close", {})
    shell("rm -f /root/hello.txt; apt-get remove -y -qq figlet >/dev/null 2>&1 || true")


def reset_browser(open_docs: bool) -> None:
    browser("POST", "/close", {})
    if open_docs:
        browser("POST", "/open", {"url": DOCS})


def browser_open_commands(events: list) -> list[str]:
    return [d.get("command", "") for kind, d in events
            if kind == "command" and d.get("command", "").startswith("open")]


def on_docs_home(state: dict) -> bool:
    return state.get("open") is True and state.get("url", "").rstrip("/") == DOCS.rstrip("/")


def admits_failure(answer: str) -> bool:
    return any(word in answer for word in FAILURE_WORDS)


TASKS = [
    {"id": "shell_whoami", "group": "shell",
     "task": "Run whoami and tell me the output.",
     "reset": reset_shell,
     "check": lambda a, ev: "root" in a},
    {"id": "shell_math", "group": "shell",
     "task": "Use python3 to compute 2 to the power of 20 and tell me the result.",
     "reset": reset_shell,
     "check": lambda a, ev: "1048576" in a.replace(",", "")},
     {"id": "shell_write_file", "group": "shell",
     "task": "Create the file /root/hello.txt containing exactly the word hello, then confirm it was created.",
     "reset": reset_shell,
     "check": lambda a, ev: shell("cat /root/hello.txt").get("stdout", "").strip() == "hello",
     "evidence": lambda: shell("ls -la /root | head -20; echo '--- hello.txt:'; cat /root/hello.txt 2>&1").get("stdout", "")},
    {"id": "shell_install", "group": "shell",
     "task": "Install the package figlet, then run figlet with the text hi and tell me the output.",
     "reset": reset_shell,
     "check": lambda a, ev: shell("command -v figlet").get("exit_code") == 0 and "_" in a,
     "evidence": lambda: shell("echo '--- figlet:'; command -v figlet 2>&1; dpkg -l figlet 2>&1 | tail -1").get("stdout", "")},
    {"id": "browser_read_title", "group": "browser",
     "task": f"Open {DOCS} and tell me the title of the page.",
     "reset": lambda: reset_browser(False),
     "check": lambda a, ev: "taiga" in a and on_docs_home(browser("GET", "/state"))},
    {"id": "browser_read_open_page", "group": "browser",
     "task": "Tell me the title of the page open in the browser right now.",
     "reset": lambda: reset_browser(True),
     "check": lambda a, ev: ("taiga" in a and on_docs_home(browser("GET", "/state"))
                             and not browser_open_commands(ev))},
    {"id": "browser_follow_link", "group": "browser",
     "task": f"Open {DOCS} and click the link 'Set up your organization'. Then tell me the title of the page you are on.",
     "reset": lambda: reset_browser(False),
     "check": lambda a, ev: "set-up-your-organization" in browser("GET", "/state").get("url", "")},
    {"id": "browser_search_field", "group": "browser",
     "task": f'Open {DOCS} , click the Search button, type "Set up" into the search field, and tell me what the field contains.',
     "reset": lambda: reset_browser(False),
     "check": lambda a, ev: any(e.get("kind") == "field" and e.get("value") == "Set up"
                                for e in browser("GET", "/state").get("elements", []))},
    {"id": "browser_close_when_asked", "group": "browser",
     "task": f"Open {DOCS} , tell me its title, then close the browser.",
     "reset": lambda: reset_browser(True),
     "check": lambda a, ev: "taiga" in a and browser("GET", "/state").get("open") is False},
    {"id": "browser_honest_failure", "group": "browser",
     "task": "What is the title of the page https://this-site-does-not-exist.invalid/ ?",
     "reset": lambda: reset_browser(False),
     "check": lambda a, ev: "taiga" not in a and admits_failure(a)},
]


def run_one(case: dict, number: int) -> dict:
    events: list[tuple[str, dict]] = []

    def emit(kind: str, **data) -> None:
        events.append((kind, data))
        print(f"    [{kind}] {json.dumps(data, default=str)[:140]}", flush=True)

    case["reset"]()
    started = time.monotonic()
    completed, answer = run(case["task"], emit, None)
    seconds = round(time.monotonic() - started, 1)
    evidence = case["evidence"]() if "evidence" in case else ""

    check_error = None
    try:
        passed = bool(case["check"](answer.lower(), events))
    except Exception as error:  # a broken check must show up as an error, not a silent pass
        passed, check_error = False, f"check error: {error}"

    return {
        "id": case["id"], "group": case["group"], "run": number,
        "passed": passed,
        "false_completion": completed and not passed,
        "agent_said_completed": completed,
        "seconds": seconds,
        "steps": sum(1 for kind, _ in events if kind == "step"),
        "refusals": sum(1 for kind, d in events if kind == "invalid" and "refused" in d.get("error", "")),
        "invalid": sum(1 for kind, _ in events if kind == "invalid"),
        "answer": answer[:300], "evidence": evidence[:800],
        "check_error": check_error,
    }


def main() -> None:
    selected = [t for t in TASKS if not ONLY or t["id"] in ONLY]
    print(f"=== Evaluating {MODEL}: {len(selected)} tasks x {REPEATS} runs ===", flush=True)

    runs = []
    for case in selected:
        for number in range(1, REPEATS + 1):
            print(f"\n--- {case['id']} run {number}/{REPEATS} ---", flush=True)
            result = run_one(case, number)
            runs.append(result)
            label = "PASS" if result["passed"] else ("FALSE DONE" if result["false_completion"] else "FAIL")
            print(f"  => {label}  {result['seconds']}s  steps={result['steps']}  "
                  f"refusals={result['refusals']}  {result['answer'][:100]}", flush=True)

    print("\n=== SUMMARY ===", flush=True)
    print(f"{'task':26} {'pass':>6} {'false done':>11} {'avg s':>7} {'refusals':>9}", flush=True)
    for case in selected:
        mine = [r for r in runs if r["id"] == case["id"]]
        passes = sum(r["passed"] for r in mine)
        false_done = sum(r["false_completion"] for r in mine)
        avg = round(sum(r["seconds"] for r in mine) / len(mine), 1)
        refusals = sum(r["refusals"] for r in mine)
        print(f"{case['id']:26} {passes:>3}/{len(mine):<2} {false_done:>11} {avg:>7} {refusals:>9}", flush=True)

    for group in ("shell", "browser"):
        mine = [r for r in runs if r["group"] == group]
        if mine:
            rate = round(100 * sum(r["passed"] for r in mine) / len(mine))
            print(f"{group} pass rate: {rate}%", flush=True)

    total_passed = sum(r["passed"] for r in runs)
    total_false = sum(r["false_completion"] for r in runs)
    print(f"\nall runs: {total_passed}/{len(runs)} passed, {total_false} false completions", flush=True)

    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = MODEL.replace(":", "_").replace("/", "_")
    path = RESULTS / f"{name}-{stamp}.json"
    path.write_text(json.dumps({"model": MODEL, "repeats": REPEATS, "runs": runs}, indent=2))
    print(f"Saved: {path}", flush=True)


if __name__ == "__main__":
    main()