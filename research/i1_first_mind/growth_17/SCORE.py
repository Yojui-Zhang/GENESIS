#!/usr/bin/env python3
"""Read-only GNLE15 scorer, emitting a report to stdout; no native invocation or draw."""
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
orig=bytes.fromhex((src/'SEED_ORIGINAL.hex').read_text());ck(len(orig)==912,'single draw size')
seed=u64(orig,0,24);rank=u64(orig,240,24);site=u64(orig,432,48);first=set(sorted(range(24),key=rank.__getitem__)[:12])
ck(len(set(seed))==len(set(rank))==24,'rank or new seed collision')
maps=[[i+1,seed[i],1+(orig[192+i]&1),orig[216+i]&1,1 if i in first else 2,*site[2*i:2*i+2],*(3+(v&1) for v in orig[816+4*i:820+4*i])] for i in range(24)]
canonical=''.join('\t'.join(map(str,a))+'\n' for a in maps).encode('ascii')
ck((p/'maps.tsv').read_bytes()==(src/'MAPS.tsv').read_bytes()==canonical,'frozen cohort mismatch')
shafile=(src/'SEEDS.sha256').read_text().splitlines();ck(shafile==[H((src/q).read_bytes())+'  '+q for q in ('SEED_ORIGINAL.hex','MAPS.tsv')],'seed originals immutability')
tree=ast.parse((src/'DRAW.py').read_text());regs=ast.literal_eval(next(e.value for e in tree.body if isinstance(e,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='sources' for x in e.targets)));old=[]
for name,num,j in regs:
 data=(src/name).read_text().splitlines();ck(len(data)==num,'prior registry length');old.extend(int(v.split()[j]) for v in data)
ck(len(old)==len(set(old))==1861 and set(old).isdisjoint(seed),'old seed reuse')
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
def unpack_joint(blob,o):
 ck(68<len(blob)<=16384 and fnv(blob[:-8])==int.from_bytes(blob[-8:],'little'),'bad joint receipt')
 magic,ver,owner,world,firstid=struct.unpack_from('<IIQQi',blob);t=struct.unpack_from('<QQ4i',blob,28)
 ck((magic,ver,owner,world,firstid)==(0x35314e47,1,o,170000+o,birth[o]['first']) and tuple(birth[o]['selectors']+birth[o]['cold'])==t,'joint identity/goal mismatch')
 off=60;components=[]
 for j in range(3):
  n,=struct.unpack_from('<I',blob,off);off+=4;ck(0<n<=16384 and off+n<=len(blob)-8,'component span');components.append(blob[off:off+n]);off+=n
 ck(off+8==len(blob) and len(components[-1])<=2048,'trailing memory or invalid model');return components
def ss(s):return {k:v for k,v in s.items() if not k.startswith('_')}
states={};views={};seen={};hist=collections.defaultdict(list)
count=collections.Counter();fees=collections.Counter();demand={};demand_steps={};picks={};places={};sites={};paths=collections.defaultdict(list)
entries={};reopens={};starts={};ends={};costrows={};birthsnaps={};entrysnaps={};neg=collections.Counter();orders=collections.defaultdict(list);grant=set();checks=0
def clone(dst,src):
 ck(dst not in states and src in states,'lineage missing');states[dst]=copy.deepcopy(states[src]);views[dst]=copy.deepcopy(views[src]);seen[dst]=dict(seen[src])
def currentfront(b,s):
 xy=ownpos(b,s);dx,dy=dirs[s['dir']];return [xy[0]+dx,xy[1]+dy]
def verify_snapshot(kind,o,wire):
 blob=(p/f'{kind}-{o}.bin').read_bytes();ck(len(blob)==wire,'snapshot byte size');return unpack_joint(blob,o)
