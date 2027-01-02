#!/usr/bin/env python3
"""Shared World Preview v0.1 frozen evaluator: actual journal/projection, world transitions and canonical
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
            m=next(x for x in meta['beliefs'] if x.get('token')==t);ck((m['first_ref'],m['last_ref'],m['invalid_ref'],m['empty_ref'])==(fr,lr,ir,er),'actual_owned_belief_summary')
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


# Normal CLI stdout and stdin are the authority for commands/results. The
# driver index identifies original copies; every command span is re-read.
import hashlib
SHA=lambda b:hashlib.sha256(b).hexdigest()
ST='shared.gmshared';AN='identity.gsid';TMP='.shared-write.tmp'
PH=('BLANK','FIRST','SECOND','FINISHED')
def decode_outer(b,a,s,state=None):
    check_blob(b,'outer_checksum_cap');ck(b[:10]==b'GMSHARED1\x01','outer_magic')
    n=struct.unpack_from('<H',b,10)[0];ident=b[12:12+n]
    ck(ident==a and ident[:7]==b'GMSID1\x01' and list(struct.unpack_from('<5Q',ident,7))==[s['world'],*s['owners'],*s['objects']] and list(ident[47:51])==[s['base'],s['rotation'],s['start'],3] and ident[52:].decode()==f"World{s['id']}" and len(ident)==52+ident[51],'independent_exact_identity_anchor')
    z=12+n;phase,paused=b[z:z+2];ln=u32(b,z+2);j=b[z+6:z+6+ln]
    ck(z+6+ln+8==len(b) and len(b)-len(j)<=512 and phase<4 and paused in (0,1),'bounded_outer_metadata')
    check_blob(j,'inner_checksum_cap');ck(j[:8]==b'GN29BJT1','inner_magic');h=struct.unpack_from('<25Q',j,8)
    ck(list(h[:8])==[s['id'],s['world'],*s['owners'],*s['objects'],s['start'],phase+1] and min(h[8:12])>0 and not any(h[14:18]) and not any(h[22:25]),'exact_inner_no_research_flags')
    parts=[];k=208
    for _ in range(5):
        l=u64(j,k);k+=8;parts.append(j[k:k+l]);k+=l
    ck(k+8==len(j),'one_world_two_minds_schedule_contact')
    if state:
        ck(PH[phase]==state['phase'] and bool(paused)==state['paused'] and h[18]==state['ready'] and h[20]==state['received'] and list(h[8:10])==state['next_ids'] and list(h[10:12])==state['next_message_ids'] and fnv(j)==state['joint_pin'] and len(j)==state['joint_size'] and fnv(b)==state['image_pin'] and len(b)==state['image_size'],'actual_outer_state_and_pending_cursor')
        ck([fnv(parts[x]) for x in (0,3,4)]==[state['world_pin'],state['schedule_pin'],state['contact_pin']] and [fnv(parts[x]) for x in (1,2)]==state['mind_pins'],'exact_all_nested_pins')
    return h,parts,j
def normal_state_equal(a,b):
    if a is None or b is None:return False
    return all(a[x]==b[x] for x in ('name','world_id','owners','objects','base','rotation','start','phase','paused','ready','received','next','opportunities','paid','stock','dissipated','next_ids','next_message_ids','world_pin','schedule_pin','contact_pin','joint_pin','joint_size','image_pin','image_size','mind_pins','world','schedule','contact','minds'))
def true_job(m,h,n,t):
    j=m['jobs'][n-1];r=j['refs'];ac=4 if n==1 else 3
    if j['kind']!=('RELOCATE' if n==1 else 'FIND') or j['object']!=t or j['result']!='COMPLETE':return False
    if not 0<r[5]==r[3]<=len(h):return False
    v=h[r[5]-1]
    if not(v[0]==2 and v[2]==ac and v[7 if n==1 else 6]==t):return False
    if n==2:return v[8]['hand']==t
    if not 0<r[4]<r[5]:return False
    p=h[r[4]-1]
    return p[0]==2 and p[2]==3 and p[6]==t and p[8]['hand']==t and not v[8]['hand'] and tuple(j['destination']) in seeing(v[8],t)
def main(inp,raw):
    global errors
    specs={};ids=set()
    for n,l in enumerate(inp.read_text().splitlines(),1):
        i,b,r,st,w,a,c,t,u=map(int,l.split());ck(i==n and b==n-1 and r in range(4) and st in (0,1),'two_fixed_original_roster')
        xx={w,a,c,t,u};ck(len(xx)==5 and min(xx)>0 and not ids&xx,'ten_opaque_unique_birth_ids');ids|=xx
        specs[i]=dict(id=i,base=b,rotation=r,start=st,world=w,owners=[a,c],objects=[t,u])
    ck(len(specs)==2 and specs[2]['rotation']==(specs[1]['rotation']+2)%4 and specs[2]['start']==1-specs[1]['start'],'balanced_two_worlds')
    byid={s['world']:s for s in specs.values()};log=jsons(raw/'driver.jsonl')
    launches={z['session']:z for z in log if z['type']=='launch'};exits={z['session']:z for z in log if z['type']=='exit'}
    ck(len(launches)==len(exits) and len({z['pid'] for z in launches.values()})==len(launches) and all(exits[i]['pid']==z['pid'] and exits[i]['rc']==0 and exits[i]['proc_absent'] for i,z in launches.items()),'real_distinct_closed_processes')
    cmds={};groups={};raw_results={};raw_state_after={};last_cmd_index={}
    for i,l in launches.items():
        p=raw/f'p{i:03d}';lines=p.with_suffix('.stdout').read_bytes().splitlines();ins=p.with_suffix('.stdin').read_text().splitlines()
        out=[];records=[];ready=[];line_start=1
        for k,x in enumerate(lines,1):
            if not x.startswith(b'@'):continue
            z=json.loads(x[1:])
            if z['type']=='ready':ready.append(z);line_start=k+1;continue
            records.append(z)
            if z['type']=='result':out.append((records,k));records=[]
        ck(len(ready)==1 and ready[0]['pid']==l['pid'] and not records and len(out)==len(ins),'actual_normal_cli_command_result_closure')
        cmds[i]=ins;groups[i]=out
    W={};SC={};M={};H={};ledger={};births={};last={};events=collections.defaultdict(list);choices={};reports={};asks={};received={};verified={};grants=collections.Counter();tot=collections.Counter();snapshots={};session_state={};session_world={}
    cold=[];ordinary=0;unverified_cold=set();resumes=[];readonly=[];negative=[];control_open=[];write_fail=None;idle=[];helper=[]
    def state_check(st,s):
        w=s['world'];i=s['id'];ck(st['world_id']==w and st['owners']==s['owners'] and st['objects']==s['objects'] and st['base']==s['base'] and st['rotation']==s['rotation'] and st['start']==s['start'],'state_same_five_ids')
        ck(st['world']==W[i] and st['schedule']==SC[i] and st['paid']==W[i]['paid'] and st['stock']==64 and st['dissipated']==W[i]['dissipated'] and st['opportunities']==SC[i]['opportunities'] and st['next']==SC[i]['next'],'actual_state_world_schedule')
        ck(st['minds']==M[i] and st['mind_pins']==[x['pin'] for x in M[i]] and st['joint_size']<=65536 and st['image_size']<=65536,'actual_private_state_no_hidden_feed')
        invariant(st['world'],s)
    def native_event(z,s,session,cmdn):
        i=s['id'];a=z['actor'];opp=z['opportunity'];ty=z['kind'];w=W[i];ss=SC[i];m=M[i][a];after=z['own_memory'];o=z['own_view'];r=z.get('receipt');q=z.get('request');ct=z.get('contact');mrec=z.get('message')
        ck(a in (0,1) and z['scope']=='OBSERVER_AUDIT' and o==after['view'] and after['ref']==after['observations'] and after['active_observations']<=32 and after['logical_bytes']<=65536 and after['search_units']<=12 and after['job_count']<=2,'actual_owner_event_scope_private_caps')
        ck(opp==ss['opportunities'] and (a==ss['next'] or ty in ('GRANT_FIRST','GRANT_SECOND')),'actual_fixed_fair_opportunity')
        out=w
        if ty=='OBSERVE':
            ck(z['observation']==project(w,a) and o==z['observation'],'owner_current_actual_observation')
            if z['changed']:H[i][a].append(row(1,o))
            else:ck(after['pin']==m['pin'],'unchanged_own_observation_no_history')
        elif ty=='DECISION':
            ck(z['decision'] is not None and z['observation']==o==project(w,a) and after['ref']==m['ref'],'own_decision_current_view')
            d=z['decision'];p=d['planning'];ck(not p['used'] or (p['eligible'] and after['job_kind']=='FIND' and seeing(o,after['job_object'])),'orientation_no_unknown_or_first_work_activation')
            choices[i,a,opp]=z
        elif ty in ('GRANT_FIRST','GRANT_SECOND'):
            if z['accepted']:
                n=1 if ty=='GRANT_FIRST' else 2;grants[i,a,n]+=1;ck(grants[i,a,n]==1 and after['job_count']==n and after['jobs'][n-1]['object']==s['objects'][a if n==1 else 1-a] and after['ref']==m['ref'],'one_typed_job_each_no_physical')
                j=after['jobs'][n-1]
                if n==1:
                    geom=geometry(s['base'],s['rotation']);dest=[geom[4+a][k]-geom[a][k] for k in (0,1)];cell0=visible_cell(o,dest)
                    ck(j['destination']==dest and cell0 is not None and cell0[0]==0 and not cell0[1] and not cell0[2] and not cell0[4] and bool(seeing(o,j['object'])),'exact_fixed_first_own_observed_empty_destination')
        elif ty=='SETTLE':
            d=choices[i,a,opp]['decision'];ck(not d['ask'] and d['action']==(q['action'] if q else None),'actual_receipt_from_own_selected_motor')
            if q:
                key=q['owner'],q['request_id'];ck(key not in ledger[i] and q['owner']==s['owners'][a] and q['world']==s['world'],'unique_owner_native_request')
                out,expected=expected_action(w,a,q);ck(r==expected,'native_reality_fee_custody_receipt');ledger[i][key]=r;tot['attempts']+=1;tot['paid']+=int(r['accepted']);tot['fee']+=r['fee']
                if z['changed']:
                    ck(r['accepted'] or r['code']=='RESOURCE','actual_receipt_only_history');H[i][a].append(row(2 if r['accepted'] else 3,r['next'],r))
                elif r['code']=='STALE':ck(after['pin']==m['pin'],'stale_no_private_mutation')
            else:ck(r is None and not z['changed'],'actual_wait_no_motor');tot['waits']+=1
            ck(z['observation']==project(out,a),'actual_post_motor_own_projection')
        elif ty=='SIGNAL':
            ck(r is None and q is None and after['ref']==m['ref'] and after['pin']==m['pin'],'actual_signal_no_physics_or_history');tot['signals']+=1
        elif ty in ('ASK','TAKE_ASK','RESPOND','TAKE_RESPONSE','DECLINE'):
            ck(mrec is not None and after['ref']==m['ref'] and after['view']==m['view'] and after['job_success']==m['job_success'],'message_no_fake_observation_or_completion')
            p=mrec['packet'];key=(i,p['contact'])
            if mrec['accepted']:
                pair=[M[i][0]['view'],M[i][1]['view']];pair[a]=o
                ck(pair==[project(w,x) for x in (0,1)] and reciprocal(pair) and all(not t['stopped'] and not t['refused'] and t['reserve']>0 for t in pair),'real_same_W_current_reciprocal_contact')
            if ty=='ASK' and mrec['accepted']:
                ck(key not in asks and p['kind']=='ASK_LOCATION' and p['token']==after['job_object'] and after['search_units']==m['search_units']+1,'one_paid_search_unit_actual_ASK')
                asks[key]=(a,z,session,cmdn)
            elif ty=='ASK':ck(after['search_units']==m['search_units'],'denied_ASK_no_search_charge')
            if ty=='RESPOND' and mrec['accepted'] and p['kind']=='REPORT_PLACEMENT':
                ck(key in asks and asks[key][0]==1-a and key not in reports and authentic_report(H[i][a],m,p,o) and after['communication']['report_evidence']==m['jobs'][0]['refs'][5],'true_sender_owned_historical_drop_evidence')
                reports[key]=(a,z,session,cmdn)
            if ty=='TAKE_RESPONSE' and mrec['accepted'] and p['kind']=='REPORT_PLACEMENT':
                c=after['communication'];anchor=peer_point(o);candidate=(anchor[0]+p['dx'],anchor[1]+p['dy']) if anchor else None
                ck(key in asks and key in reports and asks[key][0]==a and key not in received and c['receive_ref']==after['ref'] and c['clue']['state']=='UNVERIFIED_CLUE' and c['clue']['ref']==0 and tuple(c['clue']['candidate'])==candidate and after['search_units']==m['search_units'],'authentic_receipt_unverified_not_success')
                received[key]=(a,z,session,cmdn)
        elif ty=='UNVERIFIED_PAUSE':
            ck(after['communication']['clue']['state']=='UNVERIFIED_CLUE' and after['communication']['response_received'] and after['pin']==m['pin'],'actual_pause_after_received_before_choice')
        else:ck(False,'unexpected_native_event',ty)
        ck(z['world']==out,'single_physical_authority_actual_event')
        invariant(out,s)
        sch=z['schedule']
        if ty in ('SETTLE','SIGNAL'):
            ck(sch['opportunities']==opp+1 and sch['next']==1-a,'one_real_settled_opportunity')
            x,y=ss['actors'][a],sch['actors'][a]
            ck(y['opportunities']==x['opportunities']+1 and y['paid']==x['paid']+int(bool(r and r['accepted'])) and y['fees']==x['fees']+(r['fee'] if r else 0) and y['signals']==x['signals']+int(ty=='SIGNAL'),'actual_schedule_motor_signal_delta')
        else:ck(sch['opportunities']==opp and sch['next']==ss['next'],'no_hidden_opportunity')
        ck(after['ref']==len(H[i][a]) and o==H[i][a][-1][8],'own_history_exact_actual_row_prefix')
        c=after['communication'];cl=c['clue'];key=(i,c['ask_contact'])
        if ty in ('OBSERVE','SETTLE') and z['changed'] and key in received and cl['state']=='VERIFIED' and cl['ref']==after['ref']:
            qcell=visible_cell(o,cl['candidate'])
            ck(after['ref']>c['receive_ref'] and qcell is not None and qcell[0]==0 and qcell[2]==c['ask_token'],'later_own_sight_verifies_same_target')
            if key not in verified:
                recv_event=received[key][1];after_receive=False;actual_choice=False
                for _,_,prior in events[i]:
                    if prior is recv_event:after_receive=True
                    elif after_receive and prior['actor']==a and prior['kind']=='DECISION':actual_choice=True
                ck(actual_choice,'actual_own_decision_between_report_and_confirmation')
                if actual_choice:verified[key]=(a,z,session,cmdn)
        W[i]=out;SC[i]=sch;M[i][a]=after;events[i].append((session,cmdn,z))
    for z in log:
        ty=z['type'];si=z.get('session')
        if ty=='command':
            idx=z['index'];s0=launches[si];c=cmds[si][idx-1];records,end=groups[si][idx-1]
            ck(c==z['cmd'] and end==z['end_line'] and records[-1]==z['result'],'driver_index_matches_actual_stdin_stdout')
            last_cmd_index[si]=idx;raw_results[si,idx]=records[-1];raw_state_after[si,idx]=next((r for r in reversed(records) if r['type']=='state'),None)
            if not s0['slot'].startswith('slots/'):
                ck(not any(r['type']=='event' for r in records),'negative_copy_no_live_motor_or_demand')
                continue
            if c.startswith('new '):
                st=raw_state_after[si,idx];s=byid[st['world_id']];i=s['id']
                ck(records[-1]['ok'] and i not in births and st['world']==born_expected(s) and st['schedule']==sched_init(s) and st['phase']=='BLANK' and all(m['job_count']==0 and m['ref']==1 and m['reserve']==64 and not m['hand'] for m in st['minds']),'true_blank_native_birth')
                W[i]=st['world'];SC[i]=st['schedule'];M[i]=copy.deepcopy(st['minds']);H[i]=[[row(0,m['view'])] for m in M[i]];ledger[i]={};births[i]=st;session_world[si]=i
                ck([m['view'] for m in M[i]]==[project(W[i],a) for a in (0,1)],'actual_both_birth_own_packets')
            else:
                i=int(s0['slot'][-1]);s=specs[i];session_world[si]=i
            if c.split()[0] in ('status','world','view','memory','messages','why','save','open','pause','exit','run') and c.split()[0]!='run':
                ck(not any(r['type']=='event' for r in records),'readonly_or_admin_no_native_event')
            for r in records:
                if r['type']=='event':native_event(r,s,si,idx)
                elif r['type']=='state':
                    state_check(r,s);session_state[si]=r;last[i]=r
        elif ty=='snapshot':
            p=raw/'snapshots'/z['label'];b=(p/ST).read_bytes();a=(p/AN).read_bytes();st=z['state'];i=byid[st['world_id']]['id'];s=specs[i]
            ck(SHA(b)==z['state_sha'] and SHA(a)==z['anchor_sha'] and len(b)==z['size'] and normal_state_equal(st,session_state[si]),'actual_saved_file_and_latest_state')
            h,parts,j=decode_outer(b,a,s,st);verify_world(parts[0],st['world'],s,ledger[i]);schedule_wire(parts[3],s,st['schedule']);contact_wire(parts[4],s,st['contact'])
            for ac in (0,1):mind_wire(parts[ac+1],s,ac,st['minds'][ac],H[i][ac])
            snapshots[z['label']]=dict(state=st,header=h,parts=parts,bytes=b,anchor=a,session=si,hist=copy.deepcopy(H[i]))
        elif ty=='cold_open':
            ck(z['result']==raw_results[si,1] and normal_state_equal(z['state_after'],session_state[si]),'actual_cold_open_result_bound');cold.append(z)
        elif ty=='resume_one':resumes.append(dict(before=z))
        elif ty=='resume_one_done':
            ck(bool(resumes) and 'after' not in resumes[-1],'one_resume_start_end');resumes[-1]['after']=z
        elif ty=='readonly':readonly.append(z)
        elif ty=='idle':idle.append(z)
        elif ty=='negative_command':
            k=last_cmd_index[si];ck(cmds[si][k-2]==z['cmd'] and raw_results[si,k-1]==z['result'] and normal_state_equal(z['before'],raw_state_after[si,k-2]) and normal_state_equal(z['after'],raw_state_after[si,k]),'actual_negative_command_brackets');negative.append(z)
        elif ty=='negative_open':
            ck(cmds[si][0]=='open World1' and raw_results[si,1]==z['result'],'actual_negative_open_result_bound');control_open.append(z)
        elif ty=='actual_write_failure':
            ck(cmds[si][2]=='save' and raw_results[si,3]==z['result'] and raw_results[si,1]['ok'],'actual_failed_save_on_valid_open');write_fail=z
    ck(set(births)=={1,2},'all_two_original_worlds')
    results=[];complete=0;fail=0;first_count=0;auth_worlds=set();auth_roles=set()
    for i in (1,2):
        s=specs[i];f=snapshots[f'World{i}-final'];st=f['state']
        for a in (0,1):
            m=st['minds'][a];h=f['hist'][a];p=true_job(m,h,1,s['objects'][a]);ok=true_job(m,h,2,s['objects'][1-a]);first_count+=p
            ck(p==(m['jobs'][0]['result']=='COMPLETE') and ok==(m['jobs'][1]['result']=='COMPLETE'),'no_false_completion_on_nominal_status')
            ck(grants[i,a,1]==1 and grants[i,a,2]<=1,'no_regrant')
            recv=[k for k,v in received.items() if k[0]==i and v[0]==a];ver=any(k in verified for k in recv)
            if recv:auth_worlds.add(i);auth_roles.add(a)
            causal=bool(ok and ver and any(m['jobs'][1]['refs'][5]>verified[k][1]['own_memory']['ref'] for k in recv if k in verified))
            complete+=causal
            j=m['jobs'][1];reason=j['result'];cl=m['communication']['clue']['state'];honest=not ok and bool(j['kind']=='FIND' and (reason in ('UNKNOWN','SEARCH_LIMIT','RESOURCE','NO_RESERVE','STOPPED','REFUSED','SAFE_REFUSAL','STALE_NO_EFFECT') or cl in ('NO_ROUTE','UNKNOWN','LIMIT','REFUTED','NO_CONTACT','EXPIRED') or m['job_waiting'] and st['quiescent']));fail+=honest
            results.append(dict(world=i,actor=a,first_completed=p,second_acquired=ok,authentic_received=bool(recv),own_verified=ver,verified_then_acquired=causal,honest_incomplete=honest,result=reason,clue=cl,search_units=m['search_units'],paid=st['world']['bodies'][a]['step']))
    for z in cold:
        snap=snapshots[z['label']];st=snap['state'];after=z['state_after'];i=byid[st['world_id']]['id'];old=snap['session'];new=z['session']
        exact=normal_state_equal(st,after) and z['result']['ok'] and z['old_pid']==launches[old]['pid'] and z['new_pid']==launches[new]['pid'] and z['old_pid']!=z['new_pid'] and exits[old]['time_ns']<launches[new]['time_ns'] and st['paused'] and after['paused'] and z['original_sha']==SHA(snap['bytes'])
        ck(exact,'real_cold_reopen_exact_paused_state')
        if z['label'].endswith('ordinary-mid'):
            ordinary+=bool(exact and st['phase']=='FIRST' and st['paid']>0 and any(m['job_active'] for m in st['minds']) and not st['ready'])
        elif z['label'].endswith('unverified'):
            a=st['next'];m=st['minds'][a];c=m['communication'];key=(i,c['ask_contact'])
            req=received.get(key);ok=bool(exact and st['ready'] and st['received'] and c['clue']['state']=='UNVERIFIED_CLUE' and c['receive_ref']==m['ref'] and snap['header'][18]==snap['header'][20]==1 and req and req[2]==old and st['contact']['records'][a]['phase']==4)
            if ok:unverified_cold.add(i)
            ck(ok,'natural_unverified_real_fresh_cut')
    resume_worlds=set()
    for z in resumes:
        a0=z['before'];a1=z['after'];st=a0['state'];end=a1['state'];i=a0['world'];ac=st['next'];si=a0['session'];opp=st['opportunities']
        matching=[(c,e) for p,c,e in events[i] if p==si and e['opportunity']==opp]
        decisions=[e for c,e in matching if e['kind']=='DECISION'];settles=[e for c,e in matching if e['kind'] in ('SETTLE','SIGNAL')]
        bad=[e for c,e in matching if e['kind'] in ('OBSERVE','ASK','TAKE_ASK','RESPOND','TAKE_RESPONSE','GRANT_FIRST','GRANT_SECOND')]
        good=bool(st['ready'] and st['received'] and len(decisions)==1 and len(settles)==1 and not bad and decisions[0]['actor']==ac and settles[0]['actor']==ac and end['opportunities']==opp+1 and end['minds'][ac]['communication']['ask_contact']==st['minds'][ac]['communication']['ask_contact'])
        ck(good,'resume_exactly_one_prechoice_no_resend_or_regrant')
        if good:resume_worlds.add(i)
    ro_good=0
    for z in readonly:
        a=snapshots[z['label']+'-before'];b=snapshots[z['label']+'-after'];good=a['bytes']==b['bytes'] and a['anchor']==b['anchor'] and normal_state_equal(z['before'],z['after'])
        ck(good,'all_readonly_exact_bytes');ro_good+=good
    idle_good=0
    for z in idle:
        b,a=z['before'],z['after'];good=z['paused'] and z['pid']==launches[z['session']]['pid'] and b['starttime']==a['starttime'] and z['monotonic_after_ns']-z['monotonic_before_ns']>=3_000_000_000 and a['user']==b['user']
        ck(good,'actual_live_idle_zero_user_ticks');idle_good+=good
    neg_good=0;terminal_good=0
    for z in negative:
        r=z['result'];good=normal_state_equal(z['before'],z['after']) and (not r['ok'] or z['cmd']=='run 1')
        ck(good,'duplicate_grant_invalid_run_terminal_no_mutation');neg_good+=good
        terminal_good+=good and z['label'].endswith('terminal') and z['cmd']=='run 1'
    copies={z['tag']:z for z in log if z['type']=='copy'}
    exact_negative=set()
    for z in control_open:
        tag=z['tag'];p=raw/'copies'/tag;b=(p/ST).read_bytes();a=(p/AN).read_bytes();c=copies[tag];source=raw/c['source'];orig=(source/ST).read_bytes()
        good=not z['result']['ok'] and SHA(b)==c['state_sha'] and SHA(a)==c['anchor_sha'] and a==(source/AN).read_bytes() and z['state_unchanged'] and z['anchor_unchanged']
        if tag=='truncate':good=good and b==orig[:-1]
        elif tag=='checksum':good=good and b[:-1]==orig[:-1] and b[-1]!=orig[-1] and u64(b,len(b)-8)!=fnv(b[:-8])
        elif tag=='wrong-id':good=good and b[19:27]!=orig[19:27] and b[:19]==orig[:19] and b[27:-8]==orig[27:-8] and u64(b,len(b)-8)==fnv(b[:-8])
        elif tag in ('counter','message-phase'):
            n=struct.unpack_from('<H',b,10)[0];k=18+n;j=b[k:-8];oj=orig[k:-8]
            good=good and b[:k]==orig[:k] and u64(b,len(b)-8)==fnv(b[:-8]) and u64(j,len(j)-8)==fnv(j[:-8])
            if tag=='counter':good=good and u64(j,72)==u64(oj,72)+1 and j[:72]==oj[:72] and j[80:-8]==oj[80:-8]
            else:
                def contact_part(x):
                    q=208
                    for ii in range(5):
                        nn=u64(x,q);q+=8
                        if ii==4:return q,nn,x[q:q+nn]
                        q+=nn
                q,nn,v=contact_part(j);_,_,o=contact_part(oj);d=next((r for r in (31,122) if o[r]==4 and v[r]==5),None)
                good=good and d is not None and v[d+64]==0 and o[d+64]==1 and u64(v,nn-8)==fnv(v[:-8]) and j[:q]==oj[:q] and j[q+nn:-8]==oj[q+nn:-8]
                if d is not None:
                    allowed={d,d+64,*range(nn-8,nn)};good=good and all(x==y or k0 in allowed for k0,(x,y) in enumerate(zip(v,o)))
        transcript=(raw/f"p{z['session']:03d}.stdout").read_bytes()
        if tag=='counter':good=good and b'CROSS_COMPONENT_COUNTER' in transcript
        if tag=='message-phase':good=good and b'RESPONSE_CROSS_BIND' in transcript
        ck(good,'actual_rejected_negative_copy_'+tag)
        if good:exact_negative.add(tag)
    wp=raw/'copies'/'write-failure';wc=copies.get('write-failure',{});wf_good=bool(write_fail and not write_fail['result']['ok'] and write_fail['state_unchanged'] and write_fail['anchor_unchanged'] and write_fail['temp_unchanged'] and SHA((wp/ST).read_bytes())==wc.get('state_sha') and SHA((wp/AN).read_bytes())==wc.get('anchor_sha') and (wp/TMP).read_bytes()==b'PREEXISTING_PRIVATE_TEMP_NO_CLOBBER\n')
    wf_good=wf_good and b'TEMP_BUSY_OR_WRITE_FAILED' in (raw/f"p{write_fail['session']:03d}.stdout").read_bytes()
    ck(wf_good,'actual_safe_write_failure_old_bytes_retained')
    hp=[json.loads(l[1:]) for l in (raw/'helper.stdout').read_bytes().splitlines() if l.startswith(b'@')];helper={z['name']:z for z in hp};helper_ok=len(hp)==2 and set(helper)=={'U','P'} and all(x['pass'] and x['synthetic_math_only'] and x['native_worlds']==x['paid_actions']==0 and x['restricted_steps']==x['independent_steps']==7 and x['restricted_first']==x['independent_first']==2 and x['comparison_steps']==x['comparison_independent_steps']==2 and x['comparison_first']==x['comparison_independent_first']==0 and not x['peer_at_target'] for x in hp) and helper['U']['unknown_shortcut'] and helper['P']['visible_peer_traversal']
    ck(helper_ok and any(z['type']=='helper_exit' and z['rc']==0 for z in log),'two_pure_control_results_no_native_world')
    integ=checks['FAILURES']==0
    gates=dict(A=integ and first_count==4 and len(births)==2,
               B=integ and auth_worlds=={1,2} and auth_roles=={0,1} and complete>=1 and fail>=1,
               C=integ and ordinary>=1 and unverified_cold==resume_worlds=={1,2},
               D=integ and ro_good==len(readonly) and ro_good>=3 and idle_good>=1 and neg_good==len(negative) and terminal_good==2 and exact_negative=={'truncate','checksum','wrong-id','counter','message-phase'} and wf_good and helper_ok,
               E='PENDING_THREE_INDEPENDENT_RAW_AUDITS')
    report=dict(gates=gates,internal_pass=all(gates[x] for x in 'ABCD'),integrity=integ,checks=sum(v for k,v in checks.items() if k!='FAILURES'),discrepancies=checks['FAILURES'],errors=errors,actual_first=first_count,authentic_worlds=sorted(auth_worlds),authentic_receiver_roles=sorted(auth_roles),authentic_reports=len(reports),actual_received=len(received),actual_verified=len(verified),whole_verified_acquisition=complete,honest_failures=fail,owners=results,ordinary_mid_fresh=ordinary,unverified_fresh_worlds=sorted(unverified_cold),exact_resume_worlds=sorted(resume_worlds),readonly_pass=ro_good,idle=idle,negative_open_pass=sorted(exact_negative),safe_write_failure=wf_good,helper_controls=helper,native_totals=dict(tot),pids=[v['pid'] for v in launches.values()],natural_GNLE29_controls='UNVERIFIED_NO_NEW_NATIVE_DISCRIMINATORY_CLAIM')
    print(json.dumps(report,sort_keys=True,ensure_ascii=False))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage score.py INPUT.tsv NATIVE_RAW_DIRECTORY')
    main(Path(sys.argv[1]),Path(sys.argv[2]))
