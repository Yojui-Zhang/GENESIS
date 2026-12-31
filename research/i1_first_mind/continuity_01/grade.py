"""CONTINUITY-01 independent raw custody/semantic grade, never executes candidate."""
from pathlib import Path,PurePosixPath
import collections as C,copy,hashlib,json,itertools as I,sys
OPS=('STATUS','RECALL','EXPLAIN');FAMILY=list(I.product(I.permutations(OPS),('forward','reverse')))
E=('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt')
checks=C.Counter();bad=[];context='batch'
def ck(name,v):
    checks[name]+=1
    if not v:bad.append({'scope':context,'check':name})
def need(name,v):
    ck(name,v)
    if not v:raise ValueError(name)
def sha(b):return hashlib.sha256(b).hexdigest()
def order(m,d,p):
    s=[m[i] for i in p];return s if d=='forward' else s[::-1]
def hist(mask,demos):return 'UNKNOWN' if not demos else 'CONTRADICTION' if not mask else 'CONFIRMED' if mask&(mask-1)==0 else 'PARTIAL'
def one(t,k):
    a=[x for x in t[1] if x['kind']==k];need('one actual '+k,len(a)==1);return a[0]
def st(t):return t[2]['state']
def semantic_state(s):return {k:v for k,v in s.items() if k!='management_bytes'} if s is not None else None
def same_semantic(a,b):return semantic_state(a)==semantic_state(b)
def ops(t):return [x for x in t[1] if x['kind']=='step_receipt']
def projected(t):return [{'owner':x['owner'],'context':x['context'],'slot':x['slot'],'work_id':x['work_id'],'op':x['op'],'status':x['functional']['status'],'valid_work':x['valid_work'],'confirmed':x['functional']['confirmed'],'cost':x['functional']['cost']} for x in ops(t)]

def custody(root,fixture):
    def path(s):
        q=PurePosixPath(s);p=root.joinpath(*q.parts);need('actual confined regular archival file',not q.is_absolute() and '..' not in q.parts and p.resolve()==p and p.is_file() and not p.is_symlink());return p
    def lines(p):
        b=p.read_bytes();a=b.splitlines(keepends=True);need('actual original LF lines',all(x.endswith(b'\n') for x in a));return b,a
    b,a=lines(root/'activity.stdout');rows=[json.loads(x) for x in a];cfg=rows[0];need('actual one configuration/summary',cfg['kind']=='configuration' and rows[-1]['kind']=='summary' and sum(x['kind']=='configuration' for x in rows)==sum(x['kind']=='summary' for x in rows)==1)
    ck('exact frozen input, reused external transport and actual binary',cfg['cases_sha']==sha((root.parent/'cases.json').read_bytes()) and cfg['native_binary_sha']==sha((root/'genesis_continuity').read_bytes()) and cfg['transport_sha']==sha((root.parent.parent/'compose_01'/'experiment.py').read_bytes()) and cfg['seed']==fixture['seed'] and cfg['formal_fixture_in_native'] is False)
    by=C.defaultdict(list);starts={};ends={};commits={};receipts={};ordr=C.defaultdict(list);parts=C.Counter();live=pending=None
    for n,r in enumerate(rows):
        k=r['kind'];p=r.get('process_id');by[k].append(r)
        if k=='process_start':
            need('actual sequential single child start',live is pending is None and p not in starts);starts[p]=(n,r);live=p
        elif k=='command_commit':
            key=(p,r['command_id']);need('actual command precommitted to live child',p==live and pending is None and key not in commits and key[1]==len(ordr[p])+1);commits[key]=(n,r);pending=key;ordr[p].append(key)
        elif k=='command_receipt':
            key=(p,r['command_id']);need('actual receipt of same pending command',p==live and key==pending and key not in receipts);receipts[key]=(n,r);pending=None
        elif k=='process_exit':need('actual child exit before next launch',live==p and pending is None and p not in ends);ends[p]=(n,r);live=None
    need('all native processes and actual command refs complete',live is pending is None and starts.keys()==ends.keys() and commits.keys()==receipts.keys())
    records={};trajectories=C.defaultdict(list);pids=set();files=set();native_rows=0
    for p,(i,s) in starts.items():
        j,e=ends[p];tid=s['trajectory_id'];parts[tid]+=1;part=parts[tid];scope=s['scope'];mode=s['mode'];cid=s['case_id']
        ck('actual distinct PID and correct independent trajectory cwd/part/mode',type(s['pid']) is int and s['pid']>0 and s['pid'] not in pids and p==f'{tid}-p{part:02d}' and s['part']==part and s['cwd']==f'user_dirs/{tid}' and (root/s['cwd']).resolve()==root/s['cwd'] and (root/s['cwd']).is_dir() and (scope=='formal' and mode in ('C0','C1') and tid==cid+'-'+mode and s['argv_mode']=='normal' or scope=='control' and mode=='CONTROL' and cid==tid and s['argv_mode']==('test' if part==1 else 'normal')));pids.add(s['pid'])
        for key,suf in [('commands_path','.commands.tsv'),('stdout_path','.stdout.jsonl'),('stderr_path','.stderr'),('exit_path','.exit.json')]:
            expected='processes/'+p+suf;need('unique confined process file',s[key]==expected and expected not in files);files.add(expected)
        cb,cl=lines(path(s['commands_path']));ob,ol=lines(path(s['stdout_path']));eb=path(s['stderr_path']).read_bytes();ex=json.loads(path(s['exit_path']).read_bytes());native_rows+=len(ol)
        ck('exact native original byte hashes/actual clean child exit',e['commands_sha']==sha(cb) and e['stdout_sha']==sha(ob) and e['stderr_sha']==sha(eb) and not eb and e['commands']==len(cl)==len(ordr[p]) and e['stdout_lines']==len(ol) and e['trailing_bytes']==0 and e['returncode']==0 and e['normal_exit_requested'] and ex=={k:v for k,v in e.items() if k not in ('kind','exit_path')} and all(e[k]==s[k] for k in ('case_id','trajectory_id','scope','mode','process_id','pid')))
        ck('actual cumulative bounded child resource',0<s['child_cpu_cap']<=cfg['stage_cpu_cap']<=300 and 0<=s['cumulative_cpu_at_launch']<=e['cumulative_cpu_after_wait']<cfg['stage_cpu_cap'])
        at=0
        for key,line in zip(ordr[p],cl):
            ci,c=commits[key];ri,r=receipts[key];send=line[:-1].decode().split('\t');start,end=r['stdout_first_line'],r['stdout_last_line'];need('exact contiguous native stdout partition',start==at+1 and start<=end<=len(ol));seg=ol[start-1:end];at=end;vals=[json.loads(x) for x in seg];res=vals[-1];ev=vals[:-1]
            ck('actual command hash/fields and prospective ordering',i<ci<ri<j and c['send_requested']==send and c['command']==send[0] and c['command_sha']==r['command_sha']==sha(line) and all(r.get(k)==v for k,v in c.items() if k!='kind') and all(c[k]==s[k] for k in ('case_id','trajectory_id','scope','mode','process_id','pid')))
            ck('actual exact PID/command stdout receipt hash',sha(b''.join(seg))==r['stdout_slice_sha'] and sha(seg[-1])==r['result_line_sha'] and all(x['command_id']==key[1] and x['pid']==s['pid'] for x in vals) and res['kind']=='result' and all(x['kind']!='result' for x in ev) and (res['command'],res['status'],res['steps'])==(send[0],r['status'],r['steps']) and res['status'] in ('accepted','rejected','idle') and type(res['steps'])is int and 0<=res['steps']<=2)
            t=(send,ev,res);records[key]=t;trajectories[tid].append(t)
        need('no unparsed native output',at==len(ol));ck('actual explicit native process exit',records[ordr[p][-1]][0]==['exit'] and records[ordr[p][-1]][2]['status']=='accepted')
    ck('no hidden process archives',files=={p.relative_to(root).as_posix() for p in (root/'processes').iterdir()})
    def resolve(ref):
        key=(ref['process_id'],ref['command_id']);need('actual complete exact retained command ref',key in records and ref=={k:v for k,v in receipts[key][1].items() if k!='kind'});return records[key]
    return trajectories,resolve,by,starts,parts,{'configuration':cfg,'summary':rows[-1],'activity_sha':sha(b),'activity_rows':len(rows),'native_rows':native_rows,'commands':len(records),'children':len(starts)}