def fields(r,s):return all(r[a]==s[a] for a in r)
ga=None;allowed={'birth','reopen','before','commit','receipt','sites','grant','navigation','demand','hand_before','hand_after','cut','eligibility','gateA','branch_start','suffix','cost','predecessor','all_prefixes_sealed','end'}
for r in rr:
 typ=r['type'];ph=r['phase'];pr=phase[ph];at=r['seq']-1;ck(typ in allowed,'unknown raw event')
 if typ in ('predecessor','all_prefixes_sealed','end'):continue
 if typ=='gateA':
  ck(ga is None and len(entries)==24 and not starts,'Gate A must be prospectively sealed');ga=r;continue
 o=r['owner'];a=r.get('arm',-1);k=o,a;b=birth[o]
 if typ=='birth':
  ck(ph==1 and k not in states and [o,b['seed'],b['ref'],b['swap'],b['first'],*b['selectors'],*b['cold']]==maps[o-1] and b['world']==170000+o,'wrong born map')
  s=states[k]=copy.deepcopy(b['state']);v=views[k]=b['actor'];seen[k]={}
  ck(b['records']==s['steps']==s['charge']==s['hand']==0 and s['pos']==b['start'] and not s['terminal'] and 0<b['size']<=11 and len(set(s['objects']))==2 and min(s['objects'])>=0 and len(b['walls_stations'])==b['size']**2,'not real blank birth')
  check_sight(v,b,s);ingest(v,[0,0],seen[k]);continue
 if typ=='reopen':
  ck(ph==2 and a==-2 and o not in reopens and cuts[o]['placed'] and r['same_wire'] and r['world']==170000+o and r['frozen'] and r['records']==len(hist[o]) and r['scene']==cuts[o]['scene'],'bad fresh reopen')
  reopens[o]=r;clone(k,(o,-1));ck(r['state']==ss(states[k]) and r['wire']==cuts[o]['wire'],'fresh reopened state');continue
 if typ=='eligibility':
  ck(ph==2 and ga is None and o not in entries,'post hoc eligibility');entries[o]=r
  if not cuts[o]['placed']:ck(not r['eligible'] and r['reason']=='FIRST_NOT_COMPLETE' and o not in reopens,'failed first admitted');continue
  s=states[(o,-2)];v=views[(o,-2)];front=currentfront(b,s);token=3-b['first']
  genuine=(not s['terminal'] and v['remaining']>0 and v['hand']==0 and v['cells'][68:71]=='00'+str(token) and s['objects'][token-1]==relidx(front,b))
  ck(genuine==r['eligible'] and r['reason']==('LEGAL_SECOND_HAND_ENTRY' if genuine else 'SECOND_ENTRY_NOT_REACHED') and r['state']==ss(s) and r['view']==v and r['native_navigation']==count[o,-2] and r['records']==len(hist[o]),'unlawful/late denom')
  if genuine:
   blob=(p/f'entry-{o}.bin').read_bytes();entrysnaps[o]=unpack_joint(blob,o);ck(entrysnaps[o][2]==birthsnaps[o][2],'prequal updated model')
  continue
 if typ=='branch_start':
  ck(ph==2 and ga and ga['pass'] and entries[o]['eligible'] and 0<=a<6 and k not in starts and r['world']==170000+o and r['frozen'] and r['records']==len(hist[o]),'post hoc/duplicate branch')
  starts[k]=r;clone(k,(o,-2));ck(r['state']==ss(states[k]) and r['view']==views[k] and r['scene']==entries[o]['scene'] and r['wire']==(p/f'entry-{o}.bin').stat().st_size and r['model_wire']==len(entrysnaps[o][2]) and 0<=r['perm_bytes']<=r['model_bytes']<=2048 and r['model_bytes']<=r['common_own_bytes']<=65536,'unequal starting cut')
  continue
 ck(k in states,'unknown live world');s=states[k];view=views[k];front=currentfront(b,s)
 if typ=='grant':
  ck(o not in grant and ph==1 and a==-1 and r['step']==s['steps'] and r['scene']['seen'][:2]==[1,1] and all(any(tile[2]==str(id_) for tile in seen[k].values()) for id_ in (1,2)),'duplicate or unsupported task');grant.add(o)
 elif typ=='navigation':pass
 elif typ=='sites':
  j=r['ordinal'];tid=b['first'] if a==-1 else 3-b['first'];ck(j==(1 if a==-1 else 2) and r['id']==tid==s['hand'] and k not in sites and (k,0) in picks,'site selected without a genuine first acquire')
  origin=picks[k,0];pool=lawful_pool(seen[k],ownpos(b,s),[origin]) if not s['terminal'] else []
  draw=b['selectors'][j-1];chosen=pool[draw%len(pool)] if pool else None
  ck(r['pool']==pool and r['draw']==draw and r['chosen']==chosen,'site not frozen draw on complete legal pool');sites[k]=chosen
 elif typ=='demand':
  kind=r['kind'];j=r['ordinal'];tid=b['first'] if a==-1 else 3-b['first'];g=(kind,tid);cue=obs(view,front)
  ck(a!=-2 and o in grant and r['token']==tid and j==(1 if a==-1 else 2) and kind in (0,1) and r['frozen']==(a>=0) and r['records']==len(hist[o]) and r['step']==s['steps'] and r['view']==view and r['front']==front and not s['terminal'] and cue[2:4]==(0,0) and (k,kind) not in demand,'choice is not a fresh lawful cue')
  if kind==0:ck(cue[:2]==(0,tid) and s['objects'][tid-1]==relidx(front,b) and (a<0 or r['step']==entries[o]['state']['steps']),'second not genuinely unhandled or same entry')
  else:ck(cue[:2]==(tid,0) and k in sites and sites[k]==front and front!=picks[k,0],'unknown/occupied/origin destination')
  cold=b['cold'][2*(j-1)+kind];ck(cold==r['cold'],'changed frozen order')
  guesses_,pred=guesses(hist[o],cue,g,cold,a)
  ck(guesses_==r['choices'] and pred==[r['pred3'],r['pred4']],'pre-action predictions differ from own-only independent reconstruction')
  demand[k,kind]=r;demand_steps[k,r['step']]=r
 elif typ=='hand_before':
  kind=r['kind'];att=r['attempt'];d=demand[k,kind];trace=orders[k,kind]
  ck(d['token']==r['token'] and r['ordinal']==d['ordinal'] and r['step']==s['steps'] and 1<=att<=2 and att==len(trace)+1,'bad ordered decision')
  sel=d['choices'][0 if a==-1 else a][0];ck(r['code']==(sel if att==1 else 7-sel) and (att==1 or not trace[-1]['met']),'rescue repeated paid code or probed after success')
  ck(pr[at+1]['type']=='before' and pr[at+1]['action']==r['code'] and (pr[at+1]['owner'],pr[at+1]['arm'])==k,'code chosen after outcome')
 elif typ=='before':
  cm,out=pr[at+1:at+3];act=r['action'];step=s['steps']
  ck(act in ((0,1,2) if a==-2 else (0,1,2,3,4)) and not s['terminal'] and r['world']==b['world'] and r['charge']==s['charge'] and r['body']==ownpos(b,s) and r['view']==view and r['step']==step,'clock, hand choice or input substitution')
  ck(cm['type']=='commit' and out['type']=='receipt' and all((q['owner'],q['arm'],q['action'],q['step'])==(o,a,act,step) for q in (cm,out)) and cm['public']==pubhash(view),'missing/publicly inconsistent precommit')
  if act in (3,4):ck(pr[at-1]['type']=='hand_before' and pr[at+3]['type']=='hand_after','untracked physical attempt')
  check_sight(view,b,s);occupied=s['hand'];move,pick,drop=transit(b,s,act)
  cost=laws[(o-1)%4][int(bool(occupied))][int(view['cells'][71])] if move else 1
  s['charge']+=cost;ck((out['move'],out['pick'],out['drop'],out['front'],out['charge'],out['total'],out['halt'])==(bool(move),pick,drop,front,cost,s['charge'],s['terminal']),'world receipt, position or energy not independently reproduced')
  nxt=out['view'];check_sight(nxt,b,s);views[k]=nxt;ingest(nxt,ownpos(b,s),seen[k]);count[k]+=1;fees[k]+=cost;paths[k].append(act)
  if pick:ck((k,0) not in picks,'multiple acquisitions for one target');picks[k,0]=front
  if drop:ck((k,1) not in places and sites.get(k)==front and front!=picks[k,0],'fictitious changed-location drop');places[k,1]=front
 elif typ in ('commit','receipt'):
  ck(pr[at-(1 if typ=='commit' else 2)]['type']=='before','orphan physical receipt')
 elif typ=='hand_after':
  hand=pr[at-4];before=pr[at-3];out=pr[at-1];d=demand[k,r['kind']]
  ck(hand['type']=='hand_before' and out['type']=='receipt' and r['endstep']==s['steps']==before['step']+1 and r['cost']==out['charge'] and all(r[f]==hand[f] for f in ('owner','arm','ordinal','kind','token','attempt','code')),'paid causal learning mismatch')
  pre=obs(before['view'],d['front']);post=obs(out['view'],d['front']);goal=(r['kind'],r['token'])
  met_=met(post,goal);no=all(before['view'][z]==out['view'][z] for z in ('dir','initial','hand','ref','cells'))
  ck(not met(pre,goal) and no==r['no_effect'] and met_==r['met'],'synthetic no-effect or mislabeled outcome')
  orders[k,r['kind']].append(r)
  if no:neg[o,a,r['code']]+=1
  if a==-1:hist[o].append((pre,r['code'],post,r['cost'],goal));ck(len(hist[o])<=4,'owner record cap')
 elif typ in ('cut','suffix'):
  trace=[v for kind in (0,1) for v in orders[k,kind]]
  pk=orders[k,0];pl=orders[k,1];pp=bool(pk and pk[0]['met']);dp=bool(pl and pl[0]['met'])
  got=bool(pk and pk[-1]['met']);full=bool(pl and pl[-1]['met'])
  token=b['first'] if a==-1 else 3-b['first'];ix=token-1;initial=b['state']['objects'] if a==-1 else entries[o]['state']['objects']
  physical=bool((k,1) in places and sites.get(k) is not None and not s['hand'] and s['objects'][ix]==relidx(sites[k],b)!=initial[ix] and s['objects'][1-ix]==initial[1-ix])
  ck(physical==full==r['placed'] and ((r['status']=='FIRST_COMPLETE') if typ=='cut' else (r['status']=='SECOND_COMPLETE'))==full and got==r['picked'] and pp==r['first_pick'] and dp==r['first_place'] and r['negative']==[neg[o,a,3],neg[o,a,4]] and sum(q['no_effect'] for q in trace)==r['no_effects'] and r['attempts']==len(trace) and r['chosen']==sites.get(k) and r['state']==ss(s) and r['records']==len(hist[o]) and r['entry']==bool(pk or (k,0) in demand),'false closure/first-choice credit')
  if a==-1:
   ck(ph==1 and r['issued']==(o in grant) and r['frozen']==full and len(hist[o])==len(trace) and len(hist[o])<=4,'prefix memory or invented grant')
   if full:birthsnaps[o]=verify_snapshot('prefix',o,r['wire'])
   else:ck(r['wire']==0 and all(0<(p/f'partial-{part}-{o}.bin').stat().st_size<=16384 for part in ('world','body','model')),'missing partial originals')
  else:ck(ph==2 and k not in ends and r['frozen'] and not r['issued'] and len(pk)>0,'invalid heldout verification');ends[k]=r
 elif typ=='cost':
  ck(k in ends and r['steps']==count[k] and r['cost']==fees[k] and r['same_model'] and k not in costrows,'incorrect charged suffix');costrows[k]=r
 checks+=1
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
 rec=hist[o];wire=bytearray(struct.pack('<IBQQBB',0x35314c47,1,o,170000+o,int(cuts[o]['placed']),len(rec)));latest=[0,0,0]
 def fields(v):return bytes([v[0],v[1],v[2]+1,v[3],v[4]+16,v[5]+16])
 for u,code,v,c,g in rec:
  wire.extend(fields(u)+bytes([code])+fields(v)+bytes([c,*g]))
  if not met(u,g) and met(v,g):latest[0]=latest[1+g[0]]=code
 wire.extend(latest)
 for held in (0,1):
  for cls in (0,1,2):
   for a in (3,4):wire.extend(cell(rec,a,(held,cls)))
 wire.extend(struct.pack('<Q',fnv(wire)));return bytes(wire)
