#!/usr/bin/env python3
"""Frozen GNLE09 historical source -> four private capsules. Does not run an actor."""
from pathlib import Path
from hashlib import sha256
from collections import defaultdict
from struct import pack
import json,re,sys,tarfile

ARCHIVE=Path(__file__).resolve().parent.parent/"growth_11/GNLE09_RAW.tar.gz"
ARCHSHA="c76b3ba1a374dda205316c94d26f60de0a9993d5e69e2465d90ed03edd6e120a"
RAW="a189a910777994de58c58ffc8016e1513da741f64584f2ba94ce92e852b10c14"
END=3522 # first headroom event; no row after this is parsed or opened
LINES=((709,711,3041,3089),(719,727,3170,3230),(735,746,3317,3356),(763,786,3398,3476))
CHECK=(9238966548985802261,14688799393736171147,17292120562703984107,1731964848779236952)
DIR=((0,-1),(1,0),(0,1),(-1,0))
def must(b,desc):
    if not b: raise ValueError("EXPERIENCE_LINEAGE_UNQUALIFIED: "+desc)
def put(d,k,v):
    must(k not in d,"duplicate source slot"); d[k]=v
def rows(a):
    with a.extractfile("./raw.jsonl") as f:
        for i in range(1,END+1):
            l=f.readline(8192)
            must(l and len(l)<8192 and l.endswith(b'\n'),"line limit")
            typ=l.split(b'"',4)[3].decode()
            if i==END:
                must(typ=='headroom',"wrong training cutoff"); break
            yield i,typ,l
def scalar(l,k): # route by transport tags, not by any evaluator result
    m=re.search(b'"'+k.encode()+b'":(-?[0-9]+)(?:,|})',l)
    return int(m[1]) if m else None
def project(l,names):
    # Mixed-purpose raw rows have evaluator-only fields, which are never exported or accessed.
    x=json.loads(l);return {k:x[k] for k in names.split()}
def point_table(a,p,ids):
    with a.extractfile(f"./phase{p}_reply.tsv") as f:
        ans={int(k):int(v) for k,v in (l.split() for l in f) if int(k) in ids}
    with a.extractfile(f"./phase{p}_public.jsonl") as f:
        cue={scalar(l,"id"):project(l,"token reference_station reference_xy object1_xy object2_xy")
             for l in f if scalar(l,"id") in ids}
    must(set(ans)==ids==set(cue),"selected public replies/projections absent")
    return ans,cue
def local(s):
    must(len(s)==100,"lawful 5x5 packet")
    q=[]
    for i in range(0,100,4):
        w,t,o,z=[-1 if c=='-' else int(c) for c in s[i:i+4]]
        must(w in (-1,0,1) and t in (0,1,2) and o in (0,1,2) and not (t and o)
             and ((w==0 and z in (0,1,2)) or (w!=0 and z==-1 and t==o==0)),"cell")
        q.append((w,t,o,z))
    return q
def packcell(c):w,t,o,z=c;return w+1+(t<<2)+(o<<4)+((z+1)<<6)
def observe(seen,ob,cells,xy):
    d,_,_,_,ref=ob; f=DIR[d];right=DIR[(d+1)%4]
    for k,(wall,st,obj,_) in enumerate(cells):
        if wall:continue
        u,v=k//5-2,k%5-2
        loc=[xy[0]+u*f[0]+v*right[0],xy[1]+u*f[1]+v*right[1]]
        key=obj if obj else 3 if st==ref else 0
        if key:
            must(key not in seen or seen[key]==loc,"historical referent moved before first transfer")
            seen[key]=loc

