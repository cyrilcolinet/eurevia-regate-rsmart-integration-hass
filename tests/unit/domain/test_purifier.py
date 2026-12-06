"""Tests for the purifier speed slider mapping."""

from eurevia_regate_rsmart.domain.purifier import PMode, pmode_for_percentage


def test_zero_means_off_not_the_lowest_speed():
    """Home Assistant sends 0 when the slider bottoms out, and that is a request
    to stop. Folding it into the lowest band speeds the purifier up instead."""
    assert pmode_for_percentage(0) is None
    assert pmode_for_percentage(-5) is None


def test_each_band_maps_to_its_mode():
    assert pmode_for_percentage(1) is PMode.MINI
    assert pmode_for_percentage(33) is PMode.MINI
    assert pmode_for_percentage(34) is PMode.MOYEN
    assert pmode_for_percentage(66) is PMode.MOYEN
    assert pmode_for_percentage(67) is PMode.MAXI
    assert pmode_for_percentage(100) is PMode.MAXI
