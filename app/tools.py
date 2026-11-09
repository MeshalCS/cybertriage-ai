"""Read-only tools backed by the local synthetic alert dataset."""
import ipaddress
import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field, field_validator, model_validator


DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "alerts.json"
SEVERITIES = ("critical", "high", "medium", "low")
STATUSES = ("open", "investigating", "contained", "resolved")
ALERT_ID_PATTERN = re.compile(r"^ALT-\d{3}$")
DOCUMENTATION_NETWORKS = tuple(
	ipaddress.ip_network(network)
	for network in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)


class AlertRecord(BaseModel):
	alert_id: str = Field(pattern=r"^ALT-\d{3}$")
	title: str = Field(min_length=1)
	description: str = Field(min_length=1)
	severity: Literal["critical", "high", "medium", "low"]
	category: Literal[
		"suspicious_powershell_execution",
		"brute_force_authentication",
		"malware_detection",
		"suspicious_network_connection",
		"privilege_escalation",
		"data_exfiltration_indicators",
		"unusual_login_activity",
		"suspicious_file_execution",
	]
	source_ip: str
	destination_ip: str
	hostname: str = Field(min_length=1)
	timestamp: datetime
	status: Literal["open", "investigating", "contained", "resolved"]
	indicators: list[str]
	recommended_actions: list[str]

	@field_validator("source_ip", "destination_ip")
	@classmethod
	def require_documentation_ip(cls, value: str) -> str:
		address = ipaddress.ip_address(value)
		if not any(address in network for network in DOCUMENTATION_NETWORKS):
			raise ValueError("synthetic alert IPs must use documentation-reserved ranges")
		return value

	@field_validator("timestamp")
	@classmethod
	def require_timezone(cls, value: datetime) -> datetime:
		if value.tzinfo is None or value.utcoffset() is None:
			raise ValueError("timestamp must include a timezone")
		return value


class AlertDataset(BaseModel):
	dataset_label: str
	schema_version: str
	alerts: list[AlertRecord] = Field(min_length=15)

	@field_validator("dataset_label")
	@classmethod
	def require_synthetic_label(cls, value: str) -> str:
		if "SYNTHETIC" not in value.upper():
			raise ValueError("dataset must be explicitly labeled synthetic")
		return value

	@model_validator(mode="after")
	def require_unique_alert_ids(self):
		alert_ids = [alert.alert_id for alert in self.alerts]
		if len(alert_ids) != len(set(alert_ids)):
			raise ValueError("alert_id values must be unique")
		return self


@lru_cache(maxsize=1)
def load_alert_dataset() -> AlertDataset:
	"""Load and validate the local, explicitly synthetic alert dataset."""
	with DATA_PATH.open(encoding="utf-8") as dataset_file:
		return AlertDataset.model_validate(json.load(dataset_file))


def _alert_dict(alert: AlertRecord) -> dict:
	return alert.model_dump(mode="json")


@tool
def get_alert(alert_id: str) -> dict:
	"""Retrieve one synthetic alert by ID, for example ALT-001."""
	normalized_id = alert_id.strip().upper()
	if not ALERT_ID_PATTERN.fullmatch(normalized_id):
		return {"error": "alert_id must use the format ALT-001."}
	for alert in load_alert_dataset().alerts:
		if alert.alert_id == normalized_id:
			return {"dataset_label": load_alert_dataset().dataset_label, "alert": _alert_dict(alert)}
	return {"error": f"No synthetic alert found for {normalized_id}."}


@tool
def get_alert_statistics(severity: str | None = None) -> dict:
	"""Count synthetic alerts, optionally limited to critical, high, medium, or low severity."""
	if severity is not None and severity.lower() not in SEVERITIES:
		return {"error": f"severity must be one of: {', '.join(SEVERITIES)}."}
	alerts = load_alert_dataset().alerts
	matched = [alert for alert in alerts if severity is None or alert.severity == severity.lower()]
	return {
		"dataset_label": load_alert_dataset().dataset_label,
		"total_alerts": len(alerts),
		"matched_alerts": len(matched),
		"severity_filter": severity.lower() if severity else None,
		"severity_counts": {
			level: sum(alert.severity == level for alert in alerts) for level in SEVERITIES
		},
		"status_counts": {
			status: sum(alert.status == status for alert in matched) for status in STATUSES
		},
	}


@tool
def get_host_alerts(hostname: str) -> dict:
	"""Retrieve all synthetic alerts for a hostname, case-insensitively."""
	normalized_host = hostname.strip().casefold()
	if not normalized_host or len(normalized_host) > 128:
		return {"error": "hostname must contain between 1 and 128 characters."}
	alerts = [
		_alert_dict(alert)
		for alert in load_alert_dataset().alerts
		if alert.hostname.casefold() == normalized_host
	]
	return {"dataset_label": load_alert_dataset().dataset_label, "hostname": hostname, "alerts": alerts}


@tool
def get_alerts_by_severity(severity: str) -> dict:
	"""Retrieve synthetic alert records matching critical, high, medium, or low severity."""
	normalized_severity = severity.strip().lower()
	if normalized_severity not in SEVERITIES:
		return {"error": f"severity must be one of: {', '.join(SEVERITIES)}."}
	alerts = [
		_alert_dict(alert)
		for alert in load_alert_dataset().alerts
		if alert.severity == normalized_severity
	]
	return {
		"dataset_label": load_alert_dataset().dataset_label,
		"severity": normalized_severity,
		"count": len(alerts),
		"alerts": alerts,
	}


