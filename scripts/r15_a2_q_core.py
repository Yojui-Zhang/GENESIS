"""Independent mechanics, finite-support inference and capacity bounds; no result or identity in policy data."""
from r15_a2_q_common import *
G=((1,1),(1,2),(2,1),(2,2)); MENUS={'UP':(4096,8192),'DOWN':(-4096,-8192),'SPAN':(3072,4096,6144)}
def dose(h,task):
    if task=='UP':return h[0]*4096
    if task=='DOWN':return -h[1]*4096
    if task=='SPAN':return {2:3072,3:4096,4:6144}[sum(h)]
    raise Hold('unknown_goal')
def decision(mem,task):
    need(len(mem)==2 and all(type(x) is int and x in (0,1,2) for x in mem),'state_domain')
    h=[(i,k) for i,k in enumerate(G) if all(not v or v==a for v,a in zip(mem,k))];avail={dose(k,task) for i,k in h}
    m=sum(1<<MENUS[task].index(a) for a in avail)
    return (1 if len(avail)==1 else 2,next(iter(avail)) if len(avail)==1 else 0,sum(1<<i for i,k in h),m)
def optical(z,ap):
    eq(type(ap).__name__,'bool','shutter_type')
    hit=['SHUTTER' if not ap else ('LIQUID' if h<=z else 'CLEAR') for h in (-6000,6000,14000)]
    return hit,[int(t=='CLEAR') for t in hit]
def update(mem,d,bits):
    mem=list(mem);need(d in (-8192,8192) and all(type(i) is int for i in bits) and len(bits)==3,'event_domain')
    if bits==[0,0,0]:return bytes(mem)
    dim=0 if d>0 else 1
    legal=([0,0,1],[0,1,1]) if d>0 else ([1,1,1],[0,1,1])
    need(bits in legal,'impossible_optics');v=1+legal.index(bits)
    need(mem[dim] in (0,v),'contradictory_evidence');mem[dim]=v;return bytes(mem)
def erased(mem,mode):
    a=list(mem)
    if mode in ('FORGET_ALL','FORGET_UP'):a[0]=0
    if mode in ('FORGET_ALL','FORGET_DOWN'):a[1]=0
    return bytes(a)
def h_microns(area,vol):
    return vol*1000/area[1 if vol>=0 else 0]
def invert(geometry,vm,vk):
    qm=vm-262144;qk=vk-262144;zm=h_microns(geometry['main_area_mm2'],qm);zk=h_microns(geometry['counter_area_mm2'],qk)
    pressure=1000*9.81*(zm-zk)*1e-6
    energy=.5*1000*9.81*(qm*zm+qk*zk)*1e-15
    return zm,zk,pressure,energy
def value_result(task,z):
    need(len(z)==(5 if task=='SPAN' else 2),'actual_target_waveform_length')
    value=max(z)-min(z) if task=='SPAN' else z[-1]-z[0]
    target={'UP':4000,'DOWN':-4000,'SPAN':6000}[task]
    return value,abs(value-target)<=10