class Model:
    def __init__(self,c):
        self.owner=c['owner'];self.context=c['epoch'];self.tokens=c['tokens'];self.bindings=[];self.cands=list(enumerate(FAMILY));self.ledger=[];self.proposals=[];self.generation=0;self.boundaries=0;self.epoch_generation=0;self.slot=0;self.valid=0;self.active=False;self.corrections=0;self.demo_count=0;self.exact={}
    def mask(self):return sum(1<<i for i,_ in self.cands)
    def scope(self):return all(sum(b['op']==o for b in self.bindings)==1 for o in OPS)
    def authority(self):return bool(self.active and self.demo_count and self.cands and not self.corrections and self.scope())
    def proposal_current(self,p):return bool(self.authority() and not p['used'] and p['generation']==self.generation)
    def check(self,s):
        ck('actual independent current owner context active and boundary state',s['owner']==self.owner and s['context']==self.context and s['resource']['epoch']==self.context and s['active']==self.active and s['boundaries']==self.boundaries and s['epoch_generation']==self.epoch_generation)
        ck('actual complete chronological native slots/arrivals/work masks',s['slot']==s['arrivals']==s['memory_clock']==self.slot<=24 and s['known_mask']==s['attempted_mask']==(1<<self.slot)-1 and s['valid_mask']==self.valid and s['expired_mask']==s['queue_count']==0)
        q=s['resource'];ck('actual no spend/grant/source/effect or hidden learning',q['enabled'] and q['renewable'] and q['total_granted']==q['spent']==q['remaining']==q['serial']==q['observation']==s['activity_operations']==s['sequence']==s['experience_count']==s['belief_count']==s['evidence_order']==0 and not q['pending_id'] and not q['pending_phrase'] and not s['goal_active'] and not s['native_pending_effect'] and s['autobio_count']==s['autobio_serial']==self.corrections)
        ck('actual exact independent own binding/accounting and historical original epoch',s['bindings']==self.bindings and s['candidate_count']==len(self.cands) and s['candidate_mask']==self.mask() and s['generation']==self.generation and s['demonstration_count']==self.demo_count and s['contradiction']==(not self.cands) and s['ledger']==self.ledger and s['ledger_count']==len(self.ledger)<=8 and s['ledger_dropped']==0 and s['ledger_invalidated']==bool(self.corrections))
        for p in self.proposals:p['current']=self.proposal_current(p)
        ck('actual transient frozen proposal authority exactly epoch/generation scoped',s['proposal_count']==len(self.proposals)<=9 and s['proposals']==self.proposals)
        ck('actual declared measured memory/authority bounds',0<s['own_bytes'] and s['total_own_bytes']==s['own_bytes']+s['additional_private_bytes']<=32768 and 0<s['additional_private_bytes']<=2048 and 0<s['ledger_bytes']<=1536 and s['learner_bytes']+s['ledger_bytes']+s['proposal_bytes']<=s['additional_private_bytes'] and 0<s['management_bytes']<=8192 and s['shared_bytes']==0)
    def event(self,x,role,part,slot):ck('actual event matches live current owner/epoch/role/part/slot',x['owner']==self.owner and x['context']==self.context and x['role']==role and x['part']==part and x['slot']==slot)
    def primitive(self,v,role,part,phrase):
        need('actual prospective primitive chain',[x['kind'] for x in v]==list(E));a,o,d,w,x=v;self.slot+=1;u=self.slot
        for z in v:self.event(z,role,part,u)
        b=next((b for b in self.bindings if b['phrase']==phrase),None);need('actual legal exact own current binding',b is not None and self.active);op=b['op'];f=w['functional'];q=d['view']
        ck('actual commit/observation/decision/receipt agree and no paid query',a['event_id']==o['event_id']==w['work_id']==q['work']['id']==u and a['binding_index']==w['binding_index']==b['index'] and all(z['phrase']==phrase and z['op']==op for z in [a,o,w,q['work']]) and o['known'] and o['status']=='accepted' and o['native']['action']=='EXECUTE_KNOWN' and not o['native']['question_id'] and o['native']['budget_before']==o['native']['budget_after']==0 and o['due']==q['work']['due']==u+2 and q['work']['arrived']==q['slot']==u and q['work_legal'] and not q['teach_legal'] and q['queue_count']==1 and q['remaining']==q['spent']==0 and d['action']==w['action']=='WORK' and w['accepted'] and x['expired']==[])
        good=f['status']=='accepted';ck('actual functional receipt distinguishes truthful UNKNOWN from success/no external effect',f['operation']==op and f['status']==('accepted' if op=='STATUS' or self.corrections else 'unknown') and w['valid_work']==good and not f['cost'] and not f['confirmed'] and not f['source_id'] and not f['handle'] and not w['learning']['question_id'])
        b['uses']+=1;b['last_used']=u;b['successes']+=int(good);b['unresolved']+=int(not good)
        if good:self.valid|=1<<(u-1)
        return {'work_id':u,'slot':u,'binding_index':b['index'],'op':op,'functional_status':f['status'].upper(),'valid_work':good}
    def record(self,kind,transition,mask_before,mask_after,actual,pair,corr):
        return dict(id=len(self.ledger)+1,owner=self.owner,context=self.context,kind=kind,transition=transition,token1_id=pair[0] if pair else None,token2_id=pair[1] if pair else None,token1=self.tokens[pair[0]] if pair else None,token2=self.tokens[pair[1]] if pair else None,actual=actual,mask_before=mask_before,mask_after=mask_after,generation_before=self.generation,generation_after=self.generation+1,observed_slot=self.slot,observed_arrivals=self.slot,correction=corr)
    def query(self,send,t):
        q=one(t,'experience_receipt');self.event(q,send[0],0,self.slot);rec=send[0]=='recall';present=rec and len(send)==3;legal=not present or send[2] in [str(i) for i in range(1,9)];req=int(send[2]) if present and legal else None;authorized=send[1]==self.owner and legal;mask=self.mask();selected=None;evidence=[];hs='UNKNOWN';qs='REJECTED'
        if authorized and rec:
            want=req if present else len(self.ledger)
            if 1<=want<=len(self.ledger):selected=self.ledger[want-1];evidence=[selected];hs=hist(selected['mask_after'],any(x['kind']=='DEMO' for x in self.ledger[:want]));qs='CONFIRMED'
            else:qs='UNKNOWN'
        elif authorized:
            evidence=self.ledger.copy();hs=hist(mask,self.demo_count);qs='INVALIDATED' if self.demo_count and (self.corrections or not self.scope()) else hs
        last=lambda k:next((x['id'] for x in reversed(self.ledger) if x['kind']==k),None) if authorized else None
        expected=dict(query=send[0].upper(),requested_owner=send[1],requested_sequence=req,status=qs,historical_status=hs,authority_current=authorized and self.authority(),candidate_mask=mask if authorized else None,candidate_count=len(self.cands) if authorized else None,ledger_count=len(self.ledger) if authorized else None,ledger_dropped=0 if authorized else None,last_demo_id=last('DEMO'),last_correction_id=last('CORRECTION'),record=selected,evidence=evidence)
        actual={k:v for k,v in q.items() if k not in ('kind','command_id','pid','owner','context','role','part','slot')};ck('actual scoped typed historical evidence and current authority exact',actual==expected and t[2]['status']==('accepted' if authorized else 'rejected'));return qs

