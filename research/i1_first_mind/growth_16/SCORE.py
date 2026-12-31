#!/usr/bin/env python3
"""GNLE14 separate raw evaluator. No native input generation, actions, retries or model calls."""
import ast, collections, copy, functools, hashlib, json, sys
from pathlib import Path
p=Path(sys.argv[1]); src=Path(__file__).resolve().parent; rows={};files={}
def ck(ok,why):
 if not ok:raise ValueError(why)
for k in (1,2,3):
 rr=[json.loads(s) for s in (p/f'p{k}.jsonl').read_bytes().splitlines()];rows[k]=rr
 ck(rr and all(r['seq']==i+1 and r['phase']==k and r['pid']==rr[0]['pid'] for i,r in enumerate(rr)) and rr[-1]['type']=='end',f'bad phase {k} sequence')
 done=(p/f'p{k}.done').read_text().split('\t');ck(list(map(int,done))==[rr[0]['pid'],rr[-1]['actions'],rr[-1]['charge'],0],'done evidence')
 if k>1:ck(rr[0]['type']=='predecessor' and rr[0]['old']==rows[k-1][0]['pid'] and rr[0]['old_phase']==k-1 and rr[0]['reaped']==1,'earlier producer still live')
ck(len({r[0]['pid'] for r in rows.values()})==3,'same/reused process')
rr=[r for k in (1,2,3) for r in rows[k]]
def rt(t,ph=None):return [r for r in (rr if ph is None else rows[ph]) if r['type']==t]
def index(t,key,ph=None):
 a=rt(t,ph);out={key(r):r for r in a};ck(len(out)==len(a),'duplicated '+t);return out
one=lambda r:r['owner']
key=lambda r:(r['owner'],r['arm'])
births=index('birth',one,1);cuts=index('cut',one,1);reopen=index('reopened',one,2);starts=index('branch_start',key);ends=index('suffix',key)
N=set(range(1,17));ck(set(births)==set(cuts)==N,'fixed cohort')
def artifact(name):
 q=p/name;ck(q.is_file() and 0<q.stat().st_size<=16384,'snapshot size: '+name);files[name]=q.stat().st_size;return files[name]
def relidx(t,b):return (t[1]+b['start'][1])*b['size']+t[0]+b['start'][0]
def relative(z,b):return [z%b['size']-b['start'][0],z//b['size']-b['start'][1]]
def encode(t):return json.dumps(t,separators=(',',':'))
# Original prospective randomness is decoded, never regenerated.
orig=bytes.fromhex((src/'SEED_ORIGINAL.hex').read_text()); ck(len(orig)==672,'one 672-byte draw')
def words(o,n):return [int.from_bytes(orig[o+8*i:o+8*i+8],'big') for i in range(n)]
seeds=words(0,16);a=words(160,16);f=words(288,16);sites=words(416,32);ck(len(set(seeds))==len(set(a))==len(set(f))==16,'source draw collision')
rank=sorted(range(16),key=a.__getitem__);fst=set(sorted(range(16),key=f.__getitem__)[:8])
maps=[[i+1,seeds[i],1+(orig[128+i]&1),orig[144+i]&1,0 if rank.index(i)<8 else 1 if rank.index(i)<12 else 2,1+int(i not in fst),*sites[2*i:2*i+2]] for i in range(16)]
ck(maps==[list(map(int,s.split())) for s in (src/'MAPS.tsv').read_text().splitlines()],'draw binding')
for line in (src/'SEEDS.sha256').read_text().splitlines():
 h,name=line.split();ck(name in ('MAPS.tsv','SEED_ORIGINAL.hex') and hashlib.sha256((src/name).read_bytes()).hexdigest()==h,'seed hash')
tree=ast.parse((src/'DRAW.py').read_text()); registries=ast.literal_eval(next(x.value for x in tree.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='sources' for t in x.targets)))
old=[]
for name,n,col in registries:
 a=(src/name).read_text().splitlines();ck(len(a)==n,'prior source size');old.extend(int(l.split()[col]) for l in a)
