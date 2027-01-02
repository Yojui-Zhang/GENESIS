#!/usr/bin/env python3
"""GNLE23 B1 independent raw-only history/coverage audit (no physics/replay)."""
import collections as C,hashlib,json,sys
from pathlib import Path
checks=C.Counter()
def ck(x,why):
    checks[why]+=1
    if not x: raise ValueError(why)
def u(b,o,n):
    ck(0<=o<=len(b)-n,'bounded wire field');return int.from_bytes(b[o:o+n],'little')
def fnv(b):
    h=14695981039346656037
    for v in b:h=((h^v)*1099511628211)&0xffffffffffffffff
    return h
def hashed(b):ck(len(b)>=8 and u(b,len(b)-8,8)==fnv(b[:-8]),'canonical checksum')
def identity(b,magic,i):
    hashed(b);ck(b[:4]==magic and b[4]==1 and u(b,5,8)==i and u(b,13,8)==260000+i,'nested identity')
def section(b,at):
    n=u(b,at,4);a=at+4;ck(n>=8 and a+n<=len(b)-8,'nested section');hashed(b[a:a+n]);return a,n,a+n
def find(b,tag):
    matches=[]
    for i in range(4,len(b)-12):
        if b[i:i+4]!=tag:continue
        n=u(b,i-4,4)
        if n>=12 and i+n<=len(b)-8 and u(b,i+n-8,8)==fnv(b[i:i+n-8]):matches.append((i,n))
    ck(len(matches)==1,'unique nested private wire');return matches[0]
def obs(b,o):
    f=b[o];return [f&3,(f>>2)&3,((f>>4)&3)-1,f>>6,b[o+1]-16,b[o+2]-16]
def coords(b,o):return [b[o]-12,b[o+1]-12]
P={'SCOUT':0,'EARLY':1,'GUIDE':2,'LATE':3,'NAMED':4}
ACTIVE=tuple(range(2,9)) # v10.9.1: O1 is a permanently preserved partial original, never replayed
def cutname(root,k):
    i,a,s=k;return root/f'cut{s}-{i}-{a+1}.bin'
