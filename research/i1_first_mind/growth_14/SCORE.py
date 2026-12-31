#!/usr/bin/env python3
"""Independent tally from actual native originals only. Does NOT execute a native action."""
import collections, copy, functools, json, sys
from pathlib import Path
p=Path(sys.argv[1]); rows={}; files={}
def ck(ok,why):
 if not ok: raise ValueError(why)
for k in (1,2):
 data=(p/f"p{k}.jsonl").read_bytes().splitlines(); rr=[json.loads(s) for s in data]; rows[k]=rr
 ck(rr and all(r['seq']==j+1 and r['phase']==k and r['pid']==rr[0]['pid'] for j,r in enumerate(rr)) and rr[-1]['type']=='end',f"phase {k} custody")
ck(rows[1][0]['pid']!=rows[2][0]['pid'] and rows[2][0]['type']=='predecessor' and rows[2][0]['old']==rows[1][0]['pid'] and rows[2][0]['reaped']==1,"process custody")
types=lambda n,t:[r for r in rows[n] if r['type']==t]
def per(n,t): return {r['owner']:r for r in types(n,t)}
births=per(1,'birth');cuts=per(1,'cut');reopens=per(2,'reopened')
ck(set(births)==set(cuts)==set(range(1,17)) and len(types(1,'birth'))==len(types(1,'cut'))==16,"original fixed cohort")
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
seen=collections.defaultdict(dict);selections={}
def ingest(view,body,vmap):
 dx,dy=dirs[view['dir']];rx,ry=dirs[(view['dir']+1)%4]
 for i in range(25):
  tile=view['cells'][4*i:4*i+4]
  if tile[0]!='-':
   f,r=i//5-2,i%5-2;vmap[body[0]+dx*f+rx*r,body[1]+dy*f+ry*r]=tile
def verify_pool(row,phys,history,known,b):
 o=row['owner'];k=row['move'];hand=phys['hand'];ck((o,-1) in history and hand==row['id']==b['order'][k-1] and b['selectors'][k-1]==row['draw'],"placement choice binding")
 origin=tuple(history[o,-1][1]);body=(phys['pos'][0]-b['start'][0],phys['pos'][1]-b['start'][1])
 reachable={body};queue=[body]
 for x,y in queue:
  for dx,dy in dirs:
   q=x+dx,y+dy
   if q not in reachable and known.get(q,'-')[0]=='0':reachable.add(q);queue.append(q)
 pool=[] if phys['terminal'] else sorted(([x,y] for (x,y),tile in known.items() if tile[:3]=='000' and (x,y)!=origin and any((x+dx,y+dy) in reachable for dx,dy in dirs)),key=lambda xy:(xy[1],xy[0]))
 chosen=pool[row['draw']%len(pool)] if pool else None;ck(pool==row['pool'] and chosen==row['chosen'],"nonneutral eligible drop pool")
 ck((o,k) not in selections,"repeated selector");selections[o,k]=chosen
