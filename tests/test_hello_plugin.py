"""The placeholder hello plugin loads through the bastproxy core's plugin machinery."""

from pathlib import Path

import pytest

import bastaard

PLUGIN_ID = "plugins.bastaard.hello"


def test_plugin_is_discovered(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The loader's discovery finds the plugin without errors."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import find_packages_and_plugins

    result = find_packages_and_plugins(Path(bastaard.__file__).resolve().parent, "bastaard.")
    assert not result.errors
    assert "bastaard.hello" in {p["plugin_id"] for p in result.plugins}


def test_plugin_metadata_parses(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The core reads the PLUGIN_* metadata from the package ``__init__``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.plugininfo import PluginInfo

    package_path = Path(bastaard.__file__).resolve().parent / "hello"
    info = PluginInfo(PLUGIN_ID)
    info.package_path = package_path
    info.package_init_file_path = package_path / "__init__.py"
    info.package_import_location = "bastaard.hello"
    info.update_from_init()

    assert info.import_errors == []
    assert info.is_plugin
    assert info.name == "Bastaard Hello"
    assert info.author == "Bast"
    assert info.version == 1
    assert info.dependencies == []
    assert not info.is_required


def test_plugin_class_imports_through_the_loader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The plugin module imports and exposes a ``BasePlugin`` subclass as ``Plugin``."""
    monkeypatch.setenv("BASTPROXY_HOME", str(tmp_path))
    from bastproxy.libs.plugins.imputils import importmodule
    from bastproxy.plugins._baseplugin import BasePlugin

    loaded = importmodule("bastaard.hello.plugin")
    assert loaded["success"], loaded["exception"]
    plugin_class = loaded["module"].Plugin
    assert issubclass(plugin_class, BasePlugin)
