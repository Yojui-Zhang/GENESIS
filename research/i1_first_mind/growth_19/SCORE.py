#!/usr/bin/env python3
"""GNLE17 immutable-original assessor. Reads data, prints JSON, never runs a policy or draws."""
import ast, collections, hashlib, json, struct, sys
from pathlib import Path
sys.dont_write_bytecode=True
from physics_eval import ck,fnv,ix,body,lawful,witness,replay,D
p=Path(sys.argv[1]);src=Path(__file__).resolve().parent
N=set(range(1,17));arms=(0,1,2,3,5,6,7);phases={};evt=[]
def digest(b):return hashlib.sha256(b).hexdigest()
def tab(path):return [list(map(int,s.split('\t'))) for s in path.read_text().splitlines()]
def U(buf,k,n):return int.from_bytes(buf[k:k+n],'little')
def seedcheck():
    raw=bytes.fromhex((src/'SEED_ORIGINAL.hex').read_text());ck(len(raw)==1120,'single independent draw')
    def q(i,n,w=8):return [int.from_bytes(raw[j:j+w],'big') for j in range(i,i+w*n,w)]
    sd=q(0,16);rf=raw[128:144];sw=raw[144:160];fr=q(160,16);pr=q(288,16);sites=q(416,48);cold=raw[800:864];names=q(864,32,4);tr=q(992,16)
    ck(all(len(set(a))==16 for a in (sd,fr,pr,tr)) and 0 not in names and len(set(names))==32,'seed/rank/symbol collision')
    first=set(sorted(range(16),key=fr.__getitem__)[:8]);formal=set(sorted(first,key=pr.__getitem__)[:4]+sorted(set(range(16))-first,key=pr.__getitem__)[:4])
    order=sorted(range(16),key=tr.__getitem__)
    expected=[[i+1,sd[i],1+(rf[i]&1),sw[i]&1,1 if i in first else 2,sites[3*i],*(3+(x&1) for x in cold[4*i:4*i+4]),*sites[3*i+1:3*i+3],*names[2*i:2*i+2],order.index(i),int(i in formal)] for i in range(16)]
    wire=''.join('\t'.join(map(str,row))+'\n' for row in expected).encode('ascii')
    ck((p/'maps.tsv').read_bytes()==(src/'MAPS.tsv').read_bytes()==wire,'prospective draw disagrees with actual cohort')
    ck((src/'SEEDS.sha256').read_text().splitlines()==[digest((src/f).read_bytes())+'  '+f for f in ('SEED_ORIGINAL.hex','MAPS.tsv')],'seed originals not frozen')
    defs=ast.parse((src/'DRAW.py').read_text());regs=ast.literal_eval(next(a.value for a in defs.body if isinstance(a,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='sources' for t in a.targets)))
    old=[]
    for name,n,c in regs:
        l=(src/name).read_text().splitlines();ck(len(l)==n,'prior seed register size');old.extend(int(row.split()[c]) for row in l)
    ck(len(old)==len(set(old))==1909 and set(sd).isdisjoint(old),'reused owner world');return dict(zip(range(1,17),expected))
maps=seedcheck()
for k in (1,2,3):
    r=[json.loads(s) for s in (p/f'p{k}.jsonl').read_bytes().splitlines()];ck(r and r[-1]['type']=='end','native phase unfinished')
    ck(all(e['phase']==k and e['pid']==r[0]['pid'] and e['seq']==i for i,e in enumerate(r,1)),'phase row discontinuity')
    ck(list(map(int,(p/f'p{k}.done').read_text().split()))==[r[-1][n] for n in ('pid','actions','charge','wait_ns')],'phase close evidence')
    if k>1:ck(any(e['type']=='predecessor' and e['old']==phases[k-1][0]['pid'] and e['old_phase']==k-1 and e['reaped']==1 for e in r),'previous process lifetime not closed')
    phases[k]=r;evt+=r
ck(len(set(r[0]['pid'] for r in phases.values()))==3,'not three genuine processes')
def idx(typ,*keys):
    L=[r for r in evt if r['type']==typ];out={tuple(r[t] for t in keys):r for r in L};ck(len(L)==len(out),'duplicate '+typ);return out