states={};actions=collections.Counter();costs=collections.Counter();motion=collections.Counter();events=collections.defaultdict(list); pending={};last_sight={};ctrl=[]
for phase in (1,2):
 rlist=rows[phase]
 for r in rlist:
  t=r['type']
  if t=='control':ctrl.append(r);ck(r['pass'],"native control failed");continue
  if t=='sites':
   o=r['owner'];verify_pool(r,states[o,-1],pending,seen[o],births[o]);continue
  if t!='before':continue
  i=r['seq']-1;cm=rlist[i+1];ri=i+2
  while rlist[ri]['type']=='control':ri+=1
  out=rlist[ri];ck(cm['type']=='commit' and out['type']=='receipt',"non-paired real commit and outcome")
  owner=r['owner'];arm=r['arm'];k=(owner,arm);b=births[owner]
  if k not in states:states[k]=copy.deepcopy(b['state'] if phase==1 else cuts[owner]['state'])
  s=states[k];ck(r['world']==b['world'] and r['step']==s['steps'] and r['charge']==s['charge'] and r['body']==[s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]],"physical prefix mismatch")
  a=r['action'];ck(all(v['owner']==owner and v['arm']==arm and v['step']==s['steps'] and v['action']==a for v in (cm,out)),"commit/receipt mismatch")
  pre=r['view'];check_sight(pre,b,s)
  if arm==-1:ingest(pre,r['body'],seen[owner])
  ck(k not in last_sight or pre==last_sight[k],"unlogged sensory change")
  oldhand=s['hand'];prestep=s['steps'];front=[r['body'][0]+dirs[s['dir']][0],r['body'][1]+dirs[s['dir']][1]]
  move,pick,drop=transit(b,s,a)
  fee=laws[(owner-1)%4][int(bool(oldhand))][int(pre['cells'][17*4+3])] if move else 1
  s['charge']+=fee;ck(out['charge']==fee and out['total']==s['charge'] and out['move']==bool(move) and out['pick']==pick and out['drop']==drop and out['front']==front and out['halt']==s['terminal'],"native transfer/accounting")
  check_sight(out['view'],b,s);last_sight[k]=out['view']
  if arm==-1:ingest(out['view'],[s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]],seen[owner])
  actions[k]+=1;costs[k]+=fee;motion['moved']+=move;motion['picked']+=bool(pick);motion['dropped']+=bool(drop)
  if pick:ck(k not in pending,"duplicate hand");pending[k]=(pick,front,prestep,s['charge'],cm['public'])
  if drop:
   ident,origin,pt,pc,ph=pending.pop(k);ck(ident==drop and origin!=front,"mismatched relocation")
   e=rlist[ri+1];ck(e['type']=='event' and e['owner']==owner and e['arm']==arm and e['id']==ident and e['from']==origin and e['to']==front and e['pick']==pt and e['drop']==prestep and e['pick_total']==pc and e['drop_total']==s['charge'] and e['result'] and e['activity']==1 and e['prepost'][0]==ph and e['prepost'][2]==cm['public'],"event not grounded in actual own hand transfers");events[k].append(e)
   if arm==-1:ck(selections[owner,len(events[k])]==e['to'],"actual Drop not selected neutral placement")
  base=0 if phase==1 else cuts[owner]['records']
  ck(out['records']==base+len(events[k]) and out['pending_move']==(k in pending) and out['new_bytes']<=1024,"memory counting")
 phase_arms={-1,9} if phase==1 else {0,1,2,3,10}
 ck(rlist[-1]['actions']==sum(v for (o,a),v in actions.items() if a in phase_arms) and rlist[-1]['charge']==sum(v for (o,a),v in costs.items() if a in phase_arms),"phase aggregate")
def snapshot_size(q):
 n=q.stat().st_size;ck(0<n<=16384,"snapshot limit");files[q.name]=n
A=[0,0,0];unknown=[];qual=[];natural=[]
for o in range(1,17):
 b=births[o];c=cuts[o];s=states.get((o,-1),b['state']);ck(state_matches(s,c['state']),"cut environment state")
 ck(b['state']['steps']==b['state']['charge']==b['records']==0 and not b['granted'],"not blank")
 ck(0<b['size']<=11 and len(b['walls_stations'])==b['size']**2 and all(0<=v<b['size']**2 for v in b['state']['objects']) and len(set(b['state']['objects']))==2,"bad world birth")
 hist=events[(o,-1)];ck(len(hist)==c['moves']==c['records'] and len(hist)<=3,"cut event prefix")
 ck([e['id'] for e in hist]==b['order'][:len(hist)] and [e['serial'] for e in hist]==list(range(1,len(hist)+1)),"actual task order/serial")
 ck(c['ready']==(c['status']=='PREFIX_READY' and len(hist)==3),"cut ready")
 if c['settled']:
  ck(o in reopens and reopens[o]['state']==c['state'] and reopens[o]['records']==c['records'] and reopens[o]['goal']==c['goal'] and reopens[o]['ready']==c['ready'],"fresh restore mismatch");q=p/f"cut-{o}.bin";snapshot_size(q);ck(reopens[o]['bytes']==files[q.name],"exact cut bytes")
 else:ck(o not in reopens,"unsettled restored")
 first_origin=b['state']['objects']
 if c['ready']:
  A[0]+=1;ck(c['settled'] and c['goal'] and s['hand']==0,"eligible goal/cut");last={}
  for e in hist:last[e['id']-1]=(e['from'][1]+b['start'][1])*b['size']+e['from'][0]+b['start'][0]
  distinct=any(len({first_origin[i],last[i],s['objects'][i]})==3 for i in range(2))
  ck(distinct==c['distinct'],"three distinct positions");A[1]+=distinct
  if c['path_code']==1:
   witness=copy.deepcopy(c['state'])
   for ch in c['witness']:transit(b,witness,int(ch),True)
   ck(witness['objects']==first_origin and not witness['hand'] and witness['steps']<=128,"invalid independent feasible witness");A[2]+=1;qual.append(o)
  elif c['path_code']==-1:unknown.append(o)
  else:ck(c['path_code']==0 and not c['witness'],"invalid reach outcome")
 else:natural.append(o)
