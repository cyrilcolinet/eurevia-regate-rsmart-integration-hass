"""Zone outlet state, checked against the live capture: Noupys switched off at
22:22:36 on 2026-12-08 turned the terminal's outlets from [1,1,1] to [1,0,1]."""

from eurevia_regate_rsmart.domain.airflow import zone_damper_open

_OPEN = [True, True, True] + [False] * 13
_NOUPYS_OFF = [True, False, True] + [False] * 13
_TERMINAL_2 = {"Channels": 0, "Channels_Cmd": None}


def test_each_zone_reads_its_own_outlet_bit():
    terminals = [{"Channels_Cmd": _NOUPYS_OFF}, _TERMINAL_2]
    assert zone_damper_open({"Channels": 1}, terminals) is True  # Séjour, outlet 1
    assert zone_damper_open({"Channels": 2}, terminals) is False  # Noupys, outlet 2
    assert zone_damper_open({"Channels": 4}, terminals) is True  # Poux, outlet 3


def test_a_zone_on_several_outlets_is_open_if_any_is():
    assert zone_damper_open({"Channels": 6}, [{"Channels_Cmd": _NOUPYS_OFF}]) is True
    assert zone_damper_open({"Channels": 2}, [{"Channels_Cmd": _OPEN}]) is True


def test_unknown_without_mask_or_commands():
    assert zone_damper_open({}, [{"Channels_Cmd": _OPEN}]) is None
    assert zone_damper_open({"Channels": 0}, [{"Channels_Cmd": _OPEN}]) is None
    assert zone_damper_open({"Channels": 1}, [_TERMINAL_2]) is None


def test_outlet_beyond_the_command_list_is_closed():
    assert zone_damper_open({"Channels": 8}, [{"Channels_Cmd": [True, True, True]}]) is False
