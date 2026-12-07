"""Role-based model client. Stages ask for a role; this file picks the model."""
import json
import tomllib
import urllib.request
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "roles.toml"
OLLAMA_URL = "http://127.0.0.1:11434"


def load_roles(path=CONFIG_PATH):
    with open(path, "rb") as f:
        return tomllib.load(f)["roles"]


def model_for(role, roles=None):
    roles = roles if roles is not None else load_roles()
    if role not in roles:
        raise KeyError(f"Unknown role: {role!r}. Known roles: {sorted(roles)}")
    return roles[role]


def generate(role, prompt, roles=None, url=OLLAMA_URL, timeout=120, schema=None):
    cfg = model_for(role, roles)
    payload = {
        "model": cfg["model"],
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": cfg.get("temperature", 0.2)},
    }
    if schema is not None:
        # Ollama constrains the reply to this JSON schema.
        payload["format"] = schema
    req = urllib.request.Request(
        f"{url}/api/generate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())["response"]