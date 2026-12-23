"""I-authored public controls; no N/Q imports, so these never count as cross-replay."""
from __future__ import annotations
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import r16_review as v

X=(b"hi 3 100 10 900 100 1 1100 1100 1100\n"
   b"lo 3 100 10 900 100 1 990 990 990\n"
   b"amb 3 100 10 900 100 1 1030 1030 1030\n"
   b"eq 3 100 10 900 100 1 1060 1060 1060\n"
   b"open 3 100 10 900 100 0 1100 1100 1100\n"
   b"broken 3 100 10 900 100 1 990 990 1500\n"
   b"short 3 100 10 900 100 1 990 990\n"
   b"slope 2 100 0 900 100 1 1040 1140\n")
A=(b"hi PASS 1040 1110 LOWER\nlo FAIL 930 1000 UPPER\namb UNKNOWN 970 1040 OVERLAP\n"
   b"eq UNKNOWN 1000 1070 OVERLAP\nopen UNKNOWN - - UNCOVERED\nbroken REJECT - - INVALID\n"
   b"short REJECT - - INVALID\nslope UNKNOWN 990 1040 OVERLAP\n")
def meta(x=X,n=A,q=A):
    return dict(version="R16",unit="nm",case_sha256=v.digest(x),n_sha256=v.digest(n),q_sha256=v.digest(q),
                n_ref="1"*40,q_ref="2"*40,cost=dict(wall_s=1.0,new_bytes=100,cpu=1,tree_rss_bytes=1000000))
def assess(x=X,n=A,q=A):
    return v.review(meta(x,n,q),(x,n,q))

class Schema(unittest.TestCase):
    def test_complete_and_shuffled(self):
        r=assess();self.assertEqual((r["count"],r["gate"]),(8,"CONDITIONAL_ROW_MATCH"))
        z=b"\n".join(reversed(A.splitlines()))+b"\n";self.assertEqual(assess(n=z),r)
    def test_missing_extra_duplicate(self):
        for table in (A.partition(b"\n")[2],A+A.splitlines(True)[0].replace(b"hi",b"more"),A+A.splitlines(True)[0]):
            with self.subTest(table=table),self.assertRaises(v.Invalid):assess(n=table)
            with self.assertRaises(v.Invalid):assess(q=table)
    def test_input_twice_or_over_size(self):
        for data in (X+X,b" \n",b"X 1\n",b"long "+b"1 "*520, b"".join(f"{i} 1\n".encode() for i in range(65)),b"a \xff"):
            with self.subTest(data=data[:10]),self.assertRaises(v.Invalid):v.cases(data)
    def test_outer_version_units_and_inner_answer(self):
        for field,val in (("unit","mm"),("version","R15"),("q_ref","1"*40),("n_ref","branch")):
            m=meta();m[field]=val
            with self.assertRaises(v.Invalid):v.review(m,(X,A,A))
        for x in (X+b"bad 2 100 0 900 0 1 10 10 PASS\n", X.replace(b"1100",b"truth=1",1)):
            with self.assertRaises(v.Invalid):assess(x=x)
        m=meta();m["truth"]="yes"
        with self.assertRaises(v.Invalid):v.review(m,(X,A,A))
    def test_bad_column_reason_bounds(self):
        for n in (A.replace(b"1040 1110",b"100 10"),A.replace(b"LOWER",b"UPPER",1),A.replace(b"- - UNCOVERED",b"0 0 UNCOVERED")):
            with self.assertRaises(v.Invalid):assess(n=n)
    def test_wrong_digest_and_zero_rows_and_prior_version(self):
        m=meta()
        for key in ("case_sha256","n_sha256","q_sha256"):
            m2=dict(m);m2[key]="0"*64
            with self.assertRaises(v.Invalid):v.review(m2,(X,A,A))
        with self.assertRaises(v.Invalid):assess(x=b"",n=b"",q=b"")
        with self.assertRaises(v.Invalid):v.load_unique('{"version":"R16","version":"R15"}')

if __name__=="__main__":unittest.main()
