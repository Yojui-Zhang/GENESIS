#!/usr/bin/env python3
"""GNLE27 frozen evaluator: actual journal/projection, world transitions and canonical
joint/private bytes. This scorer never imports/runs the actor, authority or generator."""
import collections, copy, json, struct, sys
from pathlib import Path
MASK=(1<<64)-1
CODES=['PAID','STALE','FOREIGN','CONFLICT','RESOURCE','STOPPED','BUDGET','ILLEGAL']
V=((0,-1),(1,0),(0,1),(-1,0)); checks=collections.Counter(); errors=[]
def ck(ok,name,detail=None):
    checks[name]+=1
    if not ok and len(errors)<80: errors.append([name,detail])
    if not ok: checks['FAILURES']+=1
def fnv(b):
    h=14695981039346656037
    for x in b: h=((h^x)*1099511628211)&MASK
    return h
def u64(b,i):return struct.unpack_from('<Q',b,i)[0]
def u32(b,i):return struct.unpack_from('<I',b,i)[0]
def i32(b,i):return struct.unpack_from('<i',b,i)[0]
def jsons(p):return [json.loads(l) for l in p.read_text().splitlines()]
def qobs(o):
    b=struct.pack('<QQiiQiiBBii',o['owner'],o['world'],o['dir'],o['initial_dir'],o['hand'],o['step'],o['reserve'],o['stopped'],o['refused'],*o['local'])
    return b+b''.join(struct.pack('<iiQii',*c) for c in o['cells'])
def digest(o):return fnv(struct.pack('<I',0x314f3653)+qobs(o))
def qreq(r):return struct.pack('<QQQQii',r['owner'],r['world'],r['request_id'],r['observation'],r['step'],r['action'])
def rpin(r):
    return fnv(qreq(r['request'])+bytes([CODES.index(r['code']),r['accepted'],r['moved'],r['picked'],r['dropped']])+struct.pack('<QQi',r['picked_id'],r['dropped_id'],r['fee'])+qobs(r['next']))
def at(p,d,f=1,l=0):
    u=V[d];v=V[(d+1)%4];return (p[0]+f*u[0]+l*v[0],p[1]+f*u[1]+l*v[1])
def inside(p):return all(0<=x<11 for x in p)
def index(p):return p[1]*11+p[0]
def cell(w,p):return w['cells'][index(p)] if inside(p) else [-1,0,0,-1,0]
def visible(w,p,q):
    if not inside(q):return False
    x,y=p;ax=abs(q[0]-x);ay=abs(q[1]-y);sx=(q[0]>x)-(q[0]<x);sy=(q[1]>y)-(q[1]<y);i=j=0
    while i<ax or j<ay:
        c=(2*i+1)*ay-(2*j+1)*ax
        if c==0:
            if cell(w,(x+sx,y))[0]!=0 or cell(w,(x,y+sy))[0]!=0:return False
            x+=sx;y+=sy;i+=1;j+=1
        elif c<0:x+=sx;i+=1
        else:y+=sy;j+=1
        if (i<ax or j<ay) and cell(w,(x,y))[0]!=0:return False
    return True
def project(w,a):
    b=w['bodies'][a];p=b['pos'];other=w['bodies'][1-a]['pos']
    o={k:b[k] for k in ('owner','dir','initial_dir','hand','step','reserve','stopped','refused')}
    o['world']=w['world'];o['local']=[p[i]-b['start'][i] for i in (0,1)];o['cells']=[]
    for f in range(-2,3):
        for r in range(-2,3):
            q=at(p,b['dir'],f,r)
            if not visible(w,p,q):o['cells'].append([-1,0,0,-1,0]);continue
            c=list(cell(w,q));c[-1]=int(list(q)==other);o['cells'].append(c)
    o['digest']=digest(o);return o