def owners(typ):return {o:r for (o,),r in idx(typ,'owner').items()}
birth=owners('birth');cut=owners('cut1');r1=owners('reopen1');r2=owners('reopen2');c2=owners('cut2')
ck(set(birth)==N==set(cut),'complete fixed 16')
def image(name,o,phase,pinrow=None):
    b=(p/name).read_bytes();world=birth[o]['world'];ck(58<=len(b)<=16384 and b[:7]==b'GMDEV1\x01' and U(b,7,8)==o and U(b,15,8)==world and b[23]==phase and U(b,len(b)-8,8)==fnv(b[:-8]),'wrong joint state '+name)
    req=[b[24],U(b,25,4),b[29],b[30]];off=31;part=[]
    for _ in range(5):
        n=U(b,off,4);off+=4;ck(0<n<=16384 and off+n<=len(b)-8,'component bounds');part.append(b[off:off+n]);off+=n
    ck(off==len(b)-8,'unused/short composite')
    if phase<3:ck(req==[0,0,0,0],'formal request in old checkpoint')
    if pinrow:ck([len(x) for x in part]==pinrow['bytes'] and [fnv(x) for x in part]==pinrow['pins'],'component pins vs original')
    n=part[-1];ck(n[:5]==b'PL17\x01' and U(n,5,8)==o and U(n,13,8)==world and len(n)==30+9*n[21] and U(n,len(n)-8,8)==fnv(n[:-8]),'binding snapshot')
    names=[(U(n,k,4),n[k+4]-12,n[k+5]-12,n[k+6],n[k+7],n[k+8]) for k in range(22,len(n)-8,9)]
    return part,names,req,len(b)
def branchkey(r):return r['owner'],r['label'],r['arm']
def individualkey(r):return (r['owner'],)
tr=collections.defaultdict(list);totals=collections.Counter();count=collections.Counter()
for phase,rr in phases.items():
    for n,r in enumerate(rr):
        if r['type']!='before':continue
        c,h=rr[n+1:n+3];key=branchkey(r);ck(c['type']=='commit' and h['type']=='receipt' and branchkey(c)==branchkey(h)==key,'submitted primitive has no atomic receipt')
        tr[key].append((r,c,h));totals[phase]+=h['charge'];count[phase]+=1
    ck(count[phase]==sum(r['type']=='receipt' for r in rr)==sum(r['type']=='commit' for r in rr)==rr[-1]['actions'] and totals[phase]==rr[-1]['charge'] and rr[-1]['own_max']<=65536,'phase count, cost, private capacity')
ck(sum(count.values())<=16384 and count[2]==0,'unexpected teacher physics or batch overrun')
sg=idx('grant','owner');tt=idx('teach','owner','ordinal');wits=idx('witness','owner','label')
ctrl=idx('control','owner','test');st=idx('branch_start','owner','label','arm');rs=idx('resolution','owner','label','arm');en=idx('suffix','owner','label','arm')
ck(set(st)==set(rs)==set(en),'branch lifecycle holes')
if st:ck(wits and max(r['seq'] for r in wits.values())<min(r['seq'] for r in st.values()),'reach conditions read after outcomes')
def seen(v,head):
    t=v['cells'][68:72];f=int(t[0]) if t[0]!='-' else -1
    return bytes((v['hand']|(int(t[2])<<2)|((f+1)<<4)|(int(t[1])<<6),head[0]+16,head[1]+16))
