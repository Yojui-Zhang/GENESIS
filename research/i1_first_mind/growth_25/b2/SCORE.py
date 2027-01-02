#!/usr/bin/env python3
"""GNLE23 B2 independent raw-only history/coverage audit (no physics/replay)."""
import collections as C,hashlib,json,sys,random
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
    hashed(b);ck(b[:4]==magic and b[4]==1 and u(b,5,8)==i and u(b,13,8)==270000+i,'nested identity')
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
ACTIVE=tuple(range(1,49))
def cutname(root,k):
    i,a,s=k;return root/f'cut{s}-{i}-{a+1}.bin'
def decode(raw,key):
    i,a,st=key;hashed(raw);ck(64<=len(raw)<=16384 and raw[:8]==b'GN23B2J1' and [u(raw,8+8*j,8) for j in range(4)]==[i,270000+i,a+1,st],'joint identity/stage')
    n,m=u(raw,40,8),u(raw,48,8);ck(56+n+m+8==len(raw),'joint exact size');b,g=raw[56:56+n],raw[56+n:56+n+m];identity(b,b'G3B2',i);identity(g,b'GGR2',i)
    at=21;sections=[]
    for _ in range(4):p,q,at=section(b,at);sections.append((p,q))
    hb,hn=sections[3];h=b[hb:hb+hn];identity(h,b'G3H1',i);N=h[21];ck(N<=128 and len(h)==30+14*N,'history native count')
    rows=[]
    for x in range(N):
        j=22+14*x;r=h[j:j+14];ck(r[0]==x+1 and r[1]<=4 and r[2] in (0,1,2,3,4,6) and r[3] in range(1,7) and 0<=r[4]<=32 and r[5]<4 and r[6]<4 and r[7]<2,'typed absolute event syntax')
        rows.append(dict(step=r[0],phase=r[1],action=r[2],fee=r[3],q=r[4],pre_dir=r[5],post_dir=r[6],moved=bool(r[7]),pre_obs=obs(r,8),post_obs=obs(r,11)))
    ck(len(b)==at+29+62+8,'manager wire');consumed=b[at+25];diag,arrived,aborted=b[at+26:at+29];ck(consumed in (0,1,2) and diag==int(a==2) and arrived in (0,1) and aborted in (0,1) and (diag or not(arrived or aborted)),'opportunity/diagnostic enum');ew=b[at+29:at+60];lw=b[at+60:at+91]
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
    target=g[32];ticket_count=u(g,45,4);pool=[j for j in range(625) if (g[73+j//8]>>(j%8))&1];present=g[180];ck(present in (0,1),'common pair flag');common_pair=[coords(g,181),coords(g,183)] if present else None;admitted=g[181+4*present];ck(admitted in (0,1) and (present or not admitted) and (not diag or not admitted),'exact pair admit flag');ticket=g[32:152]+g[158:181+4*present]
    if target:
        ck(target in (1,2) and ticket_count==len(pool)>0 and g[151]<=1,'actual frozen common pool bits')
        j=pool[u(g,33,8)%ticket_count];ck(coords(g,160)==[j%25-12,j//25-12] and coords(g,158)!=coords(g,160),'same deterministic common ticket')
        ck(u(g,65,8)==fnv(g[5:21]+g[32:65]+g[158:162]+g[73:152]+g[162:181+4*present]),'frozen ticket semantic pin')
        ea,en=sections[1];wa,wn=sections[2];ev=b[ea:ea+en];we=b[wa:wa+wn];identity(ev,b'PCE1',i);identity(we,b'GWE1',i);ck(len(ev)==348 and len(we)==35,'actual own map/station wire')
        station={u(we,23,2),u(we,25,2)}
        def ordinary(v):return 0<=v<625 and ((ev[27+v//2]>>(4*(v%2)))&15)>=2 and v not in station
        ox,oy=coords(g,178);other=(oy+12)*25+ox+12;ck(all(ordinary(v) and v!=other for v in pool),'frozen pool remains actual own ordinary floor')
        remaining=[v for v in pool if v!=j]
        if len(remaining)>=2 and ordinary(other):
            ix=u(g,162,8)%len(remaining);iy=u(g,170,8)%(len(remaining)-1);iy+=iy>=ix
            ck(present and common_pair==[[remaining[v]%25-12,remaining[v]//25-12] for v in (ix,iy)],'exact common pair fixed rank selection')
        else:ck(not present,'no manufactured pair')
    else:ck(ticket_count==0 and not pool and u(g,65,8)==0 and not present,'no fabricated ticket')
    return {'body':b,'guided':g,'history':h,'history_loc':(hb,hn),'manager':at,'rows':rows,'consumed':consumed,'diag':diag,'arrived':arrived,'aborted':aborted,'native':b[sections[0][0]:sum(sections[0])],'common_pair':common_pair,'admitted_pair':admitted,'early_open':ew[0],'late_open':lw[0],'hand':hand,'hand_loc':(ha,hm),'skill':skill,'skill_loc':(sa,sm),'places':places,'ticket':ticket,'ticket_pin':u(g,65,8),'ticket_body_pin':u(g,49,8),'ticket_count':ticket_count,'end':end,'refs':refs,'edge_refs':[e[0] for e in edges]}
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

def rosters(root,name,expected):
    rs=[tuple(map(int,l.split('\t'))) for l in (root/name).read_text().splitlines()]
    ck(len(rs)==48 and [x[0] for x in rs]==list(ACTIVE) and all(len(x)==4 and all(v in (0,1) for v in x[1:]) for x in rs),'fixed full roster')
    ck({(x[0],a) for x in rs for a in (0,1,2) if x[a+1]}==expected,'actual roster outcomes')
def risk_bootstrap(v):
    ck(len(v)==48 and all(x in (-1,0,1) for x in v),'owner paired full denominator');rng=random.Random(2302)
    vals=sorted(sum(v[rng.randrange(48)] for _ in range(48))/48 for _ in range(10000))
    def q(p):
        x=(len(vals)-1)*p;i=int(x);return vals[i]+(vals[min(i+1,len(vals)-1)]-vals[i])*(x-i)
    return {'replicates':10000,'seed':2302,'metric':'paired_owner_risk_difference','estimate':sum(v)/48,'ci95':[q(.025),q(.975)]}
def main(root):
    maps=[tuple(map(int,l.split('\t'))) for l in (root/'public.tsv').read_text().splitlines()];ck(len(maps)==48 and [i for i,_,_ in maps]==list(ACTIVE) and len({s for _,s,_ in maps})==48 and all(0<s<=0xffffffff and t==1+(i+1)%2 for i,s,t in maps),'48 exact original maps');first={i:t for i,_,t in maps};seeds={i:s for i,s,_ in maps}
    paid=C.defaultdict(list);attempt=C.defaultdict(list);pairs=C.defaultdict(list);last={};native_last={};saves={};reopens=set();cut_data={};common={};seal={};early={};diag={};guide={};named={};late={};teach=C.defaultdict(list);comp={};no_pair=set();birth=set();birth_xy={};pids=[];total=0;fees=0;denials=C.Counter();admission=None;underqualified=False;packet_seal=None
    def ensure(k):
        if k not in last:
            i,a=k;ck(i in ACTIVE and a in (0,1,2) and (i,-1) in last,'actual common prefix available');paid[k]=list(paid[i,-1]);attempt[k]=list(attempt[i,-1]);pairs[k]=list(pairs[i,-1]);last[k]=dict(last[i,-1]);native_last[k]=native_last[i,-1]
    for p in (1,2,3):
        rows=[json.loads(l) for l in (root/f'p{p}.jsonl').read_text().splitlines()];ck(rows and all(r['seq']==n and r['phase']==p and r['pid']==rows[0]['pid'] for n,r in enumerate(rows,1)),'one pid ordered phase');pid=rows[0]['pid'];ck(pid not in pids,'fresh pid');pids.append(pid)
        prior=[r for r in rows if r['type']=='predecessor'];ck({(r['old_phase'],r['old_pid']) for r in prior}=={(i,pids[i-1]) for i in range(1,p)} and all(r['reaped'] for r in prior),'predecessors reaped')
        done=list(map(int,(root/f'p{p}.done').read_text().split('\t')));ck(done[0]==pid,'actual phase done pid');pending=None;pp=ff=tt=0
        for r in rows:
            t=r['type'];k=(r.get('id'),r.get('arm'));i,a=k
            if 'id' in r:ck(i in ACTIVE and a in (-1,0,1,2),'only original formal owners')
            if t=='birth':
                ck(i in ACTIVE and i not in birth and a==-1 and r['world']==270000+i and r['seed']==seeds[i] and r['target']==first[i] and r['state']['step']==0 and r['state']['r']==128 and r['state']['s']==64 and r['state']['d']==0,'true blank original owner');birth.add(i);last[k]=r['state'];state(last[k]);birth_xy[i]=(r['state']['x'],r['state']['y']);native_last[k]=None;continue
            if t=='commit':
                ck(pending is None,'no concurrent physical commit');ensure(k);ck(r['state']==last[k] and r['history_count']==len(paid[k]) and not last[k]['guard'] and (native_last[k] is None or r['native_pin']==native_last[k]),'exact actual branch prior');pending=r;continue
            if t=='receipt':
                ck(pending is not None and i in birth_xy,'receipt for one prior commit');e=verify_motor(pending,r,birth_xy[i]);pairs[k].append((pending,r));pending=None;last[k]=r['state'];native_last[k]=r['native_pin'];attempt[k].append(r);tt+=1
                if e is not None:paid[k].append(e);pp+=1;ff+=e['fee']
                else:denials[r['code']]+=1
                ck(not(a==2 and (r['context'] in ('LATE','NAMED') or r['action']==6)),'diagnostic never receives Draw/late/named');continue
            if t=='common_cut':
                ck(k not in common and a==-1 and r['state']==last[k] and r['target']==first[i],'real settled common cut');common[k]=r
                cert=r['prepared'] and r['lawful'] and r['lower']>=0 and r['upper']>=r['lower'] and r['state']['r']>=r['upper']+1 and r['state']['remaining']>=r['steps_hi']+1 and r['q_lo']>r['upper']+1
                ck(r['early_certified']==cert and r['low_r_certified']==(cert and r['state']['r']<=64) and (not cert or r['minnet_old']==r['q_lo']-r['upper']-1),'frozen exact B1 certificate and fixed64 only')
            elif t=='policy_seal':ck(k in common and k not in seal and r['D0_arm']==0 and r['D1_arm']==int(common[k]['early_certified']) and r['D2_arm']==int(common[k]['low_r_certified']) and not r['guide_target_visible_to_maintenance'] and not r['later_goal_visible_to_maintenance'],'pre-outcome policy alias seal');seal[k]=r
            elif t=='early_end':
                ensure(k);ck(k not in early and a in (0,1) and r['state']==last[k] and r['affirmative']==bool(a) and k[0] in first and (i,-1) in seal and common[i,-1]['prepared'] and (a==0 or common[i,-1]['early_certified']),'actual distinct lawful formal early branch');early[k]=r
                ev=[x for x in paid[k] if x['phase']==1];ck(r['fee']==sum(x['fee'] for x in ev) and r['steps']==len(ev) and r['q']==sum(x['q'] for x in ev) and r['net']==r['q']-r['fee'] and (a or not ev),'actual early totals')
            elif t in ('diagnostic_match','diagnostic_mismatch'):
                ensure(k);ck(a==2 and i not in diag and (i,1) in early and r['state']==last[k] and early[i,1]['window']['reached'],'actual diagnostic only after returned early source');diag[i]=r
                ck(not any(x['phase'] in (3,4) or x['action']==6 for x in paid[k]),'no diagnostic draw/free task')
            elif t=='guide_grant':ck(r['state']==last[k] and r['target']==common[i,-1]['target'] and r['dest']==common[i,-1]['dest'] and (i,a,1) in reopens,'frozen identical guide ticket and fresh cut')
            elif t=='guide_end':
                ck(k not in guide and r['state']==last[k],'formal guide result');guide[k]=r;ev=[x for x in attempt[k] if x['context']=='GUIDE' and x['accepted']];dest=common[i,-1]['dest'];target=first[i]
                if r['physical_complete']:ck(sum(x['pick']==target for x in ev)==1 and sum(x['drop']==target for x in ev)==1 and r['state']['hand']==0 and r['scene']['objects'][target-1]==dest,'actual guide physical completion')
                ck(not r['learned'] or r['physical_complete'] and r['mind']['nodes']>=2,'no false acquired skill');ck(r['common_pair']==common[i,-1]['common_pair'] and (not r['name_eligible'] or r['learned'] and r['actual_pair']==r['common_pair'] and r['common_pair'] is not None) and (a!=2 or not r['name_eligible'] and r['actual_pair'] is None and not r['life']['ready']),'same exact common candidate pair')
            elif t=='owner_comparable':ck(a==-1 and i not in comp and i in first,'one actual owner comparison');comp[i]=r
            elif t=='admission':ck(admission is None,'one pre-teacher admission');admission=r
            elif t=='teacher_packet_sealed':ck(packet_seal is None and r['paid_teacher_answers']==0,'one names-only packet');packet_seal=r
            elif t=='underqualified_stop':ck(not underqualified and admission is not None and not admission['go'] and r['no_new_physical_activity'],'insufficient no further actual work');underqualified=True
            elif t=='teach':ck(a in (0,1) and (i,a,2) in reopens and r['paid']==0 and r['slot']==len(teach[k])+1,'actual no-action names');teach[k].append(r)
            elif t=='no_legal_name_pair':ck((i,a,2) in reopens and not guide[k]['name_eligible'],'actual missing legal pair');no_pair.add(k)
            elif t=='late_end':
                ck(k not in late and a in (0,1) and r['state']==last[k] and len(teach[k])==2,'settled late only after two names');late[k]=r;ev=[x for x in paid[k] if x['phase']==3];ck(r['fee']==sum(x['fee'] for x in ev) and r['q']==sum(x['q'] for x in ev),'actual late totals')
                if r['early_consumed']:ck(not ev and not r['opened'] and not r['life']['late_submitted'],'consumed early not granted late')
            elif t=='named_grant':ck(k in late and r['state']==last[k] and r['target']==3-first[i] and r['symbol']==teach[k][0]['symbol'] and r['dest']==teach[k][0]['point'],'pre-fixed actual later task')
            elif t=='named_end':
                ck(k not in named and r['state']==last[k] and len(teach[k])==2 and r['target']==3-first[i] and r['dest']==teach[k][0]['point'],'honest named end');named[k]=r;ev=[x for x in attempt[k] if x['context']=='NAMED' and x['accepted']]
                if r['success']:ck(r['granted'] and sum(x['pick']==r['target'] for x in ev)==1 and sum(x['drop']==r['target'] for x in ev)==1 and r['state']['hand']==0 and r['scene']['objects'][r['target']-1]==r['dest'],'actual named physical completion')
            elif t in ('save','reopen'):
                ensure(k);key=(i,a,r['stage']);wire=cutname(root,key).read_bytes();d=decode(wire,key);ck(r['pin']==fnv(wire) and r['size']==len(wire) and r['state']==last[k] and d['rows']==paid[k] and r['history_pin']==fnv(d['history']) and r['history_bytes']==len(d['history']),'exact paid history versus actual receipts');ck(native_last[k] is None or fnv(d['native'])==native_last[k],'exact native body byte pin on cut');native_last[k]=fnv(d['native'])
                ck(list(d['guided'][21:24])==[r['state']['step'],r['state']['d'],r['state']['r']],'private exact native bound clock/cost/reserve')
                if common[i,-1]['prepared']:
                    ck(d['ticket_pin']==common[i,-1]['ticket_pin'] and d['ticket_count']==common[i,-1]['ticket_pool_count'] and d['common_pair']==common[i,-1]['common_pair'],'actual immutable common ticket pin and pair')
                    if a==-1:ck(d['ticket_body_pin']==fnv(d['body']),'ticket bound to common actual body')
                    else:ck(d['ticket']==cut_data[i,-1,0]['ticket'],'ticket not reranked after divergence')
                ck(r['life']['history_count']==len(d['rows'])==r['state']['step'] and sum(x['fee'] for x in d['rows'])==r['state']['d'] and sum(x['q'] for x in d['rows'])==64-r['state']['s'],'history bound to native settled balances')
                ck(r['mind']['hand_pin']==fnv(d['hand']) and r['mind']['skill_pin']==fnv(d['skill']) and r['mind']['place_pin']==fnv(d['places']),'private snapshot pins');ck(not(r['life']['early_submitted'] and r['life']['late_submitted']) and d['consumed']==(1 if r['life']['early_submitted'] else 2 if r['life']['late_submitted'] else 0),'once opportunity bit bound')
                ck(d['consumed']==(1 if any(x['context']=='EARLY' for x in attempt[k]) else 2 if any(x['context']=='LATE' for x in attempt[k]) else 0) and d['diag']==int(r['life']['diagnostic']) and d['arrived']==int(r['life']['diagnostic_arrived']) and d['aborted']==int(r['life']['diagnostic_aborted']),'actual submitted physical maintenance/diagnostic latch')
                if t=='save':ck(key not in saves,'unique checkpoint');saves[key]=r;cut_data[key]=d
                else:ck(key in saves and key not in reopens and r['pin']==saves[key]['pin'] and p>saves[key]['phase'] and r['state']==saves[key]['state'] and r['life']==saves[key]['life'] and r['mind']==saves[key]['mind'],'fresh same state exact canonical reopen');reopens.add(key)
        ck(pending is None,'settled all motor receipts');agg=rows[-1];ck(agg['type']=='aggregate' and (tt,pp,ff)==(agg['attempts'],agg['paid'],agg['fee'])==tuple(done[1:]) and agg['private_max']<=65536 and agg['history_manager_max']<=4096,'actual aggregate/quota');total+=pp;fees+=ff
    ck(birth==set(ACTIVE) and set(common)==set(seal)=={(i,-1) for i in birth} and all((i,-1,0) in saves for i in birth),'all 48 owner common originals retained')
    expected={(i,a) for i in ACTIVE if common[i,-1]['prepared'] for a in (0,1) if a==0 or common[i,-1]['early_certified']};ck(set(early)==expected and all((i,a,1) in saves for i,a in expected),'all distinct actual formal branches and failures')
    diagnostic_expected={i for i in ACTIVE if (i,1) in early and early[i,1]['window']['reached'] and any(x['phase']==1 and x['moved'] for x in paid[i,1])};ck(set(diag)==diagnostic_expected and all((i,2,1) in saves for i in diag),'all actual nonlocal arrived diagnostics only')
    ap=[tuple(map(int,l.split('\t'))) for l in (root/'ALIASES.tsv').read_text().splitlines()];ck(len(ap)==48 and [x[0] for x in ap]==list(ACTIVE) and all(len(x)==7 for x in ap),'full original alias roster');alias={}
    for i,d1,d2,c0,prep,cp,mis in ap:
        ck([d1,d2,c0,prep,cp,mis]==[seal[i,-1]['D1_arm'],seal[i,-1]['D2_arm'],int(i in diag),int(common[i,-1]['prepared']),int(common[i,-1]['common_pair'] is not None),int(i in diag and diag[i]['type']=='diagnostic_mismatch')],'exact pre-outcome aliases and actual diagnostic exposure');alias[i]=(0,d1,d2)
    pre={k for k,v in early.items() if v['usable']}|{(i,2) for i,v in diag.items() if v['type']=='diagnostic_match' and v['usable']};rosters(root,'PRE_GUIDE.tsv',pre);ck(set(guide)==pre and all((i,a,1) in reopens and (i,a,2) in saves for i,a in guide),'all actual guide outcomes kept')
    all_learned={k for k,v in guide.items() if k[1]!=2 and v['learned']};all_named={k for k,v in guide.items() if k[1]!=2 and v['name_eligible']};rosters(root,'POST_GUIDE.tsv',all_named);rosters(root,'POST_SKILL.tsv',all_learned)
    ck(set(comp)==set(ACTIVE),'all owner comparability retained');comparable={i for i in ACTIVE if common[i,-1]['common_pair'] is not None and all(k in all_named for k in all_learned if k[0]==i)}
    for i in ACTIVE:ck(comp[i]['comparable']==(i in comparable) and comp[i]['presealed_common_pair']==(common[i,-1]['common_pair'] is not None),'comparable includes failed guide, no site replacement')
    cp_rows=[tuple(map(int,l.split('\t'))) for l in (root/'COMPARABLE.tsv').read_text().splitlines()];ck(cp_rows==[(i,int(common[i,-1]['common_pair'] is not None),int(i in comparable)) for i in ACTIVE],'exact comparability roster')
    natural_lawful=sum(v['lawful'] for v in common.values());counts=[sum(v['prepared'] for v in common.values()),sum(x[1] for x in alias.values()),sum(x[2] for x in alias.values()),sum(x[1]!=x[2] for x in alias.values()),sum(r['common_pair'] is not None for r in common.values()),len(comparable),sum(v['type']=='diagnostic_mismatch' for v in diag.values())]
    gate_a=counts[0]>=32 and counts[1]>=12 and counts[2]>=5 and counts[3]>=5 and counts[5]>=24 and counts[6]==0
    ck(admission is not None and [admission[k] for k in ('lawful_cuts','D1_eligible','D2_eligible','decisions_differ','presealed_common_pair','common_comparable','diagnostic_mismatches')]==counts and admission['go']==gate_a and list(map(int,(root/'ADMISSION.tsv').read_text().split('\t')))==counts+[int(gate_a)],'independent Gate A, before teacher')
    if gate_a:
        ck(not underqualified and {(i,a) for i,a,s in reopens if s==2}==all_learned and set(named)==set(late)==set(teach)==all_named and no_pair==all_learned-all_named and all((i,a,3) in saves for i,a in named),'all actual postskill fresh reopens and legal names')
    else:ck(underqualified and not named and not late and not teach and not any(s==2 for _,_,s in reopens) and not any(x['context'] in ('LATE','NAMED') for v in attempt.values() for x in v),'underqualified no further physical/teacher activity')
    for k in named:
        i,a=k;d0=cut_data[i,a,2];d1=cut_data[i,a,3];ck(d0['hand']==d1['hand'] and d0['skill']==d1['skill'] and d0['common_pair']==d1['common_pair'],'prior skill references unchanged through task');pl=d1['places'];ck(pl[21]==2,'two genuine named private places')
        for j,t in enumerate(teach[k]):off=22+9*j;ck(u(pl,off,4)==t['symbol'] and coords(pl,off+4)==t['point'] and list(pl[off+6:off+9])==[j,j+1,1],'actual owner name binding persisted')
    packet=[tuple(map(int,l.split('\t'))) for l in (root/'TEACHER_PACKET.tsv').read_text().splitlines()];nrows=[l.split('\t') for l in (root/'NAMES.tsv').read_text().splitlines()];expected_packet=[(i,s,*common[i,-1]['common_pair'][s-1]) for i in sorted({i for i,a in all_named}) for s in (1,2)] if gate_a else []
    ck(packet==expected_packet and len(packet)==len(nrows)<=96 and packet_seal and packet_seal['declarations']==len(packet),'one exact names-only shared owner packet')
    ns={};names_seen=set()
    for (i,slot,x,y),v in zip(packet,nrows):
        ck(len(v)==3 and list(map(int,v[:2]))==[i,slot] and 2<=len(v[2])<=16 and len(v[2].encode())<=48 and v[2] not in names_seen and v[2] not in ('未知','未命名','未知地點') and all(0x3400<=ord(c)<=0x4dbf or 0x4e00<=ord(c)<=0x9fff or 0x20000<=ord(c)<=0x2fa1f or 0x30000<=ord(c)<=0x323af for c in v[2]),'single independent CJK declaration');names_seen.add(v[2]);ns[i,slot]=v[2]
    for (i,a),tt in teach.items():
        for t in tt:ck(t['name']==ns[i,t['slot']] and t['point']==common[i,-1]['common_pair'][t['slot']-1] and t['symbol']==100+2*i+t['slot'],'same grounded owner labels all formal branches')
    # Independently compare actual diagnostic paid route, present native source
    # bytes and exact receipt evidence, not just recalled destination.
    matched=set();strict=[];route_effect=[];route_effect_any=[];classification=[]
    def guide_success(k):return k in guide and guide[k]['learned']
    def work_success(k):return k in named and named[k]['success']
    def resource(k):return k in guide and not guide_success(k) and guide[k]['mind']['guide_reason']=='RESOURCE' and any(r['context']=='GUIDE' and r['code']=='RESOURCE' for r in attempt[k])
    def pre_equal(x,y):return all(x['state'][k]==y['state'][k] for k in ('x','y','dir','hand')) and x['action']==y['action']
    for i in ACTIVE:
        k0=(i,0);k2=(i,alias[i][2]);kc=(i,2);actual_draw=bool((i,1) in early and early[i,1]['q']>0)
        if i in diag and diag[i]['type']=='diagnostic_match':
            r=diag[i];actual=[(c,v) for c,v in pairs[i,1] if v['context']=='EARLY'];ret=[(c,v) for c,v in actual if v['action']!=6];c0=[(c,v) for c,v in pairs[kc] if v['context']=='EARLY'];draws=[(c,v) for c,v in actual if v['action']==6]
            ck(len(ret)==len(c0)==r['matched_steps']>0 and r['actual_draw']==actual_draw and any(v['moved'] for _,v in ret),'matched actual return sequence count')
            for (x,y),(z,w) in zip(ret,c0):
                ck(all(x[t]==z[t] for t in ('action','bind','state','history_count','native_pin')) and all(y[t]==w[t] for t in ('action','accepted','code','fee','q','moved','pick','drop','pre_obs','post_obs','state','history_count','native_pin')),'matched exact native return receipt')
            ref=(root/(('source-before-draw-' if actual_draw else 'source-arrival-')+str(i)+'.bin')).read_bytes();c0file=(root/f'source-c0-{i}.bin').read_bytes();ck(ref==c0file==cut_data[i,2,1]['native'] and fnv(ref)==r['source_native_pin'] and fnv(ref)==ret[-1][1]['native_pin'] and (not draws or fnv(ref)==draws[0][0]['native_pin']),'actual identical source native bytes before Draw/no Draw');matched.add(i)
        d2success=guide_success(k2);d0success=guide_success(k0);reason='NO_STRICT_RESCUE'
        if not d0success and i in matched and guide_success(kc):route_effect_any.append(i)
        if not d0success and d2success and alias[i][2]==1 and actual_draw and i in matched:
            if guide_success(kc):route_effect.append(i);reason='ROUTE_EFFECT_POSSIBLE_C0_SUCCESS'
            elif resource(k0) and resource(kc):
                dr=[(c,r) for c,r in pairs[k2] if r['context']=='GUIDE'];cr=[(c,r) for c,r in pairs[kc] if r['context']=='GUIDE'];idx=next((n for n,(_,r) in enumerate(cr) if r['code']=='RESOURCE'),None)
                if idx is not None and idx<len(dr):
                    # Same action/relative physical contact sequence through the
                    # actual denied counterpart; no time/stock equalization.
                    prefix=all(pre_equal(x,z) and y['accepted'] and w['accepted'] and all(y[t]==w[t] for t in ('action','fee','moved','pick','drop','pre_obs','post_obs')) for (x,y),(z,w) in zip(dr[:idx],cr[:idx]))
                    (ca,rr),(cc,rc)=dr[idx],cr[idx]
                    if prefix and rr['accepted'] and pre_equal(ca,cc) and rr['pre_obs']==rc['pre_obs'] and rc['code']=='RESOURCE':
                        strict.append({'id':i,'guide_attempt_ordinal':idx+1,'C0_resource_state':cc['state'],'D2_paid_state':ca['state'],'action':rr['action'],'actual_paid_fee':rr['fee'],'C0_resource_receipt_seq':rc['seq'],'D2_paid_receipt_seq':rr['seq'],'same_prelast_actual_guide_prefix':True});reason='RESOURCE_CAUSAL_RESCUE'
        classification.append({'id':i,'classification':reason,'D0_guide':d0success,'D1_guide':guide_success((i,alias[i][1])),'D2_guide':d2success,'diagnostic':i in diag,'matched_diagnostic':i in matched,'common_comparable':i in comparable})
    signed=[int(guide_success((i,alias[i][2])))-int(guide_success((i,0))) for i in ACTIVE];gains=sum(x==1 for x in signed);loss=sum(x==-1 for x in signed);boot=risk_bootstrap(signed);strict_ids={r['id'] for r in strict};strict_named=sorted(i for i in strict_ids if work_success((i,1)) and (i,1,1) in reopens and (i,1,2) in reopens and i in comparable)
    def policy_metrics(policy):
        keys=[(i,alias[i][policy]) if common[i,-1]['prepared'] else (i,-1) for i in ACTIVE];states=[last[k] for k in keys]
        return {'guide_completed':sum(guide_success(k) for k in keys),'named_comparable':sum(work_success((i,alias[i][policy])) for i in comparable) if gate_a else None,'named_all':sum(work_success(k) for k in keys) if gate_a else None,'actual_fee_sum_policy_alias':sum(z['d'] for z in states),'actual_steps_sum_policy_alias':sum(z['step'] for z in states),'actual_final_reserve_sum':sum(z['r'] for z in states),'actual_draw_q_sum':sum(64-z['s'] for z in states),'zero_draw_count':sum(z['s']==64 for z in states),'opportunity_unused':sum(not any(r['context'] in ('EARLY','LATE') for r in attempt[k]) for k in keys),'submitted_no_draw':sum(any(r['context'] in ('EARLY','LATE') for r in attempt[k]) and states[j]['s']==64 for j,k in enumerate(keys)),'maintenance_fee_sum':sum(r['fee'] for k in keys for r in paid[k] if r['phase'] in (1,3)),'maintenance_paid_steps':sum(r['phase'] in (1,3) for k in keys for r in paid[k]),'maintenance_zero_gain_or_waste':sum(bool([r for r in paid[k] if r['phase'] in (1,3)]) and sum(r['q']-r['fee'] for r in paid[k] if r['phase'] in (1,3))<=0 for k in keys),'resource_denials':sum(any(r['code']=='RESOURCE' for r in attempt[k]) for k in keys),'terminal_count':sum(z['terminal'] for z in states),'held_count':sum(z['hand']!=0 for z in states)}
    policies={f'D{j}':policy_metrics(j) for j in range(3)}
    def contrast(u,v,domain,success):
        x=[int(success((i,alias[i][u])))-int(success((i,alias[i][v]))) for i in domain];return {'denominator':len(x),'improved':sum(z==1 for z in x),'losses':sum(z==-1 for z in x),'ties':sum(z==0 for z in x),'net':sum(x)}
    contrasts={'D1_vs_D2_guide':contrast(1,2,ACTIVE,guide_success),'D1_vs_D0_guide':contrast(1,0,ACTIVE,guide_success),'D1_vs_D2_named_common':contrast(1,2,sorted(comparable),work_success) if gate_a else None,'D2_vs_D0_named_common':contrast(2,0,sorted(comparable),work_success) if gate_a else None};b_numeric=gains>=3 and gains-loss>=2 and loss<=1 and len(strict)>=2;gate_b=b_numeric if gate_a else None;gate_c=(policies['D2']['named_comparable']>=policies['D0']['named_comparable'] and bool(strict_named)) if gate_a else None
    if not gate_a:verdict='INSUFFICIENT_VIABILITY_DISCRIMINATION'
    elif gate_b and gate_c:verdict='CANDIDATE_PRIMARY_REVIEW'
    elif gate_b:verdict='LIMITED_GUIDE_RESCUE_DOWNSTREAM_NOT_PROVEN'
    elif route_effect and not strict:verdict='ROUTE_EFFECT_NO_RESOURCE_CAUSALITY'
    else:verdict='NOT_ADOPT_CLOSE_FAMILY'
    ck(total<=48*3*128,'unique actual paid physical bound');out={'science_gate_A':gate_a,'gate_A_counts':dict(zip(('lawful_cuts','D1_eligible','D2_eligible','decisions_differ','presealed_common_pair','common_comparable','diagnostic_mismatches'),counts)),'science_gate_B':gate_b,'B_numeric_descriptive':b_numeric,'science_gate_C':gate_c,'disposition':verdict,'primary_review_required':True,'fixed_original_owners':48,'raw_lawful_scout_cuts_before_ticket':natural_lawful,'new_world_replacements':0,'actual_distinct_formal_branches':len(expected),'actual_diagnostics':len(diag),'actual_paid_unique':total,'actual_charge_unique':fees,'raw_denials':dict(denials),'pids':pids,'checks':dict(checks),'policies':policies,'paired_secondary_contrasts':contrasts,'all48_D2_D0':{'improved':gains,'losses':loss,'ties':48-gains-loss,'net':gains-loss,'bootstrap':boot},'strict_causal_rescues':strict,'strict_rescue_named_fresh':strict_named,'route_effect_possible_primary':route_effect,'route_effect_possible_all':route_effect_any,'common_comparable_ids':sorted(comparable),'classification':classification,'owners':[{'id':i,'common':common[i,-1],'alias':{'D0':0,'D1':alias[i][1],'D2':alias[i][2]},'comparison':comp[i],'diagnostic':diag.get(i),'formal':[{'arm':a,'early':early.get((i,a)),'guide':guide.get((i,a)),'named':named.get((i,a))} for a in (0,1) if (i,a) in expected],'diagnostic_guide':guide.get((i,2))} for i in ACTIVE],'next_stage':'NO_REPEAT_PRIMARY_REVIEW'}
    with (root/'SCORE.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:out[k] for k in ('science_gate_A','gate_A_counts','science_gate_B','science_gate_C','disposition','fixed_original_owners','actual_distinct_formal_branches','actual_diagnostics','actual_paid_unique','actual_charge_unique','policies','all48_D2_D0','strict_causal_rescues','strict_rescue_named_fresh')},separators=(',',':')))
if __name__=='__main__':main(Path(sys.argv[1]))
