"""The device tree, checked by reading the source.

The entity modules cannot be imported under the Home Assistant stubs — the
platform base classes raise a metaclass conflict — so nothing in CI ever
executes a `device_info` property. A signature change in a factory is therefore
silent at every call site. This reads the tree out of the AST instead.
"""

from __future__ import annotations

import ast
from pathlib import Path

COMPONENT = Path(__file__).resolve().parents[3] / "custom_components" / "eurevia_regate_rsmart"
PLATFORMS = ("sensor.py", "button.py", "climate.py", "number.py", "fan.py")

# Every device except the hub hangs off it, so the registry shows one tree.
ROOT_FACTORY = "regate_hub_device_info"


def _tree(name: str) -> ast.Module:
    return ast.parse((COMPONENT / name).read_text())


def _factories() -> dict[str, ast.FunctionDef]:
    return {
        node.name: node
        for node in _tree("entity.py").body
        if isinstance(node, ast.FunctionDef) and node.name.endswith("_device_info")
    }


def _device_info_calls() -> list[tuple[str, str, ast.Call]]:
    """(module, class, the call a `device_info` property returns)."""
    found = []
    for module in PLATFORMS:
        for cls in _tree(module).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            for item in cls.body:
                if not (isinstance(item, ast.FunctionDef) and item.name == "device_info"):
                    continue
                returned = item.body[-1]
                assert isinstance(returned, ast.Return), (module, cls.name)
                assert isinstance(returned.value, ast.Call), (module, cls.name)
                found.append((module, cls.name, returned.value))
    return found


def test_every_platform_calls_a_factory_with_the_arity_it_declares():
    factories = _factories()
    calls = _device_info_calls()
    assert calls, "no device_info property found: the AST walk has drifted"

    mismatched = []
    for module, cls, call in calls:
        name = call.func.id if isinstance(call.func, ast.Name) else ast.unparse(call.func)
        if name not in factories:
            mismatched.append(f"{module}:{cls} calls unknown {name}")
            continue
        declared = len(factories[name].args.args)
        if len(call.args) != declared:
            mismatched.append(
                f"{module}:{cls} passes {len(call.args)} arg(s) to {name}, which takes {declared}"
            )
    assert mismatched == [], mismatched


def test_the_hub_is_the_only_root_of_the_device_tree():
    """A factory that does not link to the hub makes a second root in the
    registry, which is how the hub's vitals ended up on the hydraulic
    terminal's page."""
    rootless = [
        name
        for name, node in _factories().items()
        if name != ROOT_FACTORY and "hub_via_device(entry)" not in ast.unparse(node)
    ]
    assert rootless == [], f"devices with no parent: {rootless}"


def test_each_platform_device_is_reachable_from_a_platform():
    """A factory nothing calls is dead code; the tree is only what ships."""
    called = {
        call.func.id if isinstance(call.func, ast.Name) else ""
        for _, _, call in _device_info_calls()
    }
    unused = sorted(set(_factories()) - called - {ROOT_FACTORY})
    assert unused == [], f"factories no platform calls: {unused}"