def collect(a):
    births={};cues={};forks={};park={};initial={};asked={};reply={};teach={};withdraw={};phase_start={}
    meta_lines={}
    for i,typ,l in rows(a):
        if typ=='world' and scalar(l,'stage') in (1,2):
            x=project(l,"world owner native_world native_owner map stage token_index arm initial_public_hash")
            put(births,x["world"],(i,x));meta_lines[i]=l
        elif typ=='cue':
            w=scalar(l,"world")
            if w in births: put(cues,w,(i,project(l,"prefix_steps prefix_digest ob_hash halted scene")));meta_lines[i]=l
        elif typ=='initial_exposure':
            w=scalar(l,"world");put(initial,w,(i,project(l,"world owner token_index eligible request_order")));meta_lines[i]=l
        elif typ=='candidate_decision' and scalar(l,"arm")==3 and scalar(l,"request")==1:
            x=project(l,"world map owner arm token_index ordinal mask live legal definite_disagreement request")
            put(asked,x["world"],(i,x));meta_lines[i]=l
        elif typ=='fork' and scalar(l,"arm")==3:
            x=project(l,"world parent native_world owner map arm prefix_steps prefix_charge prefix_digest public_hash physical_replay_steps before_teacher_reply")
            put(forks,x["world"],(i,x));meta_lines[i]=l
        elif typ=='parked_request' and scalar(l,"arm")==3:
            x=project(l,"world parent arm request_order");put(park,x["world"],(i,x));meta_lines[i]=l
        elif typ=='teacher_committed':
            put(phase_start,scalar(l,"phase"),i);meta_lines[i]=l
        elif typ in ('teacher_reply','teach_record'):
            p,arm=scalar(l,'phase'),scalar(l,'arm')
            if (p,arm) not in ((1,0),(2,3)):continue
            keys="phase world owner arm token_index public_id point"
            if typ=='teacher_reply': keys+=" eligible condition";target=reply
            else:
                keys+=" native_world map token before_mask after_mask pick_attempts actual_first matched_transfer confirmed steps_in_context total_charge_in_context fingerprint"
                target=teach
            x=project(l,keys);put(target,x['world'],(i,x));meta_lines[i]=l
        elif typ=='withdrawal' and scalar(l,"arm")==3:
            x=project(l,"owner token_index mask confirmed fingerprint");put(withdraw,(x['owner'],x['token_index']),x)
    must(len(teach)==16 and set(teach)==set(reply) and len(initial)==len(asked)==len(forks)==len(park)==8
         and set(forks)==set(park) and set(teach)==set(initial)|set(forks) and len(withdraw)==8,"incomplete or ambiguous lineages")
    selected=set(initial)|set(forks)|set(asked)
    trip=defaultdict(list); evidence_lines={}
    for i,typ,l in rows(a):
        if typ not in ('commit','native_commit','receipt'):continue
        w=scalar(l,'world')
        if w not in selected:continue # no other arm's directed history
        keys="world native_world owner step"
        if typ=='commit':keys+=" action phase own_target public_hash ob local"
        if typ=='native_commit':keys+=" action"
        if typ=='receipt':keys+=" accepted native_accepted picked picked_id front_to_hand moved charge total after_public_hash after local"
        trip[w].append((i,typ,project(l,keys)));evidence_lines[i]=l
    ids={p:{x['public_id'] for _,x in reply.values() if x['phase']==p and x['public_id']} for p in (1,2)}
    tables={p:point_table(a,p,ids[p]) for p in (1,2)}
    grouped=defaultdict(list)
    for w,(teach_n,r) in sorted(teach.items(),key=lambda kv:kv[1][0]):
        p,o,k=r['phase'],r['owner'],r['token_index'];sym=int(r['token']);ni=o+1
        par=w if p==1 else forks[w][1]['parent']
        i0,b=births[par];cn,c=cues[par];s=c["scene"];rn,rr=reply[w];g=phase_start[p];pid=rr['public_id']
        must(b['owner']==o and b['native_owner']==ni and b['native_world']==r['native_world']==par and
             b['map']==r['map'] and b['arm']==(-1 if p==1 else -2) and b['stage']==p and b['token_index']==k and
             rr['owner']==o and rr['token_index']==k and rr['point']==r['point'] and pid==r['public_id']
             and i0<=cn<g<rn<teach_n and c['halted']==0,"foreign or out-of-order scene/reply")
        fl=0;link_lines=[i0,cn,g,rn,teach_n]
        if p==1:
            en,e=initial[w];must(cn<en<g and e['owner']==o and e['token_index']==k and e['eligible']==rr['eligible'],"initial path");link_lines.append(en)
        else:
            fl,f=forks[w];dn,d=asked[par];pn,pa=park[w]
            must(f['map']==b['map'] and f['owner']==o and f['native_world']==par and d['owner']==o and d['token_index']==k and
                 d['live']==d['legal']==d['definite_disagreement']==1 and d['mask']==r['before_mask'] and
                 cn<dn<fl<pn<g<rn and f['physical_replay_steps']==0 and f['before_teacher_reply']==1 and
                 pa['parent']==par and f['prefix_steps']==c['prefix_steps'] and f['prefix_digest']==c['prefix_digest'] and
                 f['public_hash']==c['ob_hash'],"fork does not trace B3 pre-answer actual prefix")
            link_lines.extend((dn,fl,pn))
        prefix=[z for z in trip[par] if z[0]<cn]
        suffix=[z for z in trip[w] if rn<z[0]<teach_n]
        must(len(prefix)==3*c['prefix_steps'] and len(suffix)%3==0 and bool(prefix) and
             (p==1 or len(prefix)==len(trip[par])) and len(suffix)+(len(prefix) if p==1 else 0)==len(trip[w]),
             "unbound physical acts")
        seen={};xy=[0,0];prev=None;cost=0;step=0;pick=None;cue_ob=None;cue_cells=None
        for segment,phase in ((prefix,0),(suffix,1)):
            for j in range(0,len(segment),3):
                (lc,tc,cm),(ln,tn,n),(lr,tr,rc)=segment[j:j+3];who=par if not phase else w
                must((tc,tn,tr)==('commit','native_commit','receipt') and ln==lc+1 and lr==lc+2 and
                     all(z['world']==who and z['owner']==ni and z['native_world']==par and z['step']==step for z in (cm,n,rc))
                     and n['action']==cm['action'] and cm['phase']==phase and cm['own_target']==(rr['point'] if phase else 0)
                     and rc['accepted']==rc['native_accepted']==1 and not pick,"unmatched native owner step")
                ob,after=cm['ob'],rc['after'];before,post=local(cm['local']),local(rc['local']);ac=cm['action'];d=ob[0]
                must(prev==(cm['public_hash'],ob,cm['local']) if prev else cm['public_hash']==b['initial_public_hash'] and ob[3]==128,"public continuity")
                must(ob[2]==0 and ob[3]==128-step and after[3]==ob[3]-1 and after[1]==ob[1] and after[4]==ob[4]
                     and after[0]==(d+(3 if ac==1 else 1 if ac==2 else 0))%4,"body continuity")
                observe(seen,ob,before,xy)
                if ac==0 and before[17][0]==0:xy[0]+=DIR[d][0];xy[1]+=DIR[d][1];moved=1
                else:moved=0
                must(rc['moved']==moved and rc['total']==cost+rc['charge'] and 1<=rc['charge']<=6,"movement/cost")
                if ac==3:
                    must(phase and rr['point'] in (1,2) and before[17][:3]==(0,0,rr['point']) and
                         post[17][0]==0 and post[17][2]==0 and after[2]==rr['point'] and
                         rc['picked']==rc['front_to_hand']==1 and rc['picked_id']==rr['point'] and rc['charge']==1,
                         "not actual first matched front-to-hand transfer")
                    pick=(lc,lr,cm,rc)
                else:
                    must(ac in (0,1,2) and not rc['picked'] and not rc['front_to_hand'] and not rc['picked_id'] and after[2]==0,
                         "unexpected act in history")
                observe(seen,after,post,xy);prev=(rc['after_public_hash'],after,rc['local']);cost=rc['total'];step+=1
            if phase==0:
                must(set(seen)=={1,2,3} and s['objects']==[seen[1],seen[2]] and s['station']==seen[3]
                     and s['body']==xy and s['heading']==prev[1][0] and s['reference']==prev[1][4] and s['seen']==[1,1,1]
                     and c['ob_hash']==prev[0] and (p==1 or cost==forks[w][1]['prefix_charge']),"cue not derived from own occluded sight")
                cue_ob=list(prev[1]);cue_cells=bytes(packcell(z) for z in local(prev[2]))
        must(step==r['steps_in_context'] and cost==r['total_charge_in_context'] and
             int(bool(pick))==r['pick_attempts']==r['matched_transfer']==r['confirmed']==rr['eligible'] and
             r['actual_first']==(pick[3]['picked_id'] if pick else 0),"admission or receipt mismatch")
        if pick:
            ans,proj=tables[p];pr=proj[pid]
            must(ans[pid]==rr['point'] and pr['token']==r['token'] and pr['reference_station']==s['reference'] and
                 pr['reference_xy']==s['station'] and [pr['object1_xy'],pr['object2_xy']]==s['objects'],
                 "literal independent pointing not bound to public own cue")
        else:
            must(p==1 and o==0 and k==1 and not pid and not rr['point'] and
                 sum(abs(u-v) for u,v in zip(s['objects'][0],s['station']))==sum(abs(u-v) for u,v in zip(s['objects'][1],s['station'])),
                 "unexpected non-confirmation")
        witness=sha256()
        for idx in sorted(link_lines+[q[0] for q in prefix+suffix]):
            witness.update(pack('<I',idx));witness.update((meta_lines if idx in meta_lines else evidence_lines)[idx])
        pcm,prcp=(pick[0],pick[1]) if pick else (0,0)
        pb,pa=(int(pick[2]['public_hash']),int(pick[3]['after_public_hash'])) if pick else (0,0)
        out=pack('<4B3IQ8I3Q',p,k,ni,pid,w,par,r['map'],sym,cn,fl,rn,pcm,prcp,teach_n,step,cost,int(c['ob_hash']),pb,pa)
        out+=pack('<8i5B',*s['objects'][0],*s['objects'][1],*s['station'],*s['body'],s['heading'],*s['seen'],s['reference'])
        out+=bytes(cue_ob)+cue_cells
        out+=bytes([rr['point'],r['actual_first'],r['matched_transfer'],r['confirmed'],r['before_mask'],r['after_mask'],
                    3 if pick else 255,1 if pick else 0,r['actual_first'],0,0,r['actual_first']])
        out+=pack('<Q',int(r['fingerprint']))+witness.digest()
        grouped[o].append((teach_n,k,sym,out,r))
    final={}
    for o in range(4):
        g=grouped[o]
        must(tuple(x[0] for x in g)==LINES[o] and tuple(x[1] for x in g)==(0,1,0,1) and
             g[0][2]==g[2][2] and g[1][2]==g[3][2] and g[0][2]!=g[1][2]
             and all(withdraw[o,k]['mask']==g[2+k][4]['after_mask'] for k in (0,1)) and
             int(withdraw[o,0]['fingerprint'])==int(withdraw[o,1]['fingerprint'])==int(g[-1][4]['fingerprint'])==CHECK[o],
             "incomplete owner or historical withdrawal disagreement")
        final[o+1]=b"GNLN10\x01\n"+pack('<B2Q',o+1,g[0][2],g[1][2])+bytes.fromhex(RAW)+bytes([4])+b''.join(x[3] for x in g)
        must(len(final[o+1])<=1024,"packet size")
    return final

def main():
    must(len(sys.argv)==2,"usage EXTRACT.py existing_empty_directory")
    dest=Path(sys.argv[1]);must(dest.is_dir() and not any(dest.iterdir()),"expected fresh empty output directory")
    must(ARCHIVE.stat().st_size==748577 and sha256(ARCHIVE.read_bytes()).hexdigest()==ARCHSHA,"source archive pin")
    with tarfile.open(ARCHIVE,'r:gz') as a:
        manifest=a.extractfile('./RAW.sha256').read().decode().splitlines()
        must([l.split()[0] for l in manifest if l.split()[1]=='raw.jsonl']==[RAW],"raw manifest pin")
        allpacks=collect(a)
    files=[]
    for o,b in allpacks.items():
        name=f'owner{o}.lin'
        with (dest/name).open('xb') as f:f.write(b)
        files.append(sha256(b).hexdigest()+'  '+name)
    with (dest/'LINEAGE.sha256').open('x') as f:f.write('\n'.join(files)+'\n')
    print("historical_sources=4 records=16 matched=15 natural_tie=1 last_row_read=3522 teacher_answers_new=0 native_actions_new=0")
if __name__=='__main__':main()
