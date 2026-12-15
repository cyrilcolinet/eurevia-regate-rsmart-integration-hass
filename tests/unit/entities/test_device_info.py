"""Device infos are built through the constructor, never set by key.

Home Assistant turned `DeviceInfo` into a dataclass and deprecates the old
TypedDict access (`info["sw_version"] = ...`, `**info`), which stops working in
2027.12. The suite stubs `DeviceInfo` as a plain `dict`, where both still work,
so these tests swap in a stub that only accepts keyword arguments.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from eurevia_regate_rsmart import entity


class _StrictDeviceInfo:
    """Keyword-only, like the dataclass, and refuses every mapping access."""

    def __init__(self, **fields):
        self.fields = fields

    def __setitem__(self, key, value):
        raise AssertionError(f"DeviceInfo[{key!r}] set by key")

    def __getitem__(self, key):
        raise AssertionError(f"DeviceInfo[{key!r}] read by key")

    def keys(self):
        raise AssertionError("DeviceInfo unpacked as a mapping")


@pytest.fixture
def strict_device_info(monkeypatch):
    monkeypatch.setattr(entity, "DeviceInfo", _StrictDeviceInfo)


def _entry(store=None):
    return SimpleNamespace(entry_id="abc", runtime_data=store)


def _hub_store(**values):
    return SimpleNamespace(
        hub_sw_version=values.get("sw_version"),
        hub_serial=values.get("serial"),
        hub_model_id=values.get("model_id"),
    )


def test_hub_device_info_passes_firmware_serial_and_model_to_the_constructor(
    strict_device_info, monkeypatch
):
    store = _hub_store(sw_version="2.4.1", serial="RG123", model_id="RSMART-2")
    monkeypatch.setattr(entity, "get_store", lambda entry: store)

    info = entity.regate_hub_device_info(_entry())

    assert info.fields["sw_version"] == "2.4.1"
    assert info.fields["serial_number"] == "RG123"
    assert info.fields["model_id"] == "RSMART-2"
    assert info.fields["identifiers"] == {entity.hub_identifier(_entry())}


def test_hub_device_info_leaves_out_what_the_hub_has_not_published(strict_device_info, monkeypatch):
    monkeypatch.setattr(entity, "get_store", lambda entry: _hub_store())

    info = entity.regate_hub_device_info(_entry())

    assert {"sw_version", "serial_number", "model_id"}.isdisjoint(info.fields)


def test_hub_device_fields_are_a_plain_mapping_for_async_get_or_create(monkeypatch):
    """Setup unpacks these into `async_get_or_create`; a `DeviceInfo` would be
    read as a mapping there, which is the deprecated path."""
    monkeypatch.setattr(entity, "get_store", lambda entry: _hub_store(sw_version="2.4.1"))

    fields = entity.regate_hub_device_fields(_entry())

    assert type(fields) is dict
    assert fields["sw_version"] == "2.4.1"


def test_zone_device_info_passes_thermostat_firmware_to_the_constructor(
    strict_device_info, monkeypatch
):
    monkeypatch.setattr(entity, "zone_thermostat_firmware", lambda entry, key: "0x0105")

    info = entity.zone_device_info(_entry(), "101", {"name": "Salon"})

    assert info.fields["sw_version"] == "0x0105"
    assert info.fields["name"] == "Salon"


def test_zone_device_info_without_a_radio_has_no_firmware(strict_device_info, monkeypatch):
    monkeypatch.setattr(entity, "zone_thermostat_firmware", lambda entry, key: None)

    info = entity.zone_device_info(_entry(), "101", {})

    assert "sw_version" not in info.fields
    assert info.fields["name"] == "101"
