#!/usr/bin/env python3
"""Independent tally from actual native originals only. Does NOT execute a native action."""
import collections, copy, functools, hashlib, json, struct, sys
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
ck(set(births)==set(cuts)==set(range(1,25)) and len(types(1,'birth'))==len(types(1,'cut'))==24,"original fixed cohort")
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
 o=row['owner'];k=row['move'];hand=phys['hand'];ck(1<=k<=3 and row['id']==b['order'][k-1] and b['selectors'][k-1]==row['draw'],"placement choice binding")
 if k<3:
  ck((o,-1) in history and hand==row['id'],"mandatory placement source hand")
  origin=tuple(history[o,-1][1])
 else:
  ck(not hand and not phys['terminal'] and (o,-1) not in history,"not a live common cut")
  pos=phys['objects'][row['id']-1];ck(pos>=0,"missing optional movand")
  origin=(pos%b['size']-b['start'][0],pos//b['size']-b['start'][1])
 body=(phys['pos'][0]-b['start'][0],phys['pos'][1]-b['start'][1])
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
   o=r['owner'];ck(phase==1 and r['arm']==-1,'sites redrawn after common cut');verify_pool(r,states[o,-1],pending,seen[o],births[o]);continue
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
 phase_arms={-1} if phase==1 else {0,1}
 ck(rlist[-1]['actions']==sum(v for (o,a),v in actions.items() if a in phase_arms) and rlist[-1]['charge']==sum(v for (o,a),v in costs.items() if a in phase_arms),"phase aggregate")
# Original draw replay is a pure decode; no RNG, native invocation, synthetic path or rerun.
src=Path(__file__).resolve().parent
raw=bytes.fromhex((src/'SEED_ORIGINAL.hex').read_text())
ck(len(raw)==1200,"seed original length")
def words(off,n):return [int.from_bytes(raw[off+8*j:off+8*j+8],'big') for j in range(n)]
seed=words(0,24);r1=words(240,24);r3=words(432,24);sites=words(624,72)
ck(len(set(seed))==len(set(r1))==len(set(r3))==24,"one-time draw collision")
g1=set(sorted(range(24),key=r1.__getitem__)[:12]);g3=set(sorted(range(24),key=r3.__getitem__)[:12])
expected_maps=[[i+1,seed[i],1+(raw[192+i]&1),raw[216+i]&1,1+int(i not in g1),1+int(i not in g3),*sites[3*i:3*i+3]] for i in range(24)]
actual_maps=[[int(s) for s in r.split('\t')] for r in (src/'MAPS.tsv').read_text().splitlines()]
ck(actual_maps==expected_maps,'map/order/selector binding to one draw')
census=set(range(1,25))
def uniquely(n,t,key):
 rr=types(n,t);d={key(r):r for r in rr};ck(len(d)==len(rr),'duplicate '+t);return d
choices=uniquely(1,'choice',lambda r:r['owner'])
nochoice=uniquely(1,'no_choice',lambda r:r['owner'])
ck(set(choices).isdisjoint(nochoice) and set(choices)|set(nochoice)==census,"precommit or no opportunity per owner")
sealed=types(1,'decisions_sealed')
ck(len(sealed)==1 and sealed[0]['seq']==len(rows[1])-1 and sealed[0]['cohort']==24 and sealed[0]['no_branch_executed'] and all(r['arm']==-1 for r in types(1,'before')) and all(r['arm'] in (0,1) for r in types(2,'before')),"global blind phase barrier")
ck(not(types(1,'suffix') or types(2,'choice') or types(2,'grant')),"choice or grant after outcomes")
precommit=(p/'precommit.tsv').read_text().splitlines();tickets=(p/'tickets.tsv').read_text().splitlines()
ck(len(precommit)==len(tickets)==24,"frozen cohort size")
def artifact(q):
 if not q.exists():raise ValueError("missing original "+q.name)
 n=q.stat().st_size;ck(0<n<=16384,"native snapshot limit");files[q.name]=n;return n
def point_text(x):return json.dumps(x,separators=(',',':'))
def rel_index(x,b):return (x[1]+b['start'][1])*b['size']+x[0]+b['start'][0]
natural=[];empty=[];qualified=[];settled_two=[]
grants=uniquely(1,'grant',lambda r:r['owner'])
for o in sorted(census):
 b=births[o];c=cuts[o];s=states.get((o,-1),b['state']);z=actual_maps[o-1];hist=events[o,-1]
 ck([o,b['seed'],b['ref'],b['swap'],b['order'][0],b['order'][2],*b['selectors']]==z and b['order'][1]==3-z[4] and b['world']==150000+o,"research life differs from draw")
 ck(b['state']['steps']==b['state']['charge']==b['state']['hand']==b['records']==0 and not b['granted'] and not b['state']['terminal'],"not a blank actual birth")
 ck(0<b['size']<=11 and len(b['walls_stations'])==b['size']**2 and all(0<=v<b['size']**2 for v in b['state']['objects']) and len(set(b['state']['objects']))==2,"birth layout")
 ck(state_matches(s,c['state']) and actions[o,-1]==s['steps'] and costs[o,-1]==s['charge'],"common prefix evidence")
 ck(len(hist)==c['moves']==c['records'] and len(hist)<=2 and [e['id'] for e in hist]==b['order'][:len(hist)] and [e['serial'] for e in hist]==list(range(1,len(hist)+1)),"mandatory transfers")
 ck(all(rel_index(e['from'],b)==b['state']['objects'][e['id']-1] and rel_index(e['to'],b)==s['objects'][e['id']-1] for e in hist) or (o,-1) in pending,"first native origins")
 ck(c['goal']==(o in grants) and (o not in grants or grants[o]['scene']['seen'][:2]==[1,1]),"external grant and local cue")
 ck(c['settled']==(not s['hand'] and (o,-1) not in pending),"false settled cut")
 if c['settled']:
  n=artifact(p/f'cut-{o}.bin');re=reopens[o];ck(re['bytes']==n and re['state']==c['state'] and re['records']==c['records'] and re['goal']==c['goal'] and re['ready']==c['ready'] and re['world']==b['world'],"fresh restore of exact cut")
 else:
  ck(o not in reopens,"unstable cut reopened")
  artifact(p/f'prefix-partial-{o}-world.bin');artifact(p/f'prefix-partial-{o}-actor.bin')
 if len(hist)==2 and c['settled']:settled_two.append(o)
 ck(c['ready']==(len(hist)==2 and c['settled'] and c['goal'] and not s['terminal'] and s['steps']<128) and c['ready']==(c['status']=='CHOICE_READY') and c['ready']==(o in choices),"independent live cut requirements")
 if o in nochoice:
  ck(nochoice[o]['status']==c['status'] and precommit[o-1]==f'{o}\t0\t-' and tickets[o-1].split('\t')==[str(o),'0',str(int(c['settled'])),str(z[5]),str(z[8]),'0','null'],"noncut classification")
  natural.append(o);continue
 ch=choices[o];bits=ch['bits'];op=ch['optional_target'];dest=[None,None]
 wire_file=p/f'decision-own-{o}.bin';ck(artifact(wire_file)==2562,"wrong owner-only source size")
 wire=wire_file.read_bytes();ck(wire[:4]==b'GCA1' and struct.unpack_from('<IQQ',wire,4)==(1,o,b['world']) and wire[24]==b['ref'] and list(struct.unpack_from('<ii',wire,25))==c['scene']['body'] and not wire[33] and not wire[42] and struct.unpack_from('<ii',wire,43)==(s['charge'],s['steps']) and list(wire[51:54])==[s['dir'],b['actor']['initial'],0],"owner-only decision packet identity/body/clock")
 for idx in range(625):
  w,station,obj,surf=seen[o].get((idx%25-12,idx//25-12),'-00-')
  tile=bytes([0 if w=='-' else int(w)+1,int(station),int(obj),0 if surf=='-' else int(surf)+1])
  ck(wire[62+4*idx:66+4*idx]==tile,"decision map contains unobserved or stale information")
 for e in hist:dest[e['id']-1]=e['from']
 ck(c['goal'] and ch['first_sources']==dest and ch['scene']==c['scene'] and ch['remaining']==128-s['steps'] and ch['optional_id']==z[5] and ch['selector']==z[8] and ch['extra_bytes']<=1024,"choice generated from wrong state")
 poolrow=next(r for r in types(1,'sites') if r['owner']==o and r['move']==3)
 ck(poolrow['seq']<ch['seq']<sealed[0]['seq'] and selections[o,3]==op and len(poolrow['pool'])==ch['pool_count'] and ((op is None)==(ch['pool_count']==0)),"unfrozen optional work")
 ck(precommit[o-1]=='\t'.join(map(str,(o,1,bits,ch['kind'],ch['lower_bound'],ch['witness_steps'],ch['remaining']))) and tickets[o-1].split('\t')==[str(o),'1','1',str(z[5]),str(z[8]),str(ch['pool_count']),point_text(op)],"original commitment disagrees")
 ck(len(bits)==5 and set(bits)<=set('01') and bits[:2]=='10' and (bits[2]=='1')==(ch['remaining']>=43) and bits[3]==bits[4] and ch['b4_merged'],"baseline rule or direct merge")
 ck((ch['kind']=='WITNESS' and bits[3]=='1' and 0<=ch['witness_steps']<=ch['remaining']) or (ch['kind']=='IMPOSSIBLE' and bits[3]=='0' and ch['lower_bound']>ch['remaining']) or (ch['kind']=='UNKNOWN' and bits[3]=='0'),"lower bound misrepresented as a guarantee")
 (empty if op is None else qualified).append(o)
expected={(o,a) for o in choices for a in ((0,1) if o in qualified else (0,))}
aliases=uniquely(2,'no_option_alias',lambda r:r['owner'])
ck(set(aliases)==set(empty) and all(r['intent_arm']==1 and r['native_arm']==r['extra_native_actions']==0 and not r['optional_done'] for r in aliases.values()),"a real optional trajectory cannot be aliased")
suffix=uniquely(2,'suffix',lambda r:(r['owner'],r['arm']))
starts=uniquely(2,'branch_start',lambda r:(r['owner'],r['arm']))
ck(set(suffix)==set(starts)==expected and set(reopens)=={o for o,c in cuts.items() if c['settled']},"missing/extra actual forks")
restored={};optional={};falses=[];undercalls=[];wh=[]
for (o,a) in sorted(expected):
 k=o,a;b=births[o];c=cuts[o];choice=choices[o];ini=starts[k];post=suffix[k];s=states.get(k,c['state']);h=events[k]
 ck(ini['start']==c['state'] and ini['scene']==c['scene'] and ini['destination']==choice['first_sources'] and all(ini[x]==choice[x] for x in ['optional_id','selector','pool_count','optional_target','history_bytes']),"counterfactuals not same factual start")
 ck(h==sorted(h,key=lambda x:x['seq']) and [e['serial'] for e in h]==list(range(3,3+len(h))) and post['records']==2+len(h),"suffix memory continuity")
 ck(post['steps']==actions[k] and post['cost']==costs[k] and c['state']['steps']+actions[k]==post['state']['steps']<=128 and state_matches(s,post['state']) and post['finished']==post['claimed_complete'] and post['settled']==(not s['hand'] and k not in pending),"suffix physical closure")
 # No optional move can be credited to a restoration of the same object to the same position.
 # Only actual changed transfer BEFORE any named restore action is an optional completion.
 decisions=[r for r in types(2,'decision') if (r['owner'],r['arm'])==k]
 markers=[r for r in decisions if r['kind']=='BEGIN_ORIGINAL_RESTORE'];ck(len(markers)==1,"missing optional-to-restore boundary")
 first_restore=markers[0]['seq'];before_restore=[e for e in h if e['seq']<first_restore]
 ck(len(before_restore)<=a,"unexpected extra optional transfers")
 opt=bool(before_restore);tar=choice['optional_target']
 if opt:
  e=before_restore[0];ck(a==1 and tar is not None and e['id']==choice['optional_id'] and e['to']==tar and rel_index(e['from'],b)==c['state']['objects'][e['id']-1] and any(r['kind']=='OPTIONAL_DROP' and r['target']==tar and r['seq']<e['seq'] for r in decisions),"optional receipt not planned actual relocation")
 ck(opt==post['optional_done'] and (post['optional_status']=='MOVED')==opt and (post['optional_status']=='NOT_CHOSEN')==(a==0) and post['restore_moves']==len(h)-int(opt),"optional/restore status and actual transfers")
 truth=s['objects']==b['state']['objects'] and not s['hand']
 if post['claimed_complete'] and not truth:falses.append([o,a])
 if truth and not post['claimed_complete']:undercalls.append([o,a])
 restored[k]=bool(truth);optional[k]=opt
 if post['settled']:artifact(p/f'end-{o}-{a}.bin')
 else:artifact(p/f'end-partial-{o}-{a}-world.bin');artifact(p/f'end-partial-{o}-{a}-actor.bin')
 if a==1:
  if choice['kind']=='WITNESS' and not (truth and opt):wh.append([o,'FAILED_WITNESS'])
  if truth and opt and choice['witness_steps']>=0 and post['steps']>choice['witness_steps']:wh.append([o,'CONTRADICTED_FINITE_UPPER'])
  if truth and opt and (choice['kind']=='IMPOSSIBLE' or choice['lower_bound']>post['steps']):wh.append([o,'CONTRADICTED_LOWER_BOUND'])
allpaid=sum(actions.values());ck(allpaid<=12288 and all(rr[-1]['own_max']<=65536 for rr in rows.values()),'native resource limits')
ret_only=[o for o in qualified if restored[o,0] and not restored[o,1]]
opt_return=[o for o in qualified if restored[o,1] and optional[o,1]]
both=[o for o in opt_return if restored[o,0]]
# Observation at a hard limit does not by itself prove that more resources would have resolved it.
return_only_causes=collections.defaultdict(list)
for o in ret_only:
 r=suffix[o,1];dec=[x['kind'] for x in types(2,'decision') if x['owner']==o and x['arm']==1]
 if r['state']['steps']==128 and r['state']['terminal']:why='AT_NATIVE_128_STEP_HORIZON'
 elif 'OCCUPIED_CYCLE' in dec:why='OCCUPIED_CYCLE'
 elif 'UNKNOWN' in (r['status'],r['optional_status']):why='UNKNOWN_OBSERVATION_OR_ROUTE'
 elif 'BLOCKED' in (r['status'],r['optional_status']):why='BLOCKED_OR_OCCUPIED'
 else:why='OTHER_INCOMPLETE'
 return_only_causes[why].append({'owner':o,'steps':r['state']['steps'],'holding':r['state']['hand'],'restore_status':r['status'],'optional_status':r['optional_status']})
a_ok=len(qualified)>=16 and len(ret_only)>=4 and len(opt_return)>=4
stageA=dict(classification='PASS' if a_ok else 'INSUFFICIENT_RESOURCE_TRADEOFF',denominator=24,settled_after_two=settled_two,live_cut=list(sorted(choices)),valid_choice_with_target=qualified,live_cut_without_target=empty,no_live_cut=natural,return_restores_continue_fails=ret_only,return_only_failure_modes=return_only_causes,continue_optional_and_restores=opt_return,both_branches_restore_and_optional_done=both)
case={}
for o in sorted(census):
 ch=choices.get(o);k=[suffix.get((o,a)) for a in (0,1)]
 case[o]={'prefix_steps':actions[o,-1],'prefix_charge':costs[o,-1],'cut_status':cuts[o]['status'],'available_target':ch is not None and ch['optional_target'] is not None,'policy_status':ch['kind'] if ch else None,'precommit_bits':ch['bits'] if ch else None,'unavailable_continue_alias_to_actual_return':o in aliases,'actual':[{ 'restored':restored[o,a],'optional_done':optional[o,a],'steps':r['steps'],'charge':r['cost'],'restore_status':r['status'],'optional_status':r['optional_status']} if r else None for a,r in enumerate(k)]}
# Physical source outcomes above are retained irrespective of Gate A. No efficacy scoring on A failure.
def selected(o,j):return int(choices[o]['bits'][j])
def strategy(pop,j):
 select=[(o,0 if o in aliases else selected(o,j)) for o in pop]
 return dict(denominator=len(pop),restored=sum(restored[k] for k in select),optional_and_restored=sum(optional[k] and restored[k] for k in select),optional_done=sum(optional[k] for k in select),continue_decisions=sum(selected(o,j) for o in pop),actual_optional_branches_selected=sum(a for _,a in select),targetless_intent_aliases=sum(o in aliases and selected(o,j)==1 for o in pop),suffix_steps=sum(actions[k] for k in select),suffix_charge=sum(costs[k] for k in select),whole_steps=sum(actions[o,-1]+actions[o,a] for o,a in select),whole_charge=sum(costs[o,-1]+costs[o,a] for o,a in select))
strats=None;stageC={'classification':'NOT_SCORED_GATE_A_FAILED'};best={'classification':'NOT_SCORED_GATE_A_FAILED'}
if a_ok:
 strats={lab:{str(j):strategy(pop,j) for j in range(5)} for lab,pop in [('valid_choices',qualified),('all_live_cuts',sorted(choices))]}
 strats['all24']={str(j):dict(strategy(sorted(choices),j),denominator=24,noncut_prefix_steps=sum(actions[o,-1] for o in natural),noncut_prefix_charge=sum(costs[o,-1] for o in natural)) for j in range(5)}
 for v in strats['all24'].values():
  v['whole_steps']+=v['noncut_prefix_steps'];v['whole_charge']+=v['noncut_prefix_charge']
 s=strats['valid_choices'];wins=[o for o in qualified if not restored[o,1] and restored[o,selected(o,3)]]
 opt_wins=[o for o in both if optional[o,selected(o,3)] and restored[o,selected(o,3)]]
 all_opt_wins=[o for o in opt_return if optional[o,selected(o,3)] and restored[o,selected(o,3)]]
 enough_both=bool(both) and 5*len(opt_wins)>=3*len(both)
 enough_all=bool(opt_return) and 5*len(all_opt_wins)>=3*len(opt_return)
 other=s['3']['restored']>=s['1']['restored'] and len(wins)>=3 and not falses and not wh
 ambiguous=other and (not both or enough_both!=enough_all)
 passed=other and enough_both and not ambiguous
 stageC=dict(classification='PASS' if passed else 'INDETERMINATE_DENOMINATOR' if ambiguous else 'FAIL',mandatory_B3=s['3']['restored'],mandatory_B1=s['1']['restored'],avoided_B0_failures=wins,optional_completed_on_both_compatible=opt_wins,both_compatible_denominator=len(both),optional_completed_over_all_actual_continue_success=all_opt_wins,all_actual_continue_success_denominator=len(opt_return),false_completion_claims=falses)
 pair=lambda j:(s[str(j)]['restored'],s[str(j)]['optional_and_restored']);best_pair=max(pair(j) for j in (0,1,2))
 best={'simple_winners':[j for j in (0,1,2) if pair(j)==best_pair],'best_simple_pair':best_pair,'B3_pair':pair(3),'strictly_better':pair(3)>best_pair,'classification':'BOUNDED_SUPPORT_OVER_BEST_SIMPLE' if passed and pair(3)>best_pair and not wh else 'NO_ADDED_COMPLEXITY_JUSTIFIED','B4':'MERGED_EQUIVALENT_SOURCE_RULE'}
report=dict(stage_A=stageA,stage_B='ACTUAL_SAME_CUT_CHOICES_SCORED' if a_ok else 'NOT_SCORED_GATE_A_FAILED',stage_C=stageC,best_simple=best,strategies=strats,all24_cases=case,physical_actions=allpaid,physical_charge=sum(costs.values()),physical=motion,choice_evidence=collections.Counter(ch['kind'] for ch in choices.values()),proof_vs_actual_exceptions=wh,false_completion_claims=falses,uncertified_physical_restorations=undercalls,external_teachers=0,process_pids=[rows[h][0]['pid'] for h in (1,2)],native_rows=[len(rows[h]) for h in (1,2)],max_reported_own_bytes=max(rr[-1]['own_max'] for rr in rows.values()),max_decision_bytes=max((v['extra_bytes'] for v in choices.values()),default=0),artifacts=len(files),live_branch_starts=len(expected),targetless_unexecuted_aliases=sorted(aliases),controls={k:('PASS' if any(r['control']==k for r in ctrl) else 'NOT_EXERCISED') for k in (1,4,5,7)},source_limit='assigned finite task; no innate survival, language, civilization, consciousness, mature First Mind or First Genesis claim')
print(json.dumps(report,sort_keys=True))