def audit_trajectory(records,c):
    models={};model=None;previous=None;lastpid=None;counts=C.Counter();queries=C.Counter();demo_order=[];positives=[];restores=[];checkpoint_states={};peak=C.Counter()
    for t in records:
        send,ev,r=t;cmd=send[0];s=r['state'];ok=r['status']=='accepted';pid=r['pid'];counts['commands']+=1;counts['steps']+=r['steps'];counts['valid_work']+=sum(w['valid_work'] for w in ops(t));counts['unknown_work']+=sum(w['functional']['status']=='unknown' for w in ops(t))
        if lastpid is not None and pid!=lastpid:model=None;previous=None
        lastpid=pid
        ck('read/save/pause/restore never performs native activity',cmd in ('demo','demo_partial','work','confirm') or not r['steps'] and not ops(t))
        if not ok:ck('actual refusal no state mutation/native activity',s==previous and not r['steps'] and not any(x['kind'] in E for x in ev))
        if cmd=='create':need('actual one new blank owner setup',model is None and ok and s is not None and send==['create',c['owner'],c['epoch'],*c['tokens']] and not ev);model=Model(c)
        elif cmd=='open':
            need('actual fresh process open only',model is None and previous is None and r['steps']==0)
            need('actual raw checkpoint open provenance',[x['kind'] for x in ev]==['checkpoint_commit','checkpoint_receipt']);ck('actual checkpoint open expected scope',all(x['operation']=='open' and x['name']==send[1] and x['requested_owner']==send[2] for x in ev))
            if ok:
                need('actual authorized previously saved owner checkpoint',send[1] in models and send[2]==c['owner']);model=copy.deepcopy(models[send[1]]);counts['restores']+=1;restores.append((pid,send[1]));ck('actual restore exactly prior paused native+research state',same_semantic(s,checkpoint_states[send[1]]) and not s['active'] and ev[-1]['owner']==s['owner'] and ev[-1]['context']==s['context'])
            else:ck('actual invalid/mismatched checkpoint rejected no owner',s is None)
        elif cmd in ('teach','correct') and ok:
            need('actual current native mapping holder',model is not None);p,op=send[1:];ck('actual passive teach/explicit correction',op in OPS and [x['kind'] for x in ev]==(['teach_commit','teach_receipt'] if cmd=='teach' else ['teach_commit','teach_receipt','experience_recorded']))
            for x in ev[:2]:model.event(x,cmd,0,model.slot);ck('actual map intent and receipt exact',x['phrase']==p and x['op']==op and x['operation']==cmd)
            ck('actual accepted mapping receipt',ev[1]['status']=='accepted')
            if cmd=='teach':ck('actual exact setup primitive mapping',p==c['phrases'][len(model.bindings)] and op==OPS[len(model.bindings)]);model.bindings.append(dict(index=len(model.bindings),phrase=p,op=op,uses=0,successes=0,unresolved=0,last_used=0))
            else:
                b=next(x for x in model.bindings if x['phrase']==p);old=b['op'];model.corrections+=1;rr=model.record('CORRECTION','CORRECTION',model.mask(),model.mask(),[],None,dict(binding_index=b['index'],old_op=old,new_op=op,summary_serial=model.corrections));ck('actual correction evidence no history rewrite',ev[-1]['record']==rr and old!=op);model.ledger.append(rr);b.update(op=op,uses=0,successes=0,unresolved=0)
            model.generation+=1
        elif cmd=='resume' and ok:ck('actual resume paused, no activity',model is not None and not model.active and not ev);model.active=True
        elif cmd=='pause' and ok:
            need('actual semantic pause after native activity',model is not None and model.active and [x['kind'] for x in ev]==['pause_commit','pause_receipt']);old=model.context;prior=len(model.proposals);before=model.generation;model.context=send[1];model.active=False;model.boundaries+=1;model.generation+=1;model.epoch_generation=model.generation;model.proposals=[]
            ck('actual pause exact epoch rotation/discarded transient proposals',old!=model.context and all(x['old_context']==old and x['new_context']==model.context and x['discarded_proposals']==prior and x['generation_before']==before for x in ev) and ev[0]['context']==old and ev[1]['context']==model.context and ev[1]['generation_after']==model.generation)
        elif cmd=='demo' and ok:
            need('complete actual native demo evidence',model is not None and len(ev)==12 and r['steps']==2 and ev[-2]['kind']=='demo_receipt' and ev[-1]['kind']=='experience_recorded');pair=tuple(model.tokens.index(x) for x in send[1:3]);actual=[model.primitive(ev[i*5:i*5+5],'demo',i+1,send[3+i]) for i in range(2)];seq=[x['op'] for x in actual];
            if c['scenario'] in ('complete','partial','correction','contradiction'):
                want=order(c['mapping'],c['direction'],pair);want=want[::-1] if c['scenario']=='contradiction' and len(demo_order)==1 else want;ck('actual external prescribed operator order, not supplied to learner',seq==want)
            before=model.mask();model.cands=[(i,(m,d)) for i,(m,d) in model.cands if order(m,d,pair)==seq];after=model.mask();transition='UNCHANGED' if before==after else 'CONTRADICTION' if not after else 'FIRST_UNIQUE' if after&(after-1)==0 and before&(before-1)!=0 else 'REDUCED';rr=model.record('DEMO',transition,before,after,actual,pair,None)
            ck('actual complete native order derived record, historical epoch and masks exact',ev[-1]['record']==rr and ev[-2]['complete'] and ev[-2]['admitted'] and ev[-2]['evidence_id']==rr['id'] and ev[-2]['sequence']==seq and ev[-2]['candidates']==len(model.cands));model.ledger.append(rr);model.generation+=1;model.demo_count+=1;counts['demos']+=1;demo_order.append(''.join('XYZ'[i] for i in pair))
            if pair not in model.exact:model.exact[pair]=seq
            elif model.exact[pair]!=seq:model.exact[pair]=None
        elif cmd=='propose':
            need('actual current actor and pure proposal receipt',model is not None and len(ev)==1);v=one(t,'prediction');pair=tuple(model.tokens.index(x) for x in send[1:3]);poss={tuple(order(m,d,pair)) for _,(m,d) in model.cands};hs='CONTRADICTION' if not poss else 'KNOWN' if len(poss)==1 else 'UNKNOWN';seq=list(next(iter(poss))) if len(poss)==1 else None;invalid=bool(model.corrections or model.demo_count and not model.scope());ps='INVALIDATED' if invalid else hs;pseq=None if invalid else seq;pid2=None
            if hs=='KNOWN' and not invalid and model.authority():
                pid2=f'P{model.generation}:{model.context}:{len(model.proposals)+1}';model.proposals.append(dict(id=pid2,generation=model.generation,token1=send[1],token2=send[2],sequence=seq,used=False,current=True))
            ck('actual proposal uses independent own finite consensus and full current epoch authority',v['historical_status']==hs and v['historical_sequence']==seq and v['status']==ps and v['sequence']==pseq and v['authority_current']==model.authority() and v['proposal_id']==pid2 and v['candidates']==len(model.cands) and v['arrivals']==model.slot and [v['token1'],v['token2']]==send[1:3] and v['b0_status']==('UNKNOWN' if pair not in model.exact else 'CONTRADICTION' if model.exact[pair] is None else 'KNOWN') and v['b0_sequence']==model.exact.get(pair) and ok==(not invalid and (hs!='KNOWN' or pid2 is not None)))
        elif cmd=='confirm':
            p=next((x for x in model.proposals if x['id']==send[1]),None) if model else None
            if ok:
                need('actual current authorized precommitted proposal',p is not None and model.proposal_current(p) and len(ev)==12 and ev[0]['kind']=='confirm_commit' and ev[-1]['kind']=='confirm_receipt' and model.slot+2<=24)
                seq=p['sequence'];a=ev[0];ck('actual exact current proposal frozen intent',a['proposal_id']==p['id'] and a['sequence']==seq)
                actual=[]
                for i,op in enumerate(seq):
                    b=next(x for x in model.bindings if x['op']==op);actual.append(model.primitive(ev[1+5*i:6+5*i],'confirm',i+1,b['phrase']))
                rr=ev[-1];ck('actual confirmed learned order and honest functional receipts',rr['proposal_id']==p['id'] and rr['sequence']==seq==[x['op'] for x in actual] and rr['completed'] and rr['valid_work_count']==sum(x['valid_work'] for x in actual));p['used']=True;positives.append(dict(id=p['id'],sequence=seq,actual=actual));counts['positive_confirm']+=1
            else:ck('actual stale previous ID cannot execute, even if fresh ordinal reused',not ev and (p is None or not model.proposal_current(p)));counts['stale_refusal']+=1
        elif cmd in ('recall','explain'):
            need('actual research query requires existing owner',model is not None);qs=model.query(send,t);queries[qs]+=1;ck('all actual query state exact unchanged',s==previous)
        elif cmd=='save':
            need('actual bounded paused source save',model is not None and not model.active and ok and [x['kind'] for x in ev]==['checkpoint_commit','checkpoint_receipt']);ck('actual save not a native mutation',s==previous);models[send[1]]=copy.deepcopy(model);checkpoint_states[send[1]]=copy.deepcopy(s)
        elif cmd in ('test_copy','test_partial_save'):
            ck('actual controlled test command never alters native state',s==previous and not r['steps']);
        elif cmd in ('inspect','exit'):
            ck('actual inspect or explicit exit state unchanged',ok and not ev and s==previous)
        else:ck('unexpected action outside declared study',False)
        if model is not None:
            need('actual current actor state available',s is not None);model.check(s)
            for k in ('own_bytes','total_own_bytes','additional_private_bytes','ledger_bytes','management_bytes','shared_bytes','slot','arrivals'):peak[k]=max(peak[k],s[k])
        else:ck('no native owner after failed fresh open',s is None)
        previous=s
    return dict(commands=counts['commands'],steps=counts['steps'],valid_work=counts['valid_work'],unknown_work=counts['unknown_work'],demos=counts['demos'],restores=counts['restores'],retained=previous['ledger_count'],dropped=previous['ledger_dropped'],query_statuses=dict(queries),demo_order=demo_order,positive_confirm=counts['positive_confirm'],stale_refusal=counts['stale_refusal'],positives=positives,actual_restores=restores,peak=dict(peak),final_state=previous)

