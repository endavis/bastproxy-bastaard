window.BENCHMARK_DATA = {
  "lastUpdate": 1796756010080,
  "repoUrl": "https://github.com/endavis/bastproxy-bastaard",
  "entries": {
    "Benchmark": [
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1e501569ab2dc7221241beeb3e493bfc523d397f",
          "message": "Initial commit",
          "timestamp": "2026-12-08T18:52:35Z",
          "tree_id": "3ec30c10d92fdcdd7b72b7eb7f52539a3f529b8e",
          "url": "https://github.com/endavis/bastproxy-bastaard/commit/1e501569ab2dc7221241beeb3e493bfc523d397f"
        },
        "date": 1796756009772,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_default",
            "value": 12515854.610649636,
            "unit": "iter/sec",
            "range": "stddev: 1.0942508880168336e-8",
            "extra": "mean: 79.89865902957263 nsec\nrounds: 131114"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_with_name",
            "value": 12960309.373762919,
            "unit": "iter/sec",
            "range": "stddev: 1.000077138346711e-8",
            "extra": "mean: 77.1586519396225 nsec\nrounds: 136166"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_long_name",
            "value": 9864308.36111271,
            "unit": "iter/sec",
            "range": "stddev: 1.1800138918171551e-8",
            "extra": "mean: 101.37558188491163 nsec\nrounds: 102125"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3449780.919290108,
            "unit": "iter/sec",
            "range": "stddev: 4.332349470697362e-8",
            "extra": "mean: 289.8734799094949 nsec\nrounds: 193574"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 766050.0594592235,
            "unit": "iter/sec",
            "range": "stddev: 1.457439749899863e-7",
            "extra": "mean: 1.3053977186633579 usec\nrounds: 83942"
          }
        ]
      }
    ]
  }
}