ck(len(old)==len(set(old))==1845 and not set(old)&set(seeds),'prior collision')
dirs=((0,-1),(1,0),(0,1),(-1,0));laws=(((1,3,6),(6,2,4)),((5,1,3),(2,6,3)),((3,6,1),(3,1,6)),((2,2,5),(5,1,1)))
def front_idx(b,s):
 x,y=s['pos'];d=s['dir'];X=x+dirs[d][0];Y=y+dirs[d][1];n=b['size']
 return Y*n+X if 0<=X<n and 0<=Y<n and b['walls_stations'][Y*n+X]!='#' else -1
def transit(b,s,act,strict=False):
 front=front_idx(b,s);before=s['hand'];move=pick=drop=0;obs=s['objects']
 ck(not s['terminal'] and s['steps']<128,"unlawful action after halt")
 if act==0 and front>=0:s['pos']=[front%b['size'],front//b['size']];move=1
 elif act in (1,2):s['dir']=(s['dir']+(-1 if act==1 else 1))%4
 elif act==3 and front>=0 and not before and front in obs:
  pick=1+obs.index(front);obs[pick-1]=-1;s['hand']=pick;s['_pick_origin']=front
 elif act==4 and before and front>=0 and front not in obs:
  ck(b['walls_stations'][front]=='0' and front!=s.get('_pick_origin'),"out-of-protocol native drop")
  drop=before;obs[before-1]=front;s['hand']=0;s.pop('_pick_origin',None)
 s['steps']+=1;s['terminal']=(s['steps']==128 or act==5)
 if strict:ck(act in (1,2) or (act==0 and move) or (act==3 and pick) or (act==4 and drop),"witness contains nonaction")
 return move,pick,drop
def state_matches(s,record):return all(s[k]==v for k,v in record.items())
@functools.lru_cache(maxsize=64000)
def visible(n,grid,x,y,X,Y):
 if not (0<=X<n and 0<=Y<n):return False
 dx=abs(X-x);dy=abs(Y-y);sx=(X>x)-(X<x);sy=(Y>y)-(Y<y);i=j=0
 def open_(u,v):return 0<=u<n and 0<=v<n and grid[n*v+u]!='#'
 while (x,y)!=(X,Y):
  z=(2*i+1)*dy-(2*j+1)*dx
  if z==0:
   if not open_(x+sx,y) or not open_(x,y+sy):return False
   x+=sx;y+=sy;i+=1;j+=1
  elif z<0:x+=sx;i+=1
  else:y+=sy;j+=1
  if (x,y)!=(X,Y) and not open_(x,y):return False
 return True
terrain={}
def check_sight(view,b,s):
 ck((view['dir'],view['hand'],view['remaining'])==(s['dir'],s['hand'],128-s['steps']) and view['ref']==b['ref'] and view['initial']==b['state']['dir'],"own view/clock divergence")
 st=view['cells'];ck(len(st)==100,"5x5 view");n=b['size'];x,y=s['pos'];dx,dy=dirs[s['dir']];rx,ry=dirs[(s['dir']+1)%4]
 for i in range(25):
  w,station,obj,surf=st[4*i:4*i+4];f,r=i//5-2,i%5-2;X=x+dx*f+rx*r;Y=y+dy*f+ry*r
  if not visible(n,b['walls_stations'],x,y,X,Y):ck(st[4*i:4*i+4]=='-00-',"outside/occlusion leak");continue
  ck(w!='-',"lawfully visible cell falsely censored")
  z=Y*n+X;cell=b['walls_stations'][z];objtruth=s['objects'].index(z)+1 if z in s['objects'] else 0
  ck(int(w)==int(cell=='#') and int(station)==(0 if cell=='#' else int(cell)) and int(obj)==objtruth and (surf=='-' if cell=='#' else surf in '012'),"visible geometry/resource divergence")
  if cell!='#':ck(terrain.setdefault((b['owner'],z),surf)==surf,"changing surface type")
def ingest(view,body,vmap):
 dx,dy=dirs[view['dir']];rx,ry=dirs[(view['dir']+1)%4]
 for i in range(25):
  tile=view['cells'][4*i:4*i+4]
  if tile[0]!='-':
   f,r=i//5-2,i%5-2;vmap[body[0]+dx*f+rx*r,body[1]+dy*f+ry*r]=tile
def lawful_pool(known,body,excluded):
 seen={tuple(body)};q=[tuple(body)];excluded={tuple(t) for t in excluded}
 for x,y in q:
  for dx,dy in dirs:
   u=x+dx,y+dy
   if u not in seen and known.get(u,'-')[0]=='0':seen.add(u);q.append(u)
 return sorted(([x,y] for (x,y),tile in known.items() if tile[:3]=='000' and (x,y) not in excluded and any((x+dx,y+dy) in seen for dx,dy in dirs)),key=lambda t:(t[1],t[0]))
states={};seen={};acts=collections.Counter();fees=collections.Counter();phase_acts=collections.Counter();phase_fee=collections.Counter()
pending={};last={};moves=collections.defaultdict(list);actual_paths=collections.defaultdict(list);proposals={};xfers={};nonce=set();all_ctrl=[];neutral={};probestates={};valid_stages=set()
def begin(k):
 if k not in states:
  o,a=k;b=births[o]
  if a==-1:
   states[k]=copy.deepcopy(b['state']);seen[k]={};ingest(b['actor'],[0,0],seen[k]);last[k]=b['actor']
  else:
   states[k]=copy.deepcopy(cuts[o]['state']);seen[k]=dict(seen[o,-1]);last[k]=last[o,-1]
def original(k):
 d=[None,None]
 for e in moves[k[0],-1]:
  if d[e['id']-1] is None:d[e['id']-1]=e['from']
 return d
for r in rr:
 ty=r['type'];ph=r['phase']
 if ty=='control':ck(r['pass'],'native control contradicted');all_ctrl.append(r);continue
 if ty=='birth':begin((r['owner'],-1));check_sight(r['actor'],r,r['state']);continue
 if ty in ('predecessor','gateA','end','all_prefixes_sealed','no_mid_source'):continue
 if 'arm' not in r:continue
 k=key(r);o,arm=k;b=births[o];begin(k);s=states[k];known=seen[k]
 if ty=='branch_start':
  ck(ph>=2 and 0<=arm<=4 and r['state']==s and r['destination']==original(k) and r['scene']==cuts[o]['scene'] and r['records']==cuts[o]['records'],'not same physical+task cut')
  ck(r['common_actor_and_memory']<=65536 and (r['workspace'] is None if arm<3 else 0<r['workspace']<=1024),'memory attribution');continue
 if ty=='sites':
  j=r['move'];ck(ph==1 and arm==-1 and k in pending and s['hand']==r['id']==(b['first'] if j==1 else 3-b['first']) and j in (1,2) and (j==1 or b['kind']==2),'neutral selection only at scheduled real hand')
  exc=[pending[k][1]];body=relative(s['pos'][1]*b['size']+s['pos'][0],b)
  if j==2:exc.append(moves[k][0]['from'])
  eligible=lawful_pool(known,body,exc);draw=b['selectors'][j-1];selected=eligible[draw%len(eligible)] if eligible else None
  ck(r['draw']==draw and r['pool']==eligible and r['chosen']==selected and (o,j) not in neutral,'unfrozen target selection');neutral[o,j]=selected;continue
 if ty=='proposal':
  ck(arm in (3,4) and ph>=2 and r['step']==s['steps'] and r['original']==original(k) and r['active'] and r['events_left']==8-cuts[o]['records']-len(moves[k]),'proposal changed source task')
  uid=(o,arm,s['steps']);ck(uid not in proposals,'multiple policy decisions at one unchanged state');proposals[uid]=r
  if r['kind'] not in ('BUFFER','DIRECT'):continue
  i=r['id']-1;goals=r['original'];fr=r['from'];to=r['to'];ck(i in (0,1) and known.get(tuple(fr),'--')[2:3]==str(i+1) and relidx(fr,b)==s['objects'][i] and 0<r['plan_len']<=8,'stale or nonlocal object')
  body=[s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]]
  eligible=lawful_pool(known,body,[]);ck(to in eligible and relidx(to,b) not in s['objects'],'unknown or occupied destination')
  if r['kind']=='DIRECT':ck(to==goals[i] and r['blocked_id']==0,'direct changed objective')
  else:
   j=r['blocked_id']-1;ck(i!=j and j in (0,1) and r['blocked_target']==goals[j]==fr and to not in goals and [s['objects'][0],s['objects'][1]]==[relidx(goals[1],b),relidx(goals[0],b)],'avoidable or fictitious obstruction')
  continue
 if ty=='guard_probe':
  ck(arm==3 and r['zero_step_unchanged'],'mutating guard');v=r['kind']
  if v=='administrative_zero_slots':ck(r['status']=='INCOMPLETE' and r['physical_expiry'] is False,'not a zero-budget API guard')
  if v=='occupied':ck(r['status']=='BLOCKED' and relidx(r['target'],b) in s['objects'],'not an occupied-site probe')
  if v=='unknown':ck(r['status']=='UNKNOWN' and tuple(r['target']) not in known,'not a genuine unknown')
  if v=='old_proposal':ck(r['status']=='STALE' and len(moves[k])>0,'not a stale completed transfer')
  if v=='closed_no_repeat':ck(r['status']=='NO_ACTIVE_GOAL' and not s['hand'] and s['objects']==b['state']['objects'],'false closed guard')
  probestates.setdefault(v,[]).append((o,ph,s['steps']));continue
 if ty=='transfer':
  uid=(o,arm,r['decision_step']);d=proposals[uid];ck(uid not in xfers and r['kind']==d['kind'] and r['step']==s['steps'] and r['records']==cuts[o]['records']+len(moves[k]),'unbound outcome');xfers[uid]=r
  if r['moved']:
   e=moves[k][-1];ck(e['pick']>=d['step'] and e['drop']+1==s['steps'] and e['id']==d['id']==r['id'] and e['from']==d['from']==r['from'] and e['to']==d['to']==r['to'] and r['goal_open'] and r['original']==original(k),'subgoal not actual owned paid result')
   cleared=d['kind']=='BUFFER' and relidx(d['blocked_target'],b) not in s['objects'] and s['objects'][d['id']-1]==relidx(d['to'],b)
   ck(r['cleared']==cleared,'unwitnessed freeing of source')
   if cleared and arm==3:valid_stages.add((o,s['steps']))
  else:ck(not any(e['pick']>=d['step'] for e in moves[k]),'failed move has completed transfer')
  continue
 if ty in ('mid_save','mid_reopen'):
  ck(arm==3 and r['state']=={z:s[z] for z in r['state']} and r['goals']==original(k) and not s['hand'] and r['goal_open'] and r['records']==cuts[o]['records']+len(moves[k]) and (o,s['steps']) in valid_stages,'checkpoint not actual open downstream of physical buffer')
  continue
 if ty!='before':continue
 i=r['seq']-1;cm=rows[ph][i+1];out=rows[ph][i+2]
 ck(cm['type']=='commit' and out['type']=='receipt' and all(key(q)==k and q['step']==s['steps'] and q['action']==r['action'] for q in (cm,out)),'missing paid primitive')
 ck((ph==1 and arm==-1) or (ph in (2,3) and arm in range(5) and k in starts and (ph==2 or arm==3)),'extra physical life')
 pre=r['view'];a=r['action'];body=[s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]]
 ck(r['step']==s['steps'] and r['world']==b['world'] and r['charge']==s['charge'] and r['body']==body and pre==last[k],'teleport or missing native step');check_sight(pre,b,s)
 f=[body[0]+dirs[s['dir']][0],body[1]+dirs[s['dir']][1]];hand=s['hand'];step=s['steps'];move,pick,drop=transit(b,s,a)
 cost=laws[(o-1)%4][int(bool(hand))][int(pre['cells'][17*4+3])] if move else 1
 s['charge']+=cost;ck(out['charge']==cost and out['total']==s['charge'] and out['move']==bool(move) and out['pick']==pick and out['drop']==drop and out['front']==f and out['halt']==s['terminal'],'unpaid/incorrect effects')
 check_sight(out['view'],b,s);last[k]=out['view'];ingest(out['view'],[s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]],known)
 acts[k]+=1;fees[k]+=cost;phase_acts[ph]+=1;phase_fee[ph]+=cost;actual_paths[k].append(a)
 if pick:ck(k not in pending,'second unresolved pick');pending[k]=(pick,f,step,s['charge'],cm['public'])
 if drop:
  id,fr,ps,pc,h0=pending.pop(k);e=rows[ph][i+3];ck(e['type']=='event' and key(e)==k and id==drop==e['id'] and e['from']==fr and e['to']==f and f!=fr and e['pick']==ps and e['drop']==step and e['pick_total']==pc and e['drop_total']==s['charge'] and e['result'] and e['activity']==1 and e['prepost'][0]==h0 and e['prepost'][2]==cm['public'],'ledger not actual Pick→Drop')
  moves[k].append(e)
  ck(e['serial']==len(moves[k])+(0 if arm==-1 else cuts[o]['records']),'event ordinal')
  if arm==-1 and (e['serial']==1 or (e['serial']==2 and b['kind']==2)):ck(neutral[o,e['serial']]==e['to'],'placement not frozen')
 ck(out['pending_move']==(k in pending) and out['records']==len(moves[k])+(0 if arm==-1 else cuts[o]['records']) and out['new_bytes']<=1024,'own receipt counter')
