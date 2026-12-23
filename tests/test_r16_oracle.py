"""Only public R6 and R16 engineering fixtures; no peer implementation."""
import importlib.util
import unittest
from pathlib import Path
from fractions import Fraction as F

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("independent_r16_q", ROOT / "scripts/r16_oracle.py")
q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(q)


class Reconstruction(unittest.TestCase):
    def test_six_fixed_labels_and_distinct_original_margins(self):
        rows = q.r6_reconstruction(q.DEFAULT_R6)
        self.assertEqual([r[-1] for r in rows], ["FAIL"] + ["PASS"] * 5)
        self.assertTrue(all(r[3] > q.TOL_M for r in rows))
        self.assertTrue(all(r[4] > q.TOL_M for r in rows))  # same no-contact bit
        self.assertTrue(all(r[2] - r[4] == F(1, 10) for r in rows))
        self.assertNotEqual(rows[0][3], rows[0][5])


if __name__ == "__main__":
    unittest.main()
