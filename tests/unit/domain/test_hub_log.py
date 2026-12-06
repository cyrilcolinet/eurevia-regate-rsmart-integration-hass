"""Tests for the reGATE syslog tail parser."""

from __future__ import annotations

from eurevia_regate_rsmart.domain.hub_log import (
    HOST_PLACEHOLDER,
    LABEL_PLACEHOLDER,
    parse_hub_log,
    redact_hub_log,
    summarize_hub_log,
)

ALARM = (
    "Nov 18 23:45:40 reGATE0D3CA209DAB57DE4 flows.js: [ERROR] (node-red) "
    "[107][Chambre du Poux][get][/][failure] [AZ301] Thermostat - Perte de communication "
    "(Mode dégradé actif) - [AZ301] Thermostat - Perte de communication (Mode dégradé actif)"
)
OTHER_ALARM = ALARM.replace("Chambre du Poux", "Chambre Noupys").replace("AZ301", "AZ201")
LATER = OTHER_ALARM.replace("Nov 18 23:45:40", "Dec  3 20:13:42")


def test_parses_the_observed_alarm_shape():
    (entry,) = parse_hub_log(ALARM)
    assert entry.timestamp == "Nov 18 23:45:40"
    assert entry.level == "ERROR"
    assert entry.source == "flows.js"
    assert entry.code == "AZ301"
    assert entry.label == "Chambre du Poux"
    # The hub repeats the message after " - "; one copy is kept.
    assert entry.message == "Thermostat - Perte de communication (Mode dégradé actif)"
    assert entry.is_error is True


def test_single_digit_day_keeps_its_double_space():
    (entry,) = parse_hub_log(LATER)
    assert entry.timestamp == "Dec  3 20:13:42"


def test_unknown_lines_are_kept_raw_not_dropped():
    entries = parse_hub_log("something the hub never logged before\n\n" + ALARM)
    assert len(entries) == 2
    assert entries[0].raw == "something the hub never logged before"
    assert entries[0].level is None
    assert entries[0].is_error is False


def test_blank_payload_parses_to_nothing():
    assert parse_hub_log(None) == []
    assert parse_hub_log("") == []
    assert parse_hub_log("\n  \n") == []


def test_summary_tallies_and_takes_the_newest_error():
    summary = summarize_hub_log(parse_hub_log("\n".join([ALARM, OTHER_ALARM, LATER])))
    assert summary["lines"] == 3
    assert summary["errors"] == 3
    assert summary["last_error_at"] == "Dec  3 20:13:42"
    assert summary["last_error_code"] == "AZ201"
    assert summary["last_error_label"] == "Chambre Noupys"
    assert summary["errors_by_code"] == {"AZ301": 1, "AZ201": 2}
    assert summary["errors_by_label"] == {"Chambre du Poux": 1, "Chambre Noupys": 2}


def test_summary_of_an_empty_log_reports_no_error():
    summary = summarize_hub_log([])
    assert summary["errors"] == 0
    assert summary["last_error_at"] is None
    assert summary["errors_by_code"] == {}


def test_redaction_removes_the_serial_and_the_zone_name():
    redacted = redact_hub_log(ALARM)
    assert "reGATE0D3CA209DAB57DE4" not in redacted
    assert "Chambre du Poux" not in redacted
    assert HOST_PLACEHOLDER in redacted
    assert LABEL_PLACEHOLDER in redacted
    # The diagnosis itself must survive.
    assert "AZ301" in redacted
    assert "Perte de communication" in redacted


def test_redaction_keeps_lines_it_cannot_parse():
    assert redact_hub_log("a line of an unknown shape") == "a line of an unknown shape"