def head(pos,dir_):return (pos[0]+D[dir_][0],pos[1]+D[dir_][1])
eligible=set();dual=set();snap={};pool={};source={};mem={};reach={};max_save=0
for o in sorted(N):
    b=birth[o];ct=cut[o];m=maps[o];s=b['state'];w=b['world'];t=b['first'];k=t-1
    ck([o,b['seed'],b['ref'],b['swap'],t]==m[:5] and w==190000+o and b['names']==b['records']==b['nodes']==s['steps']==s['charge']==s['hand']==0 and s['pos']==b['start'] and not s['terminal'] and len(set(s['objects']))==2 and min(s['objects'])>=0,'not a blank matched birth')
    ops=tr[o,-1,-1];end,view,known,hist,fee=replay(b,s,b['actor'],{},ops)
    pi=[q for q in hist if q[1]==t];dr=[q for q in hist if q[2]==t];to=ct['chosen']
    moved=bool(to is not None and pi and dr and dr[-1][3]==tuple(to) and not end['hand'] and end['objects'][k]==ix(b,to)!=s['objects'][k] and end['objects'][1-k]==s['objects'][1-k])
    grew=(o,) in sg and sg[o,]['step']>0 and any(a['step']<sg[o,]['step'] for a,_,_ in ops)
    ck(ct['state']==end and ct['placed']==moved and ct['explored']==grew and ct['records']==len([q for q in hist if q[0]>=3]),'first physical learning mismatch')
    pc,nm,_,bs=image(f'cut1-{o}.bin',o,1,ct);max_save=max(max_save,bs);ck(not nm,'names present at birth cut')
    sk=pc[3];ck(sk[:5]==b'GS16\x01' and U(sk,5,8)==o and U(sk,13,8)==w and sk[21]==int(moved) and sk[22]==len(ops) and U(sk,len(sk)-8,8)==fnv(sk[:-8]),'first skill provenance')
    if ops:
        expected=bytearray(seen(ops[0][0]['view'],head(ops[0][0]['body'],ops[0][0]['view']['dir'])))
        for event,_,paid in ops:
            pos=list(event['body']);v=paid['view'];dx,dy=D[event['view']['dir']]
            if paid['move']:pos=[pos[0]+dx,pos[1]+dy]
            expected.extend(bytes(((paid['charge']<<4)|event['action'],))+seen(v,head(pos,v['dir'])))
        ck(sk[23:23+len(expected)]==expected,'old skill observations do not equal this life')
    pp=ct['pair'];pr=ct['pool'];source[o]=s['objects'][2-t];cand=[]
    if pr or pp is not None:
        ordered=lawful(known,body(b,end));ck(pr==ordered,'actor-memorized candidate pool differs from real observed legal places')
        if len(pr)>=2:
            i=m[10]%len(pr);j=m[11]%(len(pr)-1);j+=int(j>=i);cand=[pr[i],pr[j]]
        ck(pp==(cand or None),'frozen no-replacement selector')
    legal=bool(cand and len(cand)==2 and cand[0]!=cand[1] and all(end['objects'].count(ix(b,q))==0 and b['walls_stations'][ix(b,q)]=='0' and known[tuple(q)][:3]=='000' for q in cand))
    ck(ct['authority_legal_pair']==legal,'selected observed points failed truth/legal precheck')
    valid=grew and moved and ct['nodes']>0 and legal
    ck(ct['eligible']==valid and ct['ticket']==m[14]+1,'enrolment mismatch')
    if valid:eligible.add(o);pool[o]=cand
    snap[o]=(end,view,known,pc);mem[o]={}
ck(set(r1)==set(r2)==set(c2)==eligible,'missing expected true reopen or teaching stage')
def tsum(rows):return ''.join('\t'.join(map(str,r))+'\n' for r in rows).encode()
roster=sorted(eligible,key=lambda o:maps[o][14]);public=[];decs=tab(p/'teacher.reply.tsv')
ck(tab(p/'eligibility.tsv')==[[o,int(o in eligible)] for o in sorted(N)] and len(decs)==len(roster),'native qualification/teacher coverage')
for o,line in zip(roster,decs):
    m=maps[o];ct=cut[o];e=c2[o];b=birth[o];world=b['world'];pc=snap[o][3];end,view,known=snap[o][:3];gs=[]
    public.append([m[14]+1,*m[12:14],*pool[o][0],*pool[o][1]])
    ck(len(line)==5 and line[:2]==[m[14]+1,m[12]] and line[3]==m[13] and {line[2],line[4]}=={0,1},'invalid independent teacher record')
    for label,choice in enumerate((line[2],line[4])):
        n=label+1;point=pool[o][choice];word=m[12+label];teach=tt[o,n];mem[o][label]=point
        ck([teach['ordinal'],teach['symbol'],teach['candidate'],teach['point'],teach['status'],teach['step'],teach['cost']]==[n,word,choice,point,0,end['steps'],end['charge']],'native teaching not original teacher declaration')
        gs.append((word,*point,choice,n,1))
    p2,ns,_,bs=image(f'cut2-{o}.bin',o,2,e);max_save=max(max_save,bs)
    ck(p2[:4]==pc[:4] and ns==gs and r1[o]['world']==r2[o]['world']==world and r1[o]['pins']==ct['pins'] and r2[o]['pins']==e['pins'] and r1[o]['bytes']==ct['bytes'] and r2[o]['bytes']==e['bytes'],'same-world, original skill or names unrecoverable')
    ck(r1[o]['state']==r2[o]['state']==e['state']==end and r1[o]['scene']==r2[o]['scene']==ct['scene'] and r1[o]['view']==r2[o]['view']==view and r2[o]['names']==2 and r1[o]['names']==0 and e['nodes']==r2[o]['nodes']==r1[o]['nodes']==ct['nodes'] and e['skill_unchanged'] and e['world_body_unchanged'],'restart state/cost/knowledge discontinuity');snap[o]+= (p2,)
    for lab in (0,1):
        r=wits[o,lab];dest=mem[o][lab];token=3-m[4]
        ck(r['token']==token and r['dest']==dest and r['authority_target']==ix(b,dest),'foreign/unbound qualification')
        reach[o,lab]=witness(b,end,token,dest,r['code'],r['path'])
    if reach[o,0] and reach[o,1]:dual.add(o)