for ph in (1,2,3):
 ck(phase_acts[ph]==rows[ph][-1]['actions'] and phase_fee[ph]==rows[ph][-1]['charge'],'raw phase counts')
ck(sum(acts.values())<=12288 and all(r['own_max']<=65536 for r in rt('end')),'resources')
ck(not rt('grant',2) and not rt('grant',3),'no grant after birth/branch')
grants=index('grant',one,1);coh={0:[],1:[],2:[]};reach=[];censored=[];unreachable=[];natural=[]
ticket_lines=(p/'tickets.tsv').read_text().splitlines();ck(len(ticket_lines)==16,'frozen cases')
for o in sorted(N):
 b=births[o];c=cuts[o];k=o,-1;s=states[k];h=moves[k];kind=b['kind'];g=b['state']['objects'];i=b['first']-1;j=1-i;P=s['objects']
 ck([o,b['seed'],b['ref'],b['swap'],kind,b['first'],*b['selectors']]==maps[o-1] and b['world']==160000+o,'unregistered birth')
 ck(b['records']==b['state']['steps']==b['state']['charge']==b['state']['hand']==0 and not b['granted'] and not b['state']['terminal'] and len(set(g))==2 and 0<b['size']<=11 and len(b['walls_stations'])==b['size']**2,'nonblank or invalid birth')
 ck(state_matches(s,c['state']) and c['moves']==c['records']==len(h)<=3 and c['goal']==(o in grants) and (o not in grants or grants[o]['scene']['seen'][:2]==[1,1]),'false cut')
 ck(c['settled']==(not s['hand'] and k not in pending) and [e['id'] for e in h]==([i+1,j+1,i+1] if kind==0 else [i+1,j+1])[:len(h)],'prefix source order')
 if h:ck(relidx(h[0]['from'],b)==g[i] and relidx(h[0]['to'],b) not in g,'first real neutral source')
 if len(h)>=2:
  ck(relidx(h[1]['from'],b)==g[j],'second own source')
  if kind!=2:ck(h[1]['to']==h[0]['from'],'controlled one-way occupancy')
 if len(h)==3:ck(kind==0 and h[2]['from']==h[0]['to'] and h[2]['to']==h[1]['from'],'controlled swap chain')
 geometry=(P[i]==g[j] and P[j]==g[i]) if kind==0 else ((P[i] not in g and P[j]==g[i]) if kind==1 else (P[i] not in g and P[j] not in g and P[i]!=P[j]))
 independent=bool(c['settled'] and c['goal'] and not s['terminal'] and geometry and len(h)==(3 if kind==0 else 2))
 ck(independent==c['ready']==(c['status']=='PREFIX_READY'),'not genuinely legal live source')
 ck(ticket_lines[o-1].split()==list(map(str,(o,kind,i+1,int(c['settled']),int(c['ready']),*g))),'tickets bound to birth')
 if c['settled']:
  n=artifact(f'cut-{o}.bin');re=reopen[o];ck(re['bytes']==n and re['state']==c['state'] and re['scene']==c['scene'] and re['records']==len(h) and re['goal']==c['goal'] and re['ready']==c['ready'] and re['proof_attempted']==independent,'fresh reopen')
 else:
  ck(o not in reopen,'unstable reopened');artifact(f'prefix-partial-{o}-world.bin');artifact(f'prefix-partial-{o}-actor.bin')
 if not independent:natural.append(o);continue
 coh[kind].append(o);re=reopen[o];pc=re['path_code'];path=re['witness'];ck(pc in (-1,0,1) and (pc==1 or not path),'invalid reach record')
 if pc==1:
  simulate=copy.deepcopy(s)
  for x in path:transit(b,simulate,int(x),True)
  ck(simulate['objects']==g and not simulate['hand'] and simulate['steps']<=128 and len(path)>0,'invalid independent physical path certificate')
 if kind==0:(reach if pc==1 else unreachable if pc==0 else censored).append(o)