@tool
def get_related_alerts(alert_id: str) -> dict:
	"""Find other synthetic alerts sharing the specified alert's hostname or indicators."""
	normalized_id = alert_id.strip().upper()
	if not ALERT_ID_PATTERN.fullmatch(normalized_id):
		return {"error": "alert_id must use the format ALT-001."}
	dataset = load_alert_dataset()
	alert_by_id = {alert.alert_id: alert for alert in dataset.alerts}
	target = alert_by_id.get(normalized_id)
	if target is None:
		return {"error": f"No synthetic alert found for {normalized_id}."}
	target_indicators = {indicator.casefold() for indicator in target.indicators}
	related = []
	for candidate in dataset.alerts:
		if candidate.alert_id == target.alert_id:
			continue
		shared_indicators = sorted(
			target_indicators & {indicator.casefold() for indicator in candidate.indicators}
		)
		relations = []
		if candidate.hostname.casefold() == target.hostname.casefold():
			relations.append("shared_host")
		if shared_indicators:
			relations.append("shared_indicator")
		if relations:
			related.append(
				{
					"alert": _alert_dict(candidate),
					"relationships": relations,
					"shared_indicators": shared_indicators,
				}
			)
	return {
		"dataset_label": dataset.dataset_label,
		"alert_id": target.alert_id,
		"related_alerts": sorted(related, key=lambda row: row["alert"]["alert_id"]),
	}


STAGE04_TOOLS = [get_alert, get_alert_statistics, get_host_alerts]
STAGE05_TOOLS = [*STAGE04_TOOLS, get_alerts_by_severity, get_related_alerts]
TOOLS = STAGE05_TOOLS



# ---------------------------------------------------------------- Stage 11: write tools (mocked)
# These tools stand for actions that change the world (case management, EDR containment).
# They are mocked: they validate their arguments against the synthetic dataset, never modify
# data/alerts.json, and append what they "did" to a local action log, which shows exactly
# which writes ran and under which thread. They are only reachable through human approval.
import os
from datetime import timezone

from langchain_core.runnables import RunnableConfig

ACTION_LOG_ENV = "CYBERTRIAGE_ACTION_LOG"
DEFAULT_ACTION_LOG = Path(__file__).resolve().parent.parent / "var" / "mock_actions.jsonl"
WRITABLE_STATUSES = ("investigating", "contained", "resolved")


def action_log_path() -> Path:
	return Path(os.getenv(ACTION_LOG_ENV) or DEFAULT_ACTION_LOG)


def _record_action(tool_name: str, args: dict, result: str, config: RunnableConfig | None) -> None:
	path = action_log_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	entry = {
		"timestamp_utc": datetime.now(timezone.utc).isoformat(),
		"tool": tool_name,
		"args": args,
		"result": result,
		"thread_id": ((config or {}).get("configurable") or {}).get("thread_id"),
	}
	with path.open("a", encoding="utf-8") as log:
		log.write(json.dumps(entry) + "\n")


def read_action_log(path: Path | None = None) -> list[dict]:
	path = path or action_log_path()
	if not path.is_file():
		return []
	return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@tool
def update_alert_status(alert_id: str, status: str, note: str, config: RunnableConfig) -> str:
	"""Change a synthetic alert's status in the case-management system (investigating, contained or resolved) and attach a note. This WRITES and requires analyst approval."""
	normalized_id = alert_id.strip().upper()
	normalized_status = status.strip().lower()
	if not ALERT_ID_PATTERN.fullmatch(normalized_id):
		return "Error: alert_id must use the format ALT-001. Nothing was changed."
	if normalized_id not in {alert.alert_id for alert in load_alert_dataset().alerts}:
		return f"Error: no synthetic alert {normalized_id}. Nothing was changed."
	if normalized_status not in WRITABLE_STATUSES:
		return f"Error: status must be one of {', '.join(WRITABLE_STATUSES)}. Nothing was changed."
	if not note or len(note) > 500:
		return "Error: a note of 1-500 characters is required. Nothing was changed."
	result = f"MOCK: {normalized_id} status set to {normalized_status} (note: {note.strip()})"
	_record_action("update_alert_status", {"alert_id": normalized_id, "status": normalized_status, "note": note.strip()}, result, config)
	return result


@tool
def isolate_host(hostname: str, reason: str, config: RunnableConfig) -> str:
	"""Network-isolate a synthetic host through the EDR console, giving the reason. This WRITES and requires analyst approval."""
	normalized_host = hostname.strip().upper()
	if normalized_host not in {alert.hostname.upper() for alert in load_alert_dataset().alerts}:
		return f"Error: no synthetic host {normalized_host} in the dataset. Nothing was isolated."
	if not reason or len(reason) > 500:
		return "Error: a reason of 1-500 characters is required. Nothing was isolated."
	result = f"MOCK: {normalized_host} isolated from the network (reason: {reason.strip()})"
	_record_action("isolate_host", {"hostname": normalized_host, "reason": reason.strip()}, result, config)
	return result


WRITE_TOOL_LIST = [update_alert_status, isolate_host]
WRITE_TOOLS = {tool_item.name for tool_item in WRITE_TOOL_LIST}