def decode(raw,key):
    i,a,st=key;hashed(raw);ck(64<=len(raw)<=16384 and raw[:8]==b'GN23B1J1' and [u(raw,8+8*j,8) for j in range(4)]==[i,260000+i,a+1,st],'joint identity/stage')
    n,m=u(raw,40,8),u(raw,48,8);ck(56+n+m+8==len(raw),'joint exact size');b,g=raw[56:56+n],raw[56+n:56+n+m];identity(b,b'G3B1',i);identity(g,b'GGR1',i)
    at=21;sections=[]
    for _ in range(4):p,q,at=section(b,at);sections.append((p,q))
    hb,hn=sections[3];h=b[hb:hb+hn];identity(h,b'G3H1',i);N=h[21];ck(N<=128 and len(h)==30+14*N,'history native count')
    rows=[]
    for x in range(N):
        j=22+14*x;r=h[j:j+14];ck(r[0]==x+1 and r[1]<=4 and r[2] in (0,1,2,3,4,6) and r[3] in range(1,7) and 0<=r[4]<=32 and r[5]<4 and r[6]<4 and r[7]<2,'typed absolute event syntax')
        rows.append(dict(step=r[0],phase=r[1],action=r[2],fee=r[3],q=r[4],pre_dir=r[5],post_dir=r[6],moved=bool(r[7]),pre_obs=obs(r,8),post_obs=obs(r,11)))
    ck(len(b)==at+26+62+8,'manager wire');consumed=b[at+25];ck(consumed in (0,1,2),'opportunity enum');ew=b[at+26:at+57];lw=b[at+57:at+88]
    ha,hm=find(g,b'GHR1');sa,sm=find(g,b'GSR1');pa,pm=find(g,b'PL17');hand=g[ha:ha+hm];skill=g[sa:sa+sm];places=g[pa:pa+pm]
    identity(hand,b'GHR1',i);identity(skill,b'GSR1',i);identity(places,b'PL17',i)
    ck(len(hand)==31+hand[22] and hand[21]<=1 and hand[22]<=4,'hand reference layout');refs=list(hand[23:-8]);actual=[r['step'] for r in rows if r['phase']==2 and r['action'] in (3,4)];ck(refs==actual,'all/no fake absolute hand references')
    end,t=skill[21],skill[22];dest=coords(skill,23);used,graph=skill[25],skill[26];ck(len(skill)==37+5*used and used<=4 and (graph==0 or 2<=graph==used),'skill reference layout');edges=[list(skill[27+5*x:32+5*x]) for x in range(used)]
    if not end:ck(t==0 and used==graph==0 and hand[21]==0,'unformed skill not promoted')
    else:
        ck(0<end<=N and t in (1,2) and hand[21]==1,'sealed absolute skill')
        last=rows[end-1];ck(last['phase']==2 and last['action']==4 and last['pre_obs'][0]==t and last['post_obs'][0]==0 and last['post_obs'][1]==t and last['post_obs'][4:6]==dest,'actual terminal guide drop')
        effects=[];origin=None;prior=0;visited=set();linear=True;assoc=[0,0]
        def status(o,role):
            if o[2]!=0 or o[3]:return 0
            if o[0]==t and o[1]==0:return 3
            if o[0]==0 and o[1]==t:return role
            return 0
        for r in rows[:end]:
            if r['phase']!=2 or r['action'] not in (3,4):continue
            x,y=r['pre_obs'],r['post_obs'];op=r['action']
            if x[0]!=t and y[0]==t:assoc[0]=op
            if x[0]==t and y[0]==0 and y[2]==0 and y[1]==t and y[4:6]==dest:assoc[1]=op
            if x[:2]==y[:2]:continue
            if x[4:6]==dest:role=2
            else:
                if origin is None and x[2]==0 and x[1]==t and not x[0]:origin=x[4:6]
                role=1 if origin==x[4:6] else 0
            fr,to=status(x,role),status(y,role)
            if not effects and fr:visited.add(fr)
            if not role or not fr or not to or fr==to or (fr!=1 if not effects else fr!=prior) or to in visited:linear=False
            if to:visited.add(to)
            effects.append([r['step'],role,fr,to,op]);prior=to
        ck(edges==effects and graph==(len(effects) if linear and len(effects)>=2 and prior==2 else 0) and list(skill[27+5*used:29+5*used])==assoc,'independent role-edge derivation')
    ck(len(places)==30+9*places[21] and places[21]<=2,'place wire layout')
    target=g[32];ticket_count=u(g,45,4);pool=[j for j in range(625) if (g[73+j//8]>>(j%8))&1];ticket=g[32:152]+g[158:162]
    if target:
        ck(target in (1,2) and ticket_count==len(pool)>0 and g[151]<=1,'actual frozen common pool bits')
        j=pool[u(g,33,8)%ticket_count];ck(coords(g,160)==[j%25-12,j//25-12] and coords(g,158)!=coords(g,160),'same deterministic common ticket')
        ck(u(g,65,8)==fnv(g[5:21]+g[32:65]+g[158:162]+g[73:152]),'frozen ticket semantic pin')
    else:ck(ticket_count==0 and not pool and u(g,65,8)==0,'no fabricated ticket')
    return {'body':b,'guided':g,'history':h,'history_loc':(hb,hn),'manager':at,'rows':rows,'consumed':consumed,'early_open':ew[0],'late_open':lw[0],'hand':hand,'hand_loc':(ha,hm),'skill':skill,'skill_loc':(sa,sm),'places':places,'ticket':ticket,'ticket_pin':u(g,65,8),'ticket_body_pin':u(g,49,8),'ticket_count':ticket_count,'end':end,'refs':refs,'edge_refs':[e[0] for e in edges]}
def state(s):
    ck(s['r']+s['s']+s['d']==192 and 0<=s['r']<=128 and 0<=s['s']<=64 and s['remaining']==128-s['step'] and 0<=s['step']<=128 and s['draws'] in (0,1),'physical conservation/clock')
def verify_motor(c,r,birth_xy):
    x,y=c['state'],r['state'];state(x);state(y);ck(all(c[k]==r[k] for k in ('id','arm','context','action')),'one corresponding actual receipt');op=r['action'];q=r['q'];fee=r['fee'];paid=r['accepted'];phase=P[r['context']]
    ck(op in ((0,1,2) if phase==0 else (0,1,2,6) if phase in (1,3) else (0,1,2,3,4)),'legal phase motor')
    if paid:
        ck(r['code']=='PAID' and 1<=fee<=6 and y['step']==x['step']+1 and y['r']==x['r']-fee+q and y['s']==x['s']-q and y['d']==x['d']+fee and not y['guard'],'actual paid accounting')
        if op==6:ck(q==min(32,x['s'],129-x['r'])>1 and fee==1 and (x['x'],x['y'])==birth_xy and not x['hand'] and y['draws']==x['draws']+1 and x['draws']==0 and not r['moved'],'actual lawful draw')
        else:ck(q==0 and y['draws']==x['draws'],'ordinary does not mint')
        dx,dy=((0,-1),(1,0),(0,1),(-1,0))[x['dir']]
        ck(y['dir']==(x['dir']+(-1 if op==1 else 1 if op==2 else 0))%4 and y['x']==x['x']+(dx if r['moved'] else 0) and y['y']==x['y']+(dy if r['moved'] else 0),'actual pose/heading')
        ck(r['moved']==(op==0 and r['pre_obs'][2]==0) and r['pre_obs'][0]==x['hand'] and r['post_obs'][0]==y['hand'],'actual own observations')
        pick=r['pre_obs'][1] if op==3 and not x['hand'] and r['pre_obs'][2]==0 else 0;drop=x['hand'] if op==4 and not r['pre_obs'][1] and r['pre_obs'][2]==0 else 0
        ck(r['pick']==pick and r['drop']==drop and y['hand']==(pick if pick else 0 if drop else x['hand']),'actual hand effect')
    else:
        ck(r['code']!='PAID' and fee==q==r['pick']==r['drop']==0 and not r['moved'] and all(y[k]==x[k] for k in x if k!='guard') and r['pre_obs']==r['post_obs'],'unpaid refusal immutable physical')
        ck(y['guard']==(1 if r['code']=='RESOURCE' else 2 if r['code']=='ILLEGAL' and op==6 and not x['terminal'] else x['guard']),'native guard latch')
    ck(r['history_count']==c['history_count']+int(paid),'actual history accounting')
    return dict(step=y['step'],phase=phase,action=op,fee=fee,q=q,pre_dir=x['dir'],post_dir=y['dir'],moved=r['moved'],pre_obs=r['pre_obs'],post_obs=r['post_obs']) if paid else None

def main(root):
    public=(root/'public.tsv').read_bytes();ck(hashlib.sha256(public).hexdigest()=='ba5ecf289ef390ea2368be09ef94b9a2efcc175860a28ee5a742fcd7eaba9714','unchanged original eight map bytes')
    maps=[tuple(map(int,l.split('\t'))) for l in public.decode('ascii').splitlines()];ck(len(maps)==8 and [i for i,_,_ in maps]==list(range(1,9)) and len({s for _,s,_ in maps})==8 and all(0<s<=0xffffffff and t==1+(i+1)%2 for i,s,t in maps),'eight original maps');first={i:t for i,_,t in maps};seeds={i:s for i,s,_ in maps}
    paid=C.defaultdict(list);attempt=C.defaultdict(list);last={};saves={};reopens=set();cut_data={};common={};early={};guide={};named={};late={};teach=C.defaultdict(list);controls={};no_pair=set();birth=set();birth_xy={};pids=[];total=0;fees=0;denials=C.Counter();negative=False
    def ensure(k):
        if k not in last:
            i,a=k;ck(i in ACTIVE and a in (0,1) and (i,-1) in last,'actual common prefix available');paid[k]=list(paid[i,-1]);attempt[k]=list(attempt[i,-1]);last[k]=dict(last[i,-1])
    for p in (1,2,3):
        rows=[json.loads(l) for l in (root/f'p{p}.jsonl').read_text().splitlines()];ck(rows and all(r['seq']==n and r['phase']==p and r['pid']==rows[0]['pid'] for n,r in enumerate(rows,1)),'one pid ordered phase');pid=rows[0]['pid'];ck(pid not in pids,'fresh pid');pids.append(pid)
        prior=[r for r in rows if r['type']=='predecessor'];ck({(r['old_phase'],r['old_pid']) for r in prior}=={(i,pids[i-1]) for i in range(1,p)} and all(r['reaped'] for r in prior),'predecessors reaped')
        done=list(map(int,(root/f'p{p}.done').read_text().split('\t')));ck(done[0]==pid,'actual phase done pid');pending=None;pp=ff=tt=0
        for r in rows:
            t=r['type'];k=(r.get('id'),r.get('arm'));i,a=k
            if 'id' in r:ck(i in ACTIVE and a in (-1,0,1),'only original unused continuation owners')
            if t=='birth':
                ck(i in ACTIVE and i not in birth and a==-1 and r['world']==260000+i and r['seed']==seeds[i] and r['target']==first[i] and r['state']['step']==0 and r['state']['r']==128,'blank continued original owners')
                identity_key=(i,r['world']);ck(identity_key not in birth_xy,'immutable actual birth identity')
                x,y=r['state']['x'],r['state']['y'];ck(type(x) is int and type(y) is int,'actual birth coordinate')
                birth_xy[identity_key]=(x,y);birth.add(i);last[k]=r['state'];state(last[k]);continue
            if t=='commit':
                ck(pending is None,'no concurrent physical commit');ensure(k);ck(r['state']==last[k] and r['history_count']==len(paid[k]) and not last[k]['guard'],'exact actual branch prior');pending=r;continue
            if t=='receipt':
                ck(pending is not None,'receipt for one prior commit');ck((i,260000+i) in birth_xy,'actual prior owner/world birth');e=verify_motor(pending,r,birth_xy[i,260000+i]);pending=None;last[k]=r['state'];attempt[k].append(r);tt+=1
                if e is not None:paid[k].append(e);pp+=1;ff+=e['fee']
                else:denials[r['code']]+=1
                continue
            if t=='common_cut':
                ck(k not in common and a==-1 and r['state']==last[k] and r['target']==first[i],'real settled common cut');common[k]=r
                if r['early_certified']:ck(r['prepared'] and r['lawful'] and r['lower']>=0 and r['upper']>=r['lower'] and r['state']['r']>=r['upper']+1 and r['state']['remaining']>=r['steps_hi']+1 and r['q_lo']>r['upper']+1 and r['minnet_old']==r['q_lo']-r['upper']-1,'old conservative pre-cut only')
            elif t=='early_end':
                ensure(k);ck(k not in early and r['state']==last[k] and r['affirmative']==bool(a) and common[i,-1]['prepared'] and (a==0 or common[i,-1]['early_certified']),'actual distinct lawful early branch');early[k]=r
                ev=[x for x in paid[k] if x['phase']==1];ck(r['fee']==sum(x['fee'] for x in ev) and r['steps']==len(ev) and r['q']==sum(x['q'] for x in ev) and r['net']==r['q']-r['fee'] and (a or not ev),'actual early totals')
            elif t=='guide_grant':ck(r['state']==last[k] and r['target']==common[i,-1]['target'] and r['dest']==common[i,-1]['dest'] and (i,a,1) in reopens,'frozen identical guide ticket and fresh cut')
            elif t=='guide_end':
                ck(k not in guide and r['state']==last[k],'formal guide result');guide[k]=r
                ev=[x for x in attempt[k] if x['context']=='GUIDE' and x['accepted']];dest=common[i,-1]['dest'];target=first[i]
                if r['physical_complete']:ck(sum(x['pick']==target for x in ev)==1 and sum(x['drop']==target for x in ev)==1 and r['state']['hand']==0 and r['scene']['objects'][target-1]==dest,'actual guide physical completion')
                ck(not r['learned'] or r['physical_complete'] and r['mind']['nodes']>=2,'no false acquired skill')
                if a==0 and r['learned']:ck(r['legacy_compatible'],'same actual old GS16 consumption')
            elif t=='teach':
                ck((i,a,2) in reopens and r['paid']==0 and r['slot']==len(teach[k])+1,'actual no-action names');teach[k].append(r)
            elif t=='no_legal_name_pair':ck((i,a,2) in reopens and not guide[k]['name_eligible'],'actual missing legal pair');no_pair.add(k)
            elif t=='late_end':
                ck(k not in late and r['state']==last[k] and len(teach[k])==2,'settled late only after two names');late[k]=r;ev=[x for x in paid[k] if x['phase']==3]
                ck(r['fee']==sum(x['fee'] for x in ev) and r['q']==sum(x['q'] for x in ev),'actual late totals')
                if r['early_consumed']:ck(not ev and not r['opened'] and not r['life']['late_submitted'],'consumed early not granted late')
            elif t=='named_grant':ck(k in late and r['state']==last[k] and r['target']==3-first[i] and r['symbol']==teach[k][0]['symbol'] and r['dest']==teach[k][0]['point'],'pre-fixed actual later task')
            elif t=='named_end':
                ck(k not in named and r['state']==last[k] and len(teach[k])==2 and r['target']==3-first[i] and r['dest']==teach[k][0]['point'],'honest named end');named[k]=r
                ev=[x for x in attempt[k] if x['context']=='NAMED' and x['accepted']]
                if r['success']:ck(r['granted'] and sum(x['pick']==r['target'] for x in ev)==1 and sum(x['drop']==r['target'] for x in ev)==1 and r['state']['hand']==0 and r['scene']['objects'][r['target']-1]==r['dest'],'actual named physical completion')
            elif t in ('save','reopen'):
                ensure(k);key=(i,a,r['stage']);wire=cutname(root,key).read_bytes();d=decode(wire,key);ck(r['pin']==fnv(wire) and r['size']==len(wire) and r['state']==last[k] and d['rows']==paid[k] and r['history_pin']==fnv(d['history']) and r['history_bytes']==len(d['history']),'exact paid history versus actual receipts')
                ck(list(d['guided'][21:24])==[r['state']['step'],r['state']['d'],r['state']['r']],'private exact native bound clock/cost/reserve')
                if i is not None and common[i,-1]['prepared']:
                    ck(d['ticket_pin']==common[i,-1]['ticket_pin'] and d['ticket_count']==common[i,-1]['ticket_pool_count'],'actual immutable common ticket pin')
                    if a==-1:ck(d['ticket_body_pin']==fnv(d['body']),'ticket bound to common actual body')
                    else:ck(d['ticket']==cut_data[i,-1,0]['ticket'],'ticket not reranked after divergence')
                ck(r['life']['history_count']==len(d['rows'])==r['state']['step'] and sum(x['fee'] for x in d['rows'])==r['state']['d'] and sum(x['q'] for x in d['rows'])==64-r['state']['s'],'history bound to native settled balances')
                ck(all(r['mind'][f+'_pin']==fnv(d[f]) for f in ('hand','skill','places') if f!='places') and r['mind']['place_pin']==fnv(d['places']),'private snapshot pins');ck(not(r['life']['early_submitted'] and r['life']['late_submitted']) and d['consumed']==(1 if r['life']['early_submitted'] else 2 if r['life']['late_submitted'] else 0),'once opportunity bit bound')
                ck(d['consumed']==(1 if any(x['context']=='EARLY' for x in attempt[k]) else 2 if any(x['context']=='LATE' for x in attempt[k]) else 0),'actual submitted physical maintenance latch')
                if t=='save':ck(key not in saves,'unique checkpoint');saves[key]=r;cut_data[key]=d
                else:ck(key in saves and key not in reopens and r['pin']==saves[key]['pin'] and p>saves[key]['phase'] and r['state']==saves[key]['state'] and r['life']==saves[key]['life'] and r['mind']==saves[key]['mind'],'fresh same state exact canonical reopen');reopens.add(key)
            elif t=='semantic_control':ck(r['name'] not in controls and r['rejected'] and r['paid']==0 and r['original_unchanged'],'actual semantic rejection');controls[r['name']]=r
            elif t=='controls_unverified':negative=True
        ck(pending is None,'settled all motor receipts');agg=rows[-1];ck(agg['type']=='aggregate' and (tt,pp,ff)==(agg['attempts'],agg['paid'],agg['fee'])==tuple(done[1:]) and agg['private_max']<=65536 and agg['history_manager_max']<=4096,'actual aggregate/quota');total+=pp;fees+=ff
    ck(birth==set(ACTIVE) and set(birth_xy)=={(i,260000+i) for i in ACTIVE} and set(common)=={(i,-1) for i in birth} and all((i,-1,0) in saves for i in birth),'all seven continued owner common originals retained')
    expected={(i,a) for i in ACTIVE if common[i,-1]['prepared'] for a in (0,1) if a==0 or common[i,-1]['early_certified']};ck(set(early)==expected and all((i,a,1) in saves for i,a in expected),'all qualified branches and failures retained')
    ck(set(guide)=={k for k,v in early.items() if v['usable']} and all((i,a,1) in reopens and (i,a,2) in saves for i,a in guide),'all actual guide outcomes kept')
    all_learned={k for k,v in guide.items() if v['learned']};all_named={k for k,v in guide.items() if v['name_eligible']};ck({(i,a) for i,a,s in reopens if s==2}==all_learned and set(named)==set(late)==set(teach)==all_named and no_pair==all_learned-all_named and all((i,a,3) in saves for i,a in named),'all postskill fresh reopens and actual legal names')
    # Exact original continuation rosters: no renumber, omitted inactive
    # O1, and each flag independently checked against the actual settled rows.
    for filename,wanted in (
        ('PRE_GUIDE.tsv',{k for k,v in early.items() if v['usable']}),
        ('POST_GUIDE.tsv',all_named),
        ('POST_SKILL.tsv',all_learned)):
        roster=[tuple(map(int,l.split('\t'))) for l in (root/filename).read_text().splitlines()]
        ck(len(roster)==len(ACTIVE) and all(len(x)==3 for x in roster) and [x[0] for x in roster]==list(ACTIVE) and all(v in (0,1) for x in roster for v in x[1:]),'exact original O2-O8 roster')
        ck({(x[0],a) for x in roster for a in (0,1) if x[a+1]}==wanted,'roster agrees with actual outcomes')
    for k in named:
        i,a=k;d0=cut_data[i,a,2];d1=cut_data[i,a,3];ck(d0['hand']==d1['hand'] and d0['skill']==d1['skill'],'prior skill references unchanged through task')
        pl=d1['places'];ck(pl[21]==2,'two genuine named private places')
        for j,t in enumerate(teach[k]):off=22+9*j;ck(u(pl,off,4)==t['symbol'] and coords(pl,off+4)==t['point'] and list(pl[off+6:off+9])==[j,j+1,1],'actual label binding persisted')
    packet=[tuple(map(int,l.split('\t'))) for l in (root/'TEACHER_PACKET.tsv').read_text().splitlines()];nrows=[l.split('\t') for l in (root/'NAMES.tsv').read_text().splitlines()];ck(len(packet)==len(nrows)==2*len(all_named)<=32,'exact independent naming roster')
    names=set()
    for (i,a,slot,x,y),n in zip(packet,nrows):
        ck(list(map(int,n[:3]))==[i,a,slot] and len(n)==4 and len(n[3]) in range(2,17) and len(n[3].encode())<=48 and n[3] not in names and n[3] not in ('未知','未命名','未知地點') and all(0x3400<=ord(c)<=0x4dbf or 0x4e00<=ord(c)<=0x9fff or 0x20000<=ord(c)<=0x2fa1f or 0x30000<=ord(c)<=0x323af for c in n[3]),'names only one response');names.add(n[3]);t=teach[i,a][slot-1];ck(t['name']==n[3] and t['point']==[x,y],'same actual public site name')
    early_draw={k for k,v in early.items() if v['q']>0};true_return={k for k in early_draw if any(x['phase']==1 and x['moved'] for x in paid[k])};early_guide={k for k in early_draw if k in guide and any(x['phase']==2 for x in paid[k])};early_complete={k for k in early_guide if guide[k]['learned']};early_preopen={k for k in early_draw if (*k,1) in reopens};early_named={k for k in early_complete if (*k,2) in reopens and k in named and named[k]['success']};legacy={k for k,v in guide.items() if k[1]==0 and v['learned'] and v['legacy_compatible']}
    # Reconstruct all planned semantic tamper bytes independently, no decoder or replay.
    expected_controls={'NONEXISTENT_REF','DRAW_AS_HAND_REF','DUPLICATE_ABSOLUTE_STEP','INCONSISTENT_Q','EARLY_AS_AVAILABLE_LATE','WRONG_OWNER_WORLD'}
    eligible_controls=sorted(k for k in early_complete if (*k,2) in reopens)
    def rehash(b,a,n):b[a+n-8:a+n]=fnv(b[a:a+n-8]).to_bytes(8,'little')
    if eligible_controls:
        ck(set(controls)==expected_controls and not negative,'all six controls on actual checkpoint');i,a=eligible_controls[0];key=(i,a,2);original=cutname(root,key).read_bytes();d=cut_data[key];n=len(d['body']);gbase=56+n;hbase=56+d['history_loc'][0];hn=d['history_loc'][1];draw=next(x['step'] for x in d['rows'] if x['action']==6)
        for name,r in controls.items():
            ck((r['id'],r['arm'])==(i,a) and r['original_pin']==fnv(original) and r['actual_draw_step']==draw and r['actual_history_count']==len(d['rows']),'deterministic genuine control origin')
            w=bytearray(original)
            if name=='NONEXISTENT_REF':o,l=d['skill_loc'];w[gbase+o+27]=len(d['rows'])+1;rehash(w,gbase+o,l);rehash(w,gbase,len(d['guided']))
            elif name=='DRAW_AS_HAND_REF':o,l=d['hand_loc'];w[gbase+o+23]=draw;rehash(w,gbase+o,l);rehash(w,gbase,len(d['guided']))
            elif name=='DUPLICATE_ABSOLUTE_STEP':w[hbase+36]=1;rehash(w,hbase,hn);rehash(w,56,n)
            elif name=='INCONSISTENT_Q':w[hbase+22+14*(draw-1)+4]-=1;rehash(w,hbase,hn);rehash(w,56,n)
            elif name=='EARLY_AS_AVAILABLE_LATE':w[56+d['manager']+25]=0;rehash(w,56,n)
            else:w[8:16]=(i+1000).to_bytes(8,'little');w[16:24]=(261000+i).to_bytes(8,'little')
            rehash(w,0,len(w));actual=(root/f'tamper-{name}.bin').read_bytes();ck(actual==w and actual!=original and fnv(actual)==r['copy_pin'],'exact semantic changed field plus ordinary checksums only')
    else:ck(not controls and negative,'natural missing control exposure honestly unknown')
    ck(total<=2048,'physical common + branches maximum');full=early_named&true_return
    gates={'A_paid_history_exact':True,'B_once_conservation':True,'C_two_early_draw_guide_activity':len({i for i,a in early_guide})>=2,'D_true_fresh_pre_guide_and_postskill':bool(early_preopen and any(s==2 for _,_,s in reopens)),'E_early_fresh_named':bool(early_named),'F_legacy_same_actual_stream':bool(legacy),'G_honest_all_cases':True,'six_semantic_controls':len(controls)==6,'genuine_full_return_draw_guide_named':bool(full)}
    out={'engineering_only':True,'gates':gates,'result':'ENGINEERING_GATES_MET' if all(gates.values()) else 'ENGINEERING_COVERAGE_INSUFFICIENT','original_fixed_generation':8,'initial_engineering_interrupted':1,'continued_formal_owners':len(birth),'replacement_samples':0,'original_batch_complete':False,'interrupted_original_owner_ids':[1],'interrupted_original_classification':'PARTIAL_NATIVE_ACTIVITY_VERIFIER_FAILURE','independent_owners':len(birth),'actual_branches':len(expected),'actual_paid':total,'actual_charge':fees,'denials':dict(denials),'pids':pids,'checks':dict(checks),'early_draw':sorted(early_draw),'true_return':sorted(true_return),'early_draw_guide_activity':sorted(early_guide),'early_guide_complete':sorted(early_complete),'early_pre_guide_fresh_reopen':sorted(early_preopen),'early_named_success':sorted(early_named),'full_return_draw_guide_named':sorted(full),'legacy_same_actual_stream':sorted(legacy),'semantic_controls':{k:v['reason'] for k,v in controls.items()},'owners':[{'id':i,'common':common[i,-1],'branches':[{'arm':a,'early':early.get((i,a)),'guide':guide.get((i,a)),'named':named.get((i,a))} for a in (0,1) if (i,a) in expected]} for i in ACTIVE],'stage_b2':'HOLD_PRIMARY_REVIEW'}
    with (root/'SCORE.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:out[k] for k in ('engineering_only','result','gates','original_fixed_generation','initial_engineering_interrupted','continued_formal_owners','replacement_samples','original_batch_complete','actual_paid','actual_charge','denials','pids','early_draw','early_guide_complete','early_named_success','full_return_draw_guide_named')},separators=(',',':')))
if __name__=='__main__':main(Path(sys.argv[1]))
