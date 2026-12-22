"""CLI checks against a real suite layout and the standalone example."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from robot.__main__ import load_world
from robot.native import ROOT


LAYOUT = ROOT / "experiments/suite/empty_64_64__seed-1009__p-0_02.json.gz"
TURN = ROOT / "examples/turn.json"


class SuiteCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "run"

    def cli(self, path, *args):
        return subprocess.run(
            [sys.executable, "-m", "robot", path, "--output", self.output, *args],
            cwd=ROOT, capture_output=True, text=True,
        )

    def test_list_profiles_does_not_run_simulation(self):
        result = self.cli(LAYOUT, "--list-profiles")
        self.assertEqual(result.returncode, 0, result.stderr)
        with gzip.open(LAYOUT, "rt") as source:
            names = sorted(json.load(source)["profiles"])
        self.assertEqual(result.stdout.splitlines(), names)
        self.assertFalse(self.output.exists())

    def test_profiles_match_benchmark_inputs(self):
        with gzip.open(LAYOUT, "rt") as source:
            data = json.load(source)
        for name, revisions in data["profiles"].items():
            with self.subTest(name=name):
                self.assertEqual(load_world(LAYOUT, name), dict(data["world"], revisions=revisions))

    def test_readme_run(self):
        result = self.cli(LAYOUT, "--profile", "few-cluster-near", "--radius", "20",
                          "--method", "combined_cache")
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = json.loads((self.output / "trace.json").read_text())
        self.assertEqual((trace["method"], trace["radius"]), ("combined_cache", 20))
        self.assertEqual((trace["outcome"], trace["tick"], len(trace["events"])),
                         ("arrived", 680, 58))

    def test_invalid_selection(self):
        for path, args, expected in [
            (LAYOUT, [], "Specify --profile"),
            (LAYOUT, ["--profile", "unknown"], "few-cluster-near"),
            (LAYOUT, ["--profile", "few-cluster-near", "--list-profiles"], "not allowed"),
            (TURN, ["--profile", "few-cluster-near"], "require a suite file"),
        ]:
            with self.subTest(path=path, args=args):
                result = self.cli(path, *args)
                self.assertEqual(result.returncode, 2)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.output.exists())

    def test_standalone_trace_is_unchanged(self):
        result = self.cli(TURN, "--method", "combined_cache")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.output / "trace.json").read_bytes(),
                         (ROOT / "examples/turn.expected.json").read_bytes())