for o in N:
 m=expected_model(o)
 ck(len(m)==118+16*len(hist[o]) and m==(birthsnaps[o][2] if cuts[o]['placed'] else (p/f'partial-model-{o}.bin').read_bytes()),'actual memory is not exact public prefix evidence')
 if entries[o]['eligible']:ck(entrysnaps[o][2]==m,'between-PID learned model changed')
tickets=[[int(x) for x in s.split()] for s in (p/'prefix.tsv').read_text().splitlines()]
ck(tickets==[[o,int(cuts[o]['placed']),neg[o,-1,3],neg[o,-1,4]] for o in sorted(N)],'sealed source ticket mismatch')
eligible=sorted(o for o in N if entries[o]['eligible']);n=len(eligible);first_count=sum(c['placed'] for c in cuts.values())
neg3=sum(neg[o,-1,3] for o in N);neg4=sum(neg[o,-1,4] for o in N)
both={3-birth[o]['first'] for o in eligible}=={1,2};A=first_count>=18 and n>=16 and neg3+neg4>=8 and min(neg3,neg4)>=3 and both
ck(ga and [ga[f] for f in ('first_moves','eligible','negative3','negative4','both_held_ids','pass')]==[first_count,n,neg3,neg4,both,A],'Gate A differs from observed source')
ck(set(reopens)=={o for o in N if cuts[o]['placed']},'incomplete process transition')
expected={(o,a) for o in eligible for a in range(6)} if A else set()
ck(set(starts)==set(ends)==set(costrows)==expected,'incomplete/unauthorized suffix comparison')
for ph in (1,2):
 ar=set(k for k in count if (k[1]==-1)==(ph==1))
 ck(sum(count[k] for k in ar)==phase[ph][-1]['actions'] and sum(fees[k] for k in ar)==phase[ph][-1]['charge'],'phase quantity discrepancy')
