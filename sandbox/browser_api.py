import hmac
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

TOKEN = os.environ["SANDBOX_TOKEN"]
PORT = 8002
MAX_ELEMENTS = 150
MAX_TEXT = 6000
NAV_TIMEOUT_MS = 30_000
ACTION_TIMEOUT_MS = 10_000
CLICK_TIMEOUT_MS = 4_000
MAX_TYPED = 2000

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("browser")

# Runs inside the page. Numbers the elements a user could actually click, and returns the page text.
# If a dialog is open, only the dialog's elements are numbered.
SNAPSHOT_JS = r"""
(maxElements) => {
  const selector = 'a[href], button, input, textarea, select, summary, [role=button], [role=link], [role=textbox], [role=searchbox], [contenteditable=true]';
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  // Is the element the top-most thing at its centre? If not, something covers it.
  const reachable = (el) => {
    const r = el.getBoundingClientRect();
    const x = r.left + r.width / 2;
    const y = r.top + r.height / 2;
    if (x < 0 || y < 0 || x > window.innerWidth || y > window.innerHeight) return true;
    const hit = document.elementFromPoint(x, y);
    return !!hit && (hit === el || el.contains(hit) || hit.contains(el));
  };
  const dialogs = [...document.querySelectorAll('dialog[open], [aria-modal="true"]')];
  const dialog = dialogs.length ? dialogs[dialogs.length - 1] : null;
  const scope = dialog || document;
  document.querySelectorAll('[data-ref]').forEach((el) => el.removeAttribute('data-ref'));
  const elements = [];
  for (const el of scope.querySelectorAll(selector)) {
    if (elements.length >= maxElements) break;
    if (!visible(el) || !reachable(el)) continue;
    const ref = elements.length + 1;
    el.setAttribute('data-ref', String(ref));
    const tag = el.tagName.toLowerCase();
    const isField = tag === 'input' || tag === 'textarea' || tag === 'select' || el.isContentEditable;
    const label = (el.getAttribute('aria-label') || el.innerText || el.placeholder ||
                   el.getAttribute('title') || el.value || '').replace(/\s+/g, ' ').trim().slice(0, 120);
    const item = { ref, kind: tag === 'a' ? 'link' : (isField ? 'field' : 'button'), label };
    if (tag === 'a') item.url = el.href;
    if (isField) item.value = (el.value || '').slice(0, 200);
    elements.push(item);
  }
  const main = dialog || document.querySelector('main, article, [role=main]') || document.body;
  const text = (main.innerText || '').replace(/\n{3,}/g, '\n\n');
  const dialogName = dialog ? (dialog.getAttribute('aria-label') || dialog.id || 'dialog') : null;
  return { elements, text, dialog: dialogName };
}
"""


class RefError(Exception):
    """The element number is stale, blocked, or missing from the page."""