gate=len(coh[0])>=6 and len(reach)>=4 and len(coh[1])>=3 and len(coh[2])>=3
ge=rt('gateA',2);ck(len(ge)==1 and [ge[0][n] for n in ('swap','reachable_swap','oneway','ordinary','pass')]==[len(coh[0]),len(reach),len(coh[1]),len(coh[2]),gate] and (p/'admitted.txt').read_text()==str(int(gate)),'prequal gate')
ck(all(r['seq']>ge[0]['seq'] for r in rt('branch_start',2)),'no evaluation outcomes before independent proof freeze')
eligible=sorted(sum(coh.values(),[]));expected={(o,a) for o in eligible for a in range(5)} if gate else set();ck(set(ends)==set(starts)==expected,'missing or extra native comparison')
ck(set(reopen)=={o for o in N if cuts[o]['settled']},'independent fresh source reopening coverage')
restored={};false=[];unclaimed=[];no_repeat=[];ordinary_buffer=[];actual_fail=collections.Counter();physical_exhausted=[];table={}
for k in sorted(expected):
 o,arm=k;b=births[o];c=cuts[o];init=starts[k];out=ends[k];s=states[k];h=moves[k];g=original(k)
 ck(out['state']=={key:s[key] for key in out['state']} and out['steps']==acts[k] and out['cost']==fees[k] and c['state']['steps']+acts[k]==s['steps']<=128 and c['state']['charge']+fees[k]==s['charge'],'incorrect physical closure or continuation total')
 ck(out['moves']==len(h) and out['records']==c['records']+len(h)<=8 and out['settled']==(not s['hand'] and k not in pending),'incorrect move/record cap')
 full=bool(not s['hand'] and s['objects']==b['state']['objects']);restored[k]=full
 if out['claimed_complete'] and not full:false.append(k)
 if full and not out['claimed_complete']:unclaimed.append(k)
 if not out['claimed_complete']:
  actual_fail[out['status']]+=1
  if s['steps']==128 and s['terminal']:physical_exhausted.append(k)
 if out['settled']:artifact(f'end-{o}-{arm}.bin')
 else:artifact(f'end-partial-{o}-{arm}-world.bin');artifact(f'end-partial-{o}-{arm}-actor.bin')
 count_nondirect=sum(e['to']!=g[e['id']-1] for e in h);ck(count_nondirect==out['buffers'],'actual non-original destinations not accounted')
 buf_intents=sum(1 for r in proposals.values() if key(r)==k and r['kind']=='BUFFER')
 if arm==3 and b['kind'] in (1,2) and (count_nondirect or buf_intents):ordinary_buffer.append(o)
 if arm==0:ck(not count_nondirect and all(e['to']==g[e['id']-1] for e in h),'direct comparator staged')
 if arm==1:
  if b['kind']==0 and h:ck(h[0]['id']==1 and h[0]['to'] not in g,'fixed B1 priority')
  if b['kind']!=0:ck(not count_nondirect,'unneeded simple comparator staging')
 if arm==2:
  pre=moves[o,-1]
  ck([(e['id'],e['from'],e['to']) for e in h]==[(e['id'],e['to'],e['from']) for e in reversed(pre)][:len(h)],'B2 did not reverse its actual private record')
  ck(init['history_bytes']>starts[o,3]['history_bytes'],'extra information for B2 not declared')
 if arm in (3,4):
  pp=[r for r in proposals.values() if key(r)==k];dec=[r for r in pp if r['kind'] in ('DIRECT','BUFFER')]
  ck(all((o,arm,r['step']) in xfers for r in dec) and [r for r in pp if r['kind']=='COMPLETE']==([pp[-1]] if out['claimed_complete'] else []),'proposal missing outcome/early repeat')
  if out['claimed_complete']:
   ck(pp[-1]['step']==s['steps'],'paid work after completion');no_repeat.append(k)
 table[f'{o}/{arm}']={'class':b['kind'],'restored_objects':full,'certified_original':out['claimed_complete'],'status':out['status'],'charged_steps':acts[k],'charge':fees[k],'whole_steps':s['steps'],'whole_charge':s['charge'],'moves':len(h),'non_original_drops':count_nondirect,'replans_reported':out['replans'],'policy_proposals':sum(key(r)==k for r in proposals.values()),'observed_history_bytes':init['history_bytes'],'extra_decision_bound':init['workspace']}
