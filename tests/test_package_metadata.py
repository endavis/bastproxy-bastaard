"""Tests for the bastaard package metadata."""

import importlib
import importlib.metadata
import sys
from collections.abc import Iterator
from urllib.parse import urlparse

import pytest

import bastaard

REPO_URL = "https://github.com/endavis/bastproxy-bastaard"


def test_url_is_https_repo_url() -> None:
    parsed = urlparse(bastaard.__url__)
    assert parsed.scheme == "https"
    assert parsed.netloc
    assert bastaard.__url__ == REPO_URL


def test_title_is_bastaard_plugins() -> None:
    assert bastaard.__title__ == "Bastaard Plugins"


@pytest.fixture
def restore_bastaard(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Reload the package with the real state after the test."""
    yield
    monkeypatch.undo()
    importlib.reload(bastaard)


def test_version_is_a_string() -> None:
    assert isinstance(bastaard.__version__, str)
    assert bastaard.__version__


def test_version_falls_back_to_metadata(
    monkeypatch: pytest.MonkeyPatch, restore_bastaard: None
) -> None:
    monkeypatch.setitem(sys.modules, "bastaard._version", None)
    monkeypatch.setattr(importlib.metadata, "version", lambda _name: "9.8.7")
    importlib.reload(bastaard)
    assert bastaard.__version__ == "9.8.7"


def test_version_unknown_when_metadata_missing(
    monkeypatch: pytest.MonkeyPatch, restore_bastaard: None
) -> None:
    def _missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setitem(sys.modules, "bastaard._version", None)
    monkeypatch.setattr(importlib.metadata, "version", _missing)
    importlib.reload(bastaard)
    assert bastaard.__version__ == "0+unknown"