class Browser:
    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._page = None
        self.snapshot_id = 0          # increases on every new view of the page
        # The browser starts on first use, not when the sandbox starts.

    def _launch(self) -> None:
        self._playwright = sync_playwright().start()
        # headless=False so the window shows on the sandbox screen (noVNC).
        self._browser = self._playwright.chromium.launch(headless=False, args=["--no-sandbox"])
        self._page = self._browser.new_page(viewport={"width": 1280, "height": 800})
        self._page.set_default_timeout(ACTION_TIMEOUT_MS)

    def _teardown(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
        self._browser = self._page = self._playwright = None

    def _alive(self) -> bool:
        return (
            self._browser is not None
            and self._page is not None
            and self._browser.is_connected()
            and not self._page.is_closed()
        )

    def _ensure(self) -> None:
        """Start the browser if it isn't running, or relaunch it if the window was closed."""
        if self._alive():
            return
        reason = "no browser running yet" if self._browser is None else "window closed or browser crashed"
        log.info(json.dumps({"event": "browser_start", "reason": reason}))
        self._teardown()
        self._launch()
        # Element numbers from before this moment must not match the new page.
        self.snapshot_id += 1

    def _settle(self) -> None:
        try:
            self._page.wait_for_load_state("load", timeout=5000)
        except PlaywrightTimeout:
            pass

    def _snapshot(self) -> dict:
        self._settle()
        try:
            data = self._page.evaluate(SNAPSHOT_JS, MAX_ELEMENTS)
        except PlaywrightError:
            # The page was still navigating. Wait once and try again.
            self._page.wait_for_timeout(1000)
            data = self._page.evaluate(SNAPSHOT_JS, MAX_ELEMENTS)
        self.snapshot_id += 1
        text = data["text"]
        return {
            "snapshot_id": self.snapshot_id,
            "url": self._page.url,
            "title": self._page.title(),
            "elements": data["elements"],
            "dialog": data.get("dialog"),
            "text": text[:MAX_TEXT],
            "text_truncated": len(text) > MAX_TEXT,
        }

    def _check(self, snapshot_id: int) -> None:
        if snapshot_id != self.snapshot_id:
            raise RefError("the page changed since the last snapshot. Use the latest page's numbers")

    def _locate(self, ref: int):
        locator = self._page.locator(f'[data-ref="{ref}"]')
        if locator.count() == 0:
            raise RefError(f"element {ref} is not on the page any more. Use the latest page's numbers")
        return locator.first

    def state(self) -> dict:
        """The current page, without starting a browser. Used at the start of each task."""
        if not self._alive():
            return {"open": False}
        return {"open": True, **self._snapshot()}

    def snapshot(self) -> dict:
        self._ensure()
        return self._snapshot()

    def open(self, url: str) -> dict:
        self._ensure()
        if not url.startswith(("http://", "https://")):
            raise ValueError("url must start with http:// or https://")
        self._page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
        return self._snapshot()

    def click(self, ref: int, snapshot_id: int) -> dict:
        self._ensure()
        self._check(snapshot_id)
        try:
            self._locate(ref).click(timeout=CLICK_TIMEOUT_MS)
        except PlaywrightTimeout as error:
            if "intercepts pointer events" in str(error):
                raise RefError(
                    f"element {ref} is covered by another element, such as a dialog. "
                    "Choose an element inside the open dialog, or use the latest page as it is"
                ) from None
            raise
        return self._snapshot()

    def type(self, ref: int, snapshot_id: int, text: str, submit: bool) -> dict:
        self._ensure()
        self._check(snapshot_id)
        if not 0 < len(text) <= MAX_TYPED:
            raise ValueError(f"text must be 1 to {MAX_TYPED} characters")
        locator = self._locate(ref)
        is_field = locator.evaluate(
            "e => e.tagName === 'INPUT' || e.tagName === 'TEXTAREA' || e.isContentEditable"
        )
        if not is_field:
            raise ValueError(f"element {ref} is not a text field")
        locator.fill(text)
        if submit:
            locator.press("Enter")
        return self._snapshot()

    def close(self) -> dict:
        self._teardown()
        self.snapshot_id += 1
        return {"closed": True, "snapshot_id": self.snapshot_id, "url": "", "title": "",
                "elements": [], "dialog": None, "text": "", "text_truncated": False}


def as_int(value, name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a whole number") from None


ROUTES = {
    "/open": lambda b, body: b.open(str(body["url"]).strip()),
    "/click": lambda b, body: b.click(as_int(body.get("ref"), "ref"),
                                      as_int(body.get("snapshot_id"), "snapshot_id")),
    "/type": lambda b, body: b.type(as_int(body.get("ref"), "ref"),
                                    as_int(body.get("snapshot_id"), "snapshot_id"),
                                    str(body.get("text", "")), bool(body.get("submit", False))),
    "/close": lambda b, body: b.close(),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        return hmac.compare_digest(self.headers.get("X-Sandbox-Token", ""), TOKEN)

    def _read(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("the body must be a JSON object")
        return data

    def _act(self, name: str, action) -> None:
        for attempt in (1, 2):
            try:
                result = action()
                break
            except RefError as error:
                return self._json(409, {"error": str(error)})
            except PlaywrightTimeout as error:
                return self._json(504, {"error": f"the browser timed out: {error}"})
            except PlaywrightError as error:
                # The window closed during the request. Restart once and retry.
                if attempt == 1 and "closed" in str(error).lower():
                    try:
                        self.server.browser._ensure()
                        continue
                    except Exception as restart_error:
                        return self._json(500, {"error": f"could not restart the browser: {restart_error}"})
                return self._json(500, {"error": f"browser error: {error}"})
            except (KeyError, ValueError) as error:
                return self._json(400, {"error": f"bad request: {error}"})
        log.info(json.dumps({"event": name, "url": result["url"],
                             "elements": len(result["elements"]), "snapshot_id": result["snapshot_id"]}))
        self._json(200, result)

    def do_GET(self):
        if self.path == "/health":
            return self._json(200, {"status": "ok"})
        if not self._authorized():
            return self._json(401, {"error": "missing or wrong token"})
        if self.path == "/snapshot":
            return self._act("snapshot", lambda: self.server.browser.snapshot())
        if self.path == "/state":
            try:
                return self._json(200, self.server.browser.state())
            except PlaywrightError as error:
                return self._json(500, {"error": f"browser error: {error}"})
        self._json(404, {"error": "unknown path"})

    def do_POST(self):
        if not self._authorized():
            return self._json(401, {"error": "missing or wrong token"})
        route = ROUTES.get(self.path)
        if route is None:
            return self._json(404, {"error": "unknown path"})
        try:
            body = self._read()
        except ValueError as error:
            return self._json(400, {"error": f"bad request: {error}"})
        self._act(self.path[1:], lambda: route(self.server.browser, body))


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    # Playwright's sync API stays on one thread. HTTPServer handles one request at a time,
    # so the browser is only used from this thread.
    server.browser = Browser()
    log.info(json.dumps({"event": "started", "port": PORT}))
    server.serve_forever()