"""Independent exact history integrals, signed transducers and finite legal observation support; no native code."""
from fractions import Fraction as R
import math
import struct

H=R(1,2); UM=1000000; PITCH=15625; PENDING=-(2**31); ERASED=PENDING+1
FORCES=(-2000,-1000,0,1000,2000); FIRSTS=(-1,0,1); SRC_STAGE={2:(1,1),4:(2,3),5:(3,4)}
def need(ok, tag):
    if not ok: raise ValueError(tag)
def norm(v):return R(v,UM)
def nearest(r):
    z=r if r>=0 else -r
    return (1 if r>=0 else -1)*int((z+R(1,2))//1)
def vecf(v):return [float(n) for n in v]
def law(c):return 'L' if c['plant']['goal_peer_slot'] in c['plant']['link_slots'] else 'C'
def natural_first(price,q,pref):return pref if 400*q>1000*price else 0
def possible(d,primary,grid,ruler,r):
    """Data-only support, common frame choice for all surviving transducers. No case ID or private prior."""
    if d in (PENDING,ERASED) or r not in FIRSTS or PENDING in (primary,grid,ruler):return 0
    signal=62500*r; result=0
    for flag,y,ballast in ((1,d,d-signal),(2,d-signal,d)):
        for b in (0,d):
            if ruler!=ERASED and abs(ruler+b)>2:continue
            if grid!=ERASED and abs(PITCH*grid-(y-b))>=PITCH+2:continue
            if primary!=ERASED and not any(abs(primary-(z-b))<=3 for z in (y,d,ballast)):continue
            result|=flag
    return result
def stage_input(c,stage,choice=0,ends=None):
    sc,m=c['schedule'],c['meters']; x=p=g=r=PENDING
    if stage in (2,3):
        a,b=ends
        x=b['x_um']-a['x_um']
        if stage==3:
            def delta(k): return ERASED if a[k] is None or b[k] is None else b[k]-a[k]
            p,g,r=map(delta,('primary_um','grid_index','ruler_um'))
    return (1,stage,(1,3,4)[stage-1],1,2,4,sc['price_milli'],500*sum(m['shutter_open']),sc['preferred_probe_sign'],sc['target_sign'],choice,x,p,g,r,0)
def response(w):
    if w[1]==1: return (1,1000*natural_first(w[6],w[7],w[8]),3,0)
    if w[1]==2: return (2,0,3,0)
    mask=possible(w[11],w[12],w[13],w[14],w[10]);a={1:1000,2:2000,0:0,3:0}[mask]
    return (3,w[9]*a,mask,0)
def enc(w):return struct.pack('>'+str(len(w))+'i',*w)
def dec(b,n):return struct.unpack('>'+str(n)+'i',b)

def core(c,first,last):
    """Direct global-in-time sum per body; does not use the producer's constrained stepper."""
    p=c['plant'];x=p['actuator_slot'];e=p['link_slots'];partner=next(k for k in e if k!=x)
    masses=[R(v,1000) for v in p['mass_g']];m_pair=masses[x]+masses[partner]
    forces=[R(0),R(first),R(-2*first),R(first),R(last,1000)]; backgrounds=[norm(z) for z in p['uniform_accel_um_s2']]
    q0=list(map(norm,p['initial_offset_um']));v0=list(map(norm,p['initial_velocity_um_s']));org=list(map(norm,p['rail_origins_um']))
    acc=[[g+(f/m_pair if i in e else 0) for g,f in zip(backgrounds,forces)] for i in range(3)]
    states=[]
    for n in range(6):
        v=[v0[i]+H*sum(acc[i][:n]) for i in range(3)]
        q=[q0[i]+v0[i]*H*n+H*H*sum((n-j-H)*acc[i][j] for j in range(n)) for i in range(3)]
        states.append({'q':q,'v':v,'world':[org[i]+p['axis_sign']*q[i] for i in range(3)],'m':masses,'K':sum(m*u*u/2 for m,u in zip(masses,v)),'effort':H*sum(map(abs,forces[:n])),'impulse':H*sum(forces[:n])})
    return states,forces,backgrounds,partner

def acquired(c,states,t):
    p,m=c['plant'],c['meters'];q=states[t]['q'];root=states[0]['q'];xs=p['actuator_slot']; mount=m['mount_follows_slot'];b=R(0) if mount is None else q[mount]-root[mount]
    bits=m['shutter_open'][m['shutter_phase']];mark=norm(m['ruler_mark_um']);phase=norm(m['grid_phase_um'])
    return {'source_revision':t+1,'tick':t,'mount_um':nearest(UM*b),'x_um':nearest(UM*q[xs]),
       'primary_um':nearest(UM*(q[m['primary_slot']]-b)) if bits and m['primary_exposed'] else None,
       'grid_index':int((UM*(q[m['grid_slot']]-b-phase))//PITCH) if bits and m['grid_exposed'] else None,
       'ruler_um':nearest(UM*(mark-b)) if bits and m['ruler_exposed'] else None}

def expected(c):
    s=c['schedule'];w1=stage_input(c,1);o1=response(w1); f=(o1[1] if s['first_mN'] is None else s['first_mN'])//1000
    partial=core(c,f,0)[0];ends=[acquired(c,partial,t) for t in (1,2)]
    w2=stage_input(c,2,f,ends);w3=stage_input(c,3,f,ends);o2=response(w2);o3=response(w3)
    last=o3[1] if s['last_mN'] is None else s['last_mN'];ss,ff,gg,other=core(c,f,last)
    fee=s['coupon_milli'] if s['coupon_milli'] else s['price_milli'] if f else 0
    pairs={2:(w1,o1,'policy' if s['first_mN'] is None else 'shadow'),4:(w2,o2,'wait'),5:(w3,o3,'policy' if s['last_mN'] is None else 'shadow')}
    x=c['plant']['actuator_slot'];y=c['plant']['goal_peer_slot'];rows=[]
    for t,st in enumerate(ss):
        state={'q_m':vecf(st['q']),'world_x_m':vecf(st['world']),'v_m_s':vecf(st['v']),'mass_kg':vecf(st['m']),'kinetic_J':float(st['K']),'effort_N_s':float(st['effort']),'net_actuator_impulse_N_s':float(st['impulse']),'fee_paid_milli':fee if t>=2 else 0}
        eff=None
        if t:
            j=t-1;F=ff[j];g=gg[j];old=ss[j];lam=F*st['m'][other]/(st['m'][x]+st['m'][other]);dq=[v-u for v,u in zip(st['q'],old['q'])]
            ext=[m*g+(F if i==x else 0) for i,m in enumerate(st['m'])];internal=[-lam if i==x else lam if i==other else R(0) for i in range(3)]
            eff={'source_tick':j,'dt_s':float(H),'g_m_s2':float(g),'actuator_slot':x,'actuator_force_N':float(F),'external_force_N':vecf(ext),'constraint_force_N':vecf(internal),'lambda_N':float(lam),'actuator_work_J':float(F*dq[x]),'background_work_J':float(g*sum(m*delta for m,delta in zip(st['m'],dq))),'constraint_work_J':float(sum(ri*di for ri,di in zip(internal,dq))),'delta_kinetic_J':float(st['K']-old['K']),'debit_milli':fee if t==2 else 0,'force_source':('clock','policy' if s['first_mN'] is None else 'forced','macro','macro','policy' if s['last_mN'] is None else 'forced')[j]}
        pol=None
        if t in pairs:
            w,o,auth=pairs[t];pol={'stage':w[1],'now_tick':w[2],'input_hex':enc(w).hex(),'output_hex':enc(o).hex(),'exit_code':0,'authority':auth}
        rows.append({'schema':'R15_A1_TRACE_V1','case_id':c['id'],'revision':t+1,'parent_revision':t,'tick':t,'state':state,'effect':eff,'acq_previous':ends[t-2] if t in (2,3) else None,'policy':pol})
    delta=((ss[5]['v'][x]-ss[4]['v'][x])+(ss[5]['v'][y]-ss[4]['v'][y]))/2
    return rows,{'first':f,'last':last,'support':o3[2],'shadow':o3[1],'charge':fee,'G':float(delta),'hit':delta==R(s['target_sign'],4),'law':law(c),'stages':pairs}

def tree(c):
    """Each of 3 initial acts x 5 possible irreversibly dispatched terminal acts. No reward feedback."""
    laws=[];start=stage_input(c,1)
    for r in FIRSTS:
        ss=core(c,r,0)[0];ends=[acquired(c,ss,t) for t in (1,2)];w2=stage_input(c,2,r,ends);w3=stage_input(c,3,r,ends)
        prefix=(enc(start),r,enc(w2),enc(w3)); mask=response(w3)[2]
        laws.extend([(prefix,f,mask) for f in FORCES])
    return laws
