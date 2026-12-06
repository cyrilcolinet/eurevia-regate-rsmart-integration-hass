"""Parse the reGATE's retained syslog tail (pure logic, no HA imports).

`{prefix}/logs` carries the last ~50 syslog lines of the hub, the source the
thermostat comm losses are actually recorded in:

    Nov 18 23:45:40 reGATE0D3C… flows.js: [ERROR] (node-red) [107][Chambre du Poux][get][/][failure] [AZ301] Thermostat - Perte de communication (Mode dégradé actif) - …

The hub's own tally is the record of the brief drops a 5-minute health tick
cannot see. Lines that do not match the one shape observed are kept raw rather
than dropped, so an unknown format stays visible instead of reading as silence.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

# `Mon DD HH:MM:SS host source: [LEVEL] rest` — syslog, and with no year in it.
_LINE = re.compile(
    r"^(?P<timestamp>[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+(?P<source>[^:\s]+):\s+"
    r"\[(?P<level>[A-Z]+)\]\s*(?P<rest>.*)$"
)
_BRACKETS = re.compile(r"\[([^\]]*)\]")
_CODE = re.compile(r"\[([A-Z]{2}\d{3})\]")

HOST_PLACEHOLDER = "<hub>"
LABEL_PLACEHOLDER = "<zone>"


@dataclass(frozen=True, slots=True)
class HubLogEntry:
    raw: str
    timestamp: str | None = None
    level: str | None = None
    source: str | None = None
    code: str | None = None
    label: str | None = None
    message: str | None = None

    @property
    def is_error(self) -> bool:
        return self.level == "ERROR"


def _dedupe_message(text: str, code: str | None) -> str:
    """The hub repeats the message after ` - [CODE] `; keep one copy.

    The separator has to carry the code: the message itself contains a ` - `.
    """
    text = text.strip()
    separator = f" - [{code}] " if code else " - "
    head, found, tail = text.partition(separator)
    if found and head.strip() and head.strip() == tail.strip():
        return head.strip()
    return text


def parse_hub_log(payload: str | None) -> list[HubLogEntry]:
    """Oldest line first, as the hub publishes them."""
    entries: list[HubLogEntry] = []
    for line in (payload or "").splitlines():
        line = line.strip()
        if not line:
            continue
        match = _LINE.match(line)
        if match is None:
            entries.append(HubLogEntry(raw=line))
            continue
        rest = match.group("rest")
        code_match = _CODE.search(rest)
        code = code_match.group(1) if code_match else None
        groups = [group for group in _BRACKETS.findall(rest) if group != code]
        message = _dedupe_message(rest[code_match.end() :], code) if code_match else None
        entries.append(
            HubLogEntry(
                raw=line,
                timestamp=match.group("timestamp"),
                level=match.group("level"),
                source=match.group("source"),
                code=code,
                # Shape is `[id][label][verb][path][result]`, so the label is second.
                label=groups[1] or None if len(groups) > 1 else None,
                message=message or None,
            )
        )
    return entries


def summarize_hub_log(entries: list[HubLogEntry]) -> dict[str, Any]:
    """Counts and the newest error, small enough to live in entity attributes."""
    errors = [entry for entry in entries if entry.is_error]
    last = errors[-1] if errors else None
    return {
        "lines": len(entries),
        "errors": len(errors),
        "last_error_at": last.timestamp if last else None,
        "last_error_code": last.code if last else None,
        "last_error_label": last.label if last else None,
        "last_error_message": last.message if last else None,
        "errors_by_code": dict(Counter(entry.code for entry in errors if entry.code)),
        "errors_by_label": dict(Counter(entry.label for entry in errors if entry.label)),
    }


def redact_hub_log(payload: str | None) -> str:
    """Scrub the hub serial and the zone names before the text leaves the house.

    `async_redact_data` only matches dict keys, and diagnostics get pasted into
    GitHub issues, so the raw text has to be scrubbed by hand.
    """
    lines: list[str] = []
    for entry in parse_hub_log(payload):
        line = entry.raw
        match = _LINE.match(line)
        if match:
            line = line.replace(match.group("host"), HOST_PLACEHOLDER)
        if entry.label:
            line = line.replace(f"[{entry.label}]", f"[{LABEL_PLACEHOLDER}]")
            line = line.replace(entry.label, LABEL_PLACEHOLDER)
        lines.append(line)
    return "\n".join(lines)