for uid,r in xfers.items():ck(proposals[uid]['kind'] in ('DIRECT','BUFFER'),'unproposed action')
sv=rt('mid_save');re=rt('mid_reopen');mid=[int(x) for x in (p/'mid.tsv').read_text().split()]
ck(len(mid)==7,'malformed interruption custody')
if valid_stages:
 first=min(valid_stages);ck(len(sv)==len(re)==1 and mid[0]==first[0] and (sv[0]['owner'],sv[0]['state']['steps'])==first,'not prospectively FIRST successful temporary placement with original open')
 f,v=sv[0],re[0];ck(f['phase']==2 and v['phase']==3 and rows[2][-2]==f and rows[3][1]==v and v['same_wire'] and all(f[n]==v[n] for n in ('owner','arm','state','bytes','records','goals','grant_step','goal_open')) and f['bytes']==artifact('mid.bin'),'producer not immediately reaped or state mismatch')
 ck(mid[1]==cuts[first[0]]['state']['steps'] and mid[2]==cuts[first[0]]['state']['charge'] and mid[3]==f['records'] and mid[5]>=1 and f['records']==mid[4]+cuts[first[0]]['records'],'continuation cost/record counts')
 ck(len(rt('no_mid_source'))==0 and all(r['owner']>=first[0] for r in rt('before',3)) and all(r['arm']==3 for r in rt('before',3)),'P3 repeated other comparators')
