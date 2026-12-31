#!/usr/bin/env python3
"""One two-life native CLI smoke. The driver never reads a map answer to choose a command.
After all native processes exit, a separate local verifier reconstructs paid transitions."""
from pathlib import Path
import hashlib,json,os,struct,subprocess,sys,time

DIR=Path(__file__).resolve().parent
D=((0,-1),(1,0),(0,1),(-1,0))
READS=('inspect','observe','activity','memory','why')
PHASE={'EXPLORING','AWAIT_ASSIGN','TEMPORARY','RESTORE','COMPLETE'}
FIELDS=set('owner world step cost remaining hand body dir granted finished events phase ready stable paused pid'.split())
LIMIT=24*1024**2
N=0
def ck(v,s):
 global N
 N+=1
 if not v: raise ValueError(s)
def digest(b):return hashlib.sha256(b).hexdigest()
def store(f,b):
 with f.open('xb') as w:w.write(b)
def js(f,x):store(f,(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n').encode())
def pairs(a):
 r={}
 for k,v in a:ck(k not in r,'duplicate native field');r[k]=v
 return r
def pidless(s):return {k:v for k,v in s.items() if k not in ('pid','paused')}
def fields(d,names):ck(isinstance(d,dict) and set(d)==set(names),'wrong public response schema '+str(set(d)^set(names)))
def ident(s,o,w,p):
 fields(s,FIELDS);ck(s['owner']==str(o) and s['world']==str(w) and s['pid']==p,'changed identity')
 ck(0<=s['step']<=128 and s['remaining']==128-s['step'] and s['step']<=s['cost']<=6*s['step'] and s['dir'] in range(4) and s['hand'] in (0,1,2) and s['phase'] in PHASE,'invalid body')
 ck(len(s['body'])==2 and all(abs(v)<=12 for v in s['body']) and 0<=s['events']<=5,'body/experience cap')
 for k in ('granted','finished','stable','ready','paused'):ck(type(s[k]) is bool,'nonboolean '+k)
 ck((not s['finished'] or (s['granted'] and s['phase']=='COMPLETE')) and (not s['hand'] or not s['stable']),'physical flags')
class Native:
 def __init__(self,lab,tag,state):
  self.l=lab;self.tag=tag;self.state=state;self.trace=[];self.pp=lab.folder/tag
 def __enter__(self):
  self.i=self.pp.with_suffix('.stdin').open('xb');self.o=self.pp.with_suffix('.stdout').open('xb');self.e=self.pp.with_suffix('.stderr').open('xb')
  self.start=time.monotonic_ns()
  self.p=subprocess.Popen([str(self.l.elf),str(self.state)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.e,bufsize=0,close_fds=True,start_new_session=True)
  ck(self.p.pid not in self.l.pids,'PID reuse');self.l.pids.append(self.p.pid);return self
 def call(self,c,want=True):
  req=(c+'\n').encode('ascii');self.i.write(req);self.i.flush();self.p.stdin.write(req);self.p.stdin.flush()
  raw=self.p.stdout.readline(16385);self.o.write(raw);self.o.flush();ck(len(self.trace)<1400 and 0<len(raw)<=16384 and raw.endswith(b'\n'),'native line/command cap')
  r=json.loads(raw,object_pairs_hook=pairs);cmd=c.split()[0]
  ck(r.get('cmd')==cmd and r.get('ok') is want and isinstance(r['status'],str),self.tag+' '+cmd+': '+str(r.get('reason',r['status'])))
  extras=() if want else ('reason',)
  if want:extras={'observe':('view',),'activity':('task','grant_step'),'memory':('records','original','pending_move','source'),'why':('reason',),'run':('delta',),'resume':('delta',),'assign':('delta',),'explore':('delta',)}.get(cmd,())
  fields(r,{'ok','cmd','state','status',*extras})
  if r['state'] is not None:ident(r['state'],self.l.o,self.l.w,self.p.pid)
  if r.get('delta') is not None:fields(r['delta'],('actions','cost','events'))
  if not want:
   allowed={'run':{'user assignment required','paused; use resume'},'assign':{'assignment requires two seen objects and no existing grant'},'pause':{'not at a stable save boundary'},'save':{'not at a stable save boundary'},'open':{'foreign owner or world'} if len(c.split())==3 else {'truncated'}}
   ck(r['status']=='REJECTED' and r['reason'] in allowed[cmd],'wrong guard or nonpublic rejection detail')
  else:
   action={'INCOMPLETE','LIMIT','READY_TO_ASSIGN','UNKNOWN'} if cmd=='explore' else {'LIMIT','INCOMPLETE','UNKNOWN','BLOCKED','ALREADY_COMPLETE','PLACED','READY_TO_RESTORE','RESTORED_ONE','COMPLETE'}
   fixed={'new':'BORN','open':'OPENED','assign':'ASSIGNED','pause':'PAUSED','save':'SAVED','quit':'QUIT','inspect':'INSPECTED','observe':'OBSERVED','activity':'ACTIVITY','memory':'MEMORY','why':'WHY'}
   ck(r['status'] in (action if cmd in ('explore','run','resume') else {fixed[cmd]}),'unexpected public status')
  self.trace.append((c,r));return r
 def __exit__(self,typ,val,tb):
  try:
   self.p.stdin.close()
   if typ and self.p.poll() is None:self.p.kill()
   rc=self.p.wait(timeout=5);remain=self.p.stdout.read(16385)
   if remain:self.o.write(remain)
  finally:
   if self.p.poll() is None:self.p.kill();self.p.wait()
   self.p.stdout.close();self.i.close();self.o.close();self.e.close()
   paths=[self.pp.with_suffix('.'+k) for k in ('stdin','stdout','stderr')]
   js(self.pp.with_suffix('.process.json'),{'pid':self.p.pid,'rc':self.p.returncode,'calls':len(self.trace),'duration_ns':time.monotonic_ns()-self.start,'stdio_sha':{p.suffix:digest(p.read_bytes()) for p in paths}})
  if not typ:ck(rc==0 and not remain and not paths[2].stat().st_size,'unclean native exit')
def same(r,s):ck(r['state']==s,'read/reject unexpectedly changed state');return r
def inspect_all(p,s):
 for c in READS:same(p.call(c),s)
def reject(p,c,s):return same(p.call(c,False),s)
class Life:
 def __init__(self,elf,raw,t,pids):
  self.elf,self.t,self.o,self.w,self.pids=elf,t,t[0],t[1],pids
  self.folder=raw/('life-'+str(self.o));self.folder.mkdir(mode=0o700)
  self.state=self.folder/'state';self.state.mkdir(mode=0o700);self.path=self.state/'individual.gpv3'
  self.snap={};self.calls=[];self.held_rejects=0;self.dup=False;self.denied=False;self.why_incomplete='';self.reopened=False;self.grant_step=None
 def save(self,p,s,tag):
  same(p.call('save'),s);b=self.path.read_bytes();ck(0<len(b)<=16384,'snapshot limit')
  store(self.folder/(tag+'.bin'),b);self.snap[tag]=(b,s)
 def run(self):
  with Native(self,'p1',self.state) as p:
   s=p.call('new '+' '.join(map(str,self.t)))['state'];ck(not s['paused'] and s['step']==s['cost']==s['events']==0 and not s['granted'] and not s['hand'],'not blank')
   inspect_all(p,s);reject(p,'run 1',s);self.denied=True
   while not s['ready'] and s['remaining']:
    q=p.call('explore 1');s=q['state'];same(p.call('observe'),s)
    if q['delta']['actions']==0:break
   if s['ready'] and s['remaining']:
    self.save(p,s,'explored');inspect_all(p,s);same(p.call('save'),s);ck(self.path.read_bytes()==self.snap['explored'][0],'read-only snapshot changed')
    reject(p,'run 1',s)
    r=p.call('assign');s=r['state'];self.grant_step=s['step'];ck(r['status']=='ASSIGNED' and s['granted'] and not r['delta']['actions'] and not s['events'],'real explicit assignment')
    self.save(p,s,'assigned');reject(p,'assign',s);self.dup=True;inspect_all(p,s)
    for tick in range(129):
     if s['events']>=3 or not s['remaining']:break
     was=s;q=p.call('run 1');s=q['state'];same(p.call('observe'),s)
     if not was['hand'] and s['hand'] and not self.held_rejects:
      old=self.path.read_bytes();reject(p,'pause',s);reject(p,'save',s)
      ck(self.path.read_bytes()==old and not (self.state/'.individual.gpv3.stage').exists(),'incomplete overwrote saved work');self.held_rejects+=1;inspect_all(p,s)
     if s['events']>was['events'] and s['stable']:self.save(p,s,'placed'+str(s['events']))
     if not q['delta']['actions']:break
   if s['events']==3 and s['stable'] and s['granted']:
    ck(s['phase']=='RESTORE' and not s['finished'],'wrong cut');q=p.call('pause');s=q['state'];inspect_all(p,s);self.save(p,s,'cut')
   else:self.why_incomplete='no settled three-placement restoring cut'
   same(p.call('quit'),s)
  self.calls+=p.trace
  if 'cut' not in self.snap:return
  cut,old=self.snap['cut']
  with Native(self,'p2',self.state) as p:
   reject(p,'open %d %d'%(self.o+99,self.w),None)
   s=p.call('open')['state'];ck(s['paused'] and pidless(s)==pidless(old) and old['pid']!=s['pid'],'not authentic fresh reopen')
   self.reopened=True;inspect_all(p,s);self.save(p,s,'reopened');ck(self.path.read_bytes()==cut,'cut bytes changed on fresh reopen')
   reject(p,'run 1',s) # cannot execute while paused
   for tick in range(129):
    if s['finished']:break
    q=p.call(('resume' if tick==0 else 'run')+' 1');s=q['state'];same(p.call('observe'),s)
    if not q['delta']['actions'] or not s['remaining']:break
   inspect_all(p,s)
   if s['finished']:
    d=p.call('run');same(d,s);ck(d['status']=='ALREADY_COMPLETE' and d['delta']=={'actions':0,'cost':0,'events':0},'duplicate payment')
   else:self.why_incomplete='recovery ended incomplete: '+q['status']
   if s['stable']:self.save(p,s,'final')
   same(p.call('quit'),s)
  self.calls+=p.trace
 def bad(self):
  # Separate guard-only PID. Never replace the valid slot or create another life.
  if not self.snap:return False
  d=self.folder/'invalid-state';d.mkdir(mode=0o700);store(d/'.genesis-identity',(self.state/'.genesis-identity').read_bytes())
  b=next(iter(self.snap.values()))[0];store(d/'individual.gpv3',b[:-1]);old=digest((d/'individual.gpv3').read_bytes())
  with Native(self,'guard',d) as p:
   reject(p,'open',None);same(p.call('quit'),None)
  ck(digest((d/'individual.gpv3').read_bytes())==old,'malformed copy changed');return True

# EVALUATOR ONLY, invoked after both lives; decoded state/coordinates never fed into commands.
def u32(b,i):return struct.unpack_from('<I',b,i)[0]
def u64(b,i):return struct.unpack_from('<Q',b,i)[0]
def i32(b,i):return struct.unpack_from('<i',b,i)[0]
def checktag(b):
 h=14695981039346656037
 for c in b[:-8]:h=((h^c)*1099511628211)&((1<<64)-1)
 ck(h==u64(b,len(b)-8),'corruption checksum mismatch')
def decode(b,s,t):
 o,w=t[:2];ck(b[:7]==b'GEPV03\n' and u32(b,7)==1 and (u64(b,11),u64(b,19))==(o,w),'preview schema/identity')
 ck(tuple(b[27:29])==tuple(t[6:8]) and list(struct.unpack_from('<3Q',b,29))==t[8:11],'frozen placement plan changed')
 checktag(b);z=u32(b,53);j=b[57:57+z];ck(65+z==len(b) and j[:7]==b'GMREST1' and u32(j,7)==1 and (u64(j,11),u64(j,19))==(o,w),'nested envelope')
 checktag(j);blobs=[];off=27
 for _ in range(3):
  z=u32(j,off);off+=4;blobs.append(j[off:off+z]);off+=z
 ck(off+8==len(j),'nested section lengths');v,a,m=blobs
 n=i32(v,76);x,y,idir=struct.unpack_from('<3i',v,80);ck(n in (7,9,11) and len(v)==127+5*n*n and u64(v,4)==w and u64(v,12)==o,'native world identity/length')
 cells=[list(v[104+4*k:108+4*k]) for k in range(n*n)];origin=[next(i for i,c in enumerate(cells) if c[2]==j) for j in (1,2)]
 loc=104+4*n*n;px,py,d,hand,step=struct.unpack_from('<5i',v,loc);cur=list(v[loc+23:]);curpos=[cur.index(j) if j in cur else -1 for j in (1,2)]
 ck([px-x,py-y]==s['body'] and d==s['dir'] and hand==s['hand']==0 and step==s['step'] and i32(v,20)==s['cost'],'UI/world disagree')
 ck(len(a)==2562 and a[:4]==b'GCA1' and (u64(a,8),u64(a,16))==(o,w) and a[24]==t[3] and a[51:54]==bytes([d,idir,hand]),'own actor envelope')
 ck(m[:4]==b'GAM1' and (u64(m,8),u64(m,16))==(o,w) and m[24]==step and u32(m,25)==s['cost'] and (m[29]!=255)==s['granted'] and (m[34]!=255)==s['finished'],'own memory bindings')
 count=m[39];ck(count==s['events'] and len(m)==40+50*count,'saved event count')
 e=[]
 for k in range(count):
  v1=m[40+50*k:90+50*k];seq,obj,act,res=v1[:4];ck(seq==k+1 and obj in (1,2) and act==res==1,'bad paid event')
  e.append({'seq':seq,'id':obj,'from':[v1[4]-12,v1[5]-12],'to':[v1[6]-12,v1[7]-12],'pick_step':v1[8],'drop_step':v1[9],'pick_cost':u32(v1,10),'drop_cost':u32(v1,14),'result':True})
 return dict(n=n,cells=cells,start=(x,y),initial=idir,origin=origin,current=curpos,laws=struct.unpack_from('<6i',v,52),history=e,grant=m[29])
def add(a,b):return (a[0]+b[0],a[1]+b[1])
def view_at(g,rel,d,objects):
 n=g['n'];base=g['start'];x,y=add(base,rel)
 def floor(a,b):return 0<=a<n and 0<=b<n and not g['cells'][b*n+a][0]
 def visible(X,Y):
  if not(0<=X<n and 0<=Y<n):return False
  p,q=x,y;dx,dy=abs(X-x),abs(Y-y);sx,sy=(X>x)-(X<x),(Y>y)-(Y<y);i=j=0
  while i<dx or j<dy:
   c=(2*i+1)*dy-(2*j+1)*dx
   if not c:
    if not floor(p+sx,q) or not floor(p,q+sy):return False
    p+=sx;q+=sy;i+=1;j+=1
   elif c<0:p+=sx;i+=1
   else:q+=sy;j+=1
   if (i<dx or j<dy) and not floor(p,q):return False
  return True
 out=[];patch={}
 for f in range(-2,3):
  for r in range(-2,3):
   X=x+f*D[d][0]+r*D[(d+1)%4][0];Y=y+f*D[d][1]+r*D[(d+1)%4][1]
   if not visible(X,Y):out.append([-1,0,0,-1]);continue
   k=Y*n+X;w,st,_,terrain=g['cells'][k];v=[w,st,1+objects.index(k) if k in objects else 0,terrain-1]
   out.append(v);patch[X-base[0],Y-base[1]]=v
 return out,patch
def select_site(known,body,source,choice):
 q=[tuple(body)];reachable=set(q)
 for z in q:
  for dx,dy in D:
   p=(z[0]+dx,z[1]+dy)
   if p not in reachable and p in known and known[p][0]==0:q.append(p);reachable.add(p)
 pool=sorted((p for p,v in known.items() if not any(v[:3]) and p!=source and any(add(p,d) in reachable for d in D)),key=lambda p:(p[1],p[0]))
 return pool[choice%len(pool)] if pool else None
def verify(lab):
 t=lab.t;snaps={k:decode(b,s,t) for k,(b,s) in lab.snap.items()}
 if not snaps:return dict(owner=lab.o,qualified=False,restored=None,cause='no saved geometry for independent endpoint/vision audit',commands=len(lab.calls),reopened=False)
 g=next(iter(snaps.values()));o=g['origin'][:];n=g['n'];base=g['start'];pos=(0,0);h=0;angle=g['initial'];step=cost=0;hist=[];granted=False;grantat=None;held=None;target=None;known={};views=0;trueclosed=False;counts={};moves=0;sourceproof={}
 def relidx(p):
  X,Y=add(base,p);return Y*n+X
 def original_hist():
  a=[None,None]
  for e in hist:
   if a[e['id']-1] is None:a[e['id']-1]=e['from']
  return a
 for cmdline,r in lab.calls:
  cmd=cmdline.split()[0];s=r['state'];counts[cmd]=counts.get(cmd,0)+1
  if s is None:ck(not r['ok'] and cmd=='open','null native session');continue
  dt=s['step']-step;fee=s['cost']-cost;ck(dt in (0,1),'not one paid tick')
  pick=None
  if dt:
   ck(r['ok'] and cmd in ('explore','run','resume') and step<128 and not trueclosed,'physical work outside authorized command')
   ck(cmd=='explore' if not granted else cmd in ('run','resume'),'unauthorized paid work')
   np=tuple(s['body']);nd=s['dir'];nh=s['hand'];f=add(pos,D[angle]);k=relidx(f)
   ck(f in known,'front cell not previously observed')
   if np!=pos:
    ck(np==f and nd==angle and h==nh and known[f][0]==0,'ghost movement');hz=known[f][3];ck(fee==g['laws'][3*int(bool(h))+hz],'terrain/load charge')
    moves+=1
   elif nd!=angle:ck(nd in ((angle+1)%4,(angle-1)%4) and h==nh and fee==1,'unpaid turn')
   elif h!=nh:
    ck(granted and fee==1 and known[f][0]==0 and not known[f][1],'illegal hand action')
    if not h:
     ck(nh in (1,2) and o[nh-1]==k and known[f][2]==nh and held is None,'pickup source mismatch')
     held=(nh,f,step,s['cost']);pick=nh;o[nh-1]=-1
    else:
     ck(not nh and held and held[0]==h and k not in o and tuple(f)==target and f!=held[1] and not known[f][2],'wrong or forged placement')
     e={'seq':len(hist)+1,'id':h,'from':list(held[1]),'to':list(f),'pick_step':held[2],'drop_step':step,'pick_cost':held[3],'drop_cost':s['cost'],'result':True}
     hist.append(e);o[h-1]=k;held=None;target=None
   else:ck(fee==1,'unexplained effort')
   pos,angle,h=np,nd,nh;step=s['step'];cost=s['cost']
  else:
   ck(tuple(s['body'])==pos and s['dir']==angle and s['hand']==h and not fee,'unbilled physical state change')
  if r['ok'] and cmd=='assign':
   ck(not granted and not dt and s['ready'] and s['granted'],'unexpected implicit/repeated assignment');granted=True;grantat=step
  ck(granted==s['granted'] and len(hist)==s['events'],'forged grant or memory')
  cells,patch=view_at(g,pos,angle,o);known.update(patch)
  seen=[None,None]
  for a,v in known.items():
   if v[2]:ck(seen[v[2]-1] is None,'duplicate object in observed world');seen[v[2]-1]=list(a)
  if pick:
   origins=original_hist()
   if len(hist)<3:
    ck(pick==(t[6],3-t[6],t[7])[len(hist)],'temporary order');target=select_site(known,pos,held[1],t[8+len(hist)]) if step<128 else None
   else:
    ck(origins[pick-1] is not None,'no prior actual pick for selected return object');target=tuple(origins[pick-1])
  ck(s['ready']==all(p is not None for p in seen),'observation readiness leak')
  if s['finished']:
   ck(granted and len(hist)>=3 and not h and o==g['origin'],'false native completion');trueclosed=True
  ck(s['finished']==trueclosed,'task reopened after completion')
  expectedphase='COMPLETE' if trueclosed else ('TEMPORARY' if len(hist)<3 else 'RESTORE') if granted else ('AWAIT_ASSIGN' if s['ready'] else 'EXPLORING')
  ck(s['phase']==expectedphase,'wrong activity phase')
  if r['ok'] and 'delta' in r:
   ck(r['delta']=={'actions':dt,'cost':fee,'events':int(bool(dt and h==0 and hist and hist[-1]['drop_step']==step-1))},'delta not actual')
  if r['ok'] and cmd=='observe':
   v=r['view'];fields(v,('cells','objects','ref','initial_dir'));ck(v['cells']==cells and v['objects']==seen and v['ref']==t[3] and v['initial_dir']==g['initial'],'unobserved truth or incorrect view');views+=1
  if r['ok'] and cmd=='activity':ck(r['task']==('temporary_borrow_then_restore' if granted else None) and r['grant_step']==grantat,'wrong activity provenance')
  if r['ok'] and cmd=='memory':ck(r['records']==hist and r['original']==original_hist() and r['source']=='own_matched_pick_drop_receipts' and r['pending_move']==bool(h),'UI memory not true history')
  if r['ok'] and cmd=='why':
   if trueclosed:reason='Both objects were confirmed at their own first observed pickup positions; no more work is due.'
   elif step==128:reason='No native steps remain; unfinished work is not a success.'
   elif not granted:reason='Both objects have been observed; waiting for the user to assign work.' if s['ready'] else 'Only local exploration is permitted; the two objects have not both been observed.'
   elif h:reason=('An object is in hand but there is no known reachable ordinary placement.' if target is None else 'Holding an object; moving to the neutral ordinary site chosen after pickup.' if len(hist)<3 else 'Holding an object; returning it to its own first witnessed pickup position.')
   elif len(hist)<3:reason='The assigned temporary placement is still outstanding for object %d.'%(t[6],3-t[6],t[7])[len(hist)]
   else:
    src=original_hist();occ=[None if tuple(p) not in known else known[tuple(p)][2] for p in src]
    if None in occ:reason='Cannot certify the next return from my observed map: UNKNOWN.'
    elif occ==[1,2]:reason='I observe both objects already at the two remembered first pickup positions.'
    elif 0 not in occ:reason='Cannot certify the next return from my observed map: BLOCKED.'
    else:reason='Object %d is not at its first witnessed pickup position; that known destination is free.'%(1+occ.index(0))
   ck(r['reason']==reason,'why not true observed history')
  # Keep own transaction evidence at every saveable public state. Decoder independently compares actual disk states.
  if cmd=='save' and r['ok']:
   key=(step,cost,granted,trueclosed,len(hist));sourceproof[key]=(o[:],hist[:])
 for tag,st in snaps.items():
  _,s=lab.snap[tag];key=(s['step'],s['cost'],s['granted'],s['finished'],s['events'])
  ck(st['origin']==g['origin'] and st['cells']==g['cells'] and st['start']==g['start'] and st['laws']==g['laws'] and st['current']==sourceproof[key][0] and st['history']==sourceproof[key][1],'persisted environment/event not tied to paid evidence')
  ck(st['grant']==(grantat if s['granted'] else 255),'saved grant rewritten')
  if tag=='final' and s['finished']:ck(st['current']==st['origin'],'both true original positions not restored')
 return dict(owner=lab.o,reopened=lab.reopened,qualified=True,restored=trueclosed,raw_saved_end=('final' in snaps),cause=lab.why_incomplete or None,paid_steps=step,actual_charge=cost,movements=moves,events=len(hist),legal_views=views,commands=len(lab.calls),command_counts=counts,snapshot_count=len(snaps),largest_snapshot=max(len(b) for b,_ in lab.snap.values()),held_save_rejection=lab.held_rejects,assign_received=grantat is not None)
def main():
 elf=Path(sys.argv[1]).resolve(strict=True);out=Path(sys.argv[2]).resolve(strict=True)
 ck(elf.is_file() and out.is_dir() and not list(out.iterdir()),'fresh raw directory and built ELF required')
 data=[list(map(int,a.split())) for a in (DIR/'SMOKE_MAPS.tsv').read_text().splitlines()]
 ck(len(data)==2 and all(len(t)==11 for t in data) and len(set(t[2] for t in data))==2,'expected literal two-world draw')
 ps=[];lives=[]
 for t in data:
  l=Life(elf,out,t,ps);l.run();lives.append(l)
 guard=next((l.bad() for l in lives if l.snap),False)
 # No further native operations. Never derive command choices from evaluator truth, searches, or endpoint scoring.
 reports=[verify(l) for l in lives]
 required=dict(unassigned_noaction=all(l.denied for l in lives),duplicate_assign_rejected=any(l.dup for l in lives),unfinished_save_refused=any(l.held_rejects for l in lives),malformed_refused=guard,wrong_owner_refused=any(l.reopened for l in lives),closed_no_cost=any(r['restored'] for r in reports))
 passed=all(r['qualified'] for r in reports) and any(r['reopened'] and r['restored'] for r in reports) and all(required.values())
 report=dict(release_gate='PASS' if passed else 'NOT_PASS',life_results=reports,checks=N,controls=required,native_pids=ps,tested_elf_sha256=digest(elf.read_bytes()),external_teachers=0)
 js(out/'SUMMARY.json',report);ck(sum(p.stat().st_size for p in out.rglob('*') if p.is_file())<=LIMIT,'raw size cap')
 print(json.dumps(report,sort_keys=True))
 if not passed:raise SystemExit(2)
if __name__=='__main__':main()