ck(sum(count.values())<=16384 and all(s['steps']<=128 for s in states.values()) and max(r['own_max'] for r in rows('end'))<=65536,'batch cap')
totalraw=sum(x.stat().st_size for x in p.rglob('*') if x.is_file());ck(totalraw<=64*1024*1024,'raw evidence size')
names=['B0','B1','B2','B2a','B34','B5_extra_prior'];summary={};paired={};D='NOT_SCORED';C=None
def sig(k):return (tuple(paths[k]),tuple(ends[k][j] for j in ('first_pick','first_place','picked','placed','status','no_effects')),fees[k],ends[k]['state'])
def payoff(k,h):
 t=orders[k,h];return bool(t and t[0]['met'])
def bothfirst(k):return payoff(k,0) and payoff(k,1) and ends[k]['placed']
def pair_avoided(base):
 plus=[];minus=[]
 for o in eligible:
  for kind in (0,1):
   kc=(o,4);kb=(o,base);tc,tb=orders[kc,kind],orders[kb,kind]
   if not tc or not tb:continue # never credit abstention/time-out as a saved incorrect action
   dc,db=demand[kc,kind],demand[kb,kind]
   if any(dc[f]!=db[f] for f in ('ordinal','kind','token','front','cold')) or any(dc['view'][f]!=db['view'][f] for f in ('cells','hand','dir','initial','ref')):continue
   # Same lawful context; clock can differ only after an actually paid first-operation difference.
   if tc[0]['code']==tb[0]['code']:continue
   if tc[0]['met'] and tb[0]['no_effect']:plus.append([o,kind])
   if tb[0]['met'] and tc[0]['no_effect']:minus.append([o,kind])
 return {'actually_avoided':plus,'reverse_losses':minus,'net':len(plus)-len(minus)}