else:ck(not (sv or re or (p/'mid.bin').exists()) and mid==[0]*7 and len(rt('no_mid_source',3))==1,'invented checkpoint')
if gate:ck([r['owner'] for r in rt('branch_start') if r['arm']==3]==eligible,'B3 ordering does not follow frozen order')
# Separate membership by original case, not successful steps and not retrospective cohorts.
b3_proposed=sorted({r['owner'] for r in proposals.values() if r['arm']==3 and r['kind']=='BUFFER' and r['owner'] in reach})
b3_buffered=sorted({o for o,_ in valid_stages if o in reach});success=sorted(o for o in reach if gate and restored[o,3] and ends[o,3]['claimed_complete'])
passB=gate and 4*len(success)>=3*len(reach) and len(b3_proposed)>=4 and len(b3_buffered)>=4 and not false
controls={j:('PASS' if any(r['control']==j for r in all_ctrl) else 'NOT_EXERCISED') for j in range(1,7)}
controls[7]='PASS' if valid_stages else 'NOT_EXERCISED'
if valid_stages:
 ck(all(v in probestates for v in ('occupied','unknown','old_proposal','administrative_zero_slots')),'missing true guarded interface probes')
has_incomplete=any(arm==3 and not ends[o,arm]['claimed_complete'] for o,arm in sorted(expected))
passC=gate and not ordinary_buffer and not false and all(controls[j]=='PASS' for j in range(1,8)) and bool(no_repeat)
def stats(pop,arm):
 ks=[(o,arm) for o in pop if (o,arm) in expected]
 return {'owners':len(ks),'true_restorations':sum(restored[k] for k in ks),'certified_true_restorations':sum(restored[k] and ends[k]['claimed_complete'] for k in ks),'suffix_steps':sum(acts[k] for k in ks),'suffix_charge':sum(fees[k] for k in ks),'whole_steps':sum(acts[k]+acts[k[0],-1] for k in ks),'whole_charge':sum(fees[k]+fees[k[0],-1] for k in ks),'actual_nonoriginal_moves':sum(ends[k]['buffers'] for k in ks),'actual_relocations':sum(len(moves[k]) for k in ks),'replans_reported':sum(ends[k]['replans'] for k in ks),'proposals':sum((r['owner'],r['arm']) in ks for r in proposals.values()),'private_input_bytes':sorted(set(starts[k]['history_bytes'] for k in ks)),'common_private_bytes':sorted(set(starts[k]['common_actor_and_memory'] for k in ks)),'bounded_extra_workspace':sorted(set(starts[k]['workspace'] for k in ks if starts[k]['workspace'] is not None)),'one_reverse_event_scratch':sorted(set(starts[k]['reverse_event_scratch'] for k in ks))}
