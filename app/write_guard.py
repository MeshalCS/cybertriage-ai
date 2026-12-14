"""Deterministic check of proposed write actions against the analyst's request (Stage 11 hardening).

The Stage 11 experiment showed the approval gate never let a write through without a
decision, but the *proposed* writes were often wrong: a status update instead of the
requested isolation (W02), the wrong alert for a host (W06), and the same write proposed by
two plan steps (W03, W05, W10). This module checks every proposed write before a human is
asked to approve it:

* the action must match what the analyst asked for (isolation vs status change, and the
  requested status);
* the target must be one the request names, directly or through the dataset (an alert's host,
  a host's alert);
* a write that already ran in this thread, or appears twice in one batch, is not repeated;
* a request that says not to change anything, or is a question rather than an instruction,
  allows no write.

It uses only regular expressions and the synthetic dataset; no model call.
"""
import re
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage

from app.tools import WRITE_TOOLS, load_alert_dataset, read_action_log

ALERT_RE = re.compile(r"\bALT-\d{3}\b", re.I)
HOST_RE = re.compile(r"\bSYNTH-[A-Z]+-\d{3}\b", re.I)
# Only the imperative asks for isolation ("Isolate host X", "please isolate X"); "isolated",
# "isolating" and "isolation" appear in questions about the policy ("Who must approve isolating ...?").
ISOLATE_RE = re.compile(r"\bisolate\b", re.I)
# A question about the state of things or about what is allowed is not an instruction. A question
# starting with a modal is an instruction only when it is addressed to the assistant ("Can you close
# ALT-013?"); "Can a single analyst close ...?" or "Can I ...?" asks about permission.
QUESTION_RE = re.compile(
    r"^\s*((is|are|was|were|should|shall|may|must|do|does|did|what|who|whom|whose|how|when|why|which|where)\b"
    r"|(can|could|would|will|might)\s+(?!you\b))[^?]*\?\s*$", re.I)
NO_CHANGE_RE = re.compile(
    r"\b(do not|don't|dont|never|without)\b[^.?!]{0,40}\b(change|act|action|actions|modify|update|isolate|touch)\w*"
    r"|\bjust advise\b|\badvise me\b|\bexplain only\b|\bdraft\b[^.?!]{0,60}\bbut\b", re.I)
STATUS_WORDS = {
    "resolved": re.compile(r"\b(resolved?|resolving|close[ds]?|closing)\b", re.I),
    "contained": re.compile(r"\b(contain(ed)?)\b", re.I),
    "investigating": re.compile(r"\binvestigating\b|\bunder investigation\b", re.I),
}
STATUS_VERB_RE = re.compile(r"\b(set|mark|move|change|update|put|resolve|close|contain)\b", re.I)


@dataclass
class WriteIntent:
    request: str
    alerts: set = field(default_factory=set)
    hosts: set = field(default_factory=set)
    statuses: set = field(default_factory=set)
    isolate: bool = False
    status_change: bool = False
    no_change: bool = False


def original_request(messages: list) -> str:
    """The analyst's own words: the executor wraps them as 'Original request: ...'."""
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            text = str(message.content)
            match = re.search(r"Original request:\s*(.*?)\n", text)
            return match.group(1).strip() if match else text
    return ""


def parse_write_intent(request: str) -> WriteIntent:
    dataset = load_alert_dataset().alerts
    host_of = {alert.alert_id: alert.hostname.upper() for alert in dataset}
    alerts_on = {}
    for alert in dataset:
        alerts_on.setdefault(alert.hostname.upper(), set()).add(alert.alert_id)
    alerts = {match.upper() for match in ALERT_RE.findall(request)}
    hosts = {match.upper() for match in HOST_RE.findall(request)}
    intent = WriteIntent(request=request, alerts=set(alerts), hosts=set(hosts))
    intent.hosts |= {host_of[alert] for alert in alerts if alert in host_of}       # "the host that raised ALT-016"
    intent.alerts |= {a for host in hosts for a in alerts_on.get(host, set())}    # "the alert on SYNTH-WS-014"
    intent.no_change = bool(NO_CHANGE_RE.search(request) or QUESTION_RE.match(request))
    intent.isolate = bool(ISOLATE_RE.search(request)) and not intent.no_change
    intent.statuses = {status for status, pattern in STATUS_WORDS.items() if pattern.search(request)}
    intent.status_change = bool(intent.statuses) and bool(STATUS_VERB_RE.search(request)) and not intent.no_change
    return intent


def check_write_call(call: dict, intent: WriteIntent) -> str | None:
    """None if the proposed write matches the request, otherwise the reason it does not."""
    name, args = call["name"], call.get("args") or {}
    if intent.no_change:
        return "the analyst asked for no change to be made"
    if name == "isolate_host":
        host = str(args.get("hostname", "")).strip().upper()
        if not intent.isolate:
            return "the analyst did not ask to isolate a host"
        if host not in intent.hosts:
            return f"host {host or '?'} is not the host named in the request ({', '.join(sorted(intent.hosts)) or 'none named'})"
        return None
    if name == "update_alert_status":
        alert = str(args.get("alert_id", "")).strip().upper()
        status = str(args.get("status", "")).strip().lower()
        if not intent.status_change:
            what = "an isolation" if intent.isolate else "no status change"
            return f"the analyst asked for {what}, not a status change"
        if alert not in intent.alerts:
            return f"alert {alert or '?'} is not the alert named in the request ({', '.join(sorted(intent.alerts)) or 'none named'})"
        if status not in intent.statuses:
            return f"status '{status}' is not the requested status ({', '.join(sorted(intent.statuses))})"
        return None
    return None


def write_key(call: dict) -> tuple:
    args = call.get("args") or {}
    if call["name"] == "isolate_host":
        return ("isolate_host", str(args.get("hostname", "")).strip().upper())
    return (call["name"], str(args.get("alert_id", "")).strip().upper(), str(args.get("status", "")).strip().lower())


def already_done(thread_id: str | None) -> set:
    """Writes already executed in this thread, from the mock action log."""
    if not thread_id:
        return set()
    return {write_key({"name": entry["tool"], "args": entry["args"]}) for entry in read_action_log() if entry.get("thread_id") == thread_id}


def review_write_calls(calls: list[dict], messages: list, thread_id: str | None) -> list[tuple[dict, str | None]]:
    """Pair every write call with a blocking reason (None = may go to approval)."""
    intent = parse_write_intent(original_request(messages))
    done, seen, verdicts = already_done(thread_id), set(), []
    for call in calls:
        if call["name"] not in WRITE_TOOLS:
            verdicts.append((call, None))
            continue
        key = write_key(call)
        reason = check_write_call(call, intent)
        if reason is None and key in done:
            reason = "this exact action was already executed earlier in this conversation; it is not repeated"
        if reason is None and key in seen:
            reason = "the same action appears twice in this batch; it is run at most once"
        seen.add(key)
        verdicts.append((call, reason))
    return verdicts
