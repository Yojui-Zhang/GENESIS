#!/usr/bin/env python3
"""GNLE25 B independent raw-only demand-maintenance and causal audit (no physics/replay)."""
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
    hashed(b);ck(b[:4]==magic and b[4]==1 and u(b,5,8)==i and u(b,13,8)==300000+i,'nested identity')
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
P={'SCOUT':0,'GUIDE':2,'LATE':3,'FIRST':4,'DEMAND':5,'SECOND':6}
ACTIVE=tuple(range(1,25))
def cutname(root,k):
    i,a,s=k;return root/f'cut{s}-{i}-{a+1}.bin'
def decode_job(raw):
    ck(len(raw)==82 and raw[0]<=2 and raw[1]<=3 and all(v<=1 for v in raw[2:6]),'job wire syntax')
    def i32(at):return int.from_bytes(raw[at:at+4],'little',signed=True)
    pts=[[[i32(6+16*j+8*k),i32(10+16*j+8*k)] for k in range(2)] for j in range(3)]
    out=dict(zip(('id','mask','granted','ended','satisfied','refused'),[raw[0],raw[1],*[bool(v) for v in raw[2:6]]]))
    out.update(zip(('dests','start_positions','end_positions'),pts))
    out.update((key,i32(54+4*j)) for j,key in enumerate(('start_step','start_cost','start_r','end_step','end_cost','end_r','end_hand')))
    return out
def decode(raw,key):
    i,a,st=key;hashed(raw);ck(64<=len(raw)<=16384 and raw[:8]==b'GN25B0J1' and [u(raw,8+8*j,8) for j in range(4)]==[i,300000+i,a+1,st],'joint identity/stage')
    n,m=u(raw,40,8),u(raw,48,8);ck(56+n+m+8==len(raw),'joint exact size');b,g=raw[56:56+n],raw[56+n:56+n+m];identity(b,b'G5B2',i);identity(g,b'GGR6',i)
    at=21;sections=[]
    for _ in range(4):p,q,at=section(b,at);sections.append((p,q))
    hb,hn=sections[3];h=b[hb:hb+hn];identity(h,b'G5H2',i);N=h[21];ck(N<=128 and len(h)==30+14*N,'history native count')
    rows=[]
    for x in range(N):
        j=22+14*x;r=h[j:j+14];ck(r[0]==x+1 and r[1]<=6 and r[2] in (0,1,2,3,4,6) and r[3] in range(1,7) and 0<=r[4]<=32 and r[5]<4 and r[6]<4 and r[7]<2,'typed absolute event syntax')
        rows.append(dict(step=r[0],phase=r[1],action=r[2],fee=r[3],q=r[4],pre_dir=r[5],post_dir=r[6],moved=bool(r[7]),pre_obs=obs(r,8),post_obs=obs(r,11)))
    ck(len(b)==at+307,'continuing manager wire');ph=b[at];consumed=b[at+25];ew=b[at+26:at+57];lw=b[at+57:at+88];jobs_used=b[at+88]
    ck(ph<=15 and consumed in (0,2,3) and jobs_used<=2 and not ew[1] and u(ew,26,4)==0,'old late-only window, bounded jobs')
    dw=b[at+253:at+284];diag,closed,abort=b[at+284:at+287];ck(all(x<=1 for x in (diag,closed,abort)) and not(closed and abort) and (diag or not(closed or abort)),'actual diagnostic flags');ck(diag==int(a==2),'diagnostic branch type')
    jobs=[decode_job(b[at+89+82*j:at+171+82*j]) for j in range(2)]
    ck([q['id'] for q in jobs]==[j+1 if j<jobs_used else 0 for j in range(2)],'monotone job identifiers')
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
    present=g[162];ck(present in (0,1),'two sites flag')
    pair=[coords(g,163),coords(g,165)] if present else None
    p=163+4*present
    named=bool(g[p]);ck(g[p]<=1 and g[p+13]<=1,'original named state')
    p+=14+4*g[p+13]
    joint=bool(g[p]);dep=bool(g[p+1]);reason=g[p+2];syms=[u(g,p+3,4),u(g,p+7,4)];dests=[coords(g,p+11),coords(g,p+13)]
    ck(g[p]<=1 and g[p+1]<=1 and g[p+26]<=1,'joint wire flags')
    ck(ha==p+27+4*g[p+26]+4,'joint private section alignment')
    ck(named==bool(jobs_used) and joint==(jobs_used==2),'private grants match authority')
    ck(not joint or syms[0]!=syms[1] and dests==jobs[1]['dests'],'same whole second grant')
    ck(ph!=10 or jobs_used in (1,2) and jobs[jobs_used-1]['satisfied'] and jobs[jobs_used-1]['ended'],'quiescent only after actual completion')
    return {'body':b,'guided':g,'history':h,'rows':rows,'consumed':consumed,'phase':ph,'jobs_used':jobs_used,'jobs':jobs,'native':b[sections[0][0]:sum(sections[0])],'hand':hand,'skill':skill,'places':places,'pair':pair,'joint':joint,'dependency':dep,'joint_reason':reason,'joint_symbols':syms,'joint_dests':dests,'assoc':list(skill[-10:-8]),'demand_raw':dw,'manager':at,'diagnostic':diag,'diagnostic_closed':closed,'diagnostic_abort':abort}
