#!/usr/bin/env python3
"""GNLE26B frozen evaluator: actual journal/projection, world transitions and canonical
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
    return [rot(p,r) for p in ([(4,4),(6,5),(4,5),(2,5),(1,1)] if base==0 else [(5,4),(7,5),(5,5),(3,6),(1,9)])]
def invariant(w,s):
    ck(w['world']==s['world'] and w['objects']==s['objects'] and w['n']==11 and len(w['cells'])==121,'authority_identity')
    bs=w['bodies'];ck([b['owner'] for b in bs]==s['owners'] and bs[0]['pos']!=bs[1]['pos'],'independent_nonoverlap_body')
    ck(w['stock']==64 and w['paid']==sum(b['step'] for b in bs)<=128 and w['stock']+w['dissipated']+sum(b['reserve'] for b in bs)==192,'conservation_192')
    for b in bs:ck(0<=b['reserve']<=64 and 0<=b['step']<=128 and 0<=b['dir']<4 and cell(w,b['pos'])[0]==0 and not(b['stopped'] and b['refused']),'body_legal')
    for t in s['objects']:ck(sum(c[2]==t for c in w['cells'])+sum(b['hand']==t for b in bs)==1,'unique_object_custody')
    ck(all(c[2] in [0]+s['objects'] and c[4]==0 and (not c[2] or c[0]==0) for c in w['cells']) and all(b['hand'] in [0]+s['objects'] for b in bs),'physical_ground_and_hand_domain')
def born_expected(s):
    a,b,p,q,r=geometry(s['base'],s['rotation']);cells=[None]*121
    for y in range(11):
        for x in range(11):
            wall=x in (0,10) or y in (0,10) or (s['base']==1 and (x,y)==(2,8))
            cells[index(rot((x,y),s['rotation']))]=[int(wall),0,0,-1 if wall else 0,0]
    cells[index(p)][2]=s['objects'][0];cells[index(r)][2]=s['objects'][1]
    bodies=[dict(owner=o,start=list(z),pos=list(z),initial_dir=d,dir=d,hand=0,step=0,reserve=64,stopped=False,refused=False) for o,z,d in zip(s['owners'],(a,b),((2+s['rotation'])%4,(3+s['rotation'])%4))]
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
    v=f.read_bytes();check_blob(v,'joint_checksum_and_bound');ck(v[:8]==b'GN26BJT1','joint_magic')
    h=struct.unpack_from('<17Q',v,8);ck(list(h[:8])==[s['id'],s['world'],*s['owners'],*s['objects'],stage,s['objects'][0]],'joint_identity')
    ck(h[8]>0 and h[9]>0 and h[10] in (0,1),'joint_manager_shape')
    q=dict(zip(('owner','world','request_id','observation','step','action'),h[11:17]));k=144;parts=[]
    for _ in range(3):
        n=u64(v,k);k+=8;parts.append(v[k:k+n]);k+=n
    ck(k+8==len(v),'one_shared_two_private_exact_joint_length')
    return v,parts,q,bool(h[10])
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
def md_rows(b,owner,world,expect,meta):
    check_blob(b,'mind_checksum_and_bound');ck(b[:5]==b'G6M1\x01' and (u64(b,5),u64(b,13))==(owner,world),'private_wire_owner_world')
    n=b[21];labels=[u64(b,22),u64(b,30)];active=b[38];count=u32(b,39)
    ck(n<=2 and all(labels[i] for i in range(n)) and len(set(labels[:n]))==n and all(not labels[i] for i in range(n,2)),'only_bounded_local_token_dictionary')
    ck(0<count<=161 and active<=32 and count==len(expect)==meta['observations']==meta['ref'] and active==meta['active'] and len(b)==94+148*count and fnv(b)==meta['pin'] and len(b)==meta['size'] and meta['logical_bytes']<=65536,'private_exact_count_bytes_and_bound')
    tok=lambda k:labels[k-1] if k else 0
    rows=[];discover=[]
    for i in range(count):
        r=b[86+i*148:86+(i+1)*148];kind=r[0];rid=u64(r,1);action,code,fee,flags,pk,dp=r[9:15]
        o=dict(owner=owner,world=world,local=[r[15]-12,r[16]-12],dir=r[17],initial_dir=r[18],hand=tok(r[19]),step=r[20],reserve=r[21],stopped=bool(r[22]&1),refused=bool(r[22]&2),cells=[])
        for j in range(25):
            c=r[23+5*j:28+5*j];o['cells'].append([c[0]-1,c[1],tok(c[2]),c[3]-1,c[4]])
        o['digest']=digest(o)
        for t in [o['hand']]+[c[2] for c in o['cells']]:
            if t and t not in discover:discover.append(t)
        item=(kind,rid,action,code,fee,bool(flags&1),tok(pk),tok(dp),o)
        ck(bool(flags&2)==bool(pk) and bool(flags&4)==bool(dp) and flags<8 and item==expect[i],'exact_own_native_history_row',[owner,i+1])
        rows.append(o)
    ck(discover==labels[:n] and active==sum(z[0] in (1,3) for z in expect),'dictionary_only_actual_own_observation')
    for k,t in enumerate(labels):
        first=None;firstref=0;last=None;lastref=0;invalid=0;empty=0
        if t:
            for ref,o in enumerate(rows,1):
                now=seeing(o,t);f=visible_cell(o,first) if first is not None else None
                if f and f[0]==0 and not f[2] and not empty:empty=ref
                old=visible_cell(o,last) if last is not None else None
                if lastref and invalid<lastref and ((old and old[0]==0 and old[2]!=t) or (now and now[0]!=last)):invalid=ref
                if now:
                    if not firstref:first=now[0];firstref=ref
                    last=now[0];lastref=ref
        got=struct.unpack_from('<4I',b,43+16*k)
        ck(got==(firstref,lastref,invalid,empty),'private_reference_from_actual_own_evidence',[owner,k,got])
        if k==0 and t:
            m=meta['belief'];ck((m['first_ref'],m['last_ref'],m['invalid_ref'],m['empty_ref'])==got and m['first']==list(first) and m['last']==list(last),'public_audit_ref_summary_exact')
    why,token,revise=b[75:78];start,search=struct.unpack_from('<2I',b,78)
    ck(why<=10 and token<=n and start<=count and search<=count and (not search or revise),'seek_manager_range')
    ck(meta['search_paid']==(sum(z[0]==2 for z in expect[search:]) if search else 0) and meta['search_paid']<=12,'actual_search_paid_limit')
    return [rows,expect,search]
def read_row(kind,o,r=None):
    return (kind,0,0,0,0,False,0,0,o) if r is None else (kind,r['request']['request_id'],r['request']['action'],CODES.index(r['code']),r['fee'],r['moved'],r['picked_id'],r['dropped_id'],o)
def main(inp,raw):
    spec={}
    opaque=set()
    for i,line in enumerate(inp.read_text().splitlines(),1):
        id,base,r,w,a,b,t,u=map(int,line.split());ck(id==i and base==((i-1)//4 if i<=8 else 0) and r==((i-1)%4 if i<=8 else 0),'fixed_original_input_roster')
        ck(all(x>0 for x in (w,a,b,t,u)) and len({w,a,b,t,u})==5 and not opaque.intersection((w,a,b,t,u)),'opaque_identity_unique');opaque.update((w,a,b,t,u));spec[id]=dict(id=id,base=base,rotation=r,world=w,owners=[a,b],objects=[t,u])
    ck(len(spec)==9,'eight_plus_one_worlds')
    p1=jsons(raw/'p1.jsonl');p2=jsons(raw/'p2.jsonl');pids=[]
    for ph,rs in [('p1',p1),('p2',p2)]:
        pid=rs[0]['pid'];pids.append(pid);ck(all(z['phase']==ph and z['pid']==pid and z['seq']==i for i,z in enumerate(rs,1)),'actual_single_native_process_stream')
        attempts=sum(z['type']=='receipt' for z in rs)
        ck(list(map(int,(raw/(ph+'.done')).read_text().split()))==[pid,len(rs),attempts] and rs[-1]['type']=='end' and rs[-1]['attempts']==attempts,'actual_finished_process_marker')
    ck(pids[0]!=pids[1] and p2[0]['type']=='predecessor' and p2[0]['old_pid']==pids[0] and p2[0]['exited'] and p2[0]['old_seq']==len(p1),'actual_distinct_fresh_pid_predecessor')
    states={};cache={};owned={};mem={};snap={};cuts={};starts={};choices=collections.defaultdict(list);ends={};move={};old={};birth={};pending={};submits=collections.defaultdict(list);control={};tamper=[];tot=collections.Counter()
    def init(k,w,ch,own,m):states[k]=copy.deepcopy(w);cache[k]=copy.deepcopy(ch);owned[k]=copy.deepcopy(own);mem[k]=copy.deepcopy(m)
    for z in p1+p2:
        t=z['type'];i=z['id'];a=z['arm'];k=i,a
        if not i:continue
        s=spec[i];target=s['objects'][0]
        if t=='birth':
            w=z['world'];ck(i not in birth and z['target']==target and w==born_expected(s),'actual_independent_blank_birth')
            birth[i]=z;invariant(w,s);ck(z['views']==[project(w,j) for j in (0,1)],'actual_both_birth_own_views')
            p=geometry(s['base'],s['rotation'])[2]
            for j,o in enumerate(z['views']):ck(seeing(o,target)==[tuple(p[d]-w['bodies'][j]['start'][d] for d in (0,1))] and z['minds'][j]['belief']['first_ref']==1,'both_actual_initial_p')
            init(k,w,{},[[read_row(0,o)] for o in z['views']],z['minds'])
        elif t=='reopen':
            label=z['label'];sav,cpp,jointparts,pnd,has=cuts[i,label];ck(z['joint_pin']==sav['joint_pin'] and z['joint_size']==sav['joint_size'] and z['world_pin']==sav['world_pin'] and z['minds']==sav['minds'] and z['world']==sav['world'] and z['pending']==pnd and z['has_pending']==has,'exact_cross_phase_joint_reopen')
            init(k,sav['world'],cpp[0],cpp[1],sav['minds']);starts[k]=z
        elif t in ('observe','commit','receipt','choice','save','old_claim','hidden_move','seek_start','seek_end','control_pending','control_summary','tamper','stop'):
            if k not in states and a=='MOVE':
                sav,cpp,*_=cuts[i,'before'];init(k,sav['world'],cpp[0],cpp[1],sav['minds'])
            if t=='observe':
                ac=z['actor'];o=z['observation'];ck(o==project(states[k],ac) and z['memory_before']==mem[k][ac],'actual_own_passive_observation')
                if z['updated']:owned[k][ac].append(read_row(1,o));ck(z['memory_after']['observations']==z['memory_before']['observations']+1,'actual_passive_changed_once')
                else:ck(z['memory_before']==z['memory_after'],'unchanged_passive_no_private_growth')
                mem[k][ac]=z['memory_after']
            elif t=='commit':
                ac=z['actor'];w=z['world_before'];q=z['request'];ck(k not in pending and w==states[k] and q['owner']==s['owners'][ac] and q['world']==s['world'],'actual_commit_contiguous_authority')
                invariant(w,s);ck(z['current']==project(w,ac) and z['other_view']==project(w,1-ac),'commit_legal_local_projection')
                ck(z['memory']==mem[k][ac] and z['other_memory_pin']==mem[k][1-ac]['pin'],'commit_only_own_private_memory')
                pending[k]=z
            elif t=='receipt':
                c=pending.pop(k);ac=z['actor'];w=states[k];q=c['request'];r=z['receipt'];key=q['owner'],q['request_id'];cached=cache[k].get(key)
                ck(c['seq']+1==z['seq'] and c['actor']==ac and c['reason']==z['reason'] and r['request']==q,'real_adjacent_native_commit_receipt')
                if cached is None:
                    out,rr=expected_action(w,ac,q);cache[k][key]=r;tot['actual_unique_requests']+=1;tot['paid']+=r['accepted'];tot['fee']+=r['fee'];tot[r['code']]+=1
                elif q==cached['request']:out=w;rr=cached;tot['cached_replay']+=1
                else:
                    out=w;rr=dict(request=q,code='CONFLICT',accepted=False,moved=False,picked=False,dropped=False,picked_id=0,dropped_id=0,fee=0,next=project(w,ac));rr['receipt_pin']=rpin(rr);tot['conflict']+=1
                ck(z['world_after']==out and r==rr,'actual_shared_atomic_transition_and_exact_receipt',[i,a,c['reason']]);invariant(z['world_after'],s)
                ck(z['current']==project(z['world_after'],ac) and z['other_view']==project(z['world_after'],1-ac),'fresh_receipt_own_projection')
                ck(c['other_memory_pin']==z['other_memory_pin']==mem[k][1-ac]['pin'],'no_peer_receipt_or_private_update')
                if z['memory_updated']:
                    ck(cached is None,'no_replay_learning');owned[k][ac].append(read_row(2 if r['accepted'] else 3,r['next'],r));ck(z['memory']['observations']==mem[k][ac]['observations']+1,'actual_receipt_observation_once')
                else:ck(z['memory']['observations']==mem[k][ac]['observations'],'no_fictitious_observation')
                mem[k][ac]=z['memory'];states[k]=z['world_after'];submits[k].append((c,z,cached is not None));tot['attempts']+=1
            elif t=='old_claim':
                old[i]=z;ck(z['B_view']==project(states[k],1) and z['B_memory']==mem[k][1] and z['target']==target,'old_claim_actual_own_state')
            elif t=='hidden_move':move[i]=z;ck(z['world']==states[k] and z['B_after']==project(states[k],1),'actual_hidden_move_terminal_truth_evaluator_only')
            elif t=='seek_start':
                ck(z['target']==target and z['revise']==(a!='C1') and z['memory']['observations']==mem[k][1]['observations'],'one_own_seek_no_new_evidence_on_grant');mem[k][1]=z['memory']
            elif t=='choice':
                ck(z['actor']==1 and z['current']==project(states[k],1) and z['memory_before']==mem[k][1] and z['memory_after']['observations']==mem[k][1]['observations'],'actor_decision_own_information_only')
                choices[k].append(z);mem[k][1]=z['memory_after']
            elif t=='seek_end':
                ends[k]=z;ck(z['world']==states[k] and z['success']==(states[k]['bodies'][1]['hand']==target)==z['memory']['seek_success'] and z['memory']==mem[k][1],'whole_actual_owned_pick_completion')
            elif t=='save':
                ck(z['world']==states[k] and z['minds']==mem[k],'settled_actual_save')
                v,parts,pnd,has=joint(raw/f"cut-{i}-{z['label']}.bin",s,z['stage']);ck(fnv(v)==z['joint_pin'] and len(v)==z['joint_size'] and fnv(parts[0])==z['world_pin'] and len(parts[0])==z['world_size'] and z['shared_logical_bytes']<=65536 and pnd==z['pending'] and has==z['has_pending'],'actual_joint_outer_bytes')
                verify_world(parts[0],z['world'],s,cache[k]);decoded=[md_rows(parts[1+j],s['owners'][j],s['world'],owned[k][j],z['minds'][j]) for j in (0,1)]
                cuts[i,z['label']]=(z,(copy.deepcopy(cache[k]),copy.deepcopy(owned[k])),parts,pnd,has);snap[i,z['label']]=(v,decoded)
            elif t=='control_summary':control[z['name']]=z['status']
            elif t=='tamper':tamper.append(z)
    ck(not pending and set(birth)==set(spec),'closed_actual_attempts_all_original_worlds')
    ck(set(ends)=={(i,a) for i in range(1,9) for a in ('C0','C1','C2')} and len(cuts)==41,'all_original_comparisons_and_single_control_snapshot')
    owners=[];counts=collections.Counter();arm_totals={a:collections.Counter() for a in ('C0','C1','C2')}
    for i in range(1,9):
        s=spec[i];g=geometry(s['base'],s['rotation']);p,q=g[2:4];t=s['objects'][0];rel=lambda p:tuple(p[d]-g[1][d] for d in (0,1))
        before,c1,preparts,req,has=cuts[i,'before'];after,c2,postparts,req2,has2=cuts[i,'moved'];pb=old[i]['B_memory']['belief'];hv=move[i]
        w=after['world'];Areal=[(x,y) for x,y,cached in submits[i,'MOVE'] if not cached and y['receipt']['accepted']]
        act_move=cell(w,q)[2]==t and not cell(w,p)[2] and not w['bodies'][0]['hand'] and any(y['receipt']['picked_id']==t for x,y in Areal) and any(y['receipt']['dropped_id']==t for x,y in Areal)
        hidden=preparts[2]==postparts[2] and old[i]['B_view']==hv['B_before']==hv['B_after'] and hv['B_memory_before_pin']==hv['B_memory_after']['pin']==fnv(preparts[2]) and req==req2 and has and has2 and all(x['other_view']==y['other_view']==hv['B_before'] and x['other_memory_pin']==y['other_memory_pin']==fnv(preparts[2]) for x,y,re in submits[i,'MOVE'])
        masked=visible_cell(old[i]['B_view'],rel(p)) is None and pb['first']==list(rel(p)) and pb['first_ref']==1 and pb['status']=='LAST_SEEN' and pb['empty_ref']==0
        pend=[]
        for a in ('C0','C1','C2'):
            data=submits[i,a];e=ends[i,a];orig=before if a=='C0' else after;parts=preparts if a=='C0' else postparts;final=cuts[i,a+'-final'][2];chosen=choices[i,a]
            paid=[y['receipt'] for x,y,replay in data if y['receipt']['accepted'] and not replay];arm_totals[a]['paid']+=len(paid);arm_totals[a]['fee']+=sum(r['fee'] for r in paid);arm_totals[a]['success']+=e['success'];arm_totals[a]['picks']+=sum(r['request']['action']==3 for r in paid)
            ck(final[1]==parts[1] and e['memory']['belief']['first']==list(rel(p)) and e['memory']['belief']['first_ref']==1,'frozen_original_A_and_B_first_evidence')
            ck(e['picks']==sum(x['request']['action']==3 for x,y,replay in data if not replay) and (a!='C1' or e['picks']<=1),'actual_fixed_pick_cap')
            pm=bool(data) and data[0][0]['request']==req and not data[0][2] and data[0][1]['receipt']['accepted'];pend.append(pm)
            ck(all(x['seq']<y['seq'] and x['request']['step']>=orig['world']['bodies'][1]['step'] and x['actor']==1 for x,y,re in data),'fresh_B_only_no_prefix_replay')
            for z in chosen:
                if a=='C1' and z['has_target']:ck(z['decision_target']==list(rel(p)),'C1_fixed_original_p_no_q_or_search')
        c2key=i,'C2';md=snap[i,'C2-final'][1][1];obsrows=md[0];prefix=len(snap[i,'moved'][1][1][0]);oldrows=snap[i,'moved'][1][1][0]
        ck(obsrows[:prefix]==oldrows,'actual_historical_own_rows_immutable')
        negatives=[j+1 for j,o in enumerate(obsrows[prefix:],prefix) if (c:=visible_cell(o,rel(p))) is not None and c[0]==0 and c[2]==0 and not seeing(o,t)]
        qseen=[j+1 for j,o in enumerate(obsrows[prefix:],prefix) if rel(q) in seeing(o,t)]
        neg=negatives[0] if negatives else 0;qref=qseen[0] if qseen else 0
        inv=bool(neg and (not qref or neg<qref) and any(c['memory']['belief']['empty_ref']==neg for x,c,re in submits[c2key]))
        unknown=bool(inv and any(z['reason']=='UNKNOWN_SEARCH' and z['memory_after']['belief']['status']=='UNKNOWN' and z['memory_after']['ref']>=neg and (not qref or z['memory_after']['ref']<qref) and not seeing(z['current'],t) for z in choices[c2key]))
        strict_unknown=bool(unknown and any(y['memory']['ref']>neg and (not qref or y['memory']['ref']<qref) and y['memory']['belief']['status']=='UNKNOWN' and not seeing(y['current'],t) for x,y,re in submits[c2key]))
        c2success=ends[c2key]['success'] and bool(qref) and any(y['receipt']['picked_id']==t and x['current']['cells'][17][2]==t and rel(q) in seeing(x['current'],t) for x,y,re in submits[c2key])
        c0success=ends[i,'C0']['success'] and any(y['receipt']['picked_id']==t and rel(p) in seeing(x['current'],t) for x,y,re in submits[i,'C0'])
        c1success=ends[i,'C1']['success'];c2=choices[c2key];fixed=choices[i,'C1'];diff=False;diff_before=False;action_before=False;actual_changed=False
        paid_c2={x['seq']-1:x['request']['action'] for x,y,re in submits[c2key] if y['receipt']['accepted'] and not re}
        paid_c1={x['seq']-1:x['request']['action'] for x,y,re in submits[i,'C1'] if y['receipt']['accepted'] and not re}
        for j,z in enumerate(c2):
            alt=fixed[j] if j<len(fixed) else None
            if (alt is None or z['action']!=alt['action'] or z['decision_target']!=alt['decision_target']) and z['action'] is not None and z['memory_after']['ref']>=neg:
                diff=True;diff_before|=not qref or z['memory_after']['ref']<qref
                if z['seq'] in paid_c2 and (alt is None or paid_c2[z['seq']]!=paid_c1.get(alt['seq'])):
                    actual_changed=True;action_before|=not qref or z['memory_after']['ref']<qref
        changed=bool(c2success and not c1success and actual_changed)
        changed_before=bool(changed and action_before)
        fresh=starts[c2key]['joint_pin']==after['joint_pin'] and starts[c2key]['pid']==pids[1] and after['pid']==pids[0] and pend[2]
        for name,val in [('move',act_move),('hidden_equal',hidden),('masked_old',masked),('pending_live',pend[2]),('invalidated',inv),('unknown',unknown),('strict_intervening_unknown',strict_unknown),('C0_success',c0success),('C1_success',c1success),('C2_success',c2success),('changed_after_invalidation_and_success',changed),('changed_before_q_and_success',changed_before),('fresh_C2',fresh)]:counts[name]+=bool(val)
        owners.append(dict(id=i,move=act_move,hidden_equal=hidden,masked_old=masked,pending=pend,invalid_ref=neg,q_ref=qref,unknown=unknown,strict_intervening_unknown=strict_unknown,C0=c0success,C1=c1success,C2=c2success,changed_after_invalidation_and_success=changed,changed_before_q_and_success=changed_before,fresh=fresh))
    # Natural controls: recompute actual receipts rather than trusting summary text.
    ctl={x['reason']:(x,y,re) for x,y,re in submits[9,'CONTROL']}
    def pair(n):return ctl[n]
    a0,a1,_=pair('N04_A_WINS_PICK');b0,b1,_=pair('N04_B_STALE_PICK')
    n4=a1['receipt']['picked_id']==spec[9]['objects'][0] and b1['receipt']['code']=='STALE' and b0['request']['observation']!=b0['current']['digest'] and b0['world_before']==b1['world_after'] and not b1['receipt']['fee']
    e0,e1,_=pair('N05_CURRENT_EMPTY_PICK');n5=e0['current']['cells'][17][0]==0 and e0['current']['cells'][17][2]==0 and e1['receipt']['accepted'] and e1['receipt']['fee']==1 and not e1['receipt']['picked_id'] and e1['receipt']['next']['hand']==0
    r0,r1,rep=pair('N06_EXACT_REPLAY');d0,d1,dup=pair('N06_SAME_ID_ALTERED_ACTION')
    n6=rep and dup and r1['receipt']==e1['receipt'] and r0['world_pin']==r1['world_pin'] and d1['receipt']['code']=='CONFLICT' and d0['world_pin']==d1['world_pin'] and r0['memory']==r1['memory'] and d0['memory']==d1['memory']
    t0,t1,_=pair('N07_A_INDEPENDENT_STOP');v0,v1,_=pair('N07_B_STILL_PAID')
    n7=t1['receipt']['accepted'] and t1['world_after']['bodies'][0]['stopped'] and v1['receipt']['accepted'] and v1['receipt']['fee']>0 and v0['world_before']['bodies'][0]==v1['world_after']['bodies'][0] and v0['other_memory_pin']==v1['other_memory_pin']
    names=['WRONG_OWNER','GROUND_AND_HELD','DOUBLE_HOLD','RESOURCE_TOTAL','OWN_EVIDENCE_REF'];n8=len(tamper)==5
    if tamper:
        world=(raw/'control-world-original.bin').read_bytes();mind=(raw/'control-mind-original.bin').read_bytes()
        ck(world==cuts[9,'control-final'][2][0] and mind==cuts[9,'control-final'][2][2],'actual_original_semantic_control_cut_unchanged')
    else:ck(control.get('N08')=='UNVERIFIED_NO_NATURAL_WITNESS','no_fabricated_semantic_control')
    for j,name in enumerate(names if tamper else []):
        ev=next((v for v in tamper if v['name']==name),None);cp=(raw/f'tamper-{name}.bin').read_bytes();o=mind if j==4 else world;check_blob(cp,'valid_checksum_semantic_tamper_copy')
        fixed=bytearray(o);p=geometry(spec[9]['base'],spec[9]['rotation'])[2]
        if j==0:struct.pack_into('<Q',fixed,576,spec[9]['owners'][1])
        elif j==1:struct.pack_into('<ii',fixed,560,*p)
        elif j==2:struct.pack_into('<Q',fixed,634,spec[9]['objects'][0])
        elif j==3:struct.pack_into('<i',fixed,556,i32(o,556)+1)
        else:struct.pack_into('<I',fixed,43,0);ck(i32(o,43)>0,'actual_positive_original_private_reference')
        struct.pack_into('<Q',fixed,len(fixed)-8,fnv(fixed[:-8]))
        ck(cp==fixed and cp!=o and ev and ev['original_pin']==fnv(o) and ev['copy_pin']==fnv(cp) and ev['actual_world_pin']==fnv(world) and ev['actual_B_mind_pin']==fnv(mind),'exact_semantic_tamper_bytes',[name])
        n8=bool(n8 and ev and ev['rejected'] and not ev['accepted'] and ev['no_native_attempt'])
    controls={'N01':counts['hidden_equal']==8,'N02':counts['pending_live']==8,'N03':counts['masked_old']==8,'N04':n4,'N05':n5,'N06':n6,'N07':n7,'N08':n8}
    for name,v in controls.items():
        if name in control:ck((control[name]=='PASS')==bool(v),'reported_control_consistent_with_native_result',name)
    integrity=checks['FAILURES']==0
    gates={'A':integrity and counts['move']==8,'B':integrity and counts['hidden_equal']==counts['masked_old']==counts['invalidated']==8 and counts['strict_intervening_unknown']>=6,'C':integrity and counts['C2_success']>=6 and counts['changed_after_invalidation_and_success']>=4 and counts['C0_success']>=6,'D':integrity and counts['fresh_C2']==8,'E':integrity and all(controls.values())}
    report=dict(gates=gates,integrity=integrity,assertions=sum(v for k,v in checks.items() if k!='FAILURES'),discrepancies=checks['FAILURES'],errors=errors,counts=dict(counts),owners=owners,arms={a:dict(v) for a,v in arm_totals.items()},controls={k:('PASS' if v else ('UNVERIFIED_NO_NATURAL_WITNESS' if k=='N08' and not tamper else 'FAIL')) for k,v in controls.items()},native=dict(tot),pids=pids,formal_worlds=8,control_worlds=1,private_owners=18,logical_C2_direct_same_info_alias=True,limitations=['Two fixed layouts x four rotations, no random geometry population','Single authority in-process sequential, no concurrent physical execution','No shared Draw, transfer, death, regeneration, social cognition or consciousness'])
    print(json.dumps(report,ensure_ascii=False,sort_keys=True))
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage SCORE.py INPUT.tsv RAW_DIR')
    main(Path(sys.argv[1]),Path(sys.argv[2]))