def actual_point(o,i):return at(o['local'],o['dir'],i//5-2,i%5-2)
def seeing(o,t):
    return [actual_point(o,i) for i,c in enumerate(o['cells']) if c[0]==0 and c[2]==t]
def visible_cell(o,p):
    return next((c for i,c in enumerate(o['cells']) if c[0]>=0 and actual_point(o,i)==tuple(p)),None)
def rot(p,r):
    for _ in range(r):p=(10-p[1],p[0])
    return p

def geometry(base,r):
    if base==1: a,b=(4,4),(6,6);da,db=(2,3),(8,7)
    else:a,b=(4,5),(6,5);da,db=(2,5),(8,5)
    p1,p2=((5,5),(5,6)) if base==2 else ((5,4),(5,6))
    return [rot(p,r) for p in (a,b,p1,p2,da,db)]
def invariant(w,s):
    ck(w['world']==s['world'] and w['objects']==s['objects'] and w['n']==11 and len(w['cells'])==121,'authority_identity')
    bs=w['bodies'];ck([b['owner'] for b in bs]==s['owners'] and bs[0]['pos']!=bs[1]['pos'],'independent_nonoverlap_body')
    ck(w['stock']==64 and w['paid']==sum(b['step'] for b in bs)<=128 and w['stock']+w['dissipated']+sum(b['reserve'] for b in bs)==192,'conservation_192')
    for b in bs:ck(0<=b['reserve']<=64 and 0<=b['step']<=128 and 0<=b['dir']<4 and cell(w,b['pos'])[0]==0 and not(b['stopped'] and b['refused']),'body_legal')
    for t in s['objects']:ck(sum(c[2]==t for c in w['cells'])+sum(b['hand']==t for b in bs)==1,'unique_object_custody')
    ck(all(c[2] in [0]+s['objects'] and c[4]==0 and (not c[2] or c[0]==0) for c in w['cells']) and all(b['hand'] in [0]+s['objects'] for b in bs),'physical_ground_and_hand_domain')

def born_expected(s):
    a,b,p,q,_,_=geometry(s['base'],s['rotation']);cells=[None]*121
    for y in range(11):
        for x in range(11):
            wall=x in (0,10) or y in (0,10) or (s['base']==1 and (x,y)==(2,8))
            cells[index(rot((x,y),s['rotation']))]=[int(wall),0,0,-1 if wall else 0,0]
    cells[index(p)][2]=s['objects'][0];cells[index(q)][2]=s['objects'][1]
    bodies=[dict(owner=o,start=list(z),pos=list(z),initial_dir=d,dir=d,hand=0,step=0,reserve=64,stopped=False,refused=False) for o,z,d in zip(s['owners'],(a,b),((1+s['rotation'])%4,(3+s['rotation'])%4))]
    return dict(world=s['world'],n=11,paid=0,stock=64,dissipated=0,objects=s['objects'],bodies=bodies,cells=cells)
def expected_action(w,a,q):
    out=copy.deepcopy(w);b=out['bodies'][a];o=project(w,a);r=dict(request=q,code='PAID',accepted=False,moved=False,picked=False,dropped=False,picked_id=0,dropped_id=0,fee=0)
    # Current action authority binds the current lawful actor-local view, not global cursor.
    if not q['request_id'] or q['action'] not in range(6):r['code']='ILLEGAL'
    elif q['step']!=b['step'] or q['observation']!=o['digest']:r['code']='STALE'
    elif b['stopped'] or b['refused']:r['code']='STOPPED'
    elif w['paid']>=128 or b['step']>=128:r['code']='BUDGET'
    else:
        ac=q['action'];p=at(b['pos'],b['dir']);f=cell(out,p);opened=f[0]==0;move=ac==0 and opened and list(p)!=out['bodies'][1-a]['pos'];fee=((6,2,4) if b['hand'] else (1,3,6))[f[3]] if move else 1
        if b['reserve']<fee:r['code']='RESOURCE';b['refused']=True
        else:
            r['accepted']=True;r['fee']=fee
            if move:b['pos']=list(p);r['moved']=True
            if ac==1:b['dir']=(b['dir']-1)%4
            if ac==2:b['dir']=(b['dir']+1)%4
            if ac==3 and opened and not b['hand'] and f[2]:
                b['hand']=f[2];f[2]=0;r['picked']=True;r['picked_id']=b['hand']
            if ac==4 and opened and b['hand'] and not f[2]:
                f[2]=b['hand'];r['dropped']=True;r['dropped_id']=b['hand'];b['hand']=0
            if ac==5:b['stopped']=True
            b['reserve']-=fee;b['step']+=1;out['paid']+=1;out['dissipated']+=fee
    r['next']=project(out,a);r['receipt_pin']=rpin(r);return out,r
def check_blob(b,name):
    ck(len(b)<=65536 and len(b)>=8 and u64(b,len(b)-8)==fnv(b[:-8]),name)

def joint(f,s,stage):
    v=f.read_bytes();check_blob(v,'joint_checksum_bound');ck(v[:8]==b'GN27JT01','joint_magic')
    h=struct.unpack_from('<17Q',v,8)
    ck(list(h[:8])==[s['id'],s['world'],*s['owners'],*s['objects'],s['start'],stage] and h[8]>0 and h[9]>0 and all(x in (0,1) for x in h[10:]),'joint_identity_manager')
    k=144;parts=[];offsets=[]
    for _ in range(4):
        n=u64(v,k);k+=8;offsets.append(k);parts.append(v[k:k+n]);k+=n
    ck(k+8==len(v),'one_world_two_private_one_schedule');return v,parts,h,offsets
def verify_world(b,w,s,cache):
    check_blob(b,'shared_checksum_and_bound');ck(b[:5]==b'GSW1\x01' and list(struct.unpack_from('<5Q',b,5))==[s['world'],*s['owners'],*s['objects']],'shared_wire_identity')
    z=born_expected(s);ck(b[45]==11,'wire_layout_n')
    token=lambda t:0 if not t else 1+s['objects'].index(t)
    for i,c in enumerate(z['cells']):ck(b[46+4*i:50+4*i]==bytes([c[0],c[1],c[3]+1,token(c[2])]),'immutable_birth_layout_wire')
    for a,bo in enumerate(z['bodies']):ck(b[530+9*a:539+9*a]==struct.pack('<iiB',*bo['start'],bo['initial_dir']),'wire_birth_start')
    ck(list(struct.unpack_from('<iii',b,548))==[w['paid'],w['stock'],w['dissipated']],'wire_actual_global_ledger')
    for k,t in enumerate(s['objects']):
        ground=next(((i%11,i//11) for i,c in enumerate(w['cells']) if c[2]==t),(-1,-1));ck(struct.unpack_from('<ii',b,560+8*k)==ground,'actual_ground_or_held_wire')
    for a,z in enumerate(w['bodies']):
        target=struct.pack('<QQ8iBB',z['owner'],z['hand'],*z['start'],*z['pos'],z['initial_dir'],z['dir'],z['step'],z['reserve'],z['stopped'],z['refused'])
        ck(b[576+50*a:626+50*a]==target,'exact_native_body_wire')
    n=u32(b,676);ck(n==len(cache) and n<=256 and len(b)==688+103*n,'exact_request_ledger_wire_count')
    for i,r in enumerate(cache.values()):
        o=r['next'];flags=r['accepted']|(r['moved']<<1)|(r['picked']<<2)|(r['dropped']<<3)
        p=bytes([o['dir'],o['initial_dir'],token(o['hand']),o['step'],o['reserve'],o['stopped']|(o['refused']<<1),o['local'][0]+16,o['local'][1]+16])
        for c in o['cells']:p+=struct.pack('<H',c[0]+1|(c[1]<<2)|(token(c[2])<<4)|((c[3]+1)<<6)|(c[4]<<8))
        expect=qreq(r['request'])+bytes([CODES.index(r['code']),flags,r['fee'],token(r['picked_id']),token(r['dropped_id'])])+p
        ck(b[680+103*i:783+103*i]==expect,'actual_shared_receipt_wire_exact')

AK=('opportunities','attempts','paid','waits','fees','observation_changes','demands','resources')
def schedule_wire(b,s,v):
    check_blob(b,'schedule_checksum');ck(len(b)==123 and b[:5]==b'G7S1\x01' and list(struct.unpack_from('<3Q',b,5))==[s['world'],*s['owners']],'schedule_exact_identity')
    ck((b[29],b[30],u32(b,31),u32(b,35),bool(b[39]),bool(b[40]),bool(b[41]),u32(b,42),i32(b,46),b[50])==(v['start'],v['next'],v['opportunities'],v['cycles'],v['cycle_active'],v['last_cycle_active'],v['wake_pending'],v['wakes'],v['last_wake_actor'],v['last_wake_reason']),'exact_schedule_wire')
    for j,a in enumerate(v['actors']):ck(struct.unpack_from('<8I',b,51+32*j)==tuple(a[k] for k in AK),'actual_owner_activity_wire')
def sched_init(s):
    return dict(world=s['world'],owners=s['owners'],start=s['start'],next=s['start'],opportunities=0,cycles=0,cycle_active=False,last_cycle_active=False,quiescent=False,wake_pending=False,cap_reached=False,wakes=0,last_wake_actor=-1,last_wake_reason=0,actors=[dict.fromkeys(AK,0),dict.fromkeys(AK,0)])
def awakened(v,a,reason):
    z=copy.deepcopy(v);z['wakes']+=1;z['last_wake_actor']=a;z['last_wake_reason']=reason;z['wake_pending']=True;z['quiescent']=False;return z
def schedule_step(v,c,u):
    z=copy.deepcopy(v);a=c['actor'];w=c['world_before'];end=u['world_after'];r=c['request'];changed=c['own_observation_changed'];demand=c['new_demand']
    ck(a==z['next'] and not z['cap_reached'],'fixed_alternating_real_opportunity')
    if z['quiescent']:
        ck(changed or demand,'no_repeated_poll_from_quiescent');z=awakened(z,a,1 if demand else 2)
    old=w['bodies'][a];new=end['bodies'][a];ds=new['step']-old['step'];df=old['reserve']-new['reserve']
    a0=z['actors'][a];a0['opportunities']+=1;a0['attempts']+=r is not None;a0['waits']+=r is None;a0['paid']+=ds;a0['fees']+=df;a0['observation_changes']+=changed;a0['demands']+=demand;a0['resources']+=not old['refused'] and new['refused']
    activity=r is not None or changed or demand
    if z['opportunities']%2:z['last_cycle_active']=z['cycle_active'] or activity;z['cycle_active']=False;z['cycles']+=1
    else:z['cycle_active']=activity
    z['opportunities']+=1;z['next']=1-a;z['wake_pending']=False;z['quiescent']=z['opportunities']>0 and z['opportunities']%2==0 and not z['last_cycle_active'];z['cap_reached']=z['opportunities']==512
    return z
JOB_K=('NONE','RELOCATE','FIND')
JOB_R=('NONE','ACTIVE','COMPLETE','ALREADY_SATISFIED','UNKNOWN','SEARCH_LIMIT','STALE_NO_EFFECT','SAFE_REFUSAL','RESOURCE','NO_RESERVE','STOPPED','REFUSED')
def mind_wire(b,s,actor,meta,expected):
    check_blob(b,'private_checksum_and_bound');ck(b[:5]==b'G7M1\x01' and (u64(b,5),u64(b,13))==(s['owners'][actor],s['world']),'private_identity')
    n=b[21];labels=[u64(b,22),u64(b,30)];act=b[38];count=u32(b,39);ck(n<=2 and len(set(labels[:n]))==n and all(t in s['objects'] for t in labels[:n]) and all(not x for x in labels[n:]),'local_token_dictionary')
    ck(count==len(expected)==meta['ref']==meta['observations'] and act==meta['active_observations']<=32 and len(b)==204+148*count and fnv(b)==meta['pin'] and len(b)==meta['size'] and meta['logical_bytes']<=65536,'exact_private_history_size')
    tok=lambda t: labels[t-1] if t else 0
    seen=[];decoded=[]
    for i in range(count):
        r=b[196+i*148:196+(i+1)*148];kind=r[0];rid=u64(r,1);action,code,fee,flags,pk,dp=r[9:15]
        o=dict(owner=s['owners'][actor],world=s['world'],local=[r[15]-12,r[16]-12],dir=r[17],initial_dir=r[18],hand=tok(r[19]),step=r[20],reserve=r[21],stopped=bool(r[22]&1),refused=bool(r[22]&2),cells=[])
        for j in range(25):
            c=r[23+5*j:28+5*j];o['cells'].append([c[0]-1,c[1],tok(c[2]),c[3]-1,c[4]])
        o['digest']=digest(o)
        for t in [o['hand']]+[c[2] for c in o['cells']]:
            if t and t not in seen:seen.append(t)
        a=(kind,rid,action,code,fee,bool(flags&1),tok(pk),tok(dp),o)
        ck(a==expected[i] and flags<8 and bool(flags&2)==bool(pk) and bool(flags&4)==bool(dp),'exact_owned_actual_observation_or_receipt',[s['id'],actor,i+1])
        decoded.append(o)
    ck(seen==labels[:n] and act==sum(x[0] in (1,3) for x in expected),'only_actual_own_dictionary_history')
    for k,t in enumerate(labels):
        first=None;fr=0;last=None;lr=0;ir=0;er=0
        if t:
            for ref,o in enumerate(decoded,1):
                now=seeing(o,t);f=visible_cell(o,first) if first is not None else None
                if f and f[0]==0 and not f[2] and not er:er=ref
                old=visible_cell(o,last) if last is not None else None
                if lr and ir<lr and ((old and old[0]==0 and old[2]!=t) or (now and now[0]!=last)):ir=ref
                if now:
                    if not fr:first=now[0];fr=ref
                    last=now[0];lr=ref
            m=meta['beliefs'][s['objects'].index(t)];ck((m['first_ref'],m['last_ref'],m['invalid_ref'],m['empty_ref'])==(fr,lr,ir,er),'actual_owned_belief_summary')
        ck(struct.unpack_from('<4I',b,43+16*k)==(fr,lr,ir,er),'canonical_belief_refs')
    ck(b[75]==meta['job_count']<=2,'at_most_two_typed_jobs')
    for j in range(2):
        f=76+60*j;r=b[f:f+60];obj=u64(r,2);refs=list(struct.unpack_from('<11I',r,12));q=dict(kind=JOB_K[r[0]],result=JOB_R[r[1]],object=obj,destination=[r[10]-12,r[11]-12],fixed_position=[r[56]-12,r[57]-12],refs=refs,revise=bool(r[58]),wait_code=r[59])
        ck(q==meta['jobs'][j] and max(refs)<=count,'exact_typed_demand_and_provenance_wire')
        if j<meta['job_count']:
            ck(obj in seen and refs[0]>0 and refs[2]>0 and (q['kind']!='RELOCATE' or refs[1]>0),'typed_job_bound_to_own_visible_evidence')
            if q['result']=='COMPLETE':
                ck(refs[3]>0 and refs[5]>0 and expected[refs[5]-1][0]==2 and (expected[refs[5]-1][6]==obj if q['kind']=='FIND' else expected[refs[5]-1][7]==obj),'true_paid_job_completion_provenance')
    if meta['job_count']:
        refs=meta['jobs'][meta['job_count']-1]['refs'];f=refs[6];end=refs[7] or refs[3] or count;ck(meta['search_paid']==(sum(x[0]==2 for x in expected[f:end]) if f else 0) and meta['search_paid']<=12,'actual_search_budget')
    return decoded
def row(kind,o,r=None):
    return (kind,0,0,0,0,False,0,0,o) if r is None else (kind,r['request']['request_id'],r['request']['action'],CODES.index(r['code']),r['fee'],r['moved'],r['picked_id'],r['dropped_id'],o)
def main(inp,raw):
    specs={};ids=set();bal=collections.Counter()
    for i,l in enumerate(inp.read_text().splitlines(),1):
        w0,base,r,start,w,a,b,t,u=map(int,l.split());ck(w0==i and base==((i-1)//4 if i<9 else 2) and r==((i-1)%4 if i<9 else 0) and start in (0,1) and (i<9 or start==0),'fixed_engineering_input')
        x={w,a,b,t,u};ck(len(x)==5 and not ids&x and min(x)>0,'unique_opaque_input');ids|=x;bal[base,start]+=1;specs[i]=dict(id=i,base=base,rotation=r,start=start,world=w,owners=[a,b],objects=[t,u])
    ck(len(specs)==9 and all(bal[b,a]==2 for b in range(2) for a in (0,1)),'fixed_eight_control_one_balanced_first')
    phases=[jsons(raw/f'p{i}.jsonl') for i in (1,2,3)];pids=[]
    for n,rs in enumerate(phases,1):
        pid=rs[0]['pid'];pids.append(pid);ck(all(z['phase']==f'p{n}' and z['pid']==pid and z['seq']==i for i,z in enumerate(rs,1)),'one_actual_contiguous_process')
        c=sum(z['type']=='settle' and z['receipt'] is not None for z in rs);ck(list(map(int,(raw/f'p{n}.done').read_text().split()))==[pid,len(rs),c] and rs[-1]['attempts']==c,'actual_process_exit_marker')
        ck([(z['old_phase'],z['old_pid'],z['exited']) for z in rs if z['type']=='predecessor']==[(f'p{i+1}',pids[i],True) for i in range(n-1)],'actual_predecessors_exited')
    ck(len(set(pids))==3,'three_real_fresh_pids')
    st={};sc={};cache={};hist={};mem={};cuts={};pending={};birth={};events=collections.defaultdict(list);choices=collections.defaultdict(list);opps=collections.defaultdict(list);grants=collections.defaultdict(list);contrast={};ends={};reopened={};ctrl={};tamper=[];tot=collections.Counter();first_paid_cut={};completed_other=set();quiet=set();peer_effects=collections.defaultdict(list)
    def init(k,w,schedule,ch,hs,ms):
        st[k]=copy.deepcopy(w);sc[k]=copy.deepcopy(schedule);cache[k]=copy.deepcopy(ch);hist[k]=copy.deepcopy(hs);mem[k]=copy.deepcopy(ms)
    for phase,rs in enumerate(phases,1):
        for z in rs:
            i=z['id'];t=z['type'];arm=z['arm'];k=(i,arm);time=phase*1000000+z['seq']
            if not i:continue
            s=specs[i]
            if t=='birth':
                w=z['world'];ck(i not in birth and w==born_expected(s) and z['schedule']==sched_init(s),'actual_one_blank_world_two_owners')
                invariant(w,s);birth[i]=z;ck(z['views']==[project(w,a) for a in (0,1)],'actual_initial_own_packets')
                for a,o in enumerate(z['views']):ck(all(seeing(o,t0) for t0 in s['objects']),'both_targets_initial_actual_sight')
                init(k,w,z['schedule'],{},[[row(0,o)] for o in z['views']],z['minds'])
            elif t=='reopen':
                old,parts,cache0,h0,hh,off=cuts[i,z['label']]
                ck(all(z[x]==old[x] for x in ('joint_pin','joint_size','world_pin','schedule_pin','minds','world','schedule','new_demand','captured','observation_ready','observation_changed','mid_ok')),'exact_original_joint_restore')
                init(k,old['world'],old['schedule'],cache0,h0,old['minds']);reopened[i,arm,z['stage']]=z
            elif t=='typed_grant':
                a=z['actor'];ck(z['before']==mem[k][a] and z['after']['observations']==z['before']['observations'] and z['after']['job_count']==z['before']['job_count']+int(z['granted']),'typed_grant_no_new_observation')
                if i<=8:
                    if z['job']==1:ck(phase==1 and z['object']==s['objects'][a] and z['kind']=='RELOCATE','first_typed_request_once')
                    else:ck(phase==3 and z['kind']=='FIND' and z['object']==s['objects'][1-a] and not z['destination_supplied'] and z['before']['job_count']==1,'later_only_known_peer_token')
                mem[k][a]=z['after'];grants[k].append(z)
            elif t=='wake':
                ck(z['accepted'] and z['before']==sc[k] and sc[k]['quiescent'] and any(g['actor']==z['actor'] and g['job']==2 and g['granted'] for g in grants[k]),'actual_new_demand_wake')
                w=awakened(sc[k],z['actor'],1);ck(z['after']==w,'fixed_next_actor_through_wake');sc[k]=w
            elif t=='observe':
                a=z['actor'];o=z['observation'];ck(a==sc[k]['next'] and z['schedule']==sc[k] and o==project(st[k],a) and z['memory_before']==mem[k][a],'own_explicit_legitimate_observation')
                if z['changed']:
                    hist[k][a].append(row(1,o));events[i,arm,a].append((time,o,z['memory_before'],z['memory_after']))
                else:ck(z['memory_before']==z['memory_after'],'idempotent_passive_read')
                mem[k][a]=z['memory_after']
            elif t=='choice':
                a=z['actor'];ck(a==sc[k]['next'] and z['observation']==project(st[k],a) and z['memory_before']==mem[k][a] and z['memory_after']['observations']==z['memory_before']['observations'],'own_choice_only_own_current_observation')
                choices[k].append((time,z));mem[k][a]=z['memory_after']
            elif t=='opportunity':
                a=z['actor'];ck(k not in pending and a==sc[k]['next'] and z['schedule_before']==sc[k] and z['world_before']==st[k] and z['own_view']==project(st[k],a) and z['peer_view']==project(st[k],1-a) and z['own_memory']==mem[k][a] and z['peer_memory_pin']==mem[k][1-a]['pin'],'scheduled_actual_current_owner_only')
                if i<=8:
                    prior=choices[k][-1][1];ck(prior['seq']+1==z['seq'] and prior['actor']==a and (None if z['request'] is None else z['request']['action'])==prior['action'],'formal_motor_from_own_choice_not_evaluator')
                pending[k]=(z,time)
            elif t=='settle':
                c,ctime=pending.pop(k);a=z['actor'];w=st[k];q=c['request'];r=z['receipt'];ck(c['seq']+1==z['seq'] and c['actor']==a and c['reason']==z['reason'],'adjacent_actual_opportunity_outcome')
                peer_before=mem[k][1-a];own_before=mem[k][a];new=False
                if q is None:out=w;ck(r is None,'wait_no_native_transaction');tot['waits']+=1
                else:
                    key=q['owner'],q['request_id'];old=cache[k].get(key);new=old is None
                    if new:out,expect=expected_action(w,a,q);cache[k][key]=r
                    elif old['request']==q:out=w;expect=old;tot['replays']+=1
                    else:out=w;expect=dict(request=q,code='CONFLICT',accepted=False,moved=False,picked=False,dropped=False,picked_id=0,dropped_id=0,fee=0,next=project(w,a));expect['receipt_pin']=rpin(expect)
                    ck(r==expect and z['world_after']==out,'actual_native_atomic_paid_or_reject',[i,arm,z['reason']]);tot['attempts']+=1;tot['paid']+=int(new and r['accepted']);tot['fee']+=r['fee'] if new else 0
                    if r['code']=='STALE':ck(z['own_private_exact_unchanged'] and not z['private_updated'],'stale_full_private_no_learning')
                    if z['private_updated']:
                        ck(new and (r['accepted'] or r['code']=='RESOURCE'),'no_unpaid_or_peer_receipt_learning')
                        hist[k][a].append(row(2 if r['accepted'] else 3,r['next'],r));events[i,arm,a].append((time,r['next'],own_before,z['own_memory']))
                    if arm=='C0' and i<=8 and new and r['accepted'] and (r['picked_id'] or r['dropped_id']):
                        peer_effects[i,a].append((time,r,c,z,copy.deepcopy(peer_before)))
                ck(z['world_after']==out and z['own_view']==project(out,a) and z['peer_view']==project(out,1-a),'actual_legal_own_and_peer_local_projection')
                invariant(out,s);ck(z['peer_memory_pin']==c['peer_memory_pin']==peer_before['pin'],'peer_private_bytes_no_cross_feed')
                expected= schedule_step(sc[k],c,z);ck(expected==z['schedule_after'],'exact_round_robin_wait_and_paid_counter')
                if arm=='C0' and i<=8:
                    if out['bodies'][a]['step']>w['bodies'][a]['step'] and peer_before['job_done'] and peer_before['job_success']:completed_other.add(i)
                    if phase==1 and i not in first_paid_cut and all(b['step']>=2 for b in out['bodies']):first_paid_cut[i]=z['seq']
                    if expected['quiescent']:
                        ck(q is None and not c['own_observation_changed'] and not c['new_demand'] and out==w,'actual_quiescence_no_fake_physics');quiet.add(i)
                sc[k]=expected;st[k]=out;mem[k][a]=z['own_memory'];opps[k].append((time,c,z,new))
            elif t=='natural_contrast':
                a=z['actor'];ck(phase==3 and arm=='C0' and (i,a) not in contrast and z['memory']==mem[k][a] and a==sc[k]['next'],'one_natural_contrast_per_actor')
                contrast[i,a]=(time,z)
            elif t=='freeze_policy':
                a=z['actor'];ck(arm==('C1A' if a==0 else 'C1B') and z['before']==mem[k][a] and z['other_pin']==mem[k][1-a]['pin'] and z['world']==st[k] and z['schedule']==sc[k] and z['after']['jobs'][1]['revise']==False and z['before']['jobs'][1]['revise']==True and z['before']['jobs'][0]==z['after']['jobs'][0],'same_cut_single_actor_policy_only')
                mem[k][a]=z['after']
            elif t=='stage_end':
                ck(z['world']==st[k] and z['schedule']==sc[k] and z['minds']==mem[k],'actual_stage_end');ends[i,arm,phase]=z
            elif t=='save':
                ck(z['world']==st[k] and z['schedule']==sc[k] and z['minds']==mem[k],'settled_actual_save')
                v,parts,hh,off=joint(raw/f"cut-{i}-{z['label']}.bin",s,z['stage']);ck(fnv(v)==z['joint_pin'] and len(v)==z['joint_size'] and fnv(parts[0])==z['world_pin'] and fnv(parts[3])==z['schedule_pin'] and z['shared_logical']<=65536,'exact_joint_bytes_and_caps')
                ck(list(hh[10:])==[*map(int,z['new_demand']),*map(int,z['captured']),int(z['observation_ready']),int(z['observation_changed']),int(z['mid_ok'])],'exact_joint_manager_flags')
                verify_world(parts[0],z['world'],s,cache[k]);schedule_wire(parts[3],s,z['schedule'])
                for a in (0,1):mind_wire(parts[a+1],s,a,z['minds'][a],hist[k][a])
                cuts[i,z['label']]=(z,parts,copy.deepcopy(cache[k]),copy.deepcopy(hist[k]),hh,off)
            elif t=='control_pending':
                ck(z['before']==mem[k][1] and z['view']==project(st[k],1),'actual_old_competing_own_proposal');mem[k][1]=z['after']
            elif t=='control_choice':
                ck(z['before']==mem[k][1],'separate_actual_own_control_decision');mem[k][1]=z['after']
            elif t=='control_summary':ctrl[z['name']]=z
            elif t=='tamper':tamper.append(z)
    ck(not pending and set(birth)==set(specs),'all_original_worlds_and_closed_opportunities')
    counts=collections.Counter();worlds=[];pairs=[]
    for i in range(1,9):
        s=specs[i];b=birth[i];mid=cuts[i,'mid'][0];fi=cuts[i,'first'][0];end=cuts[i,'final'][0];w=fi['world'];g=geometry(s['base'],s['rotation']);first_ok=[];second_ok=[];ordinary=[];hidden=[];pair_actors=[]
        both_paid=all(z['step']>0 for z in w['bodies']);counts['both_actor_paid']+=both_paid
        genuine_mid=mid['mid_ok'] and all(x['step']>=2 for x in mid['world']['bodies']) and i in first_paid_cut and (i,'C0',1) in reopened and reopened[i,'C0',1]['pid']==pids[1]
        ck((i,'C0',1) in reopened and (i,'C0',2) in reopened and reopened[i,'C0',2]['pid']==pids[2],'actual_first_stage_and_second_stage_fresh_process_reopen')
        for a0 in (0,1):ck(sum(z['actor']==a0 and z['job']==1 for z in grants[i,'C0'])==1 and sum(z['actor']==a0 and z['job']==2 for z in grants[i,'C0'])<=1,'no_reissued_old_or_duplicate_new_demand')
        if genuine_mid:ck(not any(z['type']=='settle' and z['id']==i and z['arm']=='C0' and z['seq']>first_paid_cut[i] for z in phases[0]),'immediate_true_midpoint_after_both_two_paid')
        counts['fresh_mid']+=genuine_mid
        for a in (0,1):
            token=s['objects'][a];dest=g[4+a];oldp=g[2+a];peer=1-a;other=s['objects'][peer];otherdest=g[4+peer]
            p0=tuple(oldp[d]-g[peer][d] for d in (0,1));q0=tuple(dest[d]-g[peer][d] for d in (0,1))
            first=fi['minds'][a]['jobs'][0];good=first['kind']=='RELOCATE' and first['result']=='COMPLETE' and cell(w,dest)[2]==token and not w['bodies'][a]['hand'];first_ok.append(good)
            counts['first_success_actors']+=good
            if good:ck(end['minds'][a]['jobs'][0]==first,'completed_first_demand_record_never_reissued_or_reset')
            effects=[x for x in peer_effects[i,a] if x[1]['picked_id']==token];drops=[x for x in peer_effects[i,a] if x[1]['dropped_id']==token and cell(x[3]['world_after'],dest)[2]==token]
            impact=False;hidd=False
            for tm,r,c,u,mb in effects:
                own=mb['beliefs'][a];visible_old=visible_cell(c['peer_view'],p0);unseen=visible_old is None and own['status']=='LAST_SEEN' and tuple(own['last'])==p0 and c['peer_view']==u['peer_view'] and c['peer_memory_pin']==u['peer_memory_pin']
                fresh_events=[x for x in events[i,'C0',peer] if x[0]>tm]
                invref=0;seenq=False;unknown=False
                for ti,o,pre,post in fresh_events:
                    bp=pre['beliefs'][a];ba=post['beliefs'][a];qseen=q0 in seeing(o,token);oldcell=visible_cell(o,p0)
                    if (oldcell is not None and oldcell[0]==0 and not oldcell[2] and ba['invalid_ref']>bp['invalid_ref']) or (qseen and ba['last_ref']>bp['last_ref'] and ba['last']!=bp['last']):impact=True
                    if not seenq and not qseen and oldcell is not None and oldcell[0]==0 and not oldcell[2] and ba['status']=='INVALIDATED' and ba['invalid_ref']==post['ref']:invref=ba['invalid_ref']
                    if invref and not seenq and not qseen and post['ref']>invref and ba['status']=='UNKNOWN':unknown=True
                    seenq|=qseen
                if unseen and invref and unknown and drops:hidd=True
            ordinary.append(impact);hidden.append(hidd);counts['hidden_directions']+=hidd
            f2=end['minds'][a]['jobs'][1];acq=bool(f2['kind']=='FIND' and f2['result']=='COMPLETE' and any(x[1]['dropped_id']==other and cell(x[3]['world_after'],otherdest)[2]==other for x in peer_effects[i,peer]) and any(c['own_memory']['job_kind']=='FIND' and z['receipt'] and z['receipt']['picked_id']==other and new for tm,c,z,new in opps[i,'C0']))
            second_ok.append(acq);counts['second_acquisition']+=acq
            if (i,a) in contrast:
                label='pair-A' if a==0 else 'pair-B';arm='C1A' if a==0 else 'C1B';cut=cuts[i,label][0];alt=cuts[i,arm+'-final'][0];atime=contrast[i,a][0]
                n=next((x for x in opps[i,'C0'] if x[0]>atime),None);c=next(iter(opps[i,arm]),None)
                ck(n and c and n[1]['world_before']==c[1]['world_before']==cut['world'] and n[1]['schedule_before']==c[1]['schedule_before']==cut['schedule'] and n[1]['actor']==c[1]['actor']==a,'actual_same_natural_prechoice_cut')
                diff=bool(n and c and n[1]['request'] and c[1]['request'] and n[1]['request']['action']!=c[1]['request']['action'] and n[2]['receipt'] and c[2]['receipt'] and n[2]['receipt']['accepted'] and c[2]['receipt']['accepted'])
                alt_ok=alt['minds'][a]['jobs'][1]['result']=='COMPLETE';positive=bool(diff and acq)
                counts['natural_pairs']+=1;counts['positive_pairs']+=positive;counts[f'positive_role_{a}']+=positive
                pair_actors.append(a);pairs.append(dict(id=i,actor=a,changed_actual_paid_action=diff,C0_success=acq,C1_success=alt_ok,C0_reserve=end['world']['bodies'][a]['reserve'],C1_reserve=alt['world']['bodies'][a]['reserve'],C0_step=end['world']['bodies'][a]['step'],C1_step=alt['world']['bodies'][a]['step'],positive=positive))
        counts['both_first_relocated']+=all(first_ok);counts['A_to_B_worlds']+=ordinary[0];counts['B_to_A_worlds']+=ordinary[1];counts['bidirectional_worlds']+=all(ordinary)
        worlds.append(dict(id=i,base=s['base'],rotation=s['rotation'],first_actor=s['start'],both_paid=both_paid,first_relocated=first_ok,ordinary_peer_update=ordinary,hidden_reversal=hidden,second_acquisition=second_ok,fresh_mid=genuine_mid,natural_contrast_actors=pair_actors,first_end=fi['world']['paid'],final_paid=end['world']['paid']))
    # Exact two-owner physical state and actual full-private bytes across N04.
    ctrl_result={name:'UNVERIFIED' for name in ('STALE_NO_PRIVATE','SEPARATE_OBSERVE','SAME_TOKEN_COMPETITION','REPLAY_CONFLICT','INDEPENDENT_STOP','SEMANTIC_JOINT')}
    co={c['reason']:(c,u,new) for tm,c,u,new in opps[9,'CONTROL']}
    if 'STALE_COMPETITION' in co:
        c,u,new=co['STALE_COMPETITION'];bef=(raw/'control-stale-private-before.bin').read_bytes();aft=(raw/'control-stale-private-after.bin').read_bytes();ob=(raw/'control-stale-private-observed.bin').read_bytes()
        ck(fnv(bef)==c['own_memory']['pin'] and fnv(aft)==u['own_memory']['pin'] and fnv(ob)==ctrl['SEPARATE_OBSERVE']['own_observed_private_pin'],'real_control_private_byte_pins')
        st0=(u['receipt']['code']=='STALE' and not u['receipt']['accepted'] and not u['receipt']['fee'] and c['world_before']==u['world_after'] and bef==aft and not ctrl['STALE_NO_PRIVATE']['direct_handler_changed']);ctrl_result['STALE_NO_PRIVATE']='PASS' if st0 else 'FAIL'
        ctrl_result['SEPARATE_OBSERVE']='PASS' if ob!=aft and u32(ob,39)==u32(aft,39)+1 and ctrl['SEPARATE_OBSERVE']['status']=='PASS' else 'FAIL'
        w=u['world_after'];t=specs[9]['objects'][0];ctrl_result['SAME_TOKEN_COMPETITION']='PASS' if st0 and w['bodies'][0]['hand']==t and w['bodies'][1]['hand']!=t and not any(c0[2]==t for c0 in w['cells']) else 'FAIL'
        c0,u0,_=co['EXACT_REPLAY'];c1,u1,_=co['ALTERED_ID'];ctrl_result['REPLAY_CONFLICT']='PASS' if c0['world_pin']==u0['world_pin'] and c1['world_pin']==u1['world_pin'] and u1['receipt']['code']=='CONFLICT' and u0['own_private_exact_unchanged'] and u1['own_private_exact_unchanged'] else 'FAIL'
        ca,ua,_=co['CONTROL_A_STOP'];cb,ub,_=next(v for key,v in co.items() if key in ('B_OWN_CHANGED_ACTION','CONTROL_B_TURN'));ctrl_result['INDEPENDENT_STOP']='PASS' if ua['receipt']['accepted'] and ua['world_after']['bodies'][0]['stopped'] and ub['receipt']['accepted'] and ub['receipt']['fee']>0 and cb['world_before']['bodies'][0]==ub['world_after']['bodies'][0] and cb['peer_memory_pin']==ub['peer_memory_pin'] else 'FAIL'
    if tamper:
        names=('JOINT_OWNER','GROUND_AND_HELD','DOUBLE_HOLD','RESOURCE_TOTAL','PRIVATE_TYPED_DEMAND_REF');original=(raw/'control-original-joint.bin').read_bytes();_,parts0,_,offs=joint(raw/'control-original-joint.bin',specs[9],5);ck(original==(raw/'cut-9-control-final.bin').read_bytes(),'semantic_joint_original_unchanged');ok=True
        for j,n in enumerate(names):
            ev=next(z for z in tamper if z['name']==n);v=bytearray(original);p=geometry(2,0)[2]
            if j==0:struct.pack_into('<Q',v,24,specs[9]['owners'][1])
            elif j==1:struct.pack_into('<ii',v,offs[0]+560,*p)
            elif j==2:struct.pack_into('<Q',v,offs[0]+634,specs[9]['objects'][0])
            elif j==3:struct.pack_into('<i',v,offs[0]+556,i32(original,offs[0]+556)+1)
            else:ck(u32(original,offs[2]+88)>0,'actual_nonzero_typed_job_ref');struct.pack_into('<I',v,offs[2]+88,0)
            if j>0:
                k=2 if j==4 else 0;off=offs[k];size=len(parts0[k]);struct.pack_into('<Q',v,off+size-8,fnv(v[off:off+size-8]))
            struct.pack_into('<Q',v,len(v)-8,fnv(v[:-8]));cp=(raw/f'tamper-{n}.bin').read_bytes();ck(cp==v and cp!=original and ev['original_pin']==fnv(original) and ev['copy_pin']==fnv(cp),'exact_valid_rehashed_semantic_joint_copy')
            ok=ok and ev['rejected'] and ev['no_native_attempt']
        ctrl_result['SEMANTIC_JOINT']='PASS' if ok else 'FAIL'
    counts['independent_other_continues_worlds']=len(completed_other);counts['actual_quiescent_worlds']=len(quiet)
    integrity=checks['FAILURES']==0
    gates=dict(A=integrity and counts['both_actor_paid']==8 and counts['both_first_relocated']>=6,B=integrity and counts['A_to_B_worlds']>=4 and counts['B_to_A_worlds']>=4 and counts['bidirectional_worlds']>=2 and counts['hidden_directions']>=4,C=integrity and counts['second_acquisition']>=8 and counts['positive_pairs']>=3 and counts['positive_role_0']>=1 and counts['positive_role_1']>=1,D=integrity and counts['fresh_mid']>=6 and len(completed_other)>=2 and bool(quiet),E=integrity and all(v=='PASS' for v in ctrl_result.values()))
    summary=dict(gates=gates,integrity=integrity,checks=sum(v for k,v in checks.items() if k!='FAILURES'),discrepancies=checks['FAILURES'],errors=errors,counts=dict(counts),worlds=worlds,pairs=pairs,controls=ctrl_result,native=dict(tot),pids=pids,classification='INSUFFICIENT_RECIPROCAL_REVISION_DISCRIMINATION' if counts['positive_pairs']<3 or counts['positive_role_0']<1 or counts['positive_role_1']<1 else 'BOUNDED_ACTUAL_RESULT',limitations=['Eight engineering layouts, not random-world sample','Fixed alternating serial authority; no concurrent physical execution','No shared replenishment, social cognition or autonomous task motivation'])
    print(json.dumps(summary,sort_keys=True,ensure_ascii=False))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage SCORE.py INPUT.tsv RAW_DIR')
    main(Path(sys.argv[1]),Path(sys.argv[2]))

