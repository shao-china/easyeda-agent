"""Phase 4 test: verify all 3 reproducible competition cases via stdio MCP subprocess."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Phase4ReproducibilityTests(unittest.TestCase):
    def test_run_all_three_competition_cases(self) -> None:
        proc = subprocess.run(
            [sys.executable, "examples/run_all_cases.py"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("[Case 1 PASS]", proc.stdout)
        self.assertIn("[Case 2 PASS]", proc.stdout)
        self.assertIn("[Case 3 PASS]", proc.stdout)


if __name__ == "__main__":
    unittest.main()