class Reader:
    def __init__(self,b):self.b=b;self.i=0
    def take(self,n):need('actual checkpoint field within bounded payload',0<=n<=len(self.b)-self.i);v=self.b[self.i:self.i+n];self.i+=n;return v
    def u(self,n):return int.from_bytes(self.take(n),'little')
    def string(self,n):z=self.u(4);need('bounded actual checkpoint string',z<=n);return self.take(z).decode('utf8')
    def blob(self,n):z=self.u(4);need('bounded actual checkpoint nested file',z<=n);return self.take(z)
    def end(self):need('exact checkpoint payload consumed',self.i==len(self.b))

def envelope(b,magic,version):
    need('actual independent checkpoint outer magic/version/length/digest',len(b)>=48 and len(b)<=256*1024 and b[:8]==magic and int.from_bytes(b[8:12],'little')==version and int.from_bytes(b[12:16],'little')==len(b)-48 and hashlib.sha256(b[48:]).digest()==b[16:48]);return b[48:]
def checkpoint(b):
    r=Reader(envelope(b,b'GMCONT1\n',1));owner=r.string(4);epoch=r.string(64);tokens=[r.string(32) for _ in range(3)];generation=r.u(4);boundaries=r.u(4);epoch_generation=r.u(4);native=r.blob(256*1024)
    nr=Reader(envelope(native,b'GMCAND1\n',1));need('actual single selected native owner nested snapshot',nr.u(1)==1 and nr.u(1)==0);native_owner=nr.string(256);display=nr.string(256);inner=nr.blob(256*1024);envelope(inner,b'FM17CP6\n',6)
    native_state=dict(owner=native_owner,slot=nr.u(4),arrivals=nr.u(4),known_mask=nr.u(8),attempted_mask=nr.u(8),valid_mask=nr.u(8),expired_mask=nr.u(8));need('actual saved native queue empty',nr.u(4)==0);recent=nr.u(4);need('bounded saved native recent input',recent<=12)
    for _ in range(recent):nr.string(256)
    nr.end();count=r.u(1);need('actual research checkpoint bounded record count',count<=8);records=[]
    for _ in range(count):
        kind=r.u(1);trans=r.u(1);rid=r.u(1);origin=r.string(64);slot=r.u(1);arr=r.u(1);mb=r.u(2);ma=r.u(2);gb=r.u(4);ga=r.u(4)
        base=dict(kind=kind,transition=trans,id=rid,context=origin,observed_slot=slot,observed_arrivals=arr,mask_before=mb,mask_after=ma,generation_before=gb,generation_after=ga)
        if kind==0:
            base.update(token1_id=r.u(1),token2_id=r.u(1),actual=[dict(work_id=r.u(1),slot=r.u(1),binding_index=r.u(1),op=r.u(1),outcome=r.u(1)) for _ in range(2)])
        elif kind==1:base.update(correction=dict(binding_index=r.u(1),old_op=r.u(1),new_op=r.u(1),summary_serial=r.u(4)))
        else:raise ValueError('unexpected corrupted kind')
        records.append(base)
    r.end();return dict(owner=owner,context=epoch,tokens=tokens,generation=generation,boundaries=boundaries,epoch_generation=epoch_generation,native_sha=sha(native),inner_sha=sha(inner),native_state=native_state,display=display,records=records)
