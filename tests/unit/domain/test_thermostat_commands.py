"""Tests for the commands addressed straight to a reSENS thermostat."""

from eurevia_regate_rsmart.domain.thermostat_commands import (
    CALIBRATE_PAYLOAD,
    REBOOT_PAYLOAD,
    thermostat_ieee,
)


def test_a_paired_thermostat_is_addressable_by_its_ieee():
    assert thermostat_ieee({"Th_ID": "0x00124b002bc7ba94"}) == "0x00124b002bc7ba94"
    assert thermostat_ieee({"Th_ID": "0X00124B002BC7BA94"}) == "0X00124B002BC7BA94"


def test_a_zone_without_a_radio_is_not_addressable():
    """A thermostat whose Zigbee interview never completed reports `0`, and an
    empty hub slot the literal `Th_ID`. Both would address a topic nobody reads.
    """
    for th_id in ("0", "Th_ID", "", "   ", None, "0x00124b", "0x00124b002bc7ba94ff"):
        assert thermostat_ieee({"Th_ID": th_id}) is None, th_id
    assert thermostat_ieee({}) is None
    assert thermostat_ieee(None) is None


def test_both_command_payloads_are_the_booleans_the_tablet_sends():
    """The converter declares enums of a single string, but the hub's own tablet
    publishes booleans for both, captured off the wire. "reset" and "calib" are
    the plausible-looking guesses the exposes invite."""
    assert REBOOT_PAYLOAD == {"eurevia_status_reset": True}
    assert CALIBRATE_PAYLOAD == {"eurevia_calib_but": True}