if A:
 for a,name in enumerate(names):
  ks=[(o,a) for o in eligible];ksuf=sum(count[k] for k in ks)
  eligible_full=sum(bothfirst(k) for k in ks)
  def selected(k,h):
   d=demand.get((k,h))
   return bool(d and d['choices'][a][1]!=-1)
  summary[name]={
   'eligible':n,'first_pick':sum(payoff(k,0) for k in ks),'first_place':sum(payoff(k,1) for k in ks),
   'both_first_and_complete':eligible_full,'eventual_complete':sum(ends[k]['placed'] for k in ks),
   'pick_not_reached':sum((k,0) not in demand for k in ks),'place_not_reached':sum((k,1) not in demand for k in ks),
   'pick_rescues':sum(len(orders[k,0])==2 for k in ks),'place_rescues':sum(len(orders[k,1])==2 for k in ks),
   'failed_first':sum(bool(orders[k,h] and not orders[k,h][0]['met']) for k in ks for h in (0,1)),
   'total_no_effect':sum(ends[k]['no_effects'] for k in ks),'actual_first_hand_choices':sum((k,h) in demand for k in ks for h in (0,1)),
   'evidence_or_prior_supported':sum(selected(k,h) for k in ks for h in (0,1)),'fallback_unknown':sum((k,h) in demand and not selected(k,h) for k in ks for h in (0,1)),
   'B34_prediction_known_on_selected_first':sum(demand[k,h]['pred'+str(orders[k,h][0]['code'])][0] for k in ks for h in (0,1) if orders[k,h]),
   'B34_prediction_known_wrong_on_selected_first':sum(1 for k in ks for h in (0,1) if orders[k,h] for v in [demand[k,h]['pred'+str(orders[k,h][0]['code'])]] if v[0] and met((v[2],v[3],0,0,0,0),(h,3-birth[k[0]]['first']))!=orders[k,h][0]['met']),
   'suffix_steps':ksuf,'suffix_charge':sum(fees[k] for k in ks),
   'whole_steps':ksuf+sum(count[o,-1]+count[o,-2] for o in eligible),'whole_charge':sum(fees[k]+fees[k[0],-1]+fees[k[0],-2] for k in ks),
   'decision_permission_bytes':sorted({starts[k]['perm_bytes'] for k in ks}),'common_model_bytes':sorted({starts[k]['model_bytes'] for k in ks}),'common_own_bytes':sorted({starts[k]['common_own_bytes'] for k in ks}),
   'statuses':dict(collections.Counter(ends[k]['status'] for k in ks)),'false_complete':0}
 for a in (0,1):paired[names[a]]=pair_avoided(a)
 best=max(summary[names[a]]['both_first_and_complete'] for a in (0,1));best_set=[a for a in (0,1) if summary[names[a]]['both_first_and_complete']==best]
 conservative_saved=min(paired[names[a]]['net'] for a in best_set)
 p34=summary['B34'];C=(100*p34['first_pick']>=85*n and 100*p34['both_first_and_complete']>=75*n and 100*(p34['both_first_and_complete']-best)>=20*n and conservative_saved>=6 and not p34['false_complete'])
 identical=all(sig((o,3))==sig((o,4)) for o in eligible)
 better_count=sum(bothfirst((o,4)) for o in eligible)>sum(bothfirst((o,3)) for o in eligible)
 D='MINIMAL_GOAL_ACTION_ASSOCIATION_SUFFICIENT' if identical and C else ('B2A_B34_EQUAL_NO_EFFICACY_PROMOTION' if identical else 'CONDITIONAL_ACTION_MODEL_CANDIDATE' if C and better_count else 'NO_INCREMENTAL_CONDITIONAL_ADVANTAGE')
