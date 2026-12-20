"""Devices are looked up by identifier through the non-deprecated API.

`DeviceRegistry.async_get_device(identifiers=...)` is deprecated because an
identifier is only unique within one config entry, and goes away in Home
Assistant 2027.8.0. Its replacement, `async_get_device_by_identifier`, only
exists in recent releases, so the helper falls back to the old call there.
"""

from __future__ import annotations

from eurevia_regate_rsmart import _device_by_identifier

IDENT = ("eurevia_regate_rsmart", "hub_abc")


class _NewRegistry:
    def __init__(self):
        self.calls = []

    def async_get_device_by_identifier(self, identifier, config_entry_id):
        self.calls.append((identifier, config_entry_id))
        return "device"

    def async_get_device(self, **_):
        raise AssertionError("deprecated async_get_device called")


class _OldRegistry:
    def async_get_device(self, identifiers):
        assert identifiers == {IDENT}
        return "device"


def test_uses_scoped_lookup_when_available():
    registry = _NewRegistry()
    assert _device_by_identifier(registry, IDENT, "abc") == "device"
    assert registry.calls == [(IDENT, "abc")]


def test_falls_back_on_older_home_assistant():
    assert _device_by_identifier(_OldRegistry(), IDENT, "abc") == "device"
