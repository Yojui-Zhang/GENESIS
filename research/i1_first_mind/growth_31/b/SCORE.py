#!/usr/bin/env python3
"""GNLE29B frozen evaluator: actual journal/projection, world transitions and canonical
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
    if base==1:a,b=(4,4),(6,6);da,db=(2,3),(8,7)
    elif base==2:a,b=(4,5),(6,5);da,db=(2,5),(6,6)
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
    v=f.read_bytes();check_blob(v,'joint_checksum_bound');ck(v[:8]==b'GN29BJT1','joint_magic')
    h=struct.unpack_from('<25Q',v,8);ck(list(h[:8])==[s['id'],s['world'],*s['owners'],*s['objects'],s['start'],stage] and all(h[j]>0 for j in range(8,12)),'joint_identity_and_counters')
    k=208;parts=[]
    for _ in range(5):n=u64(v,k);k+=8;parts.append(v[k:k+n]);k+=n
    ck(k+8==len(v),'single_world_two_minds_schedule_contact');return v,parts,h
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

AK=('opportunities','attempts','paid','waits','fees','observation_changes','demands','resources','signals','received')
def schedule_wire(b,s,v):
    check_blob(b,'schedule_checksum');ck(len(b)==139 and b[:5]==b'G8S1\x01' and list(struct.unpack_from('<3Q',b,5))==[s['world'],*s['owners']],'schedule_exact_identity')
    ck((b[29],b[30],u32(b,31),u32(b,35),bool(b[39]),bool(b[40]),bool(b[41]),u32(b,42),i32(b,46),b[50])==(v['start'],v['next'],v['opportunities'],v['cycles'],v['cycle_active'],v['last_cycle_active'],v['wake_pending'],v['wakes'],v['last_wake_actor'],v['last_wake_reason']),'exact_schedule_wire')
    for j,a in enumerate(v['actors']):ck(struct.unpack_from('<10I',b,51+40*j)==tuple(a[k] for k in AK),'actual_owner_activity_wire')
def sched_init(s):
    return dict(world=s['world'],owners=s['owners'],start=s['start'],next=s['start'],opportunities=0,cycles=0,cycle_active=False,last_cycle_active=False,quiescent=False,wake_pending=False,cap_reached=False,wakes=0,last_wake_actor=-1,last_wake_reason=0,actors=[dict.fromkeys(AK,0),dict.fromkeys(AK,0)])
def awakened(v,a,reason):
    z=copy.deepcopy(v);z['wakes']+=1;z['last_wake_actor']=a;z['last_wake_reason']=reason;z['wake_pending']=True;z['quiescent']=False;return z
def schedule_step(v,c,u,signal=False):
    z=copy.deepcopy(v);a=c['actor'];w=c['world_before'];end=u['world_after'];r=c.get('request');changed=c['own_observation_changed'];demand=c['new_demand']
    ck(a==z['next'] and not z['cap_reached'],'fixed_alternating_real_opportunity')
    if z['quiescent']:
        ck(changed or demand or c['received'],'no_repeated_poll_from_quiescent');z=awakened(z,a,1 if demand else 2 if changed else 3)
    old=w['bodies'][a];new=end['bodies'][a];ds=new['step']-old['step'];df=old['reserve']-new['reserve']
    a0=z['actors'][a];a0['opportunities']+=1;a0['attempts']+=r is not None;a0['waits']+=r is None and not signal;a0['paid']+=ds;a0['fees']+=df;a0['observation_changes']+=changed;a0['demands']+=demand;a0['resources']+=not old['refused'] and new['refused'];a0['signals']+=signal;a0['received']+=c['received']
    activity=r is not None or changed or demand or signal or c['received']
    if z['opportunities']%2:z['last_cycle_active']=z['cycle_active'] or activity;z['cycle_active']=False;z['cycles']+=1
    else:z['cycle_active']=activity
    z['opportunities']+=1;z['next']=1-a;z['wake_pending']=False;z['quiescent']=z['opportunities']>0 and z['opportunities']%2==0 and not z['last_cycle_active'];z['cap_reached']=z['opportunities']==512
    return z
JOB_K=('NONE','RELOCATE','FIND')
JOB_R=('NONE','ACTIVE','COMPLETE','ALREADY_SATISFIED','UNKNOWN','SEARCH_LIMIT','STALE_NO_EFFECT','SAFE_REFUSAL','RESOURCE','NO_RESERVE','STOPPED','REFUSED')
def mind_wire(b,s,actor,meta,expected):
    check_blob(b,'private_checksum_and_bound');ck(b[:5]==b'G8M1\x01' and (u64(b,5),u64(b,13))==(s['owners'][actor],s['world']),'private_identity')
    n=b[21];labels=[u64(b,22),u64(b,30)];act=b[38];count=u32(b,39);ck(n<=2 and len(set(labels[:n]))==n and all(t in s['objects'] for t in labels[:n]) and all(not x for x in labels[n:]),'local_token_dictionary')
    ck(count==len(expected)==meta['ref']==meta['observations'] and act==meta['active_observations']<=32 and len(b)==278+148*count and fnv(b)==meta['pin'] and len(b)==meta['size'] and meta['logical_bytes']<=65536,'exact_private_history_size')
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
    comm_wire(b[196+148*count:-8],meta)
    return decoded
def row(kind,o,r=None):
    return (kind,0,0,0,0,False,0,0,o) if r is None else (kind,r['request']['request_id'],r['request']['action'],CODES.index(r['code']),r['fee'],r['moved'],r['picked_id'],r['dropped_id'],o)

MK=('ASK_LOCATION','REPORT_PLACEMENT','UNKNOWN')
CL=('NONE','AWAITING','UNVERIFIED_CLUE','VERIFIED','REFUTED','UNKNOWN','EXPIRED','NO_ROUTE','LIMIT','NO_CONTACT','OWN_PRIOR_FALLBACK')
def comm_wire(b,meta):
    ck(len(b)==74,'compact_private_communication_wire');c=meta['communication'];flags=('attempted','ask_accepted','response_received','inbound','report_sent','report_ablated','inbound_expired')
    ck(all(b[i] in (0,1) and bool(b[i])==c[k] for i,k in enumerate(flags)),'actual_private_communication_flags')
    ck(struct.unpack_from('<4Q',b,7)==tuple(c[k] for k in ('ask_contact','ask_token','inbound_contact','inbound_token')) and struct.unpack_from('<5I',b,39)==tuple(c[k] for k in ('ask_ref','receive_ref','inbound_ref','report_ref','report_evidence')),'actual_private_communication_refs')
    ck((MK[b[59]],MK[b[60]])==(c['received_kind'],c['sent_kind']) and all([b[61+2*i]-32,b[62+2*i]-32]==c[k] for i,k in enumerate(('received_delta','receive_anchor','sent_delta'))),'actual_private_message_symbols_and_relative_delta')
    q=c['clue'];ck(CL[b[67]]==q['state'] and [b[68]-32,b[69]-32]==q['candidate'] and u32(b,70)==q['ref'],'actual_private_clue_wire')
    ck(meta['search_units']==meta['search_paid']+int(c['ask_accepted'])<=12,'one_ask_consumes_actual_total_search_unit')
def contact_wire(b,s,a):
    check_blob(b,'contact_checksum');ck(len(b)==221 and b[:5]==b'G8C1\x01' and list(struct.unpack_from('<3Q',b,5))==[s['world'],*s['owners']] and b[29]==a['issued'] and b[30]-1==a['active'],'exact_contact_identity_phase')
    for i,r in enumerate(a['records']):
        z=b[31+91*i:122+91*i];m=r['reply']
        want=bytes([r['phase']])+struct.pack('<4QI4i2B2i2B',r['ask_id'],r['token'],r['contact'],r['reply_id'],r['ask_opportunity'],*r['pose'][0],*r['pose'][1],*r['heading'],*r['peer_offset'],r['ask_taken'],r['response_taken'])+struct.pack('<BQQiiB',MK.index(m['kind']),m['contact'],m['token'],m['dx'],m['dy'],m['historical'])
        ck(z==want,'actual_token_lease_and_reply_wire')
def peer_point(o):
    p=[actual_point(o,i) for i,c in enumerate(o['cells']) if c[0]==0 and c[4]==1]
    return p[0] if len(p)==1 else None
def reciprocal(views):
    a,b=views;p,q=peer_point(a),peer_point(b)
    return p is not None and q is not None and tuple(p[j]-a['local'][j] for j in (0,1))==tuple(b['local'][j]-q[j] for j in (0,1))
def authentic_report(sender_hist,meta,packet,current):
    j=meta['jobs'][0];t=packet['token'];pr,dr=j['refs'][4],j['refs'][5]
    if not(0<pr<dr<=len(sender_hist) and j['kind']=='RELOCATE' and j['result']=='COMPLETE' and j['object']==t and dr==j['refs'][3]):return False
    p,d=sender_hist[pr-1],sender_hist[dr-1];q=tuple(j['destination'])
    if not(p[0]==d[0]==2 and p[2]==3 and d[2]==4 and p[6]==t and d[7]==t and p[8]['hand']==t and not d[8]['hand'] and q in seeing(d[8],t)):return False
    if not(packet['kind']=='REPORT_PLACEMENT' and packet['historical'] and (packet['dx'],packet['dy'])==tuple(q[j]-current['local'][j] for j in (0,1))):return False
    for h in sender_hist[dr:]:
        o=h[8];c=visible_cell(o,q)
        if (c is not None and c[0]==0 and c[2]!=t) or any(x!=q for x in seeing(o,t)) or o['hand']==t:return False
    return True
def snapshot_flags(h,z):
    return list(h[12:18])==[*map(int,z['new_demand']),*map(int,z['captured']),*map(int,z['pair_ready'])] and list(h[18:])==[int(z['observation_ready']),int(z['observation_changed']),int(z['received_this_opportunity']),int(z['ask_taken_this_opportunity']),int(z['paused_clue']),z['paused_actor']+1,int(z['mid_ok'])]

# Only actual owner history through this decision supplies terrain or visible target.
def ownmap(history):
    m={}
    for h in history:
        o=h[8]
        for k,c in enumerate(o['cells']):
            if c[0]>=0:m[actual_point(o,k)]=c[3]+2 if c[0]==0 else 1
    return m
def route(o,m,q,old,units,relaxed=False,ignore_peer=False):
    import heapq
    out=dict(candidate=False,fits=False,original_shortest=False,peer_at_target=False,steps=-1,fee=-1,original_shortest_fee=-1,original_steps=-1,original_fee=-1,new_first=None)
    peer=set() if ignore_peer else {actual_point(o,i) for i,c in enumerate(o['cells']) if c[0]==0 and c[4]}
    out['peer_at_target']=q in peer
    if q in peer:return out
    def passable(p):
        return all(-12<=x<=12 for x in p) and p not in peer and (m.get(p,0)>=2 or relaxed and p not in m)
    def fee(p):return (1,3,6)[m.get(p,2)-2]
    start=(*o['local'],o['dir'])
    if not passable(tuple(o['local'])) or not passable(q):return out
    def affordable(n,f):return n<=12-units and n<=128-o['step'] and f<=o['reserve']
    if at(o['local'],o['dir'])==q:
        out.update(candidate=True,steps=1,fee=1,original_shortest=old==3,original_shortest_fee=1 if old==3 else -1,original_steps=1 if old==3 else -1,original_fee=1 if old==3 else -1,fits=affordable(1,1),new_first=3 if affordable(1,1) else None)
        return out
    d={};h=[]
    for hd in range(4):
        p=at(q,(hd+2)%4)
        if passable(p):
            s=(*p,hd);d[s]=(1,1);heapq.heappush(h,(1,1,s))
    while h:
        n,f,s=heapq.heappop(h)
        if d[s]!=(n,f):continue
        x,y,hd=s;p=(x,y);prev=at(p,(hd+2)%4)
        ns=[((x,y,(hd+1)%4),1),((x,y,(hd+3)%4),1)]
        if passable(prev):ns.append(((*prev,hd),fee(p)))
        for v,cost in ns:
            val=(n+1,f+cost)
            if val<d.get(v,(10**6,10**6)):d[v]=val;heapq.heappush(h,(*val,v))
    if start not in d:return out
    n,f=d[start];out.update(candidate=True,steps=n,fee=f)
    x,y,hd=start;ahead=at((x,y),hd)
    edges=[(0,(*ahead,hd),fee(ahead) if passable(ahead) else 0),(1,(x,y,(hd+3)%4),1),(2,(x,y,(hd+1)%4),1)]
    choices=[]
    for ac,v,ef in edges:
        if ac==0 and not passable(ahead) or v not in d:continue
        a,b=d[v];num,cost=a+1,b+ef
        if ac==old:out.update(original_steps=num,original_fee=cost)
        if num!=n:continue
        if ac==old:out.update(original_shortest=True,original_shortest_fee=cost)
        if affordable(num,cost):choices.append((ac,cost))
    if choices:
        ac,cost=next(((ac,ff) for ac,ff in choices if ac==old),choices[0]);out.update(fits=True,new_first=ac,fee=cost)
    return out

def true_job(meta,h,jobnum,token):
    j=meta['jobs'][jobnum-1];r=j['refs'];ac=4 if jobnum==1 else 3
    if j['result']!='COMPLETE' or j['object']!=token:return False
    if not(0<r[5]<=len(h) and r[5]==r[3]):return False
    v=h[r[5]-1]
    if not(v[0]==2 and v[2]==ac and v[7 if jobnum==1 else 6]==token):return False
    if jobnum==2:return v[8]['hand']==token
    if not(0<r[4]<r[5] and h[r[4]-1][0]==2 and h[r[4]-1][2]==3 and h[r[4]-1][6]==token):return False
    return not v[8]['hand'] and tuple(j['destination']) in seeing(v[8],token)

def main(inp,raw):
    S={};ids=set();bal=collections.Counter()
    for i,line in enumerate(inp.read_text().splitlines(),1):
        w,base,r,start,world,a,b,t,u=map(int,line.split())
        ck(w==i and i<=8 and base==(i-1)//4 and r==(i-1)%4 and start in (0,1),'fixed_eight_inputs')
        xx={world,a,b,t,u};ck(len(xx)==5 and not xx&ids and min(xx)>0,'opaque_unique_ids');ids|=xx;bal[base,start]+=1
        S[i]=dict(id=i,base=base,rotation=r,start=start,world=world,owners=[a,b],objects=[t,u])
    ck(len(S)==8 and all(bal[b,a]==2 for b in (0,1) for a in (0,1)),'balanced_original_roster')
    phases=[jsons(raw/f'p{i}.jsonl') for i in (1,2,3)];pids=[]
    for p,rs in enumerate(phases,1):
        pid=rs[0]['pid'];pids.append(pid);count=sum(z['type']=='settle' and z['receipt'] is not None for z in rs)
        ck(all(z['phase']==f'p{p}' and z['pid']==pid and z['seq']==i for i,z in enumerate(rs,1)),'phase_pid_raw_sequence')
        ck(list(map(int,(raw/f'p{p}.done').read_text().split()))==[pid,len(rs),count] and rs[-1]['attempts']==count,'actual_done')
        ck([(z['old_phase'],z['old_pid'],z['exited']) for z in rs if z['type']=='predecessor']==[(f'p{i+1}',pids[i],True) for i in range(p-1)],'actual_exited_prior_phases')
    ck(len(set(pids))==3,'three_distinct_processes')
    W={};SC={};CT={};CP={};M={};H={};ledger={};cuts={};reopens={};birth={};pending={};chosen={};candidates={};stops={}
    choices=collections.defaultdict(list);ops=collections.defaultdict(list);reads=collections.defaultdict(list);messages=collections.defaultdict(list);grants=collections.defaultdict(list)
    totals=collections.Counter();counts=collections.Counter();control={k:[] for k in ('DIRECT_FRONT_PICK','FINAL_TURN_COUNTED','UNVERIFIED_NO_ACTIVATION','UNKNOWN_TERRAIN_EXCLUDED','VISIBLE_PEER_TRAVERSAL_EXCLUDED','BUDGET12_NO_FREE_PICK')}
    def init(k,w,sc,ct,cp,m,h,ld):
        W[k]=copy.deepcopy(w);SC[k]=copy.deepcopy(sc);CT[k]=copy.deepcopy(ct);CP[k]=cp;M[k]=copy.deepcopy(m);H[k]=copy.deepcopy(h);ledger[k]=copy.deepcopy(ld)
    for phase,rs in enumerate(phases,1):
      for z in rs:
        i=z['id'];arm=z['arm'];ty=z['type'];k=(i,arm);tm=(phase,z['seq'])
        if not i:continue
        s=S[i]
        if ty=='birth':
            ck(i not in birth and phase==1 and arm=='FIRST' and z['world']==born_expected(s) and z['schedule']==sched_init(s),'actual_blank_birth');birth[i]=z
            ck(z['views']==[project(z['world'],a) for a in (0,1)],'own_initial_view')
            init(k,z['world'],z['schedule'],z['contact'],None,z['minds'],[[row(0,o)] for o in z['views']],{})
        elif ty=='reopen':
            old,parts,h,ld=cuts[i,z['label']]
            ck(all(z[x]==old[x] for x in ('joint_pin','world_pin','minds','world','schedule','schedule_pin','contact','contact_pin','new_demand','captured','pair_ready','observation_ready','observation_changed','received_this_opportunity','ask_taken_this_opportunity','paused_clue','paused_actor','mid_ok')),'exact_joint_reopen')
            init(k,old['world'],old['schedule'],old['contact'],old['contact_pin'],old['minds'],h,ld);reopens[i,arm,z['stage']]=z
        elif ty=='typed_grant':
            a=z['actor'];ck(z['before']==M[k][a] and z['after']['ref']==z['before']['ref'] and z['after']['job_count']==z['before']['job_count']+int(z['granted']),'typed_goal_no_physics')
            ck((phase==1 and arm=='FIRST' and z['job']==1 and z['object']==s['objects'][a]) or (phase==3 and arm in ('B0','B1','B2','B3') and z['job']==2 and z['object']==s['objects'][1-a] and not z['destination_supplied']),'typed_grant_bound_stage')
            M[k][a]=z['after'];grants[i,arm,a].append(z)
        elif ty=='wake':
            ck(z['before']==SC[k] and z['after']==awakened(SC[k],z['actor'],1),'true_demand_wake');SC[k]=z['after']
        elif ty=='observe':
            a=z['actor'];o=z['observation'];ck(a==SC[k]['next'] and z['schedule']==SC[k] and o==project(W[k],a) and z['memory_before']==M[k][a],'explicit_lawful_own_observe')
            if z['changed']:H[k][a].append(row(1,o))
            else:ck(z['memory_before']==z['memory_after'],'same_packet_no_history')
            M[k][a]=z['memory_after'];reads[i,arm,a].append((tm,o,M[k][a],z['changed']))
        elif ty=='candidate_prechoice':
            a=z['actor'];ck(arm=='B3' and (i,a) not in candidates and z['before']==M[k][a] and z['opportunity']==SC[k]['opportunities'],'one_actual_natural_pair_per_actor')
            candidates[i,a]=z
        elif ty=='choice':
            a=z['actor'];o=z['observation'];m=z['memory_before'];p=z['planning'];ac=z['action'];opp=z['opportunity']
            ck(a==SC[k]['next'] and opp==SC[k]['opportunities'] and o==project(W[k],a) and m==M[k][a] and z['memory_after']['ref']==m['ref'],'own_choice_current_bound_view')
            orient=arm in ('B1','B3','L0A','L0B') and not (arm=='L0A' and a==0 or arm=='L0B' and a==1)
            ck(z['orientation_mode']==orient,'fixed_policy_assignment')
            ck(not z['messaging_mode'] or arm in ('B2','B3','L0A','L0B'),'fixed_communication_assignment')
            token=m['job_object'];seen=seeing(o,token) if token else [];active=m['job_kind']=='FIND' and m['job_active'] and m['job_id']==2
            if p['eligible']:
                ck(active and len(seen)==1 and not o['hand'] and m['search_units']<12 and not o['stopped'] and not o['refused'],'planner_activation_only_actual_visible_active_second_find')
                mm=ownmap(H[k][a]);q=seen[0];want=route(o,mm,q,p['old_first'],m['search_units'])
                ck(all(p[x]==v for x,v in want.items() if x in p),'independent_own_known_complete_route',[i,arm,a,opp,p,want])
                ck(ac==(p['new_first'] if orient and p['fits'] else p['old_first']) and p['used']==(orient and p['fits']) and p['changed']==(p['used'] and p['old_first']!=p['new_first']),'admitted_motor_or_exact_fallback')
                counts['planner_eligible']+=1;counts['actual_policy_changed']+=p['changed']
                # Meaningful exclusion witness: relaxing only unknown or current peer improves static completion.
                rel=route(o,mm,q,p['old_first'],m['search_units'],relaxed=True)
                if rel['candidate'] and (not want['candidate'] or rel['steps']<want['steps']):control['UNKNOWN_TERRAIN_EXCLUDED'].append([i,arm,a,opp,want['steps'],rel['steps']])
                nop=route(o,mm,q,p['old_first'],m['search_units'],ignore_peer=True)
                if not p['peer_at_target'] and nop['candidate'] and (not want['candidate'] or nop['steps']<want['steps']):control['VISIBLE_PEER_TRAVERSAL_EXCLUDED'].append([i,arm,a,opp,want['steps'],nop['steps']])
            else:
                ck(not p['used'] and not p['changed'] and p['old_first']==ac,'outside_visible_no_planner_change')
                if active and m['communication']['clue']['state']=='UNVERIFIED_CLUE' and not seen:
                    control['UNVERIFIED_NO_ACTIVATION'].append([i,arm,a,opp,m['ref']])
                if active and m['search_units']==12 and seen and ac is None and not z['ask'] and z['memory_after']['job_reason']=='SEARCH_LIMIT':
                    control['BUDGET12_NO_FREE_PICK'].append([i,arm,a,opp,m['ref']])
            chosen[i,arm,a,opp]=z;choices[i,arm,a].append((tm,z));M[k][a]=z['memory_after']
        elif ty=='message':
            a=z['actor'];r=z['receipt'];b=z['private_before'];after=z['private_after'];p=r['packet'];op=z['operation'];actual=z['actual_legal_packets']
            ck(arm in ('B2','B3','L0A','L0B') and z['schedule']==SC[k] and z['world']==W[k] and actual==[project(W[k],x) for x in (0,1)] and b==M[k][a] and z['peer_memory_pin']==M[k][1-a]['pin'],'actual_message_own_bound_state')
            if CP[k] is not None:ck(z['contact_before_pin']==CP[k],'contact_chain')
            CP[k]=z['contact_after_pin'];CT[k]=z['contact']
            ck(b['ref']==after['ref'] and b['beliefs']==after['beliefs'] and b['job_success']==after['job_success'],'no_message_observation_or_completion')
            if r['accepted']:ck(z['actor_packets']==actual and reciprocal(actual) and all(not o['stopped'] and not o['refused'] and o['reserve']>0 for o in actual),'same_real_mutual_contact')
            if op=='ASK':
                ck(after['search_units']==b['search_units']+int(r['accepted']),'once_actual_ASK_charge')
                if r['accepted']:ck(b['job_kind']=='FIND' and b['job_active'] and b['job_object']==p['token'],'actual_typed_ASK')
            if op=='RESPOND' and r['accepted']:
                ck(not z['intentional_ablation'] and p==z['own_generated_report']==z['actually_submitted'],'authentic_no_ablation')
                if p['kind']=='REPORT_PLACEMENT':ck(authentic_report(H[k][a],b,p,actual[a]) and after['communication']['report_evidence']==b['jobs'][0]['refs'][5],'actual_own_drop_report')
            if op=='TAKE_RESPONSE' and r['accepted']:
                ck(after['communication']['response_received'] and after['search_units']==b['search_units'],'actual_response_no_added_units')
                if p['kind']=='REPORT_PLACEMENT':
                    c=after['communication']['clue'];anchor=peer_point(actual[a])
                    ck(anchor is not None and c['state']=='UNVERIFIED_CLUE' and c['ref']==0 and tuple(c['candidate'])==(anchor[0]+p['dx'],anchor[1]+p['dy']) and after['communication']['receive_ref']==b['ref'],'own_contact_relative_unverified_only')
            M[k][a]=after;messages[i,arm,a].append((tm,z))
        elif ty in ('opportunity','signal_opportunity'):
            a=z['actor'];opp=z['schedule_before']['opportunities'];ck(k not in pending and a==SC[k]['next'] and z['schedule_before']==SC[k] and z['world_before']==W[k],'real_scheduled_opportunity')
            if ty=='opportunity':
                q=z['request'];c=chosen[i,arm,a,opp]
                ck(z['own_view']==project(W[k],a) and z['peer_view']==project(W[k],1-a) and z['own_memory']==M[k][a] and z['peer_memory_pin']==M[k][1-a]['pin'] and not c['ask'] and c['action']==(q['action'] if q else None) and c['seq']+1==z['seq'],'own_decision_actual_motor_binding')
            else:
                msg0=messages[i,arm,a][-1][1];ck(z['minds']==M[k] and msg0['receipt']['accepted'] and msg0['operation'] in ('ASK','RESPOND'),'accepted_signal_once')
            pending[k]=(tm,z)
        elif ty in ('settle','signal_settle'):
            _,c=pending.pop(k);a=z['actor'];opp=c['schedule_before']['opportunities'];w=W[k];sig=ty=='signal_settle';q=c.get('request');r=z.get('receipt')
            ck(c['seq']+1==z['seq'] and a==c['actor'],'actual_opportunity_settlement')
            if sig:out=w;ck(z['minds']==M[k] and z['world_after']==w,'signal_no_physical_history');totals['signals']+=1
            elif q is None:out=w;ck(r is None,'wait_no_physical');totals['waits']+=1
            else:
                reqkey=q['owner'],q['request_id'];ck(reqkey not in ledger[k] and r['request']==q,'unique_new_native_attempt_same_request')
                out,ex=expected_action(w,a,q);ck(r==ex,'native_transition_cost_and_custody');ledger[k][reqkey]=r
                totals['attempts']+=1;totals['paid']+=int(r['accepted']);totals['fee']+=r['fee'];totals['no_effect']+=int(r['accepted'] and q['action'] in (0,3,4) and not (r['moved'] or r['picked'] or r['dropped']))
                if z['private_updated']:
                    ck(r['accepted'] or r['code']=='RESOURCE','actual_own_receipt_only');H[k][a].append(row(2 if r['accepted'] else 3,r['next'],r));reads[i,arm,a].append((tm,r['next'],z['own_memory'],True))
                if r['code']=='STALE':ck(not z['private_updated'] and z['own_private_exact_unchanged'],'no_stale_learning')
                d=chosen[i,arm,a,opp];p=d['planning'];o=d['observation'];token=d['memory_before']['job_object']
                counts['actual_changed_paid_motors']+=bool(p['changed'] and r['accepted'])
                if p['eligible'] and p['fits'] and q['action']==3 and r['accepted'] and r['picked_id']==token and o['cells'][17][2]==token and not o['cells'][17][4]:
                    ck(p['steps']==1 and p['fee']==1 and r['fee']==1,'direct_front_pick_one_paid');control['DIRECT_FRONT_PICK'].append([i,arm,a,opp])
                if p['eligible'] and p['fits'] and q['action'] in (1,2) and r['accepted'] and any(abs(pt[0]-o['local'][0])+abs(pt[1]-o['local'][1])==1 for pt in seeing(o,token)):
                    ck(p['steps']>=2,'actual_final_turn_and_pick_both_counted');control['FINAL_TURN_COUNTED'].append([i,arm,a,opp,p['steps']])
            ck(z['world_after']==out,'actual_single_world');invariant(out,s)
            if not sig:
                ck(z['own_view']==project(out,a) and z['peer_view']==project(out,1-a) and c['peer_memory_pin']==z['peer_memory_pin']==M[k][1-a]['pin'],'no_remote_receipt_feed')
                M[k][a]=z['own_memory']
            ss=schedule_step(SC[k],c,z,signal=sig);ck(z['schedule_after']==ss,'actual_signal_wait_fee_and_clock');SC[k]=ss;W[k]=out
            ops[i,arm,a].append((tm,c,z))
        elif ty=='stage_end':
            ck(z['world']==W[k] and z['schedule']==SC[k] and z['minds']==M[k] and z['contact']==CT[k],'actual_terminal_state');stops[k]=z
        elif ty=='save':
            v,parts,h=joint(raw/f"cut-{i}-{z['label']}.bin",s,z['stage'])
            ck(z['minds']==M[k] and z['world']==W[k] and z['schedule']==SC[k] and z['contact']==CT[k] and len(v)==z['joint_size'] and fnv(v)==z['joint_pin'] and fnv(parts[0])==z['world_pin'] and fnv(parts[3])==z['schedule_pin'] and fnv(parts[4])==z['contact_pin'] and z['shared_logical']<=65536 and 0<z['planner_workspace_bytes']<=32768 and snapshot_flags(h,z),'same_original_joint_bytes')
            verify_world(parts[0],z['world'],s,ledger[k]);schedule_wire(parts[3],s,z['schedule']);contact_wire(parts[4],s,z['contact'])
            for a in (0,1):mind_wire(parts[a+1],s,a,z['minds'][a],H[k][a])
            cuts[i,z['label']]=(z,parts,copy.deepcopy(H[k]),copy.deepcopy(ledger[k]))
        elif ty=='local_orientation_ablation':
            a=z['actor'];cand=candidates[i,a];ck(arm==('L0A' if a==0 else 'L0B') and z['opportunity']==cand['opportunity'] and z['before']==M[k] and z['world']==W[k] and z['schedule']==SC[k] and z['contact']==CT[k],'actual_local_same_cut_only_selected_actor_disabled')
    ck(not pending and set(birth)==set(S),'all_original_worlds_no_unsettled_native_action')
    ARMS=('B0','B1','B2','B3');armstats={x:collections.Counter() for x in ARMS};worlds=[];pairs=[];all_directions={};first_mid=0;first_done=0
    def outcome(i,arm,a):
        z,_,h,_=cuts[i,arm+'-final'];token=S[i]['objects'][1-a];ok=true_job(z['minds'][a],h[a],2,token)
        ck(ok==(z['minds'][a]['jobs'][1]['result']=='COMPLETE'),'no_false_FIND_completion');return ok
    def verified_report(i,arm,a):
        token=S[i]['objects'][1-a];receives=[(tm,z) for tm,z in messages[i,arm,a] if z['operation']=='TAKE_RESPONSE' and z['receipt']['accepted'] and z['receipt']['packet']['kind']=='REPORT_PLACEMENT']
        ck(len(receives)<=1,'one_actual_report_per_receiver')
        if not receives:return False
        tm,z=receives[0];r=z['private_after']['communication'];ref=r['receive_ref'];q=tuple(r['clue']['candidate'])
        for ti,o,m,changed in reads[i,arm,a]:
            if ti<=tm or not changed or m['ref']<=ref:continue
            c=m['communication']['clue']
            if c['state']=='VERIFIED' and c['ref']==m['ref']:
                v=visible_cell(o,q);ck(v is not None and v[0]==0 and v[2]==token,'later_actual_own_verification');return True
        return False
    for i in range(1,9):
        first,_,fh,_=cuts[i,'first'];mid=cuts[i,'mid'][0];first_mid+=bool(mid['mid_ok'] and all(b['step']>=2 for b in mid['world']['bodies']))
        ck((i,'FIRST',1) in reopens and first['pid']==pids[1] and mid['pid']==pids[0] and (mid['mid_ok'] and all(b['step']>=2 for b in mid['world']['bodies']) or not mid['mid_ok'] and (mid['schedule']['quiescent'] or mid['schedule']['cap_reached'] or mid['world']['paid']>=128)),'actual_common_first_mid_or_preserved_stop')
        first_done+=all(true_job(first['minds'][a],fh[a],1,S[i]['objects'][a]) for a in (0,1))
        per={};details=[]
        for arm in ARMS:
            ck((i,arm,2) in reopens and reopens[i,arm,2]['joint_pin']==first['joint_pin'],'four_same_first_cut_reopens')
            f,_,h,_=cuts[i,arm+'-final']
            per[arm]=[]
            for a in (0,1):
                j0=first['minds'][a]['jobs'][0];j1=f['minds'][a]['jobs'][0]
                ck(len(grants[i,'FIRST',a])==1 and len(grants[i,arm,a])<=1 and all(j1[x]==j0[x] for x in ('kind','object','destination')) and j1['refs'][:3]==j0['refs'][:3] and (j0['result']=='ACTIVE' or j1==j0),'same_first_original_demand_not_reissued')
                ok=outcome(i,arm,a);per[arm].append(ok);ver=verified_report(i,arm,a)
                armstats[arm]['denominator']+=1;armstats[arm]['acquired']+=ok;armstats[arm]['verified']+=ver;armstats[arm]['verified_acquired']+=ok and ver
                b0,b1=first['world']['bodies'][a],f['world']['bodies'][a];z0,z1=first['schedule']['actors'][a],f['schedule']['actors'][a]
                armstats[arm]['paid']+=b1['step']-b0['step'];armstats[arm]['fee']+=b0['reserve']-b1['reserve'];armstats[arm]['waits']+=z1['waits']-z0['waits'];armstats[arm]['signals']+=z1['signals']-z0['signals']
                details.append(dict(arm=arm,actor=a,acquired=ok,verified=ver,paid=b1['step']-b0['step'],fee=b0['reserve']-b1['reserve'],waits=z1['waits']-z0['waits'],signals=z1['signals']-z0['signals'],result=f['minds'][a]['jobs'][1]['result']))
                all_directions[i,arm,a]=(ok,ver)
        for a in (0,1):
            if (i,a) not in candidates:continue
            c=candidates[i,a];alt='L0A' if a==0 else 'L0B';op=c['opportunity'];cut=cuts[i,c['label']][0]
            ck((i,alt,4) in reopens and reopens[i,alt,4]['joint_pin']==cut['joint_pin'],'actual_local_identical_original_cut')
            normal=next((x for x in ops[i,'B3',a] if x[1]['schedule_before']['opportunities']==op),None)
            other=next((x for x in ops[i,alt,a] if x[1]['schedule_before']['opportunities']==op),None)
            same=bool(normal and other and normal[1]['own_view']==other[1]['own_view'] and normal[1]['world_before']==other[1]['world_before'] and normal[1]['schedule_before']==other[1]['schedule_before'] and chosen[i,'B3',a,op]['memory_before']==chosen[i,alt,a,op]['memory_before']==c['before'])
            diff=bool(same and normal[2].get('receipt') and other[2].get('receipt') and normal[2]['receipt']['accepted'] and other[2]['receipt']['accepted'] and normal[1]['request']['action']==c['new_first'] and other[1]['request']['action']==c['old_first'] and c['new_first']!=c['old_first'])
            ck(same and normal is not None and other is not None,'actual_comparator_first_physical_cut')
            new_ok=per['B3'][a];old_ok=outcome(i,alt,a);token=S[i]['objects'][1-a]
            def trace(arm):
                result=[]
                for _,b,z in ops[i,arm,a]:
                    if b['schedule_before']['opportunities']<op or not z.get('receipt') or not z['receipt']['accepted']:continue
                    r=z['receipt'];o=r['next'];result.append((r['request']['action'],r['fee'],tuple(o['local']),o['dir'],o['hand'],r['picked_id'],o['cells'][17][2]==token and not o['cells'][17][4] and not o['hand']))
                    if r['picked_id']==token:break
                return result
            n,t=trace('B3'),trace(alt)
            # Strong actual compression: both really attain the new branch's
            # pre-Pick pose/heading/empty hand with lawful visible front token.
            matched=[]
            if new_ok and len(n)>=2 and n[-1][5]==token and n[-2][6]:
                x=len(n)-1;v=n[-2]
                matched=[(x,y) for y,w in enumerate(t,1) if v[2:5]==w[2:5] and w[6] and y>x]
            # Conditional bound only at the *actual current* old cap-stop
            # opportunity, not a potentially stale private packet after peer moves.
            poised_event=None
            if not old_ok:
                for _,oc,oz in ops[i,alt,a]:
                    oo=oc['schedule_before']['opportunities']
                    if oo<op or oc['type']!='opportunity' or oc['request'] is not None or oz['receipt'] is not None:continue
                    od=chosen[i,alt,a,oo];eo=oc['own_view'];em=od['memory_after']
                    if od['memory_before']['job_active'] and od['memory_before']['search_units']==12 and em['jobs'][1]['result']=='SEARCH_LIMIT' and eo['cells'][17][0]==0 and eo['cells'][17][2]==token and not eo['cells'][17][4] and not eo['hand'] and not eo['stopped'] and not eo['refused'] and eo['reserve']>=1 and eo['step']<128 and oc['world_before']['paid']<128:
                        poised_event=dict(opportunity=oo,own_ref=od['memory_before']['ref'],front_token=token,reserve=eo['reserve'],world_paid=oc['world_before']['paid']);break
            old_poised=poised_event is not None
            conditional=max(0,len(t)+1-len(n)) if old_poised and new_ok else 0
            realized=max(0,len(t)-len(n)) if diff and new_ok and old_ok else 0
            readiness=bool(diff and new_ok and not old_ok and old_poised and len(n)<=len(t) and conditional>=1)
            if realized:classification='REALIZED_OPERATION_SAVING'
            elif readiness:classification='READINESS_BOUND_SAVING'
            elif diff and new_ok and not old_ok:classification='ACQUISITION_GAIN_ONLY'
            elif diff and old_ok and not new_ok:classification='REVERSAL'
            else:classification='NO_PROVEN_SAVING'
            saved=realized if realized else conditional if readiness else 0
            positive=readiness
            counts['local_pairs']+=1;counts['local_paid_differences']+=diff;counts['local_positive']+=positive;counts['local_reversal']+=bool(diff and old_ok and not new_ok)
            counts['local_'+classification]+=1
            pairs.append(dict(id=i,actor=a,opportunity=op,direct_paid_difference=diff,old_first=c['old_first'],new_first=c['new_first'],B3_acquired=new_ok,local_old_acquired=old_ok,B3_paid_to_pick_or_end=len(n),old_paid_to_pick_or_end=len(t),B3_fee=sum(x[1] for x in n),old_fee=sum(x[1] for x in t),classification=classification,realized_actual_operation_savings=realized,matched_physical_savings=matched,old_cap_poised_visible_pick=old_poised,old_actual_cap_wait_event=poised_event,conditional_unexecuted_next_pick_lower_savings=conditional,actual_paid_difference=(len(t)-len(n)),saved_operations=saved,positive=positive))
        first_divergences=[]
        for old,new in (('B0','B1'),('B2','B3')):
            def stream(arm):
                return sorted((c['schedule_before']['opportunities'],a,c,z) for a in (0,1) for _,c,z in ops[i,arm,a])
            aa,bb=stream(old),stream(new);direct=None
            def motor(c):
                return ('signal',c['reason']) if c['type']=='signal_opportunity' else ('motor',c['request']['action'] if c['request'] else None)
            for (oa,a,oc,oz),(ob,b,nc,nz) in zip(aa,bb):
                if (oa,a,motor(oc))==(ob,b,motor(nc)):continue
                if oa==ob and a==b and oc['type']==nc['type']=='opportunity':
                    od=chosen[i,old,a,oa];nd=chosen[i,new,b,ob];pp=nd['planning']
                    same=od['memory_before']==nd['memory_before'] and od['observation']==nd['observation'] and oc['world_before']==nc['world_before'] and oc['schedule_before']==nc['schedule_before']
                    legal=bool(same and pp['eligible'] and pp['fits'] and pp['used'] and pp['changed'] and od['action']==pp['old_first'] and nd['action']==pp['new_first'] and seeing(nd['observation'],nd['memory_before']['job_object']))
                    direct=dict(opportunity=oa,actor=a,old_action=od['action'],new_action=nd['action'],same_cut=same,actual_visible_eligible=legal,old_paid=bool(oz.get('receipt') and oz['receipt']['accepted']),new_paid=bool(nz.get('receipt') and nz['receipt']['accepted']))
                else:direct=dict(opportunity=[oa,ob],actual_visible_eligible=False,old=motor(oc),new=motor(nc))
                ck(direct['actual_visible_eligible'],'formal_first_direct_divergence_only_current_own_VISIBLE')
                break
            if direct is None:ck(len(aa)==len(bb),'identical_predivergence_no_unexplained_extra_opportunities')
            first_divergences.append(dict(old=old,new=new,first=direct))
        worlds.append(dict(id=i,first_actor=S[i]['start'],formal=per,details=details,first_divergences=first_divergences))
    for base in ('B2','B1'):
        gains=losses=positive_worlds=verified_gains=verified_gain_worlds=0
        for i in range(1,9):
            n=[all_directions[i,'B3',a] for a in (0,1)];b=[all_directions[i,base,a] for a in (0,1)]
            gains+=sum(x[0] and not y[0] for x,y in zip(n,b));losses+=sum(y[0] and not x[0] for x,y in zip(n,b));positive_worlds+=sum(x[0] for x in n)>sum(y[0] for y in b)
            vg=sum(x[0] and x[1] and not y[0] for x,y in zip(n,b));verified_gains+=vg;verified_gain_worlds+=bool(vg and sum(x[0] for x in n)>sum(y[0] for y in b))
        counts[f'gain_vs_{base}']=gains;counts[f'loss_vs_{base}']=losses;counts[f'positive_world_vs_{base}']=positive_worlds;counts[f'verified_gain_vs_{base}']=verified_gains;counts[f'verified_gain_world_vs_{base}']=verified_gain_worlds
    counts['first_mid_worlds']=first_mid;counts['first_both_relocated_worlds']=first_done
    good=checks['FAILURES']==0;den=all(v['denominator']==16 for v in armstats.values())
    controls={k:dict(status='PASS' if v else 'UNVERIFIED',count=len(v),witnesses=v[:20]) for k,v in control.items()}
    gates=dict(A=good and len(birth)==8 and den,
               B=good and den and armstats['B3']['acquired']-armstats['B2']['acquired']>=2 and counts['positive_world_vs_B2']>=2 and counts['local_positive']>=2 and counts['loss_vs_B2']<=1,
               C=good and den and armstats['B3']['acquired']-armstats['B1']['acquired']>=2 and counts['positive_world_vs_B1']>=2 and counts['verified_gain_vs_B1']>=2 and counts['verified_gain_world_vs_B1']>=2,
               D=good and den and controls['DIRECT_FRONT_PICK']['status']=='PASS')
    print(json.dumps(dict(gates=gates,integrity=good,checks=sum(v for k,v in checks.items() if k!='FAILURES'),discrepancies=checks['FAILURES'],errors=errors,pids=pids,counts=dict(counts),formal_arms={a:dict(v) for a,v in armstats.items()},worlds=worlds,natural_pairs=pairs,controls=controls,D_control_coverage='PASS' if all(v['status']=='PASS' for v in controls.values()) else 'UNVERIFIED_MISSING_NATURAL_WITNESS',native_totals=dict(totals),limitations=['same fixed eight engineering layouts','orientation route is static only, no guarantee against peer changes','same-cut actual selected actor disabled only; later peer actions may diverge','unknown or absent natural control remains UNVERIFIED']),sort_keys=True))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage SCORE.py INPUT.tsv RAW_DIR')
    main(Path(sys.argv[1]),Path(sys.argv[2]))
