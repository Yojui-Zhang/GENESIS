#!/usr/bin/env python3
"""Read-only GNLE16 scorer, emitting a report to stdout; no native invocation or draw."""
import ast,collections,copy,functools,hashlib,json,struct,sys
from pathlib import Path
p=Path(sys.argv[1]);src=Path(__file__).resolve().parent
def ck(ok,msg):
 if not ok:raise ValueError(msg)
def H(data):return hashlib.sha256(data).hexdigest()
def fnv(data):
 h=14695981039346656037
 for c in data:h=((h^c)*1099511628211)&((1<<64)-1)
 return h
def pubhash(v):
 z=[-1 if c=='-' else int(c) for c in v['cells']]
 a=[0x384c4250,1]+[x for i,x in enumerate(z) if i%4!=3]+z[3::4]+[v[k] for k in ('dir','initial','hand','remaining','ref')]
 return fnv(struct.pack('<'+'i'*len(a),*a))
phase={k:[json.loads(l) for l in (p/f'p{k}.jsonl').read_bytes().splitlines()] for k in (1,2)}
for k,rr in phase.items():
 ck(rr and all(r['seq']==j+1 and r['phase']==k and r['pid']==rr[0]['pid'] for j,r in enumerate(rr)) and rr[-1]['type']=='end','phase ordering')
 ck(list(map(int,(p/f'p{k}.done').read_text().split()))==[rr[0]['pid'],rr[-1]['actions'],rr[-1]['charge'],0],'phase closure')
rr=phase[1]+phase[2];ck(phase[2][0]['type']=='predecessor' and phase[2][0]['old']==phase[1][0]['pid']!=phase[2][0]['pid'] and phase[2][0]['reaped']==1,'no real process break')
def rows(t):return [r for r in rr if r['type']==t]
def idx(t,fields):
 ls=rows(t);out={tuple(r[s] for s in fields):r for r in ls};ck(len(out)==len(ls),'duplicate '+t);return out