result={'scope':'One bounded native two-item hand-choice task; locomotion assisted, not acquired. Six actual branches; B3/B4 one isomorphic branch. No subjective or open-ended learning claim.',
 'decision':'NOT_SCORED_INSUFFICIENT_EXPLORATORY_CONTRAST' if not A else 'PHYSICAL_GATE_C_MET' if C else 'PHYSICAL_GATE_C_NOT_MET',
 'gate_A':{'pass':A,'first_moves_of_24':first_count,'eligible':eligible,'noneligible':{o:entries[o]['reason'] for o in sorted(N-set(eligible))},'real_cold_no_effects':{'3':neg3,'4':neg4},'second_ids':sorted({3-birth[o]['first'] for o in eligible})},
 'gate_B':{'status':'EXACT_OWNER_EVIDENCE_RESTORED' if A else 'NOT_FORMALLY_SCORED','model_wire_reconstructed_for':len(N),'restored_prefixes':len(reopens),'mutable_suffixes':0,'distinct_pids':[phase[k][0]['pid'] for k in (1,2)]},'gate_C':C,'gate_D':D,'arms':summary,'paired_native_no_effect_savings':paired,
 'raw_paid_actions':sum(count.values()),'raw_actual_charge':sum(fees.values()),'native_raw_bytes':totalraw,'audit_checked_events':checks,'independent_owners':24,'teacher_calls':0}
print(json.dumps(result,sort_keys=True,indent=2))