groups={'reachable_swap':reach,'actual_swap':coh[0],'one_way':coh[1],'ordinary':coh[2],'all_valid':eligible}
arms={name:{str(arm):stats(pool,arm) for arm in range(5)} for name,pool in groups.items()} if gate else None
comp={}
if gate:
 for a in (0,1,2,4):
  comp[str(a)]={'both_complete':[o for o in eligible if restored[o,3] and restored[o,a]],'only_B3':[o for o in eligible if restored[o,3] and not restored[o,a]],'only_other':[o for o in eligible if restored[o,a] and not restored[o,3]],'actual_identical_action_trajectory':[o for o in eligible if actual_paths[o,3]==actual_paths[o,a]],'paired_success_charge_delta_B3_minus_other':sum(fees[o,3]-fees[o,a] for o in eligible if restored[o,3] and restored[o,a])}
 fixed_tie=not comp['1']['only_B3'] and not comp['1']['only_other'] and comp['1']['paired_success_charge_delta_B3_minus_other']>=0
 same_info_tie=not comp['4']['only_B3'] and not comp['4']['only_other'] and comp['4']['paired_success_charge_delta_B3_minus_other']==0
 if not passB or not passC:decision='NO_ADDED_COMPLEXITY_JUSTIFIED'
 elif fixed_tie:decision='FIXED_B1_SUFFICIENT_PREFER_SIMPLE'
 elif same_info_tie:decision='NO_SUPERIORITY_TO_SAME_INFORMATION_SEARCH'
 else:decision='COMPARE_PAIRED_FUNCTION_AND_ACTUAL_COST_NO_AUTOMATIC_ADOPTION'
