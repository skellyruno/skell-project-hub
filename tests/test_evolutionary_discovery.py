"""Run isolated R10 discovery qualification from existing Python CI."""
import json
from pathlib import Path
import subprocess
import unittest

class EvolutionaryDiscoveryTests(unittest.TestCase):
    def test_research_harness(self):
        root = Path(__file__).resolve().parents[1]
        p = subprocess.run(["node", str(root / "tests/evolutionary_discovery.cjs")], cwd=root, capture_output=True, text=True, timeout=60, check=True)
        result = json.loads(p.stdout)
        self.assertEqual(result["assertions"], 27)
        totals = result["totals"]
        self.assertEqual(set(totals), {"catalog", "random", "evolution", "adaptive"})
        self.assertEqual({v["evaluations"] for v in totals.values()}, {9216})
        self.assertEqual({v["trainingEvaluations"] for v in totals.values()}, {82944})
        print(p.stdout.strip())
