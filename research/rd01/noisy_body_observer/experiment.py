"""E76 bounded approximate private body observer, actual native noisy control."""
from base64 import b64encode
from hashlib import sha256
from typing import NamedTuple
import json
import math
import struct

LIMIT=100
CAP=448976
FINAL=8192
PRE_LIMIT=256
RETURN_LIMIT=320
SIZES={"K":112,"R":112,"C":0}
WINDOW=12
A=((1.,.02,0.,0.),(0.,1.,-.014341463414634149,0.),
   (0.,0.,1.,.02),(0.,0.,.3155121951219513,1.))
B=(0.,.01951219512195122,0.,-.029268292682926828)
Q=(1e-8,.0004,1e-8,.0004)
OBS_R=.01
GAIN=tuple(float.fromhex(s) for s in ("-0x1.d2ef6c6fc57c0p-1","-0x1.e7415c93cc5c1p+0",
                                    "-0x1.d9c6f474e106fp+4","-0x1.e386ae8f2a8f7p+2"))
THETA_LIMIT=12*2*math.pi/360
CLIP=struct.unpack("<2f",struct.pack("<2f",2*2.4,2*THETA_LIMIT))
NATIVE_TOL=1e-12
INTERVAL_Z=1.96
UPPER=tuple((i,j) for i in range(4) for j in range(i,4))
used=0

def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def h(b):
    return sha256(b).hexdigest()

def b64(b):
    return b64encode(b).decode("ascii")

def size(row):
    return len(canon(row))+1

def emit(row,limit=8192):
    global used
    n=size(row)
    assert n<=limit and used+n<=CAP
    used+=n
    print(canon(row).decode("ascii"),flush=True)

def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")

def bounded(row,limit=8192):
    assert size(row)<=limit
    reserve(size(row))
    emit(row,limit)

def stop(reason,case=None,tick=None,detail=None):
    emit(["INVALID",case,tick,reason,detail],FINAL)
    raise RuntimeError(reason)

class Packet(NamedTuple):
    tick:int
    last_action:int | None
    obs:bytes

def own_sha(p):
    return h(canon([p.tick,p.last_action,b64(p.obs)]))

def read_obs(raw):
    assert type(raw) is bytes and len(raw)==8
    obs=struct.unpack("<2f",raw)
    assert all(math.isfinite(v) and abs(v)<=CLIP[i] for i,v in enumerate(obs))
    return obs

def clipped(obs,i):
    return abs(obs[i])==CLIP[i]

def native_obs(a):
    assert a.dtype.str=="<f4" and a.shape==(2,) and a.flags.c_contiguous
    raw=a.tobytes(order="C")
    read_obs(raw)
    return raw

def true_state(env):
    """Evaluator-only actual hidden native f64 state; never fed to actor."""
    a=env.state
    assert a.dtype.str=="<f8" and a.shape==(4,) and a.flags.c_contiguous
    raw=a.tobytes(order="C")
    assert all(math.isfinite(v) for v in struct.unpack("<4d",raw))
    return raw

def dot(x,y):
    # Explicit f64 multiply then add, left-to-right, no fused operation.
    assert len(x)==len(y)
    result=0.
    for a,b in zip(x,y,strict=True):
        result=result+a*b
    return result

def transpose(a):
    return tuple(tuple(a[i][j] for i in range(4)) for j in range(4))

def matmul(a,b):
    bt=transpose(b)
    return tuple(tuple(dot(row,col) for col in bt) for row in a)

def diag(d):
    return tuple(tuple(d[i] if i==j else 0. for j in range(4)) for i in range(4))

def symmetric(p):
    # Average off-diagonal pair once in a fixed index order; diagonal exact.
    q=[[0.]*4 for _ in range(4)]
    for i,j in UPPER:
        v=p[i][i] if i==j else (p[i][j]+p[j][i])*.5
        assert math.isfinite(v)
        q[i][j]=q[j][i]=v
    assert all(q[i][i]>=0 for i in range(4))
    return tuple(tuple(r) for r in q)

def validate_estimate(mu,p):
    assert len(mu)==len(p)==4 and all(math.isfinite(v) for v in mu)
    assert all(len(r)==4 for r in p)
    assert all(math.isfinite(p[i][j]) and p[i][j]==p[j][i] for i in range(4) for j in range(4))
    assert all(p[i][i]>=0 for i in range(4))

def predict(mu,p,action):
    validate_estimate(mu,p)
    assert type(action) is int and action in (0,1)
    force=10. if action==1 else -10.
    m=tuple(dot(row,mu)+B[i]*force for i,row in enumerate(A))
    ap=matmul(A,p)
    cov=matmul(ap,transpose(A))
    cov=tuple(tuple(cov[i][j]+(Q[i] if i==j else 0.) for j in range(4)) for i in range(4))
    cov=symmetric(cov)
    validate_estimate(m,cov)
    return m,cov