ga=A[0]>=12 and A[1]>=8 and A[2]>=8
g=types(1,'gateA');ck(len(g)==1 and [g[0]['ready'],g[0]['distinct'],g[0]['feasible']]==A and g[0]['pass']==ga and g[0]['uncertified']==len(unknown),"source gate mismatch")
ck(sum(actions.values())<=12288 and all(r[-1]['own_max']<=65536 for r in rows.values()),"batch budget")
suffix={(v['owner'],v['arm']):v for v in types(2,'suffix')};projections={(v['owner'],v['arm']):v for v in types(2,'projection')};b4=per(2,'B4')
expected={(o,a) for o in cuts if ga and cuts[o]['ready'] for a in range(4)}
ck(set(suffix)==set(projections)==expected and set(b4)=={o for o,a in expected} and len(types(2,'suffix'))==len(expected),"strategy gate/actual denominator")
outcome={};false_claim=[]; arm_summary={}
for o,arm in sorted(expected):
 b=births[o];v=projections[(o,arm)];a=suffix[(o,arm)];s=states.get((o,arm),cuts[o]['state']);hist=events[(o,-1)];dest=[None,None]
 for e in hist:
  i=e['id']-1
  if arm!=0 and (arm==1 or dest[i] is None):dest[i]=e['from']
 ck(v['destination']==dest and v['start']==cuts[o]['state'],"unsafe history projection or unfair start")
 if arm==3:ck(b4[o]['merged'] and b4[o]['destination']==dest and b4[o]['bytes']==v['bytes'],"direct query mismatch")
 ck(a['steps']==actions[(o,arm)] and a['cost']==costs[(o,arm)] and a['records']==len(hist)+len(events[(o,arm)]) and a['moves']==len(events[(o,arm)]) and state_matches(s,a['state']) and a['finished']==a['claimed_complete'] and a['state']['steps']<=128,"suffix state/effects")
 objective=a['state']['objects']==b['state']['objects'] and a['state']['hand']==0;outcome[(o,arm)]=objective
 if a['claimed_complete'] and not objective:false_claim.append([o,arm])
 if a['settled']:snapshot_size(p/f"end-{o}-{arm}.bin")
for arm in range(4):
 v=[suffix[(o,arm)] for o in qual if (o,arm) in expected]
 arm_summary[arm]=dict(qualified_tested=len(v),restored=sum(outcome[r['owner'],arm] for r in v),paid_steps=sum(r['steps'] for r in v),actual_cost=sum(r['cost'] for r in v),replans=sum(r['replans'] for r in v),history_payload_bytes=sorted(set(r['history_bytes'] for r in v)),unknown_blocked_incomplete=collections.Counter(r['status'] for r in v))
good=lambda arm:arm_summary[arm]['restored']
wins=[o for o in qual if ga and outcome[o,3] and not outcome[o,1]]
gate_c=ga and not unknown and 4*good(3)>=3*len(qual) and 4*(good(3)-max(good(0),good(1)))>=len(qual) and len(wins)>=4 and not false_claim
equal=ga and all((outcome[o,2],suffix[o,2]['steps'],suffix[o,2]['cost'],suffix[o,2]['replans'])==(outcome[o,3],suffix[o,3]['steps'],suffix[o,3]['cost'],suffix[o,3]['replans']) for o in qual)
gB=bool(A[0]) and set(reopens)=={o for o,c in cuts.items() if c['settled']}
report=dict(denominator=16,stage_A=dict(classification='PASS' if ga else 'INSUFFICIENT_HISTORY_DEPENDENCE',complete=A[0],distinct=A[1],reachable=A[2],unknown=unknown,natural_stops=natural,qualified=qual),stage_B=dict(classification='PASS' if gB else 'NOT_VERIFIED',true_new_pid=[rows[1][0]['pid'],rows[2][0]['pid']],restored_settled=len(reopens)),stage_C=dict(classification='NOT_RUN' if not ga else 'INDETERMINATE_ELIGIBILITY' if unknown else 'PASS' if gate_c else 'FAIL',denominator=len(qual),full_wins_vs_latest=wins,false_claims=false_claim),stage_D='NOT_RUN' if not ga else 'B2_SUFFICIENT_PREFER_MINIMAL' if equal and good(2)>0 and not unknown else 'NO_ADDED_B3_VALUE_DEMONSTRATED' if equal else 'COMPARE_OBSERVED_TRAJECTORIES',arms=arm_summary,controls={k:('PASS' if any(r['control']==k for r in ctrl) else 'NOT_EXERCISED') for k in range(1,8)},placement_pools=len(selections),all_real_actions=sum(actions.values()),all_real_charge=sum(costs.values()),physical=motion,new_private_bytes=sorted({r['new_bytes'] for ph in (1,2) for r in types(ph,'receipt')}),joint_snapshots=len(files),largest_joint_bytes=max(files.values(),default=0),direct_B4_equal=len(b4),native_rows=[len(rows[k]) for k in (1,2)],external_teachers=0,unverified='endogenous needs, lifelong autonomy, language, consciousness, First Mind/First Genesis')
print(json.dumps(report,sort_keys=True))