ck((p/'teacher.public.tsv').read_bytes()==tsum(public) and abs(sum(line[2]==0 for line in decs)*2-len(decs))<=1,'unredacted/misbound tickets or unbalanced actual naming')
ck(len(tt)==2*len(roster)<=32 and set(wits)=={(o,l) for o in roster for l in (0,1)},'extra teacher/witness')
controls=('UNKNOWN_SYMBOL','FOREIGN_OWNER','FOREIGN_WORLD','DUPLICATE','CONFLICT','TEACH_SKILL','READ_ONLY','PREMATURE')
ck(set(ctrl)=={(o,n) for o in eligible for n in controls},'missing authority control')
standards={k:v for k,v in zip(controls,(-1,-1,-1,3,4,0,0,0))}
for (o,test),r in ctrl.items():
    sx=snap[o][0];first=maps[o][12];cand=pool[o].index(mem[o][0]);sub=r['submitted_index']
    ck(r['unchanged'] and r['status']==standards[test] and (r['step'],r['cost'])==(sx['steps'],sx['charge']),'ineffective or mutating control')
    ck((r['symbol'] not in maps[o][12:14]) if test=='UNKNOWN_SYMBOL' else (r['symbol']==first),'control name not the requested negative')
    ck(sub==(cand if test=='DUPLICATE' else 1-cand if test=='CONFLICT' else -1),'control did not actually submit contrasting point')
all3=phases[3];seal=[r for r in all3 if r['type']=='pre_outcome_seal']
ck(len(seal)==1 and seal[0]['enrolled']==len(eligible) and seal[0]['witness_count']==2*len(eligible) and all(r['seq']<seal[0]['seq'] for r in wits.values()) and all(r['seq']>seal[0]['seq'] for r in st.values()),'prospective comparison selection')
runowners=eligible if len(eligible)>=12 else set()
stop=[r for r in all3 if r['type']=='gateA_stop']
ck((not stop if len(eligible)>=12 else len(stop)==1 and stop[0]['eligible']==len(eligible) and stop[0]['required']==12),'Gate A stopping rule')
ck(set(st)=={(o,l,a) for o in runowners for l in (0,1) for a in arms},'missing declared physical comparison')
out={};requests=collections.defaultdict(list)
for r in evt:
    if r['type']=='request':requests[branchkey(r)].append(r)
    if r['phase']==3:ck(r['type'] not in ('navigation','grant','demand','sites','hand_before','hand_after','teach'),'midpoint guidance during held work')