def assimilate(mu,p,obs_raw):
    obs=read_obs(obs_raw)
    for k,index in enumerate((0,2)):
        if clipped(obs,k):continue
        denom=p[index][index]+OBS_R
        assert denom>0
        gain=tuple(p[i][index]/denom for i in range(4))
        innovation=obs[k]-mu[index]
        mu=tuple(mu[i]+gain[i]*innovation for i in range(4))
        # Scalar Joseph form (I-KH)P(I-KH)^T+K R K^T.
        m=tuple(tuple((1. if i==j else 0.)-(gain[i] if j==index else 0.)
                      for j in range(4)) for i in range(4))
        left=matmul(m,p)
        cov=matmul(left,transpose(m))
        p=symmetric(tuple(tuple(cov[i][j]+gain[i]*OBS_R*gain[j] for j in range(4)) for i in range(4)))
        validate_estimate(mu,p)
    return mu,p

def reset_estimate(obs_raw):
    return assimilate((0.,)*4,diag((.05*.05/3.,)*4),obs_raw)

def broad(obs_raw):
    obs=read_obs(obs_raw)
    mu=(obs[0],0.,obs[1],0.)
    p=diag((1. if clipped(obs,0) else .01,4.,1. if clipped(obs,1) else .01,4.))
    validate_estimate(mu,p)
    return mu,p

def pack_k(mu,p):
    validate_estimate(mu,p)
    data=struct.pack("<14d",*mu,*(p[i][j] for i,j in UPPER))
    assert len(data)==112
    return data

def unpack_k(data):
    assert type(data) is bytes and len(data)==112
    a=struct.unpack("<14d",data)
    p=[[0.]*4 for _ in range(4)]
    for (i,j),v in zip(UPPER,a[4:],strict=True):p[i][j]=p[j][i]=v
    mu,cov=tuple(a[:4]),tuple(tuple(r) for r in p)
    assert pack_k(mu,cov)==data
    return mu,cov

def pack_r(records,tick):
    assert len(records)==min(tick+1,WINDOW)
    start=tick-len(records)+1
    out=[]
    for j,(obs,action) in enumerate(records):
        read_obs(obs)
        assert action==255 if start+j==0 else type(action) is int and action in (0,1)
        out.append(obs+bytes((action,)))
    data=b"".join(out)+bytes(112-9*len(records))
    assert len(data)==112
    return data

def unpack_r(data,tick):
    assert type(data) is bytes and len(data)==112
    n=min(tick+1,WINDOW)
    records=tuple((data[9*i:9*i+8],data[9*i+8]) for i in range(n))
    assert pack_r(records,tick)==data
    return records

def initialize(arm,p):
    assert p.tick==0 and p.last_action is None
    if arm=="K":return pack_k(*reset_estimate(p.obs))
    if arm=="R":return pack_r(((p.obs,255),),0)
    assert arm=="C"
    return b""

def estimate(arm,p,data):
    assert type(p) is Packet and type(data) is bytes and len(data)==SIZES[arm]
    assert 0<=p.tick<=LIMIT
    read_obs(p.obs)
    if p.tick==0:assert p.last_action is None
    else:assert type(p.last_action) is int and p.last_action in (0,1)
    if arm=="K":return unpack_k(data)
    if arm=="R":
        records=unpack_r(data,p.tick)
        assert records[-1]==(p.obs,255 if p.tick==0 else p.last_action)
        # Oldest retained observation either true t0 reset or fixed broad
        # posterior anchor. Never assimilate broad anchor a second time.
        mu,cov=reset_estimate(records[0][0]) if p.tick<len(records) else broad(records[0][0])
        for obs,action in records[1:]:
            mu,cov=assimilate(*predict(mu,cov,action),obs)
        return mu,cov
    assert arm=="C"
    return reset_estimate(p.obs) if p.tick==0 else broad(p.obs)

def choose(arm,p,data):
    """Pure same-controller actor; returns only chosen latent next prediction."""
    mu,cov=estimate(arm,p,data)
    u=-dot(GAIN,mu)
    action=1 if u>=0 else 0
    m,c=predict(mu,cov,action)
    forecast=struct.pack("<8d",*m,*(c[i][i] for i in range(4)))
    return action,forecast

