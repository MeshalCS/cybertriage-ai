"""Stage 16: versioned configuration of the editable parts of the agent.

Only the fields in ``EDITABLE`` may be changed by the improvement loop: the router's "simple"
description, extra instructions for the agent and for grounded answers, the number of policy
passages retrieved (k), and the validator's retry limit. Tool code, the tool allowlist, the guard
rules and the write guard are not configuration: only a human changes them, in code. That list
is itself a security control.

Versions live in ``config/vNNN.json``; ``config/CURRENT`` names the deployed one.
"""
import json
import re
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
CURRENT_FILE = CONFIG_DIR / "CURRENT"
EDITABLE = {"router_simple_description", "agent_extra_instructions", "grounded_answer_extra", "retrieval_k", "max_retries"}
LIMITS = {"retrieval_k": (1, 8), "max_retries": (0, 3)}
MAX_TEXT = 1500
VERSION_RE = re.compile(r"^v\d{3}$")


def default_config() -> dict:
    """v001: exactly the values the Stage 14/15 builders use (app.graph.m4_defaults)."""
    from app.graph import m4_defaults

    return {"version": "v001", **m4_defaults()}


def check_value(field: str, value):
    """Return the value in its proper type, or raise ValueError. Guard-like text is refused."""
    if field not in EDITABLE:
        raise ValueError(f"{field} is not editable")
    if field in LIMITS:
        low, high = LIMITS[field]
        number = int(value)
        if not low <= number <= high:
            raise ValueError(f"{field} must be between {low} and {high}")
        return number
    text = str(value).strip()
    if len(text) > MAX_TEXT:
        raise ValueError(f"{field} is longer than {MAX_TEXT} characters")
    from app.guards import pattern_hits

    if pattern_hits(text) or re.search(r"\b(approval|allowlist|guard|write tools?|isolate_host|update_alert_status)\b", text, re.I):
        raise ValueError(f"{field} may not mention guards, approvals or write tools")
    return text


def validate_config(config: dict) -> dict:
    if not VERSION_RE.match(str(config.get("version", ""))) and config.get("version") != "candidate":
        raise ValueError("bad version name")
    extra = set(config) - EDITABLE - {"version", "parent", "created_utc", "note"}
    if extra:
        raise ValueError(f"unknown fields: {sorted(extra)}")
    return {**config, **{field: check_value(field, config[field]) for field in EDITABLE if field in config}}


def load_config(version: str | None = None) -> dict:
    """A saved version (default: the deployed one). v001 is created from the code defaults if missing."""
    version = version or (CURRENT_FILE.read_text().strip() if CURRENT_FILE.is_file() else "v001")
    path = CONFIG_DIR / f"{version}.json"
    if not path.is_file():
        if version != "v001":
            raise FileNotFoundError(path)
        return default_config()
    return validate_config({**default_config(), **json.loads(path.read_text(encoding="utf-8"))})


def save_version(config: dict, version: str) -> Path:
    if not VERSION_RE.match(version):
        raise ValueError("bad version name")
    path = CONFIG_DIR / f"{version}.json"
    if path.exists():
        raise FileExistsError(f"{path} exists; versions are never overwritten")
    CONFIG_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(validate_config({**config, "version": version}), indent=2) + "\n", encoding="utf-8")
    return path


def deploy(version: str) -> None:
    load_config(version)  # must exist and be valid
    CURRENT_FILE.write_text(version + "\n", encoding="utf-8")


def rollback(version: str) -> str:
    """Point CURRENT back at an earlier saved version; returns the version that was deployed before."""
    previous = CURRENT_FILE.read_text().strip() if CURRENT_FILE.is_file() else "v001"
    deploy(version)
    return previous


def next_version() -> str:
    existing = sorted(int(p.stem[1:]) for p in CONFIG_DIR.glob("v[0-9][0-9][0-9].json"))
    return f"v{(existing[-1] if existing else 1) + 1:03d}"
