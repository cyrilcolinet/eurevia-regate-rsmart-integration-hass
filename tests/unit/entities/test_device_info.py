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


def _store_with_hub(hub_device_id):
    return SimpleNamespace(
        hub_device_id=hub_device_id, hub_sw_version=None, hub_serial=None, hub_model_id=None
    )


def test_devices_link_to_the_hub_by_registry_id(monkeypatch):
    """`via_device` stops working in Home Assistant 2027.8."""
    monkeypatch.setattr(entity, "_registry_takes_via_device_id", lambda: True)

    link = entity.hub_via_device(_entry(_store_with_hub("hub-device-id")))

    assert link == {"via_device_id": "hub-device-id"}


def test_an_older_home_assistant_still_gets_the_identifier(monkeypatch):
    monkeypatch.setattr(entity, "_registry_takes_via_device_id", lambda: False)

    link = entity.hub_via_device(_entry(_store_with_hub("hub-device-id")))

    assert link == {"via_device": entity.hub_identifier(_entry())}


def test_the_identifier_stands_in_until_setup_has_registered_the_hub(monkeypatch):
    monkeypatch.setattr(entity, "_registry_takes_via_device_id", lambda: True)

    assert entity.hub_via_device(_entry(_store_with_hub(None))) == {
        "via_device": entity.hub_identifier(_entry())
    }
    assert entity.hub_via_device(_entry()) == {"via_device": entity.hub_identifier(_entry())}


@pytest.mark.parametrize(
    "factory",
    [
        entity.regate_zigbee_device_info,
        entity.regate_outdoor_device_info,
        entity.regate_sensors_device_info,
        entity.bloc_cvc_device_info,
        entity.regate_system_device_info,
        entity.regate_scheduler_device_info,
    ],
)
def test_child_devices_pass_the_hub_link_to_the_constructor(
    strict_device_info, monkeypatch, factory
):
    monkeypatch.setattr(entity, "_registry_takes_via_device_id", lambda: True)

    info = factory(_entry(_store_with_hub("hub-device-id")))

    assert info.fields["via_device_id"] == "hub-device-id"
    assert "via_device" not in info.fields


def test_zone_device_info_links_to_the_hub_by_registry_id(strict_device_info, monkeypatch):
    monkeypatch.setattr(entity, "_registry_takes_via_device_id", lambda: True)
    monkeypatch.setattr(entity, "zone_thermostat_firmware", lambda entry, key: None)

    info = entity.zone_device_info(_entry(_store_with_hub("hub-device-id")), "101", {})

    assert info.fields["via_device_id"] == "hub-device-id"


class _RegistryBefore2026_8:
    def async_get_or_create(self, *, config_entry_id, via_device=None): ...


class _RegistrySince2026_8:
    def async_get_or_create(self, *, config_entry_id, via_device=None, via_device_id=None): ...


@pytest.mark.parametrize(
    ("registry", "expected"),
    [(_RegistryBefore2026_8, False), (_RegistrySince2026_8, True)],
)
def test_the_registry_check_reads_async_get_or_create(monkeypatch, registry, expected):
    monkeypatch.setattr(entity.dr, "DeviceRegistry", registry)
    entity._registry_takes_via_device_id.cache_clear()
    try:
        assert entity._registry_takes_via_device_id() is expected
    finally:
        entity._registry_takes_via_device_id.cache_clear()
