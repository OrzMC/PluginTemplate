import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectRegistryAcceptanceTests(unittest.TestCase):
    def test_disposable_multi_project_acceptance_passes(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/accept_project_registry.py")],
            cwd=ROOT, capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + "\n" + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["acceptance"], "PASS")
        self.assertTrue(all(report["checks"].values()))
        self.assertEqual(report["remote_summary"]["matching_projects"], 3)
        self.assertEqual(report["drift_summary"]["by_status"]["behind"], 1)
        self.assertEqual(report["drift_summary"]["by_status"]["current"], 1)
        self.assertEqual(report["drift_summary"]["by_status"]["unknown"], 1)


if __name__ == "__main__":
    unittest.main()
