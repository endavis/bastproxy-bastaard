"""Regression test for the session-wide ``BASTPROXY_HOME`` fixture (#279)."""

import os
import subprocess
import sys
from pathlib import Path


def _import_bastproxy(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", "import bastproxy"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_session_fixture_provides_usable_home() -> None:
    """The ``_bastproxy_home`` fixture leaves a usable home for every test.

    Without the fixture, a run with ``BASTPROXY_HOME`` unset (as on CI) reaches
    this test with no variable, so the first assertion fails with ``KeyError``;
    a test that imports ``bastproxy`` without setting its own home then fails
    with the ``RuntimeError`` shown below.
    """
    home = os.environ["BASTPROXY_HOME"]
    assert Path(home).is_dir()

    without_home = {k: v for k, v in os.environ.items() if k != "BASTPROXY_HOME"}
    failed = _import_bastproxy(without_home)
    assert failed.returncode != 0
    assert "BASTPROXY_HOME" in failed.stderr

    with_home = {**without_home, "BASTPROXY_HOME": home}
    ok = _import_bastproxy(with_home)
    assert ok.returncode == 0, ok.stderr