else:decision='NOT_SCORED_GATE_A_FAILED'
out={'A':dict(classification='PASS' if gate else 'INSUFFICIENT_SUBGOAL_SOURCE',original_counts=[8,4,4],legal_by_class=coh,certified_reachable_swaps=reach,proven_unreachable_swaps=unreachable,unresolved_swaps=censored,not_live_or_incomplete=natural,fresh_common_opens=sorted(reopen)),'B':dict(classification=('PASS' if passB else 'FAIL') if gate else 'NOT_RUN',prequalified_denominator=reach,restored_B3=success,derived_buffer_cases=b3_proposed,actual_cleared_cases=b3_buffered,false_completion_claims=false,uncertified_actual_endpoints=unclaimed),'C':dict(classification=('PASS' if passC else 'INCOMPLETE_OR_FAIL') if gate else 'NOT_RUN',unexpected_staging_noncycle=ordinary_buffer,controls=controls,zero_step_probes={k:len(v) for k,v in probestates.items()},natural_B3_incomplete_observed=has_incomplete,real_native_horizon_incomplete_pairs=physical_exhausted,actual_B3_physical_expiry='OBSERVED' if any(a==3 for o,a in physical_exhausted) else 'NOT_EXERCISED',resource_scope='Administrative zero-slot rejection is not physical exhaustion; no observed natural expiry means unverified.',no_repeat_actual_completed=no_repeat,first_midwork_checkpoint=(list(min(valid_stages)) if valid_stages else None)),'D':dict(classification=decision,actual_per_arm=arms,paired_B3_against=comp,baseline_workspace='B0 existing direct routine, B1 streamed <=96 B reach mask, B2 one copied MoveEvent plus common streamed validation; entire baseline stack not measured. B3/B4 extra workspace is a conservative compiled logical bound, not RSS.',no_prospective_aliases=True,attribution_limit='B1 fixed ID1 vs B3 freeing goal1 may change order. A difference in success/cost alone does not isolate decomposition from tie-breaks.'),'cases':table,'actual_physical_actions':sum(acts.values()),'actual_charge':sum(fees.values()),'phase_actions':dict(phase_acts),'failure_modes':dict(actual_fail),'phase_pids':[rows[n][0]['pid'] for n in (1,2,3)],'raw_rows':[len(rows[n]) for n in (1,2,3)],'max_own_bytes':max(v['own_max'] for v in rt('end')),'largest_snapshot':max(files.values(),default=0),'external_teachers':0,'scope':'Controlled two-object, assigned restoration; no spontaneous general goals, language, culture, awareness or First Mind/First Genesis acceptance.'}
print(json.dumps(out,sort_keys=True))