def update(arm,data,p):
    assert 1<=p.tick<=LIMIT and type(p.last_action) is int and p.last_action in (0,1)
    read_obs(p.obs)
    if arm=="K":
        mu,cov=unpack_k(data)
        return pack_k(*assimilate(*predict(mu,cov,p.last_action),p.obs))
    if arm=="R":
        records=unpack_r(data,p.tick-1)
        records=(*records,(p.obs,p.last_action))[-WINDOW:]
        return pack_r(records,p.tick)
    assert arm=="C" and data==b""
    return b""

def native_transition(previous,action):
    """Independent nonlinear actual-transition evaluator, not actor model."""
    x,xd,theta,td=struct.unpack("<4d",previous)
    force=10. if action==1 else -10.
    costheta=math.cos(theta)
    sintheta=math.sin(theta)
    total_mass=1.+.1
    polemass_length=.1*.5
    temp=(force+polemass_length*(td*td)*sintheta)/total_mass
    thetaacc=(9.8*sintheta-costheta*temp)/(.5*(4./3.-.1*(costheta*costheta)/total_mass))
    xacc=temp-polemass_length*thetaacc*costheta/total_mass
    return (x+.02*xd,xd+.02*xacc,theta+.02*td,td+.02*thetaacc)

class Trial:
    """Independent native world and evaluator; actor functions get no instance."""
    def __init__(self,case,seed,arm,Env):
        self.case,self.seed,self.arm=case,seed,arm
        self.env=Env(noise_sigma=.1,max_episode_length=LIMIT,render_mode=None)
        reserve(1024)
        obs,info=self.env.reset(seed=seed)
        raw=native_obs(obs)
        truth=true_state(self.env)
        assert info=={} and self.env.num_steps==0 and self.env.max_episode_length==LIMIT
        assert self.env.render_mode is None and self.env.kinematics_integrator=="euler"
        assert (self.env.masscart,self.env.masspole,self.env.length,self.env.gravity,self.env.tau,self.env.force_mag)==(1.,.1,.5,9.8,.02,10.)
        assert self.env.x_threshold==2.4 and self.env.theta_threshold_radians==THETA_LIMIT
        assert self.env.observation_space.high.tobytes()==struct.pack("<2f",*CLIP)
        assert self.env.observation_space.low.tobytes()==struct.pack("<2f",*(-x for x in CLIP))
        assert tuple(float(x) for x in self.env.noise_sigma)==(.1,.1)
        assert all(-.05<=x<=.05 for x in struct.unpack("<4d",truth))
        self.initial=(raw,truth)
        self.truth=truth
        self.p=Packet(0,None,raw)
        self.state=initialize(arm,self.p)
        self.steps=0
        self.term=self.trunc=False
        self.latent_sse=[0.]*4
        self.cover=[0]*4
        self.obs_sse=[0.]*2
        self.clips=[0]*2
        self.transition_max_error=0.
        self.reward_sum=0.
        bounded(["M",case,seed,arm,b64(raw),b64(truth),own_sha(self.p),len(self.state),b64(self.state),h(self.state)],1024)

    def step(self):
        assert not self.term and not self.trunc and self.steps==self.p.tick<LIMIT
        action,forecast=choose(self.arm,self.p,self.state)
        pre=["P",self.case,self.steps,own_sha(self.p),len(self.state),h(self.state),action,b64(forecast)]
        assert size(pre)<=PRE_LIMIT
        reserve(PRE_LIMIT+RETURN_LIMIT)
        emit(pre,PRE_LIMIT)
        self.steps+=1
        obs,reward,term,trunc,info=self.env.step(action)
        raw=truth=None
        try:
            raw=native_obs(obs)
            truth=true_state(self.env)
            actual=struct.unpack("<4d",truth)
            expected=native_transition(self.truth,action)
            residual=max(abs(x-y) for x,y in zip(actual,expected,strict=True))
            assert residual<=NATIVE_TOL
            assert type(term) is bool and type(trunc) is bool and info=={}
            assert term==(abs(actual[0])>2.4 or abs(actual[2])>THETA_LIMIT)
            assert trunc==(self.steps==LIMIT) and self.env.num_steps==self.steps
            reward=float(reward)
            assert reward==1/LIMIT
            packet=Packet(self.steps,action,raw)
            state=update(self.arm,self.state,packet)
            row=["R",self.case,self.steps,b64(raw),b64(truth),reward.hex(),term,trunc,len(state),b64(state)]
            assert size(row)<=RETURN_LIMIT
        except (AssertionError,TypeError,ValueError,IndexError) as e:
            # Retain actual available return bytes even if later validation fails.
            if raw is None and hasattr(obs,"tobytes") and obs.nbytes<=8:raw=obs.tobytes()
            emit(["INVALID_ACTUAL",self.case,self.steps,None if raw is None else b64(raw),
                  None if truth is None else b64(truth),str(reward),str(term),str(trunc),
                  type(e).__name__,str(e)[:160]],2048)
            stop("NATIVE_OR_ACTOR_RETURN_ADMISSION",self.case,self.steps)
        values=struct.unpack("<8d",forecast)
        pred,var=values[:4],values[4:]
        for i,(x,m,v) in enumerate(zip(actual,pred,var,strict=True)):
            assert v>=0 and math.isfinite(v)
            err=x-m
            self.latent_sse[i]+=err*err
            self.cover[i]+=int(abs(err)<=INTERVAL_Z*math.sqrt(v))
        observed=read_obs(raw)
        for j,i in enumerate((0,2)):
            e=observed[j]-pred[i]
            self.obs_sse[j]+=e*e
            self.clips[j]+=int(clipped(observed,j))
        self.transition_max_error=max(self.transition_max_error,residual)
        self.reward_sum+=reward
        self.p,self.state,self.truth=packet,state,truth
        self.term,self.trunc=term,trunc
        emit(row,RETURN_LIMIT)

    def summary(self):
        return dict(case=self.case,seed=self.seed,arm=self.arm,actual_actions=self.steps,
                    alive_steps=self.steps-int(self.term),terminated=self.term,truncated=self.trunc,
                    actual_reward_sum_hex=self.reward_sum.hex(),latent_rmse_hex=[math.sqrt(x/self.steps).hex() for x in self.latent_sse],
                    latent_interval_coverage_count=self.cover,obs_rmse_hex=[math.sqrt(x/self.steps).hex() for x in self.obs_sse],
                    actual_observation_clip_count=self.clips,native_max_transition_error_hex=self.transition_max_error.hex(),
                    final_state_sha256=h(self.state))