def private_receipt(ledger,cases):
    b=raw(ledger,1<<18);eq(dig(('R15-A2A0-Q-PAPER-v1\n'+dig(b)+'\n').encode()),BIND,'private_commitment_opening')
    st={};commands={};gauge={}
    for line in b.decode().splitlines():
        if not re.match(r'^P\d\d\s',line):continue
        seg=[i.strip() for i in line.split('|')];p,h,a,c=seg[0].split()
        need(re.fullmatch('[NW]{2}',h) and re.fullmatch('[012]{2}',a) and re.fullmatch('[012]{2}',c),'private_row_shape')
        need(p not in st,'private_duplicate_parent');st[p]=(h,bytes(map(int,a)),bytes(map(int,c)))
        ts=seg[2].split();t=seg[1].split(';');tok=t[0].split();eq(len(ts),len(tok)+(2 if len(t)==2 else 0),'private_column_count')
        for bid,x in zip(ts,tok):
            need(x=='?' or re.fullmatch(r'[+-]?\d+',x),'private_actor_expectation')
            need(bid not in commands,'private_duplicate_terminal');commands[bid]=0 if x=='?' else int(x)
        if len(t)==2:
            fs=re.findall(r'F([DJ])\(([+-]?\d+),([+-]?\d+(?:\.\d+)?)mm,(MISS|HIT_NO_IDENTIFICATION)\)',t[1]);eq(len(fs),2,'private_forced_expectation')
            for bid,e in zip(ts[-2:],fs):
                need(bid not in commands,'private_duplicate_forced');commands[bid]=0;gauge[bid]=(int(e[1]),float(e[2])*1000,e[3]!='MISS')
    eq(set(st),set(cases),'private_parent_coverage')
    eq(set(commands),{br['id'] for p in cases.values() for br in p['branches']},'private_terminal_coverage')
    eq(len(gauge),8,'private_forced_denominator')
    return st,commands,gauge
def bit_table():
    # One arbitrary fixed deterministic bit of the valid complete past, not a bit per late query.
    profiles=[]
    for enc in itertools.product((0,1),repeat=4):
        scores=[]
        for tasks in (('UP','DOWN'),('SPAN',)):
            forced=safe=0
            for task in tasks:
                for code in (0,1):
                    group=[dose(h,task) for h,e in zip(G,enc) if e==code]
                    if not group:continue
                    forced+=max(collections.Counter(group).values());safe+=len(group) if len(set(group))==1 else 0
            scores.extend((forced,safe))
        profiles.append(scores)
    eq([max(row[i] for row in profiles) for i in range(4)],[6,4,3,2],'strong_onebit_frontier')
    return {'scope':'analytic full lawful histories only; no extra hydraulic runs','fixed_joint_encoders':16,
            'direction_full_cells':8,'joint_span_full_cells':4,'profiles_D_forced_safe_J_forced_safe':sorted(set(map(tuple,profiles))),
            'direction_max_forced':6,'direction_max_safe':4,'span_max_forced':3,'span_max_safe':2,
            'separate_best_honest_utility_before_common_fee':{'D':.8,'J':.8},'joint_single_encoder':True}
def pack_in(op,r,d=0,bits=None,mem=b'\xff\xff',task=None):
    clock=(0,2*r-2,2*r,4,4)[op];acq,avail=((2*r-1,2*r) if op==2 else ((4,4) if op==4 else (-1,-1)))
    if bits is None:bits=[-1]*3
    go=0 if not task else ('UP','DOWN','SPAN').index(task)+1
    w=[1,op,r,clock,d,0,(117720 if d>0 else -117720) if op==2 else 0,acq,avail,*bits,50,go,(0,4000,-4000,6000)[go],0]
    need(len(mem)==2 and len(w)==16,'packing');return struct.pack('>16i',*w)+mem
def pack_out(op,mem,command=0,status=0,hm=0,am=0):
    return struct.pack('>5i',op,command,status,hm,am)+mem
def curve(q,task):return [q,-q,-q,q] if task=='SPAN' else [q]
def split_heads(heads,b):
    v=b['owner'];return heads[v] if isinstance(heads,list) else heads
def latest_valid_observation(history,mode='KEEP'):
    """One signed valid observation, not an accumulating belief. Input is a single authorized actor's chronological tape."""
    latest=b'\0\0'
    for d,bs in history:
        need(type(d) is int and d in (-8192,8192),'last_valid_requires_real_accepted_nonzero_stroke')
        if mode=='FORGET_ALL' or (mode=='FORGET_UP' and d>0) or (mode=='FORGET_DOWN' and d<0):continue
        one=update(b'\0\0',d,bs)  # validates type and legally possible signed optical signature; 011 is data
        if bs[2]==1:latest=one  # an actual shutter occlusion (000) does not replace a previous valid measurement
    return latest
