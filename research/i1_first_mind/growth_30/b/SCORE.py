#!/usr/bin/env python3
"""GNLE28B frozen evaluator: actual journal/projection, world transitions and canonical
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
    v=f.read_bytes();check_blob(v,'joint_checksum_bound');ck(v[:8]==b'GN28BJT1','joint_magic')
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
def main(inp,raw):
    specs={};ids=set();bal=collections.Counter()
    for i,l in enumerate(inp.read_text().splitlines(),1):
        w0,base,r,start,w,a,b,t,u=map(int,l.split());ck(w0==i and base==((i-1)//4 if i<9 else 2 if i<11 else 3) and r==((i-1)%4 if i<9 else 0) and start in (0,1) and (i<9 or start==0),'fixed_new_input')
        x={w,a,b,t,u};ck(len(x)==5 and not x&ids and min(x)>0,'unique_opaque_identities');ids|=x;bal[base,start]+=1;specs[i]=dict(id=i,base=base,rotation=r,start=start,world=w,owners=[a,b],objects=[t,u])
    ck(len(specs)==11 and all(bal[b,a]==2 for b in range(2) for a in (0,1)),'eight_formal_three_controls_balanced')
    phases=[jsons(raw/f'p{i}.jsonl') for i in (1,2,3,4)];pids=[]
    for n,rs in enumerate(phases,1):
        pid=rs[0]['pid'];pids.append(pid);ck(all(z['phase']==f'p{n}' and z['pid']==pid and z['seq']==i for i,z in enumerate(rs,1)),'one_actual_phase_pid')
        count=sum(z['type']=='settle' and z['receipt'] is not None for z in rs);ck(list(map(int,(raw/f'p{n}.done').read_text().split()))==[pid,len(rs),count] and rs[-1]['attempts']==count,'actual_process_done')
        ck([(z['old_phase'],z['old_pid'],z['exited']) for z in rs if z['type']=='predecessor']==[(f'p{i+1}',pids[i],True) for i in range(n-1)],'actual_predecessor_exits')
    ck(len(set(pids))==4,'four_genuinely_distinct_processes')
    st={};sc={};ch={};cp={};mem={};hist={};cache={};cuts={};birth={};pending={};choices=collections.defaultdict(list);ops=collections.defaultdict(list);messages=collections.defaultdict(list);receives=collections.defaultdict(list);reports=collections.defaultdict(list);grants=collections.defaultdict(list);states=collections.defaultdict(list);ctrl={};reopens={};tot=collections.Counter()
    def init(k,w,ss,cc,pin0,mm,hh,cached):
        st[k]=copy.deepcopy(w);sc[k]=copy.deepcopy(ss);ch[k]=copy.deepcopy(cc);cp[k]=pin0;mem[k]=copy.deepcopy(mm);hist[k]=copy.deepcopy(hh);cache[k]=copy.deepcopy(cached)
    for ph,rs in enumerate(phases,1):
        for z in rs:
            i=z['id'];ty=z['type'];arm=z['arm'];k=(i,arm);tm=ph*1000000+z['seq']
            if not i:continue
            s=specs[i]
            if ty=='birth':
                w=z['world'];ck(i not in birth and w==born_expected(s) and z['schedule']==sched_init(s),'actual_blank_independent_birth');birth[i]=z;invariant(w,s)
                ck(z['views']==[project(w,a) for a in (0,1)],'actual_initial_own_projection')
                init(k,w,z['schedule'],z['contact'],None,z['minds'],[[row(0,o)] for o in z['views']],{})
            elif ty=='reopen':
                old,parts,hh,cached,header=cuts[i,z['label']]
                ck(all(z[x]==old[x] for x in ('joint_pin','world_pin','minds','world','schedule','schedule_pin','contact','contact_pin','new_demand','captured','pair_ready','observation_ready','observation_changed','received_this_opportunity','ask_taken_this_opportunity','paused_clue','paused_actor','mid_ok')),'actual_exact_joint_fresh_or_same_cut')
                init(k,old['world'],old['schedule'],old['contact'],old['contact_pin'],old['minds'],hh,cached);reopens[i,arm,z['stage']]=z
            elif ty=='typed_grant':
                a=z['actor'];ck(z['before']==mem[k][a] and z['after']['ref']==z['before']['ref'] and z['after']['job_count']==z['before']['job_count']+int(z['granted']),'typed_goal_no_physical_or_extra_sight')
                if i<=8:ck((ph==1 and arm=='FIRST' and z['job']==1 and z['object']==s['objects'][a]) or (ph==3 and arm in ('C0','C1','C2') and z['job']==2 and z['object']==s['objects'][1-a] and not z['destination_supplied']),'exact_typed_demand_and_stage')
                mem[k][a]=z['after'];grants[k].append(z)
            elif ty=='wake':
                ck(z['before']==sc[k] and z['after']==awakened(sc[k],z['actor'],1),'actual_new_demand_wake_next_unchanged');sc[k]=z['after']
            elif ty=='observe':
                a=z['actor'];o=z['observation'];ck(a==sc[k]['next'] and z['schedule']==sc[k] and o==project(st[k],a) and z['memory_before']==mem[k][a],'actual_explicit_own_observe')
                if z['changed']:hist[k][a].append(row(1,o))
                else:ck(z['memory_before']==z['memory_after'],'same_packet_no_new_history')
                mem[k][a]=z['memory_after'];states[k,a].append((tm,o,z['memory_after'],'observe',z['changed']))
            elif ty=='choice':
                a=z['actor'];ck(a==sc[k]['next'] and z['observation']==project(st[k],a) and z['memory_before']==mem[k][a] and z['memory_after']['ref']==z['memory_before']['ref'],'actual_own_choice_only_actual_view')
                choices[k].append((tm,z));mem[k][a]=z['memory_after']
            elif ty=='message':
                a=z['actor'];r=z['receipt'];b=z['private_before'];after=z['private_after'];op=z['operation'];p=r['packet'];actual=z['actual_legal_packets']
                ck(z['schedule']==sc[k] and z['world']==st[k] and actual==[project(st[k],a0) for a0 in (0,1)] and b==mem[k][a] and z['peer_memory_pin']==mem[k][1-a]['pin'],'actual_message_cut_no_hidden_private_feed')
                if cp[k] is not None:ck(z['contact_before_pin']==cp[k],'actual_contact_state_continuity')
                cp[k]=z['contact_after_pin'];ch[k]=z['contact']
                ck(b['observations']==after['observations'] and b['ref']==after['ref'] and b['beliefs']==after['beliefs'] and b['job_success']==after['job_success'],'message_not_own_sight_or_completion')
                if r['accepted']:
                    ck(z['actor_packets']==actual and reciprocal(actual) and all(not o['stopped'] and not o['refused'] and o['reserve']>0 for o in actual),'accepted_message_real_same_W_contact_and_both_current_own_packets')
                if op=='ASK' and r['accepted']:
                    ck(b['job_kind']=='FIND' and b['job_active'] and b['job_object']==p['token'] and p['kind']=='ASK_LOCATION' and b['search_units']+1==after['search_units'] and after['communication']['ask_accepted'],'actual_one_bound_ASK_unit')
                if op=='ASK' and not r['accepted']:ck(after['search_units']==b['search_units'],'rejected_ASK_no_search_fee')
                if op=='RESPOND' and r['accepted']:
                    own=z['own_generated_report'];valid=own['kind']=='REPORT_PLACEMENT' and authentic_report(hist[k][a],b,own,actual[a])
                    if own['kind']=='REPORT_PLACEMENT':ck(valid and after['communication']['report_evidence']==b['jobs'][0]['refs'][5] and after['communication']['report_ref']==b['ref'],'authentic_own_paid_placement_report_not_truth_oracle')
                    if z['intentional_ablation']:ck(valid and p['kind']=='UNKNOWN','deliberate_equal_cost_content_ablation')
                    if p['kind']=='REPORT_PLACEMENT':ck(valid and p==own and not z['intentional_ablation'],'actual_original_report_packet')
                    reports[k].append((tm,z,valid))
                if op=='TAKE_RESPONSE' and r['accepted']:
                    ck(after['communication']['response_received'] and after['search_units']==b['search_units'],'actual_response_no_free_extra_ASK')
                    if p['kind']=='REPORT_PLACEMENT':
                        c=after['communication']['clue'];anchor=peer_point(actual[a]);cand=tuple(anchor[j]+(p['dx'],p['dy'])[j] for j in (0,1)) if anchor is not None else None
                        ck(c['state']=='UNVERIFIED_CLUE' and c['ref']==0 and tuple(c['candidate'])==cand and after['communication']['receive_ref']==b['ref'],'report_begins_unverified_own_peer_anchor_only')
                    receives[k].append((tm,z))
                if op in ('ASK_EXACT_REPLAY','ASK_ALTERED_REPLAY','NO_CONTACT_CONTROL_ASK'):
                    ck(not r['accepted'] and b==after and z['contact_before_pin']==z['contact_after_pin'],'rejected_control_no_repeat_effect')
                mem[k][a]=after;messages[k].append((tm,z))
            elif ty in ('opportunity','signal_opportunity'):
                a=z['actor'];ck(k not in pending and a==sc[k]['next'] and z['schedule_before']==sc[k] and z['world_before']==st[k],'actual_fixed_alternating_opportunity')
                if ty=='opportunity':
                    ck(z['own_view']==project(st[k],a) and z['peer_view']==project(st[k],1-a) and z['own_memory']==mem[k][a] and z['peer_memory_pin']==mem[k][1-a]['pin'],'actual_own_motor_cut')
                    if i<=8:
                        ch0=choices[k][-1][1];ck(ch0['seq']+1==z['seq'] and ch0['actor']==a and not ch0['ask'] and ch0['action']==(None if z['request'] is None else z['request']['action']),'formal_native_motor_only_own_chosen_proposal')
                else:ck(z['minds']==mem[k] and messages[k] and messages[k][-1][1]['receipt']['accepted'] and messages[k][-1][1]['operation'] in ('ASK','RESPOND'),'one_actual_accepted_signal_opportunity')
                pending[k]=(tm,z)
            elif ty in ('settle','signal_settle'):
                ctime,c=pending.pop(k);a=z['actor'];w=st[k];sig=ty=='signal_settle';ck(c['seq']+1==z['seq'] and a==c['actor'],'one_actual_opportunity_settlement')
                q=c.get('request');r=z.get('receipt');new=False
                if sig:out=w;ck(z['minds']==mem[k] and z['world_after']==w,'message_opportunity_no_physical_or_new_own_obs');tot['signals']+=1
                elif q is None:out=w;ck(r is None,'actual_wait_no_physical');tot['waits']+=1
                else:
                    key=q['owner'],q['request_id'];old=cache[k].get(key);new=old is None
                    if new:out,expect=expected_action(w,a,q);cache[k][key]=r
                    elif old['request']==q:out=w;expect=old
                    else:out=w;expect=dict(request=q,code='CONFLICT',accepted=False,moved=False,picked=False,dropped=False,picked_id=0,dropped_id=0,fee=0,next=project(w,a));expect['receipt_pin']=rpin(expect)
                    ck(r==expect,'actual_native_transition_receipt_charge');tot['attempts']+=1;tot['paid']+=int(new and r['accepted']);tot['fee']+=r['fee'] if new else 0
                    if z['private_updated']:ck(new and (r['accepted'] or r['code']=='RESOURCE'),'physical_receipt_actual_only');hist[k][a].append(row(2 if r['accepted'] else 3,r['next'],r));states[k,a].append((tm,r['next'],z['own_memory'],'receipt',True))
                    if r['code']=='STALE':ck(z['own_private_exact_unchanged'] and not z['private_updated'],'stale_motor_no_private_learning')
                ck(z['world_after']==out,'actual_single_world_settlement');invariant(out,s)
                if not sig:
                    ck(z['own_view']==project(out,a) and z['peer_view']==project(out,1-a) and c['peer_memory_pin']==z['peer_memory_pin']==mem[k][1-a]['pin'],'projected_own_receipt_no_peer_feed');mem[k][a]=z['own_memory']
                ss=schedule_step(sc[k],c,z,signal=sig);ck(z['schedule_after']==ss,'actual_alternating_physical_signal_wait_received_counts');sc[k]=ss;st[k]=out;ops[k].append((tm,c,z,new))
            elif ty=='stage_end':ck(z['world']==st[k] and z['schedule']==sc[k] and z['minds']==mem[k] and z['contact']==ch[k],'actual_stage_end')
            elif ty=='save':
                v,parts,h=joint(raw/f"cut-{i}-{z['label']}.bin",s,z['stage']);ck(z['minds']==mem[k] and z['world']==st[k] and z['schedule']==sc[k] and z['contact']==ch[k] and len(v)==z['joint_size'] and fnv(v)==z['joint_pin'] and fnv(parts[0])==z['world_pin'] and fnv(parts[3])==z['schedule_pin'] and fnv(parts[4])==z['contact_pin'] and z['shared_logical']<=65536 and snapshot_flags(h,z),'actual_joint_save_one_world_two_minds_and_lease')
                verify_world(parts[0],z['world'],s,cache[k]);schedule_wire(parts[3],s,z['schedule']);contact_wire(parts[4],s,z['contact'])
                for a in (0,1):mind_wire(parts[a+1],s,a,z['minds'][a],hist[k][a])
                cuts[i,z['label']]=(z,parts,copy.deepcopy(hist[k]),copy.deepcopy(cache[k]),h)
            elif ty=='control_summary':ctrl[z['name']]=z['status']
    ck(not pending and set(birth)==set(specs),'all_original_blanks_closed_actual_opportunities')
    counts=collections.Counter();by=[];pairs=[];arms={x:collections.Counter() for x in ('C0','C1','C2')};auth_worlds=set();role=set()
    for i in range(1,9):
        s=specs[i];first=cuts[i,'first'][0]
        for arm in arms:
            ck((i,arm,2) in reopens and sum(g['job']==2 for g in grants[i,arm])<=2,'same_first_cut_and_once_later_demand')
            final=cuts[i,arm+'-final'][0]
            for a in (0,1):
                arms[arm]['denominator']+=1
                j=final['minds'][a]['jobs'][1];success=j['kind']=='FIND' and j['result']=='COMPLETE' and any(c['actor']==a and z.get('receipt') and new and z['receipt']['picked_id']==s['objects'][1-a] and c['own_memory']['job_kind']=='FIND' for tm,c,z,new in ops[i,arm])
                arms[arm]['success']+=bool(success)
                arms[arm]['paid']+=final['world']['bodies'][a]['step']-first['world']['bodies'][a]['step'];arms[arm]['fee']+=first['world']['bodies'][a]['reserve']-final['world']['bodies'][a]['reserve'];arms[arm]['signals']+=final['schedule']['actors'][a]['signals']-first['schedule']['actors'][a]['signals'];arms[arm]['waits']+=final['schedule']['actors'][a]['waits']-first['schedule']['actors'][a]['waits']
                ck(final['minds'][a]['jobs'][0]==first['minds'][a]['jobs'][0] or not first['minds'][a]['job_success'],'completed_first_job_immutable')
        out={arm:[] for arm in arms};per=[]
        for a in (0,1):
            for arm in arms:
                v=cuts[i,arm+'-final'][0]['minds'][a]['jobs'][1];out[arm].append(v['result']=='COMPLETE' and v['kind']=='FIND')
            ask=[z for tm,z in messages[i,'C2'] if z['actor']==a and z['operation']=='ASK' and z['receipt']['accepted']]
            rep=[z for tm,z,valid in reports[i,'C2'] if z['actor']==1-a and z['receipt']['packet']['kind']=='REPORT_PLACEMENT' and valid]
            recv=[(tm,z) for tm,z in receives[i,'C2'] if z['actor']==a and z['receipt']['packet']['kind']=='REPORT_PLACEMENT']
            ck(len(ask)<=1 and len(rep)<=1 and len(recv)<=1,'at_most_one_ask_report_per_actor_job')
            counts['lawful_asks']+=len(ask);counts['authentic_reports']+=len(rep)
            if rep:auth_worlds.add(i);role.add(1-a)
            unverified=bool(recv and recv[0][1]['private_after']['communication']['clue']['state']=='UNVERIFIED_CLUE')
            verified=False;refuted=False;pre_q_changed=False;pair_positive=False;pair_arm='LATER' # actual local comparison only
            if unverified:
                counts['unverified_clues']+=1
                tm,r=recv[0];cr=r['private_after']['communication'];candidate=tuple(cr['clue']['candidate']);token=r['receipt']['packet']['token'];ref=cr['receive_ref']
                for ti,o,m,typ,changed in states[i,'C2',a]:
                    if ti<=tm or not changed or m['ref']<=ref:continue
                    c=m['communication']['clue'];seen=visible_cell(o,candidate)
                    if c['state']=='VERIFIED' and c['ref']==m['ref']:
                        ck(seen is not None and seen[0]==0 and seen[2]==token,'verification_only_later_actual_own_sight');verified=True
                    if c['state']=='REFUTED' and c['ref']==m['ref']:
                        ck(seen is not None and seen[0]==0 and seen[2]!=token,'refutation_only_later_actual_own_visible_contradiction');refuted=True
                counts['verified']+=verified;counts['natural_refuted']+=refuted
                label='pair-A' if a==0 else 'pair-B';pa='C1A' if a==0 else 'C1B'
                if (i,pa+'-final') in cuts:
                    cut=cuts[i,label][0];alt=cuts[i,pa+'-final'][0];ra=next(((ti,z) for ti,z in receives[i,pa] if z['actor']==a and z['receipt']['packet']['kind']=='UNKNOWN'),None)
                    n=next((x for x in ops[i,'C2'] if x[0]>tm and x[1]['actor']==a and x[1].get('request') is not None),None)
                    altop=next((x for x in ops[i,pa] if ra and x[0]>ra[0] and x[1]['actor']==a and x[1].get('request') is not None),None)
                    ck((i,pa,4) in reopens and ra is not None and r['pure_same_private_choice_differs'],'actual_natural_same_cut_alternate_message')
                    diff=bool(n and altop and n[1]['request']['action']!=altop[1]['request']['action'] and n[2]['receipt']['accepted'] and altop[2]['receipt']['accepted'])
                    equalcost=bool(ra and ra[1]['private_after']['communication']['ask_accepted'] and ra[1]['private_after']['search_units']==r['private_after']['search_units'] and all(ra[1][field]==r[field] for field in ('private_before','actor_packets','actual_legal_packets','world_pin','schedule')))
                    ck(equalcost,'actual_equal_cost_same_receiver_cut_before_report_vs_UNKNOWN')
                    pre_q_changed=bool(diff and equalcost and not seeing(n[1]['own_view'],token) and n[1]['own_memory']['communication']['receive_ref']==ref and n[1]['own_memory']['communication']['clue']['state']=='UNVERIFIED_CLUE')
                    alt_ok=alt['minds'][a]['jobs'][1]['result']=='COMPLETE';pair_positive=bool(pre_q_changed and out['C2'][a] and not alt_ok)
                    counts['local_pairs']+=1;counts['changed_paid_before_own_q']+=pre_q_changed;counts['local_causal_changed_acquisition']+=pair_positive
                    pairs.append(dict(id=i,receiver=a,actual_action_difference=diff,pre_own_q_paid_difference=pre_q_changed,equal_ASK_cost=equalcost,C2=out['C2'][a],local_UNKNOWN=alt_ok,positive=pair_positive,C2_R=cuts[i,'C2-final'][0]['world']['bodies'][a]['reserve'],local_R=alt['world']['bodies'][a]['reserve']))
            per.append(dict(actor=a,ASK=bool(ask),authentic_peer_report=bool(rep),received_unverified=unverified,verified=verified,refuted=refuted,changed_before_q=pre_q_changed,local_causal_positive=pair_positive))
        counts['positive_worlds_both_main_baselines']+=sum(out['C2'])>sum(out['C0']) and sum(out['C2'])>sum(out['C1'])
        counts['positive_directions_vs_C0']+=sum(c and not b for c,b in zip(out['C2'],out['C0']));counts['loss_directions_vs_C0']+=sum(b and not c for c,b in zip(out['C2'],out['C0']))
        counts['positive_directions_vs_C1']+=sum(c and not b for c,b in zip(out['C2'],out['C1']));counts['loss_directions_vs_C1']+=sum(b and not c for c,b in zip(out['C2'],out['C1']))
        if (i,'C2-pause') in cuts:
            pause=cuts[i,'C2-pause'][0];a=pause['paused_actor'];fresh=reopens.get((i,'C2',3))
            good=bool(fresh and fresh['pid']==pids[3] and pause['pid']==pids[2] and pause['paused_clue'] and pause['minds'][a]['communication']['clue']['state']=='UNVERIFIED_CLUE' and pause['minds'][a]['communication']['ask_accepted'] and pause['received_this_opportunity'] and fresh['minds']==pause['minds'] and fresh['contact']==pause['contact'] and fresh['schedule']==pause['schedule'])
            counts['actual_unverified_fresh_resume_worlds']+=good
        by.append(dict(id=i,formal=out,actors=per,paused=(i,'C2-pause') in cuts))
    counts['authentic_report_worlds']=len(auth_worlds);counts['authentic_sender_roles']=len(role)
    control={k:ctrl.get(k,'UNVERIFIED') for k in ('NO_CONTACT','NO_PRIOR_PLACEMENT_UNKNOWN','REPLAY_CONFLICT','CONTACT_EXPIRY')}
    # Native controls are checked against actual administrative receipts.
    for i in (9,10,11):
        for tm,z in messages[i,'CONTROL']:
            op=z['operation'];r=z['receipt']
            if op=='NO_CONTACT_CONTROL_ASK':ck(not r['accepted'] and r['code']=='NO_CONTACT' and z['private_before']==z['private_after'] and not reciprocal(z['actual_legal_packets']),'true_no_contact_negative')
            if op=='ASK_EXACT_REPLAY':ck(not r['accepted'] and r['code']=='DUPLICATE','true_exact_replay_denial')
            if op=='ASK_ALTERED_REPLAY':ck(not r['accepted'] and r['code']=='CONFLICT','true_altered_replay_denial')
            if op=='EXPIRE_AFTER_ACTUAL_CONTACT_CHANGE':ck(not r['accepted'] and r['code']=='EXPIRED' and z['contact']['records'][1]['reply_id']==0,'actual_no_remote_expired_contact')
    control['RECEIVE_NO_DIRECT_EVIDENCE_EFFECT']='PASS' if counts['unverified_clues'] else 'UNVERIFIED'
    control['TRUE_OUTDATED_REPORT']='UNVERIFIED_NO_NATURAL_OLD_REPORT_CONTROL'
    integrity=checks['FAILURES']==0
    gates={'A':integrity and counts['lawful_asks']>=8 and counts['authentic_reports']>=6 and len(auth_worlds)>=4 and len(role)==2,'B':integrity and counts['unverified_clues']>=6 and counts['verified']>=4 and counts['changed_paid_before_own_q']>=4,'C':integrity and all(x['denominator']==16 for x in arms.values()) and arms['C2']['success']>=8 and arms['C2']['success']-arms['C0']['success']>=3 and arms['C2']['success']-arms['C1']['success']>=3 and counts['positive_worlds_both_main_baselines']>=3 and counts['local_causal_changed_acquisition']>=2,'D':integrity and counts['actual_unverified_fresh_resume_worlds']>=2}
    report=dict(gates=gates,integrity=integrity,checks=sum(v for k,v in checks.items() if k!='FAILURES'),discrepancies=checks['FAILURES'],errors=errors,counts=dict(counts),formal_arms={k:dict(v) for k,v in arms.items()},worlds=by,natural_pairs=pairs,controls=control,native_totals=dict(tot),pids=pids,classification='INSUFFICIENT_LIVE_COMMUNICATION_OPPORTUNITY' if not gates['A'] else 'BOUNDED_ACTUAL_TYPED_REPORT_OUTCOME',false_report_control='NATURAL_FALSE_REPORT_UNVERIFIED' if not counts['natural_refuted'] else 'ACTUAL_OWN_REFUTATION_PRESENT_NOT_AUTOMATICALLY_TRUE_OUTDATED_FIXTURE',limitations=['new eight fixed engineering worlds, not generalization','typed symbolic report only; unverified clue until own lawful observation','single in-process serial world; no shared resource regeneration or emergent language/social cognition'])
    print(json.dumps(report,sort_keys=True,ensure_ascii=False))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage SCORE.py INPUT.tsv RAW_DIR')
    main(Path(sys.argv[1]),Path(sys.argv[2]))