def run():
    from popgym.envs.noisy_position_only_cartpole import NoisyPositionOnlyCartPole
    bounded(["LAW","E76","own SHA256 canonical [tick,last_action_or_null,actual_obs_f32_base64]",
             "K112: little f64 mean4 then covariance upper row-major10; R112: 12 chronological records f32x2+action byte, t0 sentinel255, count=min(t+1,12), zero padding; C0",
             "dot explicit left-to-right multiply/add; prediction AP then AP A^T then Q; symmetry offdiag average; Joseph (I-KH)P(I-KH)^T + gain[i]*R*gain[j]",
             "P: case,source_tick,own_sha,state_len,state_sha,action,predicted_mean4+variance_diagonal4 little f64 b64",
             "R: case,return_tick,actual_obs_f32_b64,actual_hidden_f64_b64,rewardhex,terminated,truncated,state_len,state_b64",
             "M: case,seed,arm,actual_obs_b64,actual_hidden_b64,own_sha,state_len,state_b64,state_sha",
             "native nonlinear independent math trig tolerance absolute",NATIVE_TOL.hex(),
             "latent interval coverage +/-1.96 std; noisy obs forecast error all actual observations; clip equality fixed f32",list(x.hex() for x in CLIP),
             "A",[[v.hex() for v in row] for row in A],"B",[v.hex() for v in B],"Q",[v.hex() for v in Q],
             "R",OBS_R.hex(),"gain",[v.hex() for v in GAIN]])
    trials=[Trial(i,seed,arm,NoisyPositionOnlyCartPole) for i,(seed,arm) in enumerate(
        ((0,"K"),(0,"R"),(0,"C"),(1,"K"),(1,"R"),(1,"C")))]
    assert len({id(t.env) for t in trials})==6
    equal=[a.initial==b.initial==c.initial for a,b,c in (trials[:3],trials[3:])]
    bounded(["ACTUAL_INITIAL_GATE",equal])
    if not all(equal):stop("ACTUAL_INITIAL_STATE_OR_OBSERVATION_MISMATCH")
    for t in trials:
        while not t.term and not t.trunc:t.step()
    summaries=[t.summary() for t in trials]
    comparisons=[]
    for k,r,c in (summaries[:3],summaries[3:]):
        comparisons.append(dict(seed=k["seed"],K_minus_R=k["alive_steps"]-r["alive_steps"],
                                K_minus_C=k["alive_steps"]-c["alive_steps"]))
    practical=all(x["K_minus_R"]>=0 and x["K_minus_C"]>=0 for x in comparisons) and any(
        x["K_minus_R"]>0 for x in comparisons)
    bounded(dict(kind="summary",result="E76_NOISY_BODY_OBSERVER_COMPLETE_PENDING_EXTERNAL_AUDIT",
                 actual_steps=sum(t.steps for t in trials),practical_policy_candidate=practical,
                 comparisons=comparisons,arms=summaries,
                 observer_equivalence="ANALYTIC SAME-INFO RECURSIVE OBSERVER; independent raw reconstruction required"))
