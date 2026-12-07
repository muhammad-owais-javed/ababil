"""Browser service checks. Run from the project folder:

docker run --rm --network ababil_default --env-file .env \
  -v "$PWD":/app -w /app python:3.11-slim python checks/browser_step2.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("BROWSER_URL", "http://sandbox-service:8002").rstrip("/")
TOKEN = os.environ["SANDBOX_TOKEN"]
results: list[bool] = []


def call(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"X-Sandbox-Token": TOKEN, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.load(error)
        except ValueError:
            return error.code, {"error": error.reason}


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def expect_ok(name: str, status: int, data: dict) -> dict | None:
    """Record a PASS or FAIL for a request. Returns the data only if the request succeeded."""
    good = status == 200
    check(name, good, "" if good else f"HTTP {status}: {data.get('error', data)}")
    return data if good else None


def find(snapshot: dict, label: str, kind: str) -> dict | None:
    for element in snapshot.get("elements", []):
        if label.lower() in element["label"].lower() and element["kind"] == kind:
            return element
    return None


def finish() -> None:
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)


# 1. Open a page and read its numbered elements
snap = expect_ok("open docs.tai.ga", *call("POST", "/open", {"url": "https://docs.tai.ga/"}))
if snap is None:
    finish()
check("page title is Taiga", "Taiga" in snap.get("title", ""), snap.get("title", ""))
print("    first numbered elements:")
for element in snap["elements"][:12]:
    print(f"      [{element['ref']}] {element['kind']}: {element['label']}")

# 2. Click a numbered link
link = find(snap, "Set up your organization", "link")
check("sidebar link is numbered", link is not None, f"ref {link['ref'] if link else '-'}")
if link is None:
    finish()
old_id = snap["snapshot_id"]
after = expect_ok("click by number", *call("POST", "/click", {"ref": link["ref"], "snapshot_id": old_id}))
if after is not None:
    check("click navigated to the page", "set-up-your-organization" in after.get("url", ""), after.get("url", ""))

# 3. A snapshot_id from before the click must be refused
status, data = call("POST", "/click", {"ref": 1, "snapshot_id": old_id})
check("stale snapshot_id is refused", status == 409, f"HTTP {status}")

# 4. Search by label: open the search box, then type into the field labelled as search
snap = expect_ok("open docs.tai.ga again", *call("POST", "/open", {"url": "https://docs.tai.ga/"}))
if snap is None:
    finish()
search = find(snap, "Search", "button")
if search is None:
    check("Search button is numbered", False)
    finish()
snap = expect_ok("click Search", *call("POST", "/click", {"ref": search["ref"], "snapshot_id": snap["snapshot_id"]}))
if snap is None:
    finish()
field = next((e for e in snap["elements"] if e["kind"] == "field"), None)
if field is None:
    check("a text field appears after clicking Search", False)
    finish()
typed = expect_ok("type into the search field", *call("POST", "/type", {
    "ref": field["ref"], "snapshot_id": snap["snapshot_id"], "text": "Set up"}))
if typed is not None:
    value = next((e.get("value") for e in typed["elements"] if e["ref"] == field["ref"]), None)
    check("typed text is in the field", value == "Set up", f"value={value!r}")

finish()