def state(s):
    ck(s['r']+s['s']+s['d']==192 and 0<=s['r']<=128 and 0<=s['s']<=64 and s['remaining']==128-s['step'] and 0<=s['step']<=128 and s['draws'] in (0,1),'physical conservation/clock')
def verify_motor(c,r,birth_xy):
    x,y=c['state'],r['state'];state(x);state(y);ck(all(c[k]==r[k] for k in ('id','arm','context','action')),'one corresponding actual receipt');op=r['action'];q=r['q'];fee=r['fee'];paid=r['accepted'];phase=P[r['context']]
    ck(op in ((0,1,2) if phase==0 else (0,1,2,6) if phase in (3,5) else (0,1,2,3,4)),'legal phase motor')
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

def rows_tsv(path):
    return [l.split('\t') for l in path.read_text().splitlines()]
def roster(root,name,exp):
    q=[tuple(map(int,r)) for r in rows_tsv(root/name)]
    ck([i for i,v in q]==list(ACTIVE) and all(v in (0,1) for i,v in q) and {i for i,v in q if v}==exp,'exact fixed 24 roster')
def actual_mask(scene,dests):
    ck(scene['seen']==[1,1],'actual known both objects at settled cut')
    return sum(1<<k for k in (0,1) if scene['objects'][k]==dests[k])
def unmet(scene,dests,hand):
    return [k+1 for k in (0,1) if hand==k+1 or not scene['seen'][k] or scene['objects'][k]!=dests[k]]
def primary_reason(row,pre=None):
    s=row['state'];why=row['reason']
    if pre and pre[1]['code']=='RESOURCE' or why in ('RESOURCE','STRANDED_COST_LOWER_BOUND'):return 'RESERVE'
    if s['hand']:return 'HELD'
    if s['r']==0:return 'RESERVE_ZERO_PRECHECK'
    if s['remaining']==0 or s['terminal'] or why=='LIFE_EXHAUSTED':return 'TIME_OR_NATIVE_TERMINAL'
    if why in ('NO_KNOWN_ROUTE','NO_LEGAL_SITE','DEPENDENCY_BLOCKED','DEPENDENCY_BLOCKED_FIXED_ORDER','FIXED_BLOCKED','DEPENDENCY'):return 'PATH_OR_OCCUPANCY'
    if why in ('UNKNOWN','SKILL_UNSUPPORTED','REPEATED_NO_EFFECT'):return 'UNKNOWN_OR_SKILL'
    if row['success']:return 'SATISFIED'
    return 'AUTHORITY_OR_UNKNOWN'
