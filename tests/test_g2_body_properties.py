import math
import os
from pathlib import Path
import subprocess
import pytest
from scripts.study_g2_body_properties import affine_geom, covariance, inertia, check_regular, analytical, match

def test_affine_mixing_and_nonuniform_scaling_on_disjoint_asymmetric_tensor():
    C=[[2.,.3,.1],[.3,4.,.2],[.1,.2,6.]];J=inertia(C)
    for i in range(3):
        for j in range(3):assert abs(covariance(J)[i][j]-C[i][j])<1e-12
    p={'V_model_u3':1.,'volume_centroid_model_u':[3.,5.,7.],'J_V_model_u5':J};r=affine_geom(p,(2.,3.,.5),(1.,4.,1.))
    assert r['volume_centroid_model_u']==[5.,7.,4.] and r['V_model_u3']==3.
    assert math.isclose(r['J_V_model_u5'][0][1],-.3*2*3*3)
def test_wrong_prism_domain_refused_and_dimensionless_self_check():
    with pytest.raises(ValueError):check_regular([(0,0,0)],[],(0,0),1,1,8)
    p=analytical(.3,.75,(.2,0),8);q=affine_geom(p,(2.,2.,2.),(0.,0.,0.));match(q,analytical(.6,1.5,(.4,0.),8))
def test_disjoint_actual_prism_connectivity_and_reject_cross_rim_faces():
    N=8;R=.19;L=.65;cx,cy=.05,-.03;v=[];fs=[]
    for level in (-L/2,L/2):
        for k in range(N):v.append((cx+R*math.cos(2*math.pi*k/N),cy+R*math.sin(2*math.pi*k/N),level))
    v.extend([(cx,cy,-L/2),(cx,cy,L/2)])
    for k in range(N):
        j=(k+1)%N;fs.extend([(2*N,j,k),(2*N+1,N+k,N+j),(k,j,N+j),(k,N+j,N+k)])
    assert check_regular(v,fs,(cx,cy),R,L,N)['matched_sides']==8
    bad=list(fs);bad[2]=(0,3,N+1)
    with pytest.raises(ValueError):check_regular(v,bad,(cx,cy),R,L,N)
def test_native_synthetic_properties_and_separate_conditional_source():
    b=os.environ.get('I2_BODY_PROP_BIN')
    if not b:pytest.skip('set I2_BODY_PROP_BIN')
    p=subprocess.run([str(Path(b)/'world'),'unit'],capture_output=True);assert p.returncode==0 and p.stdout==b'OK\n',p.stderr
