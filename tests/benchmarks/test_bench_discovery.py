"""Performance benchmark for plugin discovery over this package."""

from pathlib import Path
from typing import Any

import pytest

import bastaard


@pytest.mark.benchmark
def test_bench_find_packages_and_plugins(benchmark: Any) -> None:
    """Benchmark the core's discovery scan over the bastaard package."""
    from bastproxy.libs.plugins.imputils import find_packages_and_plugins

    root = Path(bastaard.__file__).resolve().parent
    benchmark(find_packages_and_plugins, root, "bastaard.")