birth={o:r for (o,),r in idx('birth',['owner']).items()};cuts={o:r for (o,),r in idx('cut',['owner']).items()}
N=set(range(1,25));ck(set(birth)==set(cuts)==N,'24 independent births')
def u64(buf,off,n):return struct.unpack_from('>'+'Q'*n,buf,off)
orig=bytes.fromhex((src/'SEED_ORIGINAL.hex').read_text());ck(len(orig)==1104,'single draw size')
seed=u64(orig,0,24);rank=u64(orig,240,24);site=u64(orig,432,48);first=set(sorted(range(24),key=rank.__getitem__)[:12])
ck(len(set(seed))==len(set(rank))==len(set(u64(orig,912,24)))==24,'rank or new seed collision')
group={idx:1+n//8 for n,idx in enumerate(sorted(range(24),key=u64(orig,912,24).__getitem__))}
maps=[[i+1,seed[i],1+(orig[192+i]&1),orig[216+i]&1,1 if i in first else 2,*site[2*i:2*i+2],*(3+(v&1) for v in orig[816+4*i:820+4*i]),group[i]] for i in range(24)]
canonical=''.join('\t'.join(map(str,a))+'\n' for a in maps).encode('ascii')
ck((p/'maps.tsv').read_bytes()==(src/'MAPS.tsv').read_bytes()==canonical,'frozen cohort mismatch')
shafile=(src/'SEEDS.sha256').read_text().splitlines();ck(shafile==[H((src/q).read_bytes())+'  '+q for q in ('SEED_ORIGINAL.hex','MAPS.tsv')],'seed originals immutability')
tree=ast.parse((src/'DRAW.py').read_text());regs=ast.literal_eval(next(e.value for e in tree.body if isinstance(e,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='sources' for x in e.targets)));old=[]
for name,num,j in regs:
 data=(src/name).read_text().splitlines();ck(len(data)==num,'prior registry length');old.extend(int(v.split()[j]) for v in data)
ck(len(old)==len(set(old))==1885 and set(old).isdisjoint(seed),'old seed reuse')
def relidx(a,b):return (a[1]+b['start'][1])*b['size']+a[0]+b['start'][0]
def ownpos(b,s):return [s['pos'][0]-b['start'][0],s['pos'][1]-b['start'][1]]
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

def obs(v,xy):
 raw=v['cells'][68:72];return (v['hand'],int(raw[2]),(-1 if raw[0]=='-' else int(raw[0])),int(raw[1]),xy[0],xy[1])
def met(v,goal):
 kind,tid=goal;return v[0]==tid if kind==0 else v[0]==0 and v[1]==tid and v[2]==0
def context(v):return (int(bool(v[0])),2 if v[2]==1 else int(v[1]!=0)) if v[2] in (0,1) and v[3]==0 else None
def observed_prediction(mem,cue,code):
 # A positive, known relational prediction may or may not satisfy this external goal.
 ctxt=context(cue);ex=[(u,v,cost) for u,act,v,cost,_ in mem if ctxt is not None and context(u)==ctxt and act==code]
 n=len(ex)
 if not ex:return [False,False,-1,-1,-1,0]
 def roles(x,u):return (1 if x==0 else 0)|(2 if x!=0 and x==u[0] else 0)|(4 if x!=0 and x==u[1] else 0)
 def projected(j):
  role=7
  for u,v,_ in ex:role &= roles(v[j],u)
  vals=set(([0] if role&1 else [])+([cue[0]] if role&2 else [])+([cue[1]] if role&4 else []))
  return vals
 a,b=projected(0),projected(1);costs={cost for _,_,cost in ex}
 if not a or not b or len(costs)!=1:return [False,True,-1,-1,-1,n]
 if len(a)!=1 or len(b)!=1:return [False,False,-1,-1,-1,n]
 return [True,False,next(iter(a)),next(iter(b)),next(iter(costs)),n]
def guesses(mem,cue,goal,cold,arm):
 def ans(n):return [cold if n is None else n,-1 if n is None else n]
 exact=[];positive=[];preds=[]
 for code in (3,4):
  sam=[met(post,goal) for pre,a,post,c,_ in mem if pre==cue and a==code]
  if sam and all(sam):exact.append(code)
  pr=observed_prediction(mem,cue,code);preds.append(pr)
  if pr[0] and met((pr[2],pr[3],cue[2],cue[3],*cue[4:]),goal):positive.append(code)
 success=[(act,g) for pre,act,post,c,g in mem if not met(pre,g) and met(post,g)]
 specific=[a for a,g in success if g[0]==goal[0]]
 upper=(3 if goal[0]==0 else 4) # supplied only at an independently verified two-payable true cue
 return [ans(None),ans(exact[0] if len(exact)==1 else None),ans(success[-1][0] if success else None),ans(specific[-1] if specific else None),ans(positive[0] if len(positive)==1 else None),ans(upper) if arm==5 else [-1,-1]],preds
# Actor state and authority are rebuilt from each charged transaction, not from final credits.
def stable(s):return {k:v for k,v in s.items() if not k.startswith('_')}
def front(b,s):
 x,y=ownpos(b,s);dx,dy=dirs[s['dir']];return [x+dx,y+dy]
def coord(b,ix):return [ix%b['size']-b['start'][0],ix//b['size']-b['start'][1]] if ix>=0 else None
def makes():
 return collections.defaultdict(list)
states={};views={};known={};counts=collections.Counter();fees=collections.Counter()
actions=makes();receipts=makes();requests=makes();sites={};grant=set();hlog=makes();hand_receipt=makes();hist=makes();first_receipts=makes();cuts4={}
reopen={};elig={};starts={};ends={};ga=None;events=0
def clone(k,src):
 ck(src in states and k not in states,'source cut absent/reused')
 states[k]=copy.deepcopy(states[src]);views[k]=dict(views[src]);known[k]=dict(known[src])
def validate_native(r,o,a):
 k=o,a;s=states[k];v=views[k];b=birth[o];ph=r['phase'];at=r['seq']-1;ls=phase[ph]
 ck(0<=at<len(ls)-2,'receipt truncated');cm,paid=ls[at+1:at+3];code=r['action'];f=front(b,s)
 ck(0<=code<=4 and r['step']==s['steps'] and r['charge']==s['charge'] and r['body']==ownpos(b,s) and r['view']==v and r['world']==b['world'],'submitted action from wrong cut')
 ck(cm['type']=='commit' and paid['type']=='receipt' and all((t['owner'],t['arm'],t['action'],t['step'])==(o,a,code,s['steps']) for t in (cm,paid)) and cm['public']==pubhash(v),'missing actual precommit')
 check_sight(v,b,s);occupied=s['hand'];m,picked,dropped=transit(b,s,code)
 cost=laws[(o-1)%4][bool(occupied)][int(v['cells'][71])] if m else 1;s['charge']+=cost
 ck((paid['move'],paid['pick'],paid['drop'],paid['front'],paid['charge'],paid['total'],paid['halt'])==(bool(m),picked,dropped,f,cost,s['charge'],s['terminal']),'native direction, effect, price, horizon or receipt divergence')
 if a>=0:
  ck(k in starts and k not in ends and requests[k],'action without prior actor decision')
  cmd=requests[k][-1]
  ck((cmd['op']==2 and code in (0,1,2)) or (cmd['op']==3 and cmd['point']==f and cmd['code']==code and cmd['step']==r['step'] and ls[at-1]['type']=='request'),'operand order: decision was not committed first')
 if a==-2:
  ck(b['probe']==2 and o in reopen and o not in elig and (code<3 or (ls[at-1]['type']=='navigation' and ls[at-1]['status']=='T2_PREPARATION_CODE_'+str(code))),'nonphysical/extra qualification work')
 if a==-1 and code>=3:ck(ls[at-1]['type']=='hand_before' and ls[at+3]['type']=='hand_after','first hand not actual guided receipt')
 nxt=paid['view'];check_sight(nxt,b,s);views[k]=nxt;ingest(nxt,ownpos(b,s),known[k]);counts[k]+=1;fees[k]+=cost
 actions[k].append(code);receipts[k].append(paid)
 if a==-1:first_receipts[o].append((obs(v,f),code,obs(nxt,front(b,s)),cost))
 if code>=3:
  orig=obs(v,f);post=obs(nxt,f);hand_receipt[k].append((code,f,picked,dropped,not(picked or dropped)))
  if a==-1:hist[o].append((orig,code,post,cost,(ls[at-1]['kind'],ls[at-1]['token'])))
def exact_bytes(o,r):
 v=[(p/f'{j}-{o}.bin').read_bytes() for j in ('world','body','model','skill')]
 ck([len(b) for b in v]==r['bytes'] and [fnv(b) for b in v]==r['pins'] and all(0<len(b)<=16384 for b in v) and sum(map(len,v))<=16384 and len(v[2])<=2048 and len(v[3])<=2048,'archived native owner components mismatch')
 return v
def check_enrolment(o,r):
 okey=(o,-2);b=birth[o];g=b['probe'];s=states[okey];v=views[okey];m=known[okey];tid=3-b['first'];ix=tid-1;init=b['state']['objects'][ix]
 ck(r['state']==stable(s) and r['view']==v and r['pins'][2:]==cuts[o]['pins'][2:] and r['bytes'][2:]==cuts[o]['bytes'][2:],'preparation changed history or source')
 if r['eligible']:
  src=r['source'];dst=r['target'];ck(r['reason']=='READY' and r['token']==tid and not s['terminal'] and r['probe']==g and relidx(src,b)==init,'not a live prospective second object')
  ck((o,-2) in sites and sites[okey]==dst,'unbound external destination')
  known_target=m.get(tuple(dst));ck(known_target and known_target[:2]=='00','destination neither known nor legal')
  actual_src=relidx(src,b);actual_dst=relidx(dst,b)
  if g==1:ck(src!=dst and v['hand']==0 and s['objects'][ix]==actual_src and known_target[2]=='0' and not actions[okey],'T1 source invalid')
  elif g==2:
   ck(src!=dst and v['hand']==tid and s['objects'][ix]==-1 and s.get('_pick_origin')==actual_src and known_target[2]=='0' and [q[2] for q in hand_receipt[okey]]==[tid],'T2 did not actually acquire second item')
  else:ck(src==dst and not v['hand'] and s['objects'][ix]==actual_dst and known_target[2]==str(tid) and not actions[okey],'T3 manufactured success')
for r in rr:
 typ=r['type'];ph=r['phase'];at=r['seq']-1;ls=phase[ph];events+=1
 if typ in ('end','predecessor','all_prefixes_sealed'):continue
 if typ=='gateA':
  ck(ph==2 and ga is None and set(elig)==N and not starts,'prospective cohort gate after outcomes');ga=r;continue
 o=r['owner'];b=birth[o];a=r.get('arm',-1);k=o,a
 if typ=='birth':
  ck(ph==1 and k not in states and a==-1 and [o,b['seed'],b['ref'],b['swap'],b['first'],*b['selectors'],*b['cold'],b['probe']]==maps[o-1] and b['world']==180000+o,'interchanged group or birth')
  s=states[k]=copy.deepcopy(b['state']);v=views[k]=b['actor'];known[k]={}
  ck(b['records']==b['nodes']==s['steps']==s['charge']==s['hand']==0 and s['pos']==b['start'] and not s['terminal'] and 0<b['size']<=11 and len(set(s['objects']))==2 and min(s['objects'])>=0 and len(b['walls_stations'])==b['size']**2,'nonblank first individual')
  check_sight(v,b,s);ingest(v,[0,0],known[k]);continue
 if typ=='reopen':
  ck(ph==2 and a==-2 and o not in reopen and cuts[o]['placed'] and r['world']==180000+o and r['pins']==cuts[o]['pins'] and r['bytes']==cuts[o]['bytes'] and r['nodes']==cuts[o]['nodes'] and r['scene']==cuts[o]['scene'],'saved evidence/identity mismatch')
  clone(k,(o,-1));ck(r['state']==stable(states[k]) and r['view']==views[k],'physically unequal reopen');reopen[o]=r;continue
 if typ=='eligibility':
  ck(ph==2 and ga is None and o not in elig and r['probe']==b['probe'],'late/foreign qualification');elig[o]=r
  if not cuts[o]['placed']:ck(not r['eligible'] and r['reason']=='FIRST_NOT_COMPLETE' and o not in reopen,'incomplete training advanced')
  else:check_enrolment(o,r)
  continue
 if typ=='branch_start':
  ck(ph==2 and ga and ga['pass'] and elig[o]['eligible'] and 0<=a<6 and k not in starts and r['goal']==[elig[o]['token'],elig[o]['target']] and r['pins']==elig[o]['pins'],'unequal branch input/late candidate')
  clone(k,(o,-2));ck(r['state']==stable(states[k]) and r['view']==views[k] and r['scene']==elig[o]['scene'] and r['nodes']==cuts[o]['nodes'] and 0<=r['permission_bytes']<=r['skill_private_bytes']<=2048 and r['common_own_bytes']<=65536,'unequal native state or storage ceiling')
  starts[k]=r;continue
 ck(k in states,'receipt without live owner');s=states[k];v=views[k];m=known[k];f=front(b,s)
 if typ=='before':validate_native(r,o,a)
 elif typ in ('commit','receipt'):ck(ls[at-(2 if typ=='receipt' else 1)]['type']=='before','orphan receipt')
 elif typ=='grant':ck(ph==1 and a==-1 and o not in grant and r['step']==s['steps'],'extra goal during verification');grant.add(o)
 elif typ=='navigation':ck(a in (-2,-1),'intermediate direction supplied to candidate')
 elif typ=='sites':
  tid=r['id'];draw=b['selectors'][0 if a==-1 else 1]
  ck(k not in sites and r['draw']==draw and ((a==-1 and r['ordinal']==1 and tid==s['hand']==b['first']) or (a==-2 and r['ordinal']==2 and tid==3-b['first'])),'unexpected target binder')
  initial=coord(b,b['state']['objects'][tid-1])
  pool=[initial] if a==-2 and b['probe']==3 else lawful_pool(m,ownpos(b,s),[initial]) if not s['terminal'] else []
  chosen=pool[draw%len(pool)] if pool else None
  ck(pool==r['pool'] and chosen==r['chosen'],'candidate destination is not from complete own legal pool');sites[k]=chosen
 elif typ=='demand':
  ck(a==-1 and ph==1 and o in grant and r['token']==b['first'] and r['ordinal']==1 and r['kind'] in (0,1) and r['step']==s['steps'] and r['view']==v and r['front']==f and not r['frozen'] and r['records']==len(hist[o]),'supplier gave intermediate instruction to a transfer arm or wrong prefix')
  g=(r['kind'],r['token']);cs,pred=guesses(hist[o],obs(v,f),g,b['cold'][g[0]],-1);ck(r['choices']==cs and [r['pred3'],r['pred4']]==pred,'guided first menu/order provenance')
  hlog[k,r['kind']].append(r)
 elif typ=='hand_before':
  g=r['kind'];d=hlog[k,g][-1]
  ck(a==-1 and r['token']==b['first'] and r['ordinal']==1 and r['step']==s['steps'] and r['attempt'] in (1,2) and r['code']==(d['cold'] if r['attempt']==1 else 7-d['cold']) and ls[at+1]['type']=='before' and ls[at+1]['action']==r['code'],'uncontrolled/after-the-fact prefix operation')
 elif typ=='hand_after':
  pre,code,post,cost,g=hist[o][-1];hand=ls[at-4]
  ck(a==-1 and hand['type']=='hand_before' and all(r[f]==hand[f] for f in ('owner','arm','ordinal','kind','token','attempt','code')) and r['endstep']==s['steps']==hand['step']+1 and r['cost']==cost and r['met']==met(post,g) and r['no_effect']==(pre==post),'miscredited original paid evidence')
 elif typ=='cut':
  ck(ph==1 and a==-1 and r['state']==stable(s) and r['issued']==(o in grant) and r['records']==len(hist[o])<=4 and r['attempts']==len(hand_receipt[k]) and r['no_effects']==sum(q[4] for q in hand_receipt[k]),'miscredited first-task cost')
  ix=b['first']-1;dst=sites.get(k);h=hand_receipt[k];full=bool(dst is not None and any(q[2]==ix+1 for q in h) and any(q[3]==ix+1 and q[1]==dst for q in h) and not s['hand'] and s['objects'][ix]==relidx(dst,b)!=b['state']['objects'][ix] and s['objects'][1-ix]==b['state']['objects'][1-ix])
  ck(r['chosen']==dst and r['placed']==full==r['skill_frozen'] and r['nodes']<=8,'first task claimed without physical relocation')
  cuts4[o]=exact_bytes(o,r)
 elif typ=='request':
  ck(ph==2 and a>=0 and k in starts and k not in ends and r['goal']==starts[k]['goal'] and r['cursor']==len(hand_receipt[k]) and r['step']==s['steps'] and r['view']==v and r['op'] in (0,1,2,3),'decision not from active settled body')
  pos=[next((list(site) for site,tile in m.items() if tile[2]==str(tid)),None) for tid in (1,2)]
  tar=tuple(elig[o]['target']);val=int(m[tar][2]) if tar in m else None
  origin=coord(b,s['_pick_origin']) if '_pick_origin' in s else None
  ck(r['own_items']==pos and r['held_origin']==origin,'nonlocal owner memory/origin supplied')
  ck(r['at_dest']==val,'goal lookup is not own observation');requests[k].append(r)
 elif typ=='suffix':
  e=elig[o];g=b['probe'];token=e['token'];ix=token-1;src=relidx(e['source'],b);dst=relidx(e['target'],b);x=starts[k]['state'];exist=not s['hand'] and s['objects'][ix]==dst;intact=s['objects'][1-ix]==x['objects'][1-ix]
  physical_pick=any(q[2]==token for q in hand_receipt[k]);physical_drop=any(q[3]==token and q[1]==e['target'] for q in hand_receipt[k])
  logs=requests[k];ck(logs and (logs[-1]['op']==1)==r['claim'] and r['authority']==exist and r['other_unchanged']==intact and r['state']==stable(s) and r['steps']==counts[k] and r['cost']==fees[k] and r['hands']==len(hand_receipt[k]) and r['no_effects']==sum(q[4] for q in hand_receipt[k]) and r['model_unchanged'] and k not in ends,'outcome/charge independently disagrees')
  done=bool(r['claim'] and exist and (g==3 or (src!=dst and physical_drop and (g==2 or physical_pick))))
  ends[k]={'done':done,'claim':r['claim'],'false':r['claim'] and not exist,'physical':exist,'other_unchanged':intact,'status':r['status'],'steps':counts[k],'cost':fees[k],'no_effects':r['no_effects'],'hands':r['hands'],'orders':sorted(set(q['node']//2 for q in logs if q['node']>=0)) if a in (3,5) else [],'unneeded_pick':sum(q[0]==3 for q in hand_receipt[k]) if g==2 else 0,'actions':actions[k]}
 else:raise ValueError('unrecognized raw type '+typ)
def cell(mem,code,ctxt):
 data=[(u,v,c) for u,a,v,c,_ in mem if a==code and context(u)==ctxt]
 n=len(data);hr=fr=0;projected=partial=conflict=False;prices={c for _,_,c in data}
 def role(x,pre):return 1 if x==0 else ((2 if x==pre[0] else 0)|(4 if x==pre[1] else 0))
 for pre,after,_ in data:
  h=role(after[0],pre);f=role(after[1],pre) if after[2]>=0 else 0
  if not h or not f:partial=True;continue
  if not projected:projected=True;hr=h;fr=f
  else:hr &= h;fr &= f;conflict |= not hr or not fr
 return [n,hr,fr,int(projected),int(partial),int(conflict),1+next(iter(prices)) if len(prices)==1 else 0]
def expected_model(o):
 rec=hist[o];wire=bytearray(struct.pack('<IBQQBB',0x35314c47,1,o,180000+o,int(cuts[o]['placed']),len(rec)));latest=[0,0,0]
 def fields(v):return bytes([v[0],v[1],v[2]+1,v[3],v[4]+16,v[5]+16])
 for u,code,v,c,g in rec:
  wire.extend(fields(u)+bytes([code])+fields(v)+bytes([c,*g]))
  if not met(u,g) and met(v,g):latest[0]=latest[1+g[0]]=code
 wire.extend(latest)
 for held in (0,1):
  for cls in (0,1,2):
   for a in (3,4):wire.extend(cell(rec,a,(held,cls)))
 wire.extend(struct.pack('<Q',fnv(wire)));return bytes(wire)
def packed_obs(v):
 hand,fo,wall,sta,x,y=v;return bytes([hand|(fo<<2)|((wall+1)<<4)|(sta<<6),x+16,y+16])
def relation(v,token,role):
 hand,fo,w,sta,*_=v
 if w!=0 or sta!=0:return 0
 if hand==token and fo==0:return 3
 return role if hand==0 and fo==token else 0
evidence={}
def skill_from_receipts(o):
 rec=first_receipts[o];sealed=cuts[o]['placed'];id_=birth[o]['first'] if sealed else 0;dst=cuts[o]['chosen'] if sealed else [0,0]
 raw=bytearray(struct.pack('<IBQQBB',0x36315347,1,o,180000+o,int(sealed),len(rec)))
 raw.extend(packed_obs(rec[0][0]) if rec else bytes((0,16,16)));edges=[];origin=None;assoc=[0,0]
 for i,(u,a,v,c) in enumerate(rec,1):
  if i>1:ck(u==rec[i-2][2],'noncontiguous paid skill evidence')
  raw.extend(bytes([(c<<4)|a])+packed_obs(v))
  if not sealed or a<3:continue
  point=list(u[4:])
  if u[0]!=id_ and v[0]==id_:assoc[0]=a
  if u[0]==id_ and v[:2]==(0,id_) and v[2]==0 and point==dst:assoc[1]=a
  if u[:2]==v[:2]:continue
  if point==dst:role=2
  else:
   if origin is None and u[2]==0 and u[:2]==(0,id_):origin=point
   role=1 if origin==point else 0
  edges.append((i,role,relation(u,id_,role),relation(v,id_,role),a,point[0]+16,point[1]+16,u[0],u[1]))
 if len(edges)>4:edges=[]
 linear=bool(len(edges)>=2 and edges[0][2]==1 and edges[-1][3]==2 and all(e[1] and e[2] and e[3] and e[2]!=e[3] for e in edges))
 if linear:
  chain=[edges[0][2]]+[e[3] for e in edges]
  linear=all(edges[i-1][3]==edges[i][2] for i in range(1,len(edges))) and len(set(chain))==len(chain)
 graph=edges if linear else []
 raw.extend(bytes([id_,dst[0]+16,dst[1]+16,len(edges),len(graph)]));raw.extend(b''.join(bytes(e) for e in edges));raw.extend(bytes(assoc));raw.extend(struct.pack('<Q',fnv(raw)))
 ck(len(raw)==41+4*len(rec)+9*len(edges) and cuts[o]['nodes']==2*len(graph),'incorrect sketch/node count')
 evidence[o]=(edges,graph,assoc)
 return bytes(raw)
def verify_controller(o,a,q,b4=False):
 # B4 is an independent finite graph *lookup*, never a fabricated physical arm.
 edges,graph,assoc=evidence[o];token,dst=q['goal'];v=q['view'];u=obs(v,[0,0]);hand,fo,w,sta=u[:4];pos=q['own_items'][token-1];atdest=q['at_dest']
 # Absolute birth-relative front is in the complete real per-arm trace. Each actual
 # step has one public preaction view; terminal/abstention requests may use the end pose.
 ss_=starts[o,a]['state'];d=ss_['dir'];x,y=ss_['pos'];start=birth[o]['start']
 for code in actions[o,a][:q['step']-ss_['steps']]:
  if code==1:d=(d-1)%4
  elif code==2:d=(d+1)%4
  elif code==0:
   X=x+dirs[d][0];Y=y+dirs[d][1];n=birth[o]['size']
   if 0<=X<n and 0<=Y<n and birth[o]['walls_stations'][Y*n+X]!='#':x,y=X,Y
 f=[x-start[0]+dirs[d][0],y-start[1]+dirs[d][1]];unknown=(0,[0,0],-1,-1)
 def request(p,code,i):
  if p is None or code not in (3,4):return unknown
  aligned=p==f;return (3 if aligned else 2,p,code if aligned else -1,2*i+int(aligned))
 if not hand and atdest==token:return (1,[0,0],-1,-1)
 if a==0:return unknown
 if a in (1,2):
  j=q['cursor']
  if j>=len(edges):return unknown
  _,role,_,_,code,x0,y0,h0,f0=edges[j]
  p=[x0-16,y0-16] if a==1 else dst if role==2 else (q['held_origin'] if hand==token else pos) if role==1 else None
  if a==1 and p==f and (w!=0 or sta or hand!=h0 or fo!=f0):return unknown
  return request(p,code,j)
 if a in (3,5):
  ac=assoc if a==3 else [3,4]
  if hand==0:
   if pos is None or (f==pos and (w!=0 or sta or fo!=token)):return unknown
   return request(pos,ac[0],0)
  if hand!=token or atdest!=0 or (f==dst and (w!=0 or sta or fo!=0)):return unknown
  return request(dst,ac[1],1)
 cur=3 if hand==token else (1 if hand==0 and pos is not None and atdest==0 and pos!=dst else 0)
 if not cur:return unknown
 if b4:
  # Enumerate all simple same-information directed paths to terminal. No other
  # inputs or transition are allowed. DAG recognition makes this equivalent on and off-path.
  def paths(st,seen):
   if st==2:return [()]
   out=[]
   for j,e in enumerate(graph):
    if e[2]==st and e[3] not in seen:
     out.extend((j,)+tail for tail in paths(e[3],seen|{e[3]}))
   return out
  solutions=paths(cur,{cur});idx=next(iter(solutions))[0] if len(solutions)==1 and solutions[0] else None
 else:idx=next((j for j,e in enumerate(graph) if e[2]==cur),None)
 if idx is None:return unknown
 e=graph[idx];role=e[1];p=dst if role==2 else pos if role==1 else None
 if p is None or (role==2 and atdest not in (0,token)) or (f==p and relation(u,token,role)!=cur):return unknown
 return request(p,e[4],idx)
for o in sorted(N):
 ck(skill_from_receipts(o)==cuts4[o][3],'complete new skill bytes are not the individual actual first paid trajectory')
for (o,a),ls in requests.items():
 oldbytes,gr,asc=evidence[o];perm=(0,1+5*len(oldbytes),1+2*len(oldbytes),2,1+4*len(gr),0)
 ck(starts[o,a]['permission_bytes']==perm[a],'comparator information footprint mismatch')
 for q in ls:
  actual=(q['op'],q['point'],q['code'],q['node'])
  ck(actual==verify_controller(o,a,q),'distinct control decision not independently reconstructible from permitted information')
  if a==4:ck(actual==verify_controller(o,a,q,True),'matched information finite search differs from B3, no real separate B4')
for o in sorted(N):
 ck(cuts4[o][2]==expected_model(o),'earlier goal-to-action memory does not match independently replayed first evidence')
ticket=[[int(x) for x in row.split()] for row in (p/'prefix.tsv').read_text().splitlines()]
ck(ticket==[[o,int(cuts[o]['placed'])] for o in sorted(N)] and set(reopen)=={o for o in N if cuts[o]['placed']},'missing actual fresh reopen/ticket')
groups={g:sorted(o for o in N if birth[o]['probe']==g) for g in (1,2,3)}
eligible={g:[o for o in group if elig[o]['eligible']] for g,group in groups.items()}
ng=[len(eligible[g]) for g in (1,2,3)];A=len(reopen)>=18 and min(ng)>=6
ck(ga and ga['pass']==A and ga['restored']==len(reopen) and ga['by_probe']==ng and all(len(v)==8 for v in groups.values()),'Gate A mismatch')
expected={(o,a) for o in N if A and elig[o]['eligible'] for a in range(6)}
ck(expected==set(starts)==set(ends),'paid comparator suffix missing or extra')
for ph in (1,2):
 kk=[q for q in counts if (q[1]==-1)==(ph==1)]
 ck(sum(counts[q] for q in kk)==phase[ph][-1]['actions'] and sum(fees[q] for q in kk)==phase[ph][-1]['charge'],'phase charges mismatch')
paid=sum(counts.values());totalfees=sum(fees.values());rawsize=sum(x.stat().st_size for x in p.rglob('*') if x.is_file())
ck(paid<=18432 and rawsize<=64*1024*1024 and all(s['steps']<=128 for s in states.values()) and max(x['own_max'] for x in rows('end'))<=65536,'resource cap discrepancy')
names=('B0_blank','B1_literal','B2_fixed','B2a_2B_scaffold','B34_shared_learned','B5_extra_prior');comparisons={};gates={};full=lambda a,g:sum(ends[o,a]['done'] for o in eligible[g])
def gate_bc(den1,den2):
 n1=full(4,1);n2=full(4,2);baseline=max(full(0,1),full(1,1))
 return (100*n1>=75*den1 and n1>=4 and 100*(n1-baseline)>=25*den1 and not false1,
         100*n2>=75*den2 and not unused and control_ok and len(saved)>=4 and not false23)
if A:
 for a,name in enumerate(names):
  comp={}
  for g in (1,2,3):
   owners=eligible[g];kk=[(o,a) for o in owners];comp['T'+str(g)]={
    'assigned':8,'eligible':len(owners),'true_done':full(a,g),'physical_relation':sum(ends[k]['physical'] for k in kk),
    'already_met_control':g==3,'false_claims':sum(ends[k]['false'] for k in kk),'changed_other_final_location':sum(not ends[k]['other_unchanged'] for k in kk),
    'actions':sum(counts[k] for k in kk),'charge':sum(fees[k] for k in kk),'no_effect_hand':sum(ends[k]['no_effects'] for k in kk),
    'unneeded_pick_while_initially_holding':sum(ends[k]['unneeded_pick'] for k in kk),
    'zero_action_done':sum(ends[k]['done'] and counts[k]==0 for k in kk),'external_order_legs':sum(len(ends[k]['orders']) for k in kk),
    'whole_steps_including_actual_prefix':sum(counts[k]+counts[k[0],-1]+counts[k[0],-2] for k in kk),
    'whole_charge_including_actual_prefix':sum(fees[k]+fees[k[0],-1]+fees[k[0],-2] for k in kk),
    'statuses':dict(collections.Counter(ends[k]['status'] for k in kk))}
  comp['permission_bytes']=sorted({starts[o,a]['permission_bytes'] for o in N if elig[o]['eligible']})
  comparisons[name]=comp
 false1=sum(ends[o,4]['false'] for o in eligible[1]);false23=sum(ends[o,4]['false'] for g in (2,3) for o in eligible[g])
 unused=sum(ends[o,4]['unneeded_pick'] for o in eligible[2]);control_ok=all(ends[o,4]['done'] and counts[o,4]==0 for o in eligible[3])
 saved=[];loss=[]
 for g in (2,3):
  for o in eligible[g]:
   rich,base=ends[o,4],ends[o,2]
   # Never credit an abstention, theoretical shortcut or budget unspent after failure.
   if rich['done'] and ((not base['done']) or (counts[o,4]<counts[o,2] and (base['unneeded_pick']>rich['unneeded_pick'] or base['no_effects']>rich['no_effects'] or g==3))):saved.append(o)
   if base['done'] and (not rich['done'] or (counts[o,2]<counts[o,4] and (rich['no_effects']>base['no_effects'] or rich['unneeded_pick']>base['unneeded_pick']))):loss.append(o)
 B,C=gate_bc(ng[0],ng[1]);B8,C8=gate_bc(8,8)
 managed=[o for g in (1,2) for o in eligible[g] if ends[o,4]['done'] and ends[o,3]['done'] and ends[o,3]['orders'] and not ends[o,4]['orders'] and any(q['node']>=0 for q in requests[o,4])]
 d_noninferior=all(full(4,g)>=full(3,g) for g in (1,2,3))
 D=B and C and d_noninferior and bool(managed);gates={
  'B_T1_unprompted':B,'C_T2_T3_skip':C,'B_if_all_eight':B8,'C_if_all_eight':C8,
  'D_limited_candidate':D,'B34_at_least_B2a_each_probe':d_noninferior,'same_owner_mid_order_removed_with_both_completions':managed,
  'actual_B34_saves_vs_fixed_B2_unique_owners':saved,'reverse_losses':loss,
  'B34_vs_B2a_exact_physical_paths_costs_on_every_eligible_owner':all((actions[o,3],fees[o,3],ends[o,3]['physical'])==(actions[o,4],fees[o,4],ends[o,4]['physical']) for o in N if elig[o]['eligible'])}
 owners=[{'owner':o,'probe':birth[o]['probe'],'first_complete':cuts[o]['placed'],'eligible':elig[o]['eligible'],'reason':elig[o]['reason'],
  'arms':{names[a]:{key:ends[o,a][key] for key in ('done','claim','physical','status','steps','cost','orders','no_effects')} for a in range(6)} if elig[o]['eligible'] else {}} for o in sorted(N)]
else:
 owners=[{'owner':o,'probe':birth[o]['probe'],'first_complete':cuts[o]['placed'],'eligible':elig[o]['eligible'],'reason':elig[o]['reason']} for o in sorted(N)]
print(json.dumps({'scope':'One finite guided first transfer, held-out final-relation probes; not intrinsic goals, general skill learning, or consciousness.',
 'decision':('INSUFFICIENT_SKILL_TRANSFER_SOURCE' if not A else 'BOUNDED_EXPERIENTIAL_SKILL_CANDIDATE' if gates['D_limited_candidate'] else 'PROMOTION_NOT_ESTABLISHED'),
 'GateA':{'pass':A,'restored_first':len(reopen),'eligible_by_probe':ng,'assigned':[8,8,8]},'gates':gates,'comparators':comparisons,'owners':owners,
 'common_B34':'B4 mathematically shares the prospective B3 finite path; no independent seventh native arm or additional search value claimed.',
 'total_paid_native':paid,'total_native_charge':totalfees,'audited_raw_rows':events,'native_raw_bytes':rawsize,'teacher_calls':0,
 'prefix_actions':sum(counts[o,-1] for o in N),'preparation_actions':sum(counts[o,-2] for o in N),'suffix_actions':sum(counts[k] for k in expected),
 'fresh_pids':[phase[k][0]['pid'] for k in (1,2)]},sort_keys=True,indent=2))
