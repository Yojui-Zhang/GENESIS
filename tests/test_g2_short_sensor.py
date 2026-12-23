import os
from pathlib import Path
import subprocess
import pytest
from scripts.study_g2_short_sensor import calc, history

def test_two_sided_section_shared_edge_and_excluded_behind():
    vs=[(.071,-.1,-.1),(.071,.1,-.1),(.071,.1,.1),(.071,-.1,.1)]
    triangles=[(vs[0],vs[1],vs[2]),(vs[0],vs[2],vs[3])]
    for tri in (triangles,[list(reversed(x)) for x in triangles]):
        s,d,n=calc(tri,(0,0,0));assert s==1 and abs(d-.071)<1e-12 and n==1
        assert calc(tri,(.072,0,0))[0]==3 and calc(tri,(.071,0,0))[0]==2
def test_coplanar_vs_parallel():
    t=[((.04,0,0),(.14,0,0),(.05,0,.1))]
    assert calc(t,(0,0,0))[0]==2 and calc(t,(0,.001,0))[0]==3
def test_nonformal_native_geometry():
    d=os.environ.get('I2_SHORT_SENSOR_BIN')
    if not d:pytest.skip('set I2_SHORT_SENSOR_BIN')
    r=subprocess.run([str(Path(d)/'world'),'kernel-unit'],capture_output=True);assert r.returncode==0 and r.stdout==b'OK\n',r.stderr
