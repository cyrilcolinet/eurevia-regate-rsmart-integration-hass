"""Climate temperatures use the native_ names, checked by reading the source.

Home Assistant 2026.11 renamed the climate temperature members to native_*
and reports a class that only provides the old names; they stop working in
2027.11. A class providing both is not reported, so the old names stay as
aliases for Home Assistant before 2026.11. The climate module cannot be
imported under the stubs (see test_device_tree), hence the AST.
"""

from __future__ import annotations

import ast
from pathlib import Path

CLIMATE = (
    Path(__file__).resolve().parents[3]
    / "custom_components"
    / "eurevia_regate_rsmart"
    / "climate.py"
)

# Deprecated name -> its native replacement
RENAMED = {
    "current_temperature": "native_current_temperature",
    "target_temperature": "native_target_temperature",
}
UNIT = ("_attr_temperature_unit", "_attr_native_temperature_unit")


def _climate_classes() -> list[ast.ClassDef]:
    tree = ast.parse(CLIMATE.read_text())
    classes = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "ClimateEntity" for base in node.bases)
    ]
    assert classes, "no ClimateEntity subclass found in climate.py"
    return classes


def _properties(cls: ast.ClassDef) -> set[str]:
    return {
        node.name
        for node in cls.body
        if isinstance(node, ast.FunctionDef)
        and any(isinstance(dec, ast.Name) and dec.id == "property" for dec in node.decorator_list)
    }


def _assignments(cls: ast.ClassDef) -> dict[str, ast.expr]:
    return {
        target.id: node.value
        for node in cls.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }


def test_climate_temperatures_are_native_properties():
    for cls in _climate_classes():
        properties = _properties(cls)
        for old, native in RENAMED.items():
            assert native in properties, f"{cls.name} lacks the {native} property"
            assert old not in properties, f"{cls.name} still defines {old} as a property"


def test_old_temperature_names_alias_the_native_ones():
    for cls in _climate_classes():
        assignments = _assignments(cls)
        for old, native in RENAMED.items():
            value = assignments.get(old)
            assert isinstance(value, ast.Name) and value.id == native, (
                f"{cls.name}.{old} should alias {native}"
            )


def test_native_temperature_unit_is_set_with_its_legacy_twin():
    old, native = UNIT
    for cls in _climate_classes():
        assignments = _assignments(cls)
        assert native in assignments, f"{cls.name} lacks {native}"
        assert old in assignments, f"{cls.name} lacks {old} for Home Assistant before 2026.11"
        assert ast.literal_eval(assignments[native]) == ast.literal_eval(assignments[old])
