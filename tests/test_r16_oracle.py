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


class PublicProfiles(unittest.TestCase):
    def records(self):
        with (ROOT / "docs/R16/Q/cases.txt").open("rb") as f:
            return dict(q.read_cases(f))

    def test_contract_anchors_and_negatives(self):
        rows = [q.derive(info)[0] for info in self.records().values()]
        self.assertEqual([r[0] for r in rows], ["PASS","FAIL","UNKNOWN","UNKNOWN","UNKNOWN","REJECT",
                                               "REJECT","PASS","FAIL","UNKNOWN","REJECT","UNKNOWN"])
        self.assertEqual(rows[:4], [
            ("PASS","1040","1110","LOWER"), ("FAIL","930","1000","UPPER"),
            ("UNKNOWN","970","1040","OVERLAP"), ("UNKNOWN","1000","1070","OVERLAP")])
        self.assertEqual(rows[4], ("UNKNOWN","-","-","UNCOVERED"))
        self.assertEqual(rows[10], ("REJECT","-","-","INVALID"))

    def test_exact_extrema_by_independent_half_grid(self):
        # The extrema of sampled cones with integer nm intercepts and slopes +/-1
        # lie on integers/half-integers or zero plateaus. Check every half-nm.
        for info in self.records().values():
            if info is None or not info[4]:
                continue
            d, e, _, _, _, y = info
            bounds = []
            for j in range((len(y)-1)*d*2+1):
                z = F(j,2)
                lo = max([F(0)] + [v-e-abs(z-i*d) for i,v in enumerate(y)])
                hi = min(v+e+abs(z-i*d) for i,v in enumerate(y))
                self.assertLessEqual(lo, hi)
                bounds.append((lo,hi))
            self.assertEqual(q.exact(d,e,y), (min(b[0] for b in bounds),min(b[1] for b in bounds)))

    def test_blind_pair_at_identical_input_and_missed_opportunity(self):
        info = self.records()["q03"]
        d, e, r, g, _, y = info
        flat = lambda z: 1030
        notch = lambda z: 1030-min(z,d-z) if z <= d else 1030
        self.assertEqual([flat(i*d) for i in range(3)], list(y))
        self.assertEqual([notch(i*d) for i in range(3)], list(y))
        self.assertTrue(all(abs(notch(z+1)-notch(z))<=1 for z in range(2*d)))
        self.assertGreater(flat(50), r+g+F(1,10))
        self.assertLessEqual(notch(50), r+g+F(1,10))
        out, evidence = q.derive(self.records()["q10"])
        self.assertEqual(out[0], "UNKNOWN")
        self.assertEqual(evidence[:3], ("1035","1055","PASS"))

    def test_id_and_batch_integrity(self):
        from io import BytesIO
        p = b" 3 100 10 900 100 1 1100 1100 1100"
        for bad in [b"bad?"+p, b"a"+p+b"\na"+p, b"a "+b"1"*1023,
                    b"\n".join(b"q"+str(i).encode()+p for i in range(65))]:
            with self.assertRaises(q.BatchError):
                q.judge(BytesIO(bad), "expected")
        self.assertEqual(q.judge(BytesIO(b"b"+p+b"\na"+p), "expected"),
                         ["b PASS 1040 1110 LOWER","a PASS 1040 1110 LOWER"])


if __name__ == "__main__":
    unittest.main()
