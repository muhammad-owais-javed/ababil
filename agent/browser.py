import json
import os
import urllib.error
import urllib.request

PAGE_TEXT_CHARS = 1500   # page text shown to the model per snapshot
MAX_ELEMENTS = 60        # numbered elements shown to the model per snapshot


class BrowserError(Exception):
    pass


class Browser:
    """Client for the browser service. It remembers the latest page's snapshot ID and
    elements, so the agent only has to pick element numbers and the policy can check them."""

    def __init__(self) -> None:
        self.base_url = os.environ.get("BROWSER_URL", "http://sandbox-service:8002").rstrip("/")
        self.token = os.environ["SANDBOX_TOKEN"]
        self.snapshot_id: int | None = None
        self.elements: list[dict] = []

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        headers = {"X-Sandbox-Token": self.token}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.base_url}{path}", data=data, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            try:
                message = json.load(error).get("error", error.reason)
            except ValueError:
                message = error.reason
            raise BrowserError(message) from None
        except OSError as error:
            raise BrowserError(f"browser service unreachable: {error}") from None

    def _remember(self, data: dict) -> dict:
        if data.get("open") is False or data.get("closed"):
            self.snapshot_id = None
            self.elements = []
        else:
            self.snapshot_id = data["snapshot_id"]
            self.elements = data.get("elements", [])
        return data

    def current(self) -> dict:
        """The page that is open right now, if any. Does not start a browser."""
        return self._remember(self._request("GET", "/state"))

    def open(self, url: str) -> dict:
        return self._remember(self._request("POST", "/open", {"url": url}))

    def click(self, ref: int) -> dict:
        if self.snapshot_id is None:
            raise BrowserError("no page is open. Use browser_open first")
        return self._remember(self._request("POST", "/click",
                                            {"ref": ref, "snapshot_id": self.snapshot_id}))

    def type(self, ref: int, text: str, submit: bool) -> dict:
        if self.snapshot_id is None:
            raise BrowserError("no page is open. Use browser_open first")
        return self._remember(self._request("POST", "/type", {
            "ref": ref, "snapshot_id": self.snapshot_id, "text": text, "submit": submit,
        }))

    def close(self) -> dict:
        return self._remember(self._request("POST", "/close", {}))


def describe(snapshot: dict) -> str:
    """The page as the model sees it: any open dialog, numbered elements, then text."""
    lines = [f"Page title: {snapshot['title']}", f"URL: {snapshot['url']}"]
    if snapshot.get("dialog"):
        lines.append(f"A dialog is open in front of the page: {snapshot['dialog']}. "
                     "Only its elements are numbered.")
    lines.append("Numbered elements:")
    for element in snapshot["elements"][:MAX_ELEMENTS]:
        line = f"[{element['ref']}] {element['kind']}: {element['label'] or '(no label)'}"
        if element.get("url"):
            line += f" -> {element['url']}"
        if element["kind"] == "field":
            line += f" (current value: {element.get('value', '')!r})"
        lines.append(line)
    hidden = len(snapshot["elements"]) - MAX_ELEMENTS
    if hidden > 0:
        lines.append(f"... {hidden} more elements not shown")
    lines.append("Page text (may be truncated):")
    lines.append(snapshot["text"][:PAGE_TEXT_CHARS])
    return "\n".join(lines)