def raw_record(x):
    names=['REDUCED','FIRST_UNIQUE','UNCHANGED','CONTRADICTION','CORRECTION'];kind=0 if x['kind']=='DEMO' else 1;z={k:x[k] for k in ('id','context','observed_slot','observed_arrivals','mask_before','mask_after','generation_before','generation_after')};z.update(kind=kind,transition=names.index(x['transition']))
    if kind==0:z.update(token1_id=x['token1_id'],token2_id=x['token2_id'],actual=[dict(work_id=a['work_id'],slot=a['slot'],binding_index=a['binding_index'],op=OPS.index(a['op']),outcome=0 if a['functional_status']=='ACCEPTED' else 1) for a in x['actual']])
    else:
        a=x['correction'];z.update(correction=dict(binding_index=a['binding_index'],old_op=OPS.index(a['old_op']),new_op=OPS.index(a['new_op']),summary_serial=a['summary_serial']))
    return z

def main(argv):
    global context
    need('exact original root arg',len(argv)==2);root=Path(argv[1]).resolve();fixture=json.loads(Path('cases.json').read_bytes());adm=json.loads(Path('CASE_ADMISSION.json').read_bytes());ck('actual independently admitted frozen input',adm['status']=='PASS' and adm['input_sha256']==sha(Path('cases.json').read_bytes()))
    tr,resolve,by,starts,parts,raw=custody(root,fixture);cases={c['id']:c for c in fixture['cases']};expected={c+'-'+m for c in cases for m in ('C0','C1')}|{'NEGATIVE','PARTIAL_SAVE'};need('actual 16 paired formal trajectories and two controls',set(tr)==expected)
    end={x['trajectory_id']:x for x in by['trajectory_end']};need('actual one end each trajectory',set(end)==expected and len(end)==len(by['trajectory_end']))
    metrics={};cp_files=set();parsed={};allocation_differences=[]
    def meta(x):
        q=PurePosixPath(x['path']);p=root.joinpath(*q.parts);need('actual bounded confined checkpoint path',not q.is_absolute() and '..' not in q.parts and p.resolve()==p and p.name==x['name'] and p.suffix=='.continuity')
        if not x['exists']:ck('no forbidden test output file',not p.exists() and x['bytes']==0 and x['sha256'] is None);return None
        need('actual checkpoint regular file exact size/hash',p.is_file() and not p.is_symlink() and 0<p.stat().st_size==x['bytes']<=256*1024 and sha(p.read_bytes())==x['sha256']);cp_files.add(q.as_posix());return p.read_bytes()
    def valid_blob(x,pause,c):
        b=meta(x);p=checkpoint(b);s=st(pause);ck('actual exact saved scope/generation/boundary and original records in bytes',p['owner']==s['owner'] and p['context']==s['context'] and p['tokens']==c['tokens'] and p['generation']==s['generation'] and p['boundaries']==s['boundaries'] and p['epoch_generation']==s['epoch_generation'] and p['records']==[raw_record(q) for q in s['ledger']]);ck('actual nested native snapshot owner and chronological masks equal paused source',p['native_state']=={k:s[k] for k in ('owner','slot','arrivals','known_mask','attempted_mask','valid_mask','expired_mask')});parsed[x['path']]=p;return p
    for tid in sorted(tr):
        context=tid;z=end[tid]
        if tid in ('NEGATIVE','PARTIAL_SAVE'):c=dict(fixture['cases'][0],id=tid,owner='A',epoch='C01-CONT-'+tid,scenario=tid.lower(),demo_order=[])
        else:c=cases[z['case_id']]
        rows=tr[tid];m=audit_trajectory(rows,c);metrics[tid]=m;ck('actual exact aggregate and command refs',all(z[k]==m[k] for k in ('commands','steps','valid_work','unknown_work','demos','restores','retained','dropped','query_statuses')) and [resolve(q) for q in z['command_refs']]==rows and resolve(z['terminal_ref'])==rows[-2] and resolve(z['exit_ref'])==rows[-1])
        if z['scope']=='formal':
            mode=z['mode'];sc=c['scenario'];want=2 if sc=='partial' else 1;ck('exact paired independent formal scope/part and restores',parts[tid]==(want+1 if mode=='C1' else 1) and m['restores']==(want if mode=='C1' else 0) and len(z['boundaries'])==want and m['demo_order']==c['demo_order'])
            ck('actual continued learned capability only where lawful, honest contradiction/correction',m['positive_confirm']==int(sc in ('complete','partial')) and m['final_state']['candidate_count']==(0 if sc=='contradiction' else 1) and m['final_state']['ledger_invalidated']==(sc=='correction') and m['stale_refusal']>=want)
            if sc in ('complete','partial'):ck('actual continued learned order matches external expected held pair',m['positives'][0]['sequence']==order(c['mapping'],c['direction'],(1,0)))
            for b in z['boundaries']:
                pause=resolve(b['pause_ref']);pre=resolve(b['before_ref']);resume=resolve(b['resume_ref']);ck('actual exact semantic boundary and cleared old proposals',pause[0]==['pause',b['epoch']] and st(pause)['context']==b['epoch'] and not st(pause)['active'] and st(pause)['proposals']==[] and st(pause)['ledger']==st(pre)['ledger'] and resume[0]==['resume'] and st(resume)['active'] and st(resume)['context']==b['epoch'])
                if mode=='C1':
                    sv,ex,op=[resolve(b[k]) for k in ('save_ref','exit_ref','open_ref')];ck('genuine new PID after actual save and exit, exact pause/open no replay',sv[0]==['save',b['checkpoint']['name']] and ex[0]==['exit'] and op[0]==['open',b['checkpoint']['name'],c['owner']] and st(sv)==st(ex)==st(pause) and same_semantic(st(pause),st(op)) and b['paused_equal']==(st(pause)==st(op)) and sv[2]['pid']==ex[2]['pid']==b['old_pid']!=op[2]['pid']==b['new_pid']==resume[2]['pid'] and b['checkpoint']==b['checkpoint_after_open'] and op[2]['steps']==0);valid_blob(b['checkpoint'],pause,c)
                    if st(pause)['management_bytes']!=st(op)['management_bytes']:allocation_differences.append(dict(trajectory=tid,boundary=b['number'],saved=st(pause)['management_bytes'],restored=st(op)['management_bytes']))
                else:ck('C0 same in-process semantic boundary no checkpoint',all(b[k] is None for k in ('save_ref','exit_ref','open_ref','checkpoint','checkpoint_after_open')) and b['old_pid']==b['new_pid']==pause[2]['pid']==resume[2]['pid'])
            if sc=='partial':
                first=resolve(z['boundaries'][0]['pause_ref']);second=resolve(z['boundaries'][1]['pause_ref']);ck('actual unfinished first boundary then two new demonstrations and unique second restore',st(first)['candidate_count']==2 and st(second)['candidate_count']==1 and len(st(first)['ledger'])==1 and len(st(second)['ledger'])==3 and st(second)['ledger'][0]==st(first)['ledger'][0] and all(r['context']==z['boundaries'][0]['epoch'] for r in st(second)['ledger'][1:]))
    # Actual full pair equivalence: remove only external process metadata and
    # extra explicitly authorized file operations. Keep every semantic field,
    # original historical epoch, native receipt, accounting and result reason.
    def semantic(rows):
        return [(send,[{k:v for k,v in x.items() if k not in ('pid','command_id')} for x in ev],{k:(semantic_state(v) if k=='state' else v) for k,v in r.items() if k not in ('pid','command_id')}) for send,ev,r in rows if send[0] not in ('save','open','exit')]
    for cid,c in cases.items():
        context=cid;ck('100% actual continuous vs cross-process semantic trajectory equivalence',semantic(tr[cid+'-C0'])==semantic(tr[cid+'-C1']))
        a=[x for x in tr[cid+'-C0'] if x[0][0] not in ('save','open','exit')];b=[x for x in tr[cid+'-C1'] if x[0][0] not in ('save','open','exit')];ds=[dict(command=x[0][0],continuous=st(x)['management_bytes'],restored=st(y)['management_bytes']) for x,y in zip(a,b) if st(x)['management_bytes']!=st(y)['management_bytes']]
        if ds:allocation_differences.append(dict(case=cid,paired_management=ds))
    # Verify every capture's actual reference, not asserted driver outcome.
    for name,key in [('query_capture','query_ref'),('demo_capture','demo_ref'),('proposal_capture','propose_ref'),('confirmation_capture','confirm_ref'),('correction_capture','correction_ref')]:
        for x in by[name]:
            context=x['trajectory_id'];t=resolve(x[key]);prev=resolve(x['prior_ref']);ck('actual exact adjacent capture provenance',t[2]['pid']==prev[2]['pid'] and t[2]['command_id']==prev[2]['command_id']+1)
            if name=='query_capture':ck('actual scoped query metadata and unchanged native state',one(t,'experience_receipt')==x['receipt'] and st(t)==st(prev) and x['unchanged'])
            elif name in ('demo_capture','confirmation_capture'):
                ck('actual native operation projection exact',x['actual_operations']==projected(t))
                if name=='confirmation_capture' and x['stage']=='stale_cut1_old_id' and end[x['trajectory_id']]['scenario'] in ('complete','partial'):
                    ck('actual stale old ID refused while fresh same ordinal is current',t[2]['status']=='rejected' and any(p['current'] and p['id']!=x['proposal_id'] and p['id'].rsplit(':',1)[-1]==x['proposal_id'].rsplit(':',1)[-1] for p in st(prev)['proposals']))
            elif name=='proposal_capture':ck('actual prospective receipt projection exact',one(t,'prediction')==x['prediction'])
            else:ck('actual correction maps exact current primitive',t[0][2]==x['new_op'] and any(b['phrase']==t[0][1] and b['op']==x['old_op'] for b in st(prev)['bindings']))
    context='controls';mut={x['control']:x for x in by['mutation_capture']};neg={x['control']:x for x in by['negative_open']};need('actual six corrupt copies and wrong expected owner, exact denominator',set(mut)=={f'N{i:02d}' for i in range(1,7)} and set(neg)==set(mut)|{'N08'})
    ctrlc=dict(fixture['cases'][0],owner='A',epoch='C01-CONT-NEGATIVE');good=mut['N01']['source'];goodbytes=meta(good);goodp=checkpoint(goodbytes)
    for label,x in mut.items():
        t=resolve(x['mutation_ref']);src=meta(x['source']);dst=meta(x['destination']);ck('actual test mutation emitted only from test process, original byte identical',t[0]==['test_copy',x['source']['name'],x['destination']['name'],label] and t[2]['status']=='accepted' and src==goodbytes and x['source']==x['source_after'] and src!=dst)
        if label=='N01':ck('actual precise truncation of genuine checkpoint',dst==src[:-1])
        else:
            y=checkpoint(dst);ck('actual semantic corruption passes outer+inner digest, not just checksum mismatch',y['native_sha']==goodp['native_sha'] and y['inner_sha']==goodp['inner_sha'] and y['records']!=goodp['records'] and all(y[k]==goodp[k] for k in ('owner','context','tokens','generation','boundaries','epoch_generation','native_state')))
            old=goodp['records'];new=y['records'];ck('semantic corrupted record capacity unchanged',len(old)==len(new));expected_bad=copy.deepcopy(goodp);r0=expected_bad['records'][0]
            if label=='N02':r0['context']=goodp['context']
            elif label=='N03':r0['id']=2
            elif label=='N04':r0['mask_after']^=1
            elif label=='N05':next(a for a in expected_bad['records'] if a['kind']==1)['generation_after']+=1
            elif label=='N06':r0['actual'][0]['op']=3
            ck('actual deliberately corrupted single semantic field, all other bytes decoded equal',y==expected_bad)
            if label=='N02':ck('actual N02 original epoch corrupted to current',old[0]['context']!=new[0]['context']==y['context'])
            elif label=='N03':ck('actual N03 record sequence/order corrupted',[r['id'] for r in new]!=[r['id'] for r in old] or [r['observed_slot'] for r in new]!=[r['observed_slot'] for r in old])
            elif label=='N04':ck('actual N04 receipt-derived candidate mask corrupted',any(a['mask_after']!=b['mask_after'] for a,b in zip(old,new)))
            elif label=='N05':ck('actual N05 genuine correction generation corrupted',any(a['kind']==1 and (a['generation_before'],a['generation_after'])!=(b['generation_before'],b['generation_after']) for a,b in zip(old,new)))
            elif label=='N06':ck('actual N06 forbidden op in retained demonstration',any(r['kind']==0 and any(a['op']>=3 for a in r['actual']) for r in new))
    for label,x in neg.items():
        t=resolve(x['open_ref']);ck('actual native rejected corrupt/wrong-owner open, bytes unmodified before any state/work',t[0][0]=='open' and t[2]['status']=='rejected' and t[2]['steps']==0 and st(t) is None and x['checkpoint']==x['checkpoint_after'] and not ops(t));meta(x['checkpoint'])
        if label=='N08':ck('actual owner mismatch legitimate checkpoint',t[0][1:]==['good.continuity','B'] and x['checkpoint']==good)
    control_restores={x['control']:x for x in by['control_restore']};need('two genuine bounded control restores',set(control_restores)=={'NEGATIVE','PARTIAL_SAVE'})
    for label,x in control_restores.items():
        pause,op=resolve(x['pause_ref']),resolve(x['open_ref']);c=dict(fixture['cases'][0],owner='A',epoch='C01-CONT-'+label);ck('actual genuine fresh control restore exact prior state no replay',pause[2]['pid']!=op[2]['pid'] and op[2]['status']=='accepted' and same_semantic(pause[2]['state'],op[2]['state']) and op[2]['steps']==0 and x['equal']==(pause[2]['state']==op[2]['state']) and x['checkpoint']==x['checkpoint_after']);valid_blob(x['checkpoint'],pause,c)
        if st(pause)['management_bytes']!=st(op)['management_bytes']:allocation_differences.append(dict(control=label,saved=st(pause)['management_bytes'],restored=st(op)['management_bytes']))
    need('one actual N10 partial write control',len(by['partial_save_control'])==1);x=by['partial_save_control'][0];p,n,f=[resolve(x[k]) for k in ('prior_pause_ref','new_pause_ref','failure_ref')];ck('actual failed partial save preserves legitimate prior bytes and current different native state',x['prior']==x['after'] and meta(x['prior'])==meta(x['after']) and st(p)!=st(n) and st(n)==st(f) and x['unchanged_live'] and f[0]==['test_partial_save',x['prior']['name']] and f[2]['status']=='rejected' and f[2]['steps']==0)
    need('actual normal test-only command gate',len(by['normal_test_refusal'])==1);x=by['normal_test_refusal'][0];r=resolve(x['ref']);ck('actual default native mode refuses test-only mutation and creates no file',r[2]['status']=='rejected' and not r[1] and meta(x['destination']) is None)
    ck('actual exact checkpoint file/directory closure/no residual stages',cp_files=={p.relative_to(root).as_posix() for p in (root/'user_dirs').rglob('*') if p.is_file()} and {p.name for p in (root/'user_dirs').iterdir() if p.is_dir()}==expected and not any(p.is_dir() for d in (root/'user_dirs').iterdir() if d.is_dir() for p in d.iterdir()))
    context='batch';counts={m:sum(metrics[c+'-'+m]['restores'] for c in cases) for m in ('C0','C1')};ck('actual ten genuine normal cross-process restores, C0 zero',counts=={'C0':0,'C1':10});ck('actual matched legal continuation 4 each, no invalid authority',all(sum(metrics[c+'-'+m]['positive_confirm'] for c in cases)==4 for m in ('C0','C1')))
    summary=raw['summary'];ck('actual external archive denominator/resource cap',summary['formal_cases']==8 and summary['formal_trajectories']==16 and summary['control_cases']==2 and summary['child_processes']==raw['children'] and summary['originals_bytes']<=64*1024*1024 and not summary['formal_fixture_in_native'])
    for name,tids in [('C0',[c+'-C0' for c in cases]),('C1',[c+'-C1' for c in cases]),('control',['NEGATIVE','PARTIAL_SAVE'])]:
        q=C.Counter();[q.update(metrics[x]['query_statuses']) for x in tids];d=dict(**{k:sum(metrics[x][k] for x in tids) for k in ('commands','steps','valid_work','unknown_work','demos','restores','retained','dropped')},query_statuses=dict(q));actual=summary['controls'] if name=='control' else summary['formal'][name];ck('actual independent aggregate matches driver '+name,actual==d)
    report=dict(status='PASS' if not bad else 'FAIL',checks=sum(checks.values()),failed=len(bad),failures=bad,classes=dict(checks),formal_restores=counts,allocation_only_management_differences=allocation_differences,metrics=metrics,raw=raw,actual_user=False,formal_first_mind=False);(root/'grade.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('status','checks','failed','formal_restores','failures')},ensure_ascii=False));return int(bool(bad))
if __name__=='__main__':sys.exit(main(sys.argv))