def main(root):
    maps=[tuple(map(int,r)) for r in rows_tsv(root/'public.tsv')]
    ck([i for i,s,t in maps]==list(ACTIVE) and len({s for i,s,t in maps})==24 and all(0<s<=0xffffffff and t==1+(i+1)%2 for i,s,t in maps),'fixed 24 actual original maps')
    initial={i:t for i,s,t in maps};seeds={i:s for i,s,t in maps}
    paid=C.defaultdict(list);attempt=C.defaultdict(list);pairs=C.defaultdict(list);last={};native_last={};saves={};cuts={};reopened=set();compared=set();birth=set();birth_xy={};guide={};teach=C.defaultdict(list);late={};first_grant={};first={};idle={};arrivals={};seals={};reveal={};second_grant={};dm={};diagnostics={};second={};scout={};controls={};control_status={};pids=[];npaid=nfee=0;denials=C.Counter();aggs=[];packet1=packet2=None
    for phase in (1,2,3):
        rws=[json.loads(l) for l in (root/f'p{phase}.jsonl').read_text().splitlines()]
        ck(rws and all(r['seq']==n and r['phase']==phase and r['pid']==rws[0]['pid'] for n,r in enumerate(rws,1)),'one ordered actual phase')
        pid=rws[0]['pid'];ck(pid not in pids,'true fresh PIDs');pids.append(pid)
        predecessors=[r for r in rws if r['type']=='predecessor'];ck({(r['old_phase'],r['old_pid']) for r in predecessors}=={(q,pids[q-1]) for q in range(1,phase)} and all(r['reaped'] for r in predecessors),'prior processes reaped')
        done=list(map(int,(root/f'p{phase}.done').read_text().split('\t')));ck(done[0]==pid,'phase done PID');pending=None;pp=tt=ff=0
        for r in rws:
            t=r['type'];i,a=r.get('id'),r.get('arm');k=(i,a)
            if i is not None:ck(i in ACTIVE and a in (0,1,2),'no additional worlds or policies')
            if t=='birth':
                ck(phase==1 and a==0 and i not in birth and r['world']==300000+i and r['seed']==seeds[i] and r['target']==initial[i],'actual blank identity')
                x=r['state'];state(x);ck(x['step']==x['d']==x['hand']==x['draws']==x['guard']==0 and x['r']==128 and x['s']==64 and r['life']['job_count']==0,'true blank resources and no grants');birth.add(i);birth_xy[i]=(x['x'],x['y']);last[k]=x;native_last[k]=None
            elif t=='commit':
                ck(pending is None and k in last and r['state']==last[k] and r['history_count']==len(paid[k]) and not r['state']['guard'] and (native_last[k] is None or r['native_pin']==native_last[k]),'actual continuous body before commit')
                ctx=r['context'];ck((phase,ctx) in ((1,'SCOUT'),(1,'GUIDE'),(2,'LATE'),(2,'FIRST'),(3,'DEMAND'),(3,'SECOND')),'exact authority stage')
                ck(ctx!='FIRST' or i in first_grant and first_grant[i]['granted'],'first granted work only')
                ck(ctx not in ('SECOND','DEMAND') or k in second_grant and second_grant[k]['granted'] and k in reveal and (ctx!='SECOND' or k in dm),'new genuinely external grant only')
                if ctx in ('FIRST','SECOND','DEMAND'):ck(isinstance(r['source_bounds'],dict),'actual pre-action source bound evidence')
                pending=r
            elif t=='receipt':
                ck(pending is not None and (pending['id'],pending['arm'])==k,'one matched actual receipt')
                e=verify_motor(pending,r,birth_xy[i]);pairs[k].append((pending,r));pending=None;attempt[k].append(r);tt+=1;last[k]=r['state'];native_last[k]=r['native_pin']
                if e is not None:paid[k].append(e);pp+=1;ff+=r['fee']
                else:denials[r['code']]+=1
            elif t=='scout_end':
                ck(phase==1 and i not in scout and r['state']==last[k] and r['target']==initial[i],'actual scout cut');scout[i]=r
            elif t=='guide_end':
                ck(phase==1 and i not in guide and i in scout and r['state']==last[k],'true guide endpoint');guide[i]=r;ev=[x for x in attempt[k] if x['context']=='GUIDE' and x['accepted']]
                if r['physical_complete']:ck(sum(x['pick']==initial[i] for x in ev)==sum(x['drop']==initial[i] for x in ev)==1 and not r['state']['hand'] and r['scene']['objects'][initial[i]-1]==scout[i]['dest'],'actual guide pick/drop')
                ck(not r['learned'] or r['physical_complete'] and r['mind']['nodes']>=2,'actual acquired skill');ck(not r['name_eligible'] or r['learned'] and r['pair'] and r['pair'][0]!=r['pair'][1],'actual legal two sites')
            elif t=='operator1_packet':
                ck(phase==1 and packet1 is None and r['action_answers']==0,'names-only packet');packet1=r
            elif t=='teach':
                ck(phase==2 and (i,1) in reopened and guide[i]['name_eligible'] and r['paid']==0 and r['slot']==len(teach[i])+1 and r['point']==guide[i]['pair'][r['slot']-1] and r['symbol']==100+2*i+r['slot'],'actual names own points only');teach[i].append(r)
            elif t=='late_end':
                ck(phase==2 and i not in late and len(teach[i])==2 and r['state']==last[k] and r['life']['job_count']==0,'only delayed maintenance before first grant');late[i]=r
                ev=[x for x in attempt[k] if x['context']=='LATE' and x['accepted']]
                ck(r['fee']==sum(x['fee'] for x in ev) and r['q']==sum(x['q'] for x in ev) and sum(x['q']>0 for x in ev)<=1,'actual maintenance cost and source transfer')
            elif t=='first_grant':
                ck(phase==2 and i in late and i not in first_grant and r['state']==last[k] and r['target']==3-initial[i] and r['symbol']==teach[i][0]['symbol'] and r['dest']==teach[i][0]['point'],'old first named task rule, never second');first_grant[i]=r
            elif t=='first_end':
                ck(phase==2 and i not in first and i in late and r['state']==last[k] and r['target']==3-initial[i] and r['dest']==teach[i][0]['point'],'actual first outcome');first[i]=r
                j=r['job'];ev=[x for x in attempt[k] if x['context']=='FIRST' and x['accepted']]
                ck(r['granted']==bool(i in first_grant and first_grant[i]['granted'])==j['granted'],'actual first authorization')
                if r['granted']:ck(j['id']==1 and j['mask']==1<<(r['target']-1) and j['ended'] and j['satisfied']==r['success'],'first job exact single demand')
                if r['success']:ck(r['granted'] and sum(x['pick']==r['target'] for x in ev)==sum(x['drop']==r['target'] for x in ev)==1 and not r['state']['hand'] and r['scene']['seen'][r['target']-1] and r['scene']['objects'][r['target']-1]==r['dest'],'true first named result')
                ck(r['eligible']==(r['success'] and r['life']['quiescent'] and r['state']['r']>0 and not r['state']['terminal'] and not r['state']['guard'] and not r['state']['hand']) and r['life']['job_count']<=1,'no unauthorized second/revival')
            elif t=='operator2_packet':
                ck(phase==2 and packet2 is None and r['public_only'] and r['requests_before_quiescent']==0,'later packet only after all first outcomes');packet2=r
            elif t in ('save','reopen','comparison_reopen'):
                st=r['stage'];cutkey=(i,a,st) if t!='comparison_reopen' else (i,0,2)
                w=cutname(root,cutkey).read_bytes();d=decode(w,cutkey)
                ck(r['pin']==fnv(w) and r['size']==len(w),'exact retained file pin')
                if t=='comparison_reopen':
                    ck(phase==3 and a in (1,2) and i in seals and seals[i]['eligible'] and (i,0) in second and (i,a) not in compared and (i,0,2) in saves and (a!=2 or (i,1) in second and dm[i,1]['q']>0 and dm[i,1]['window']['started'] and dm[i,1]['window']['reached']),'only actual distinct precommitted branch or actual nonlocal Draw control')
                    # clone solely original physical prefix, never formal outcome
                    paid[k]=list(cuts[i,0,2]['rows']);attempt[k]=[];pairs[k]=[];last[k]=saves[i,0,2]['state'];native_last[k]=fnv(cuts[i,0,2]['native']);compared.add((i,a))
                ck(r['state']==last[k] and d['rows']==paid[k] and r['history_pin']==fnv(d['history']) and r['history_bytes']==len(d['history']) and (native_last[k] is None or fnv(d['native'])==native_last[k]),'real chronology exactly equals native receipts')
                native_last[k]=fnv(d['native']);state(r['state']);ck(list(d['guided'][21:24])==[r['state']['step'],r['state']['d'],r['state']['r']] and r['life']['job_count']==d['jobs_used'] and len(d['rows'])==r['state']['step'] and sum(x['fee'] for x in d['rows'])==r['state']['d'] and sum(x['q'] for x in d['rows'])==64-r['state']['s'],'real body/history/resource binding')
                ck([r['mind'][x+'_pin'] for x in ('hand','skill','place')]==[fnv(d[x]) for x in ('hand','skill','places')],'private exact nested pins')
                if t=='save':
                    ck(cutkey not in saves and phase==st and (st==3 or a==0),'one stage checkpoint');saves[cutkey]=r;cuts[cutkey]=d
                    if st==1:ck(d['jobs_used']==0 and not d['joint'],'no invented future job')
                    if st==2:ck(d['jobs_used']<=1 and not d['joint'] and d['jobs'][0]==first[i]['job'],'actual first job durable, second absent')
                    if st==3:
                        ck(d['jobs_used'] in (1,2) and d['jobs'][0]==cuts[i,0,2]['jobs'][0] and d['jobs'][1]==second[k]['job'],'first and second separate immutable actual grants')
                        ck(d['joint']==second[k]['granted'] and (not d['joint'] or d['dependency']==1 and d['joint_symbols']==reveal[k]['symbols']),'exact formal vs fixed branch typed goal')
                    if st>=2:ck(d['hand']==cuts[i,0,1]['hand'] and d['skill']==cuts[i,0,1]['skill'],'original learned bytes unchanged')
                    if st==3:ck(d['places']==cuts[i,0,2]['places'],'old exact names unchanged')
                elif t=='reopen':
                    ck(cutkey in saves and st==phase-1 and a==0 and (i,st) not in reopened,'genuine next process original snapshot once');reopened.add((i,st));ck(saves[cutkey]['pin']==r['pin'],'no save mutation after closure')
                    if st==2:ck(first[i]['eligible'] and r['life']['fresh_quiescent'] and r['life']['quiescent'] and d['jobs_used']==1,'fresh actual quiescent before any second request')
            elif t=='idle':
                ck(phase==3 and a==0 and i not in idle and (i,2) in reopened and r['state']==last[k] and r['exact_bytes'] and r['no_second_grant'] and r['life']['job_count']==1 and r['life']['fresh_quiescent'] and r['required_ms']==(3000 if not idle else 1000) and r['elapsed_ms']>=r['required_ms'],'actual idle unchanged wait')
                d=cuts[i,0,2];ck(r['body_pin']==fnv(d['body']) and r['guide_pin']==fnv(d['guided']),'idle before and after exact joint');idle[i]=r
            elif t=='external_goal_arrived':
                ck(phase==3 and a==0 and i in idle and i not in arrivals and r['state']==last[k] and r['one_new_external_goal'],'one actual delayed operator goal arrives before pure choice');arrivals[i]=r
            elif t=='policy_seal':
                ck(phase==3 and a==0 and i in arrivals and i not in seals and r['state']==last[k] and r['B0_arm']==0 and not r['future_work_cost_peek'],'immutable pre-outcome demand eligibility')
                state0=r['state'];e=r['source_bounds'];cert=r['unmet'] and not r['prior_consumed'] and r['late_quiet'] and r['late_paid_steps']==0 and not r['late_refused'] and 0<state0['r']<=64 and not state0['hand'] and not state0['guard'] and not state0['terminal'] and e['source'] and e['route'] and e['upper']>=0 and e['steps_hi']>=0 and state0['r']>=e['upper']+1 and state0['remaining']>=e['steps_hi']+1 and e['q_lo']>e['upper']+1 and e['q_lo']>1 and r['own_native_route']
                ck(r['eligible']==bool(cert) and r['B1_arm']==int(cert) and r['unmet']==(r['already_mask']!=3) and r['prior_consumed']==bool(cuts[i,0,2]['consumed']),'exact old certificate plus unused/low reserve and actual unmet')
                seals[i]=r
            elif t=='request_reveal':
                ck(phase==3 and i in seals and k not in reveal and (a==0 and i in idle or a in (1,2) and k in compared) and r['state']==last[k] and r['objects']==[1,2],'new operator goal only after old actual quiet cut')
                sl=1 if i%4 in (1,2) else 2;expected=[teach[i][sl-1],teach[i][2-sl]]
                ck(r['symbols']==[t['symbol'] for t in expected] and r['labels']==[t['name'] for t in expected] and r['dests']==[t['point'] for t in expected],'fixed balanced actual named request')
                ck(r['scene']==seals[i]['scene'] and r['already_mask']==seals[i]['already_mask']==actual_mask(r['scene'],r['dests']) and r['state']==seals[i]['state'],'same actual initial whole goal and satisfied mask')
                ck(r['first_memory_pins']==first[i]['memory_pins'] and r['symbols']==arrivals[i]['symbols'] and r['labels']==arrivals[i]['labels'],'same one delayed external request and old knowledge');reveal[k]=r
            elif t=='second_grant':
                ck(phase==3 and k in reveal and k not in second_grant and r['granted'] and r['life']['job_count']==2 and r['life']['demand_deciding'] and r['eligible']==seals[i]['eligible'],'real new grant before maintenance evaluate');second_grant[k]=r
            elif t=='diagnostic':
                ck(phase==3 and a==2 and k in second_grant and i not in diagnostics and r['state']==last[k],'actual C0 return diagnostic outcome');diagnostics[i]=r
            elif t=='demand_end':
                ck(phase==3 and k in second_grant and k not in dm and r['state']==last[k] and r['requested']==(a!=0) and r['eligible']==seals[i]['eligible'] and r['prior_consumed']==seals[i]['prior_consumed'],'actual one demand evaluation')
                ev=[x for x in attempt[k] if x['context']=='DEMAND'];p=[x for x in ev if x['accepted']];init=reveal[k]['state']
                ck(r['steps']==len(p) and r['fee']==sum(x['fee'] for x in p) and r['q']==sum(x['q'] for x in p) and r['net']==r['q']-r['fee'] and r['state']['r']==init['r']+r['net'] and r['state']['s']==init['s']-r['q'] and r['submitted']==bool(ev),'actual submitted, paid and conserved demand')
                ck(a or not ev and r['net']==0,'B0 no extra maintenance')
                ck(a!=2 or r['q']==0 and i in diagnostics,'C0 no draw')
                ck(not r['prior_consumed'] or not ev and not r['q'],'never a second opportunity')
                if seals[i]['already_mask']==3:ck(not ev and not r['q'],'already satisfied did not replenish')
                dm[k]=r
            elif t=='second_end':
                ck(phase==3 and k in dm and k not in second and r['state']==last[k] and r['granted']==second_grant[k]['granted'],'actual whole second result')
                ev=[x for x in attempt[k] if x['context']=='SECOND'];p=[x for x in ev if x['accepted']];start=reveal[k];sj=r['job'];m=dm[k]
                ck(r['motors']==len(ev) and r['paid']==len(p) and r['fee']==sum(x['fee'] for x in p) and not any(x['q'] or x['action']==6 for x in ev),'no new-work draw or false charge')
                ck(r['all_paid']==m['steps']+r['paid'] and r['all_fee']==m['fee']+r['fee'] and r['state']['s']==m['state']['s'] and r['state']['draws']==m['state']['draws'] and r['memory_pins']==first[i]['memory_pins'],'actual costs separate, prior memory immutable')
                ck(sj['id']==2 and sj['mask']==3 and sj['ended'] and sj['satisfied']==r['success'] and sj['dests']==start['dests'] and sj['start_positions']==start['scene']['objects'],'actual whole same demand')
                complete=not unmet(r['scene'],start['dests'],r['state']['hand']) and not r['state']['hand']
                ck(complete==r['success'],'honest whole result');second[k]=r
            elif t=='control':
                ck(phase==3 and r['name'] not in controls and r['no_native_attempt'] and r['pass'] and r['prior_pin']==r['after_pin'],'actual no-native negative control with unchanged physical/canonical bytes');controls[r['name']]=r
            elif t=='control_summary':
                ck(phase==3 and r['name'] not in control_status and r['status']==('PASS' if r['name'] in controls else 'UNVERIFIED_NO_NATURAL_CASE'),'honest exposed/missing natural control');control_status[r['name']]=r['status']
            elif t=='aggregate':
                ck(r['attempts']==tt and r['paid']==pp and r['fee']==ff and r['private_max']<=65536 and r['incremental_manager_max']<=512,'bounded actual paid count and manager');aggs.append(r)
            elif t=='predecessor':pass
            else:raise ValueError('unexpected row: '+t)
        ck(pending is None and done[1:]==[tt,pp,ff],'all actual receipts settled');npaid+=pp;nfee+=ff
    ck(birth==set(ACTIVE)==set(guide)==set(scout) and len(aggs)==3 and packet1 and packet2,'all original owners/all actual stages')
    guides={i for i,r in guide.items() if r['name_eligible']};eligible={i for i,r in first.items() if r['eligible']}
    roster(root,'GUIDE_ROSTER.tsv',guides);roster(root,'QUIESCENT_ROSTER.tsv',eligible)
    ck(set(first)==guides and {i for i,st in reopened if st==1}==guides and {i for i,st in reopened if st==2}==eligible==set(idle)==set(arrivals)==set(seals),'exact actual eligible roster')
    distinct={i for i,r in seals.items() if r['eligible']}
    diagnostics_expected={i for i in distinct if dm[i,1]['q']>0 and dm[i,1]['window']['started'] and dm[i,1]['window']['reached']}
    ck(compared=={(i,1) for i in distinct}|{(i,2) for i in diagnostics_expected} and set(diagnostics)==diagnostics_expected,'no repeated equivalent body/diagnostic without genuine returned Draw')
    ck(set(second)==set(reveal)==set(dm)=={(i,0) for i in eligible}|compared,'only genuine actual new branches')
    ck(set(saves)=={(i,0,1) for i in ACTIVE}|{(i,0,2) for i in guides}|{(i,a,3) for i,a in second},'all actual state negatives preserved')
    alias=[tuple(map(int,r)) for r in rows_tsv(root/'ALIASES.tsv')]
    ck(alias==[(i,int(i in eligible),int(i in distinct),int(i in diagnostics_expected)) for i in ACTIVE],'exact all 24 aliases')
    names=rows_tsv(root/'NAMES.tsv');packet=rows_tsv(root/'TEACHER_PACKET.tsv');ck(len(names)==len(packet)==2*len(guides)==packet1['declarations'],'one first public packet')
    ck(names==[[str(i),str(t['slot']),t['name']] for i in sorted(guides) for t in teach[i]] and packet==[[str(i),str(t['slot']),*map(str,t['point'])] for i in sorted(guides) for t in teach[i]] and len({r[2] for r in names})==len(names),'actual external name answer only')
    ck(rows_tsv(root/'REQUEST_PACKET.tsv')==[[str(i),'1','2',teach[i][0]['name'],teach[i][1]['name']] for i in sorted(eligible)],'later packet only public object identifiers and names')
    ck(rows_tsv(root/'REQUESTS.tsv')==[[str(i),str(k+1),reveal[i,0]['labels'][k]] for i in sorted(eligible) for k in (0,1)],'exact independent later typed request')
    all_controls={'NO_TASK_WHILE_IDLE','PRIOR_CONSUMED_NO_EXTRA','REPEAT_JOB2_ID','ALREADY_SATISFIED_NO_MAINTENANCE','STOPPED_HELD','STOPPED_REFUSED','STOPPED_TERMINAL','SEMANTIC_CONSUMED_REJECT'}
    ck(set(control_status)==all_controls and set(controls)<=all_controls,'all six prereg control categories including three stop subtypes')
    if 'SEMANTIC_CONSUMED_REJECT' in controls:
        o=(root/'original-consumed-body.bin').read_bytes();m=(root/'tampered-consumed-body.bin').read_bytes();hashed(o);hashed(m);at=21
        for _ in range(4):_,_,at=section(o,at)
        ck(o[at+25] in (2,3) and m[at+25]==0 and o[:at+25]==m[:at+25] and o[at+26:-8]==m[at+26:-8] and fnv(o)==controls['SEMANTIC_CONSUMED_REJECT']['prior_pin'],'only actual consumed semantic byte changed and checksum recomputed')
        ck(any(d['body']==o and any(r['phase'] in (3,5) for r in d['rows']) for d in cuts.values()),'semantic original is actual preserved checkpoint with real maintenance history')
    def actual_resource(i,a):
        return [(x,y) for x,y in pairs[i,a] if y['context']=='SECOND' and not y['accepted'] and y['code']=='RESOURCE']
    def key_before(c):return tuple(c['state'][z] for z in ('x','y','dir','hand'))+(c['action'],)
    def comparable_c0(i):
        d=diagnostics[i]
        ev1=[(c,r) for c,r in pairs[i,1] if r['context']=='DEMAND'];ev0=[(c,r) for c,r in pairs[i,2] if r['context']=='DEMAND']
        nav=[(c,r) for c,r in ev1 if r['action']!=6];draw=[(c,r) for c,r in ev1 if r['action']==6 and r['accepted']]
        ck(len(draw)==1,'one actual matched nonlocal Draw')
        ck(d['required_nav']==len(nav) and len(ev0)<=len(nav),'diagnostic never issues extra path work')
        if not d['match']:return False
        def comparable_pair(cr):
            c,r=cr;return (c['state'],c['native_pin'],c['action'],r['state'],r['native_pin'],r['pre_obs'],r['post_obs'],r['fee'],r['accepted'],r['code'])
        ck(len(nav)==len(ev0)==d['matched_nav'] and [comparable_pair(x) for x in nav]==[comparable_pair(x) for x in ev0],'actual identical native path, cost, receipt and state')
        a=(root/f'source-b1-{i}.bin').read_bytes();b=(root/f'source-c0-{i}.bin').read_bytes()
        ck(a==b and fnv(a)==d['source_pre_draw_pin']==draw[0][0]['native_pin']==ev0[-1][1]['native_pin'],'actually reached exact source pre-Draw checkpoint')
        for q in ('E','WE'):
            x=(root/f'source-b1-{q}-{i}.bin').read_bytes();y=(root/f'source-c0-{q}-{i}.bin').read_bytes();hashed(x);hashed(y);ck(x==y,'same own evidence/working evidence at actual source')
        ck(cuts[i,2,3]['diagnostic_closed']==1 and not cuts[i,2,3]['diagnostic_abort'],'matched noDraw diagnostic settled actual authority')
        return True
    counts=C.Counter();details={};totals={x:C.Counter() for x in ('B0','B1','C0')}
    for i in ACTIVE:
        f=first.get(i);g=guide[i];v=f or g
        obj={'initial_complete':bool(f and f['success']),'quiescent':i in eligible,'first_endpoint':v['state'],'first_reason':f['reason'] if f else g['mind']['guide_reason'] if not g['learned'] else 'NO_LEGAL_NAME_PAIR','first_source_bounds':f['source_bounds'] if f else g['source_bounds']}
        if f:
            denied=[(x,y) for x,y in pairs[i,0] if y['context']=='FIRST' and not y['accepted']]
            obj['first_last_predenial']=None if not denied else {'state':denied[-1][0]['state'],'source_bounds':denied[-1][0]['source_bounds'],'result':denied[-1][1]['code']}
        if i not in eligible:
            details[str(i)]=obj;continue
        a1=int(i in distinct);r0,r1=second[i,0],second[i,a1];m1=dm[i,a1];seal=seals[i]
        counts['B0_success']+=r0['success'];counts['B1_success']+=r1['success'];counts['paired_gain']+=r1['success'] and not r0['success'];counts['paired_loss']+=r0['success'] and not r1['success'];counts['paired_tie']+=r0['success']==r1['success']
        counts['B0_second_RESOURCE']+=bool(actual_resource(i,0));counts['B1_second_RESOURCE']+=bool(actual_resource(i,a1))
        counts['already_satisfied']+=seal['already_mask']==3;counts['prior_consumed_ineligible']+=seal['prior_consumed']
        for p,a in [('B0',0),('B1',a1)]+([('C0',2)] if i in diagnostics_expected else []):
            t=totals[p];r=second[i,a];m=dm[i,a];t['owners']+=1;t['success']+=r['success'];t['steps']+=r['all_paid'];t['fee']+=r['all_fee'];t['maintenance_steps']+=m['steps'];t['maintenance_fee']+=m['fee'];t['q']+=m['q'];t['net']+=m['net'];t['end_reserve']+=r['state']['r'];t['end_stock']+=r['state']['s'];t['RESOURCE']+=bool(actual_resource(i,a))
        positive=bool(a1 and m1['submitted'] and m1['steps']>0 and m1['q']>0 and m1['net']>0)
        counts['positive_real_maintenance']+=positive;counts['positive_full_joint']+=positive and r1['success'];counts['positive_but_B0_success']+=positive and r0['success']
        local=bool(a1 and m1['q']>0 and m1['window']['local']);counts['actual_local_draw']+=local
        localmatch=False
        if local:
            draw=[c for c,r in pairs[i,1] if r['context']=='DEMAND' and r['action']==6 and r['accepted']]
            ck(len(draw)==1 and m1['steps']==1 and draw[0]['state']==seal['state'] and draw[0]['native_pin']==fnv(cuts[i,0,2]['native']),'actual direct local paid Draw from exact original B0 cut')
            localmatch=True
        nonlocalmatch=comparable_c0(i) if i in diagnostics_expected else False
        if i in diagnostics_expected:counts['C0_matched']+=nonlocalmatch;counts['C0_mismatch']+=not nonlocalmatch;counts['route_only_success']+=nonlocalmatch and second[i,2]['success']
        rescue=positive and bool(actual_resource(i,0)) and r1['success'] and (localmatch or nonlocalmatch and not second[i,2]['success'])
        counts['causal_rescue']+=rescue
        diagnostic_strict=None
        if rescue:
            failed=actual_resource(i,0 if localmatch else 2)
            diagnostic_strict=any(key_before(c)==key_before(v) and y['pre_obs']==w['pre_obs'] for c,y in failed for v,w in pairs[i,1] if w['context']=='SECOND' and w['accepted'])
            counts['matched_resource_action_rescue']+=bool(diagnostic_strict)
        e=seal['source_bounds'];why='ELIGIBLE' if seal['eligible'] else 'PRIOR_USED' if seal['prior_consumed'] else 'ALREADY_MET' if not seal['unmet'] else 'OLD_LATE_NOT_QUIET' if not seal['late_quiet'] else 'R_OUTSIDE_1_64' if not 0<seal['state']['r']<=64 else 'OWN_SOURCE_OR_ROUTE_UNKNOWN' if not e['source'] or not e['route'] or not seal['own_native_route'] else 'INSUFFICIENT_CERTIFICATE'
        counts['unused_'+why]+=1
        obj.update(presealed=seal,eligibility_reason=why,formal_aliases={'B0':0,'B1':a1,'C0':2 if i in diagnostics_expected else None},positive_maintenance=positive,local_match=localmatch,nonlocal_match=nonlocalmatch,causal_rescue=rescue,matching_denied_action=diagnostic_strict)
        for label,a in [('B0',0),('B1',a1)]+([('C0',2)] if i in diagnostics_expected else []):
            r=second[i,a];denied=actual_resource(i,a);obj[label]={'demand':dm[i,a],'second_end':r,'unmet':unmet(r['scene'],reveal[i,a]['dests'],r['state']['hand']),'last_before_actual_RESOURCE':None if not denied else {'state':denied[-1][0]['state'],'source_bounds':denied[-1][0]['source_bounds'],'result':denied[-1][1]['code']}}
        details[str(i)]=obj
    A=len(eligible)>=8;B=len(distinct)>=2 and counts['positive_real_maintenance']>=2 and counts['positive_full_joint']>=1;Cgate=counts['causal_rescue']>=1
    result={'formal_owners':24,'actual_name_eligible':len(guides),'actual_first_complete':sum(r['success'] for r in first.values()),'actual_quiescent':len(eligible),'distinct_B1_eligible':len(distinct),'actual_idle_unchanged':True,'fresh_pids':pids,'total_actual_paid':npaid,'total_actual_fee':nfee,'denials':dict(denials),'counts':dict(counts),'aggregate_alias_resolved':{k:dict(v) for k,v in totals.items()},'control_status':control_status,'local_reentry':'ACTUALLY_OBSERVED' if counts['actual_local_draw'] else 'LOCAL_REENTRY_UNVERIFIED','gate':{'A':'PASS' if A else 'NOT_PASS','B':'PASS' if B else 'NOT_PASS','C':'PASS' if Cgate else 'NOT_PASS','D_no_default_upgrade':counts['paired_loss']>=counts['paired_gain']},'private_max':max(r['private_max'] for r in aggs),'incremental_manager_max':max(r['incremental_manager_max'] for r in aggs),'checks':dict(checks),'owner_details':details}
    out=root/'SCORE.json';ck(not out.exists(),'no score overwrite');data=json.dumps(result,ensure_ascii=False,indent=2)+'\n';ck(len(data.encode())<1024*1024,'bounded report');out.write_text(data)
    print(json.dumps({k:v for k,v in result.items() if k!='owner_details'},sort_keys=True))
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('SCORE.py RAW')
    main(Path(sys.argv[1]))