for o in sorted(runowners):
    b=birth[o];m=maps[o];sx,v,k,pc,p2=snap[o];tok=3-b['first'];srcidx=sx['objects'][tok-1]
    srcpos=(srcidx%b['size']-b['start'][0],srcidx//b['size']-b['start'][1]);ds=[sum(abs(x-y) for x,y in zip(q,srcpos)) for q in pool[o]];near=int(ds[1]<ds[0])
    for lab in (0,1):
        truth=mem[o][lab];symbol=m[12+lab];formal=lab==m[15]
        for arm in arms:
            k3=o,lab,arm;x,r,y=st[k3],rs[k3],en[k3];ops=tr[k3];qq=requests[k3]
            chosen={0:None,1:truth,2:mem[o][1],3:truth,5:truth,6:pool[o][lab],7:pool[o][(1-near) if lab else near]}[arm]
            exe={0:-1,1:0,2:4,3:4,5:5,6:4,7:4}[arm]
            ck(x['seq']<r['seq']<y['seq'] and x['formal']==y['formal']==formal and x['formal_life']==y['formal_life']==(formal and arm==3) and x['token']==r['token']==tok and x['symbol']==r['symbol']==y['symbol']==symbol and x['authorized'] and x['world']==b['world'] and x['state']==sx and x['view']==v and x['scene']==r2[o]['scene'] and x['pins']==r2[o]['pins'] and x['bytes']==r2[o]['bytes'] and x['private_bytes']<=65536 and x['integration_bytes']<=2048,'branch improperly initialized')
            ck(r['resolved']==chosen and r['executor']==exe and y['truth']==truth and y['goal']==chosen and r['access']==arm,'strategy did not use declared evidence')
            ck(all(r['seq']<q['seq']<y['seq'] and q['goal']==[tok,chosen] for q in qq) and all(r['seq']<a['seq']<c['seq']<h['seq']<y['seq'] for a,c,h in ops),'external/late chooser')
            if arm==0:ck(not qq and not ops and chosen is None,'B0 used unlearned name')
            if arm==1:ck(len(qq)==1 and qq[0]['op']==0 and not ops,'B1 ran a retained action')
            if chosen is not None:ck(qq and all(q['policy']==exe for q in qq),'unrecorded branch decision')
            ci=0
            for act,_,_ in ops:
                while ci+1<len(qq) and qq[ci+1]['seq']<act['seq']:ci+=1
                q=qq[ci];a=act['action']
                ck(q['seq']<act['seq'] and ((a<3 and q['op']==2) or (a>=3 and q['op']==3 and q['code']==a and q['step']==act['step'] and q['seq']+1==act['seq'])),'physical movement without prior skill decision')
            end,after,known,paid,fee=replay(b,sx,v,k,ops);held=end['hand'];other=end['objects'][2-tok]==sx['objects'][2-tok]
            correct=not held and end['objects'][tok-1]==ix(b,truth)
            local=chosen is not None and not held and end['objects'][tok-1]==ix(b,chosen)
            pick=any(z[1]==tok for z in paid);drop=any(z[2]==tok and z[3]==tuple(truth) for z in paid)
            done=bool(correct and other and pick and drop and srcidx!=ix(b,truth));cl=bool(qq and qq[-1]['op']==1);sy=cl and arm in (1,3,5)
            ck((y['state'],y['steps'],y['cost'],y['authority'],y['other_unchanged'],y['claim'],y['symbol_claim'],y['bogus_if_promoted'])==(end,len(paid),fee,correct,other,cl,sy,cl and not correct),'physical supervisor does not match native report')
            ck(y['hands']==sum(d[0]>=3 for d in paid) and y['no_effects']==sum(d[0]>=3 and not(d[1] or d[2]) for d in paid) and y['model_unchanged'] and y['skill_unchanged'] and y['places_unchanged'],'arm learning/hidden actions')
            ck(not done or (paid and paid[-1][2]==tok and paid[-1][3]==tuple(truth)),'extra paid operation after physical delivery')
            last,names,req,bs=image(f'final-{o}-{lab}-{arm}.bin',o,3)
            ck(last[2:]==p2[2:] and bs==y['final_bytes'] and req==[tok,symbol,1,(2 if sy else 1 if chosen is not None else 0)],'terminal snapshot or capability retention')
            max_save=max(max_save,bs)
            out[k3]={'delivered':done,'claimed_delivery':done and cl,'local_claim':cl,'reached_chosen':local,'grounded_claim':sy,'false_grounded':sy and not correct,'false_if_promoted':cl and not correct,'choice_correct':chosen==truth,'wrong_site':bool(pick and not correct and chosen is not None and local),'refused':chosen is None,'hands':y['hands'],'steps':len(paid),'cost':fee,'status':y['status']}
ck(set(k for k,vv in tr.items() if vv)<=({(o,-1,-1) for o in N}|set(st)),'orphan trajectories')
def summaries(group,selection):
    pairs=[(o,l) for o in sorted(group) for l in (0,1) if selection=='both' or (selection=='formal')==(l==maps[o][15])]
    ret={}
    for a in arms:
        results=[out[o,l,a] for o,l in pairs if (o,l,a) in out];tot=collections.Counter()
        for v in results:
            for k in ('delivered','claimed_delivery','reached_chosen','local_claim','false_grounded','false_if_promoted','wrong_site','refused','choice_correct','hands','steps','cost'):tot[k]+=int(v[k])
        tot['requests_in_denominator']=len(pairs);tot['executed']=len(results);tot['not_executed']=len(pairs)-len(results)
        tot['unique_owners_both_delivered']=sum(all(out.get((o,l,a),{}).get('delivered',False) for l in (0,1)) for o in group) if selection=='both' else None
        ret[a]=dict(tot)
    return ret
ap=sorted(o for o in eligible if cut[o]['explored'] and cut[o]['placed'] and o in r1 and o in r2)
A=len(ap)>=12 and sum(cut[o]['authority_legal_pair'] for o in N)>=12
G=summaries(dual,'both');n=len(dual);d=G[3].get('delivered',0);d2=G[2].get('delivered',0);both=G[3]['unique_owners_both_delivered']
necessary=sorted(o for o in dual & runowners if all(out[o,l,0]['refused'] and not out[o,l,0]['choice_correct'] and not out[o,l,0]['steps'] and out[o,l,1]['choice_correct'] and out[o,l,1]['status']=='NO_SKILL' and not out[o,l,1]['steps'] for l in (0,1)) and any(out[o,l,3]['delivered'] for l in (0,1)))
B=A and bool(n) and 100*d>=80*(2*n) and 100*(d-d2)>=25*(2*n) and 100*both>=70*n and d>=12 and len(necessary)>=8 and not any(v['false_grounded'] for (o,l,a),v in out.items() if a==3)
C=bool(eligible) and all(v['pass'] and v['unchanged'] for v in ctrl.values()) and not any(v['false_grounded'] for v in out.values())
Dgate=A and B and C
def serialize():
    return {'individuals':16,'fresh_pids':[phases[k][0]['pid'] for k in (1,2,3)],'phase_actions':dict(count),'phase_fees':dict(totals),
      'paid_exploration':sum(cut[o]['explored'] for o in N),'initial_transfers':sum(cut[o]['placed'] for o in N),'valid_dual_points':sum(cut[o]['authority_legal_pair'] for o in N),'two_true_restorations':ap,
      'first_prefix_by_owner':{o:[cut[o]['state']['steps'],cut[o]['state']['charge'],cut[o]['grant_step'],cut[o]['status']] for o in sorted(N)},
      'teaching_records':len(tt),'controls':len(ctrl),'positive_witnesses':sum(reach.values()),'qualified_owners':sorted(dual),'nonqualified_owners':sorted(N-dual),
      'primary':G,'primary_formal':summaries(dual,'formal'),'primary_alternate':summaries(dual,'alternate'),
      'all_births':summaries(N,'both'),'all_births_formal':summaries(N,'formal'),'all_births_alternate':summaries(N,'alternate'),
      'ablation_necessary_owners':necessary,'per_owner_branch_status':{o:{l:{a:out[o,l,a] for a in arms} for l in (0,1)} if o in runowners else {'not_executed':'GATE_A_STOP' if o in eligible else cut[o]['status']} for o in sorted(N)},
      'max_joint_file':max_save,'peak_private_bytes':max(rr[-1]['own_max'] for rr in phases.values()),
      'peak_integration_bytes':max((r['integration_bytes'] for r in st.values()),default=0),
      'A':A,'B_conditional_on_source_authority_audit':B,'C':C,'D_candidate_conditional_on_source_authority_audit':Dgate,
      'B4':'Merged with B3 by source-level unique-key lookup + same acquired skill; not another physical trajectory.',
      'science':'Source authority and the independent teacher must also be audited; private name mapping + previously acquired finite transport skill, not unbounded learning/general language/autonomous goals.'}
print(json.dumps(serialize(),sort_keys=True,separators=(',',':')))
