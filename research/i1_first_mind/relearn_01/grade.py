"""RELEARN-01 independent raw-only grader; no candidate or teacher import/execution.
Raw custody mechanics adapted from accepted prior CONTINUITY source, not its data/results.
"""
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
def hist(mask):return 'CONTRADICTION' if not mask else 'CONFIRMED' if mask&(mask-1)==0 else 'PARTIAL'
def one(t,k):
    a=[x for x in t[1] if x['kind']==k];need('one actual '+k,len(a)==1);return a[0]
def st(t):return t[2]['state']
def sem(s):return {k:v for k,v in s.items() if k!='management_bytes'} if s is not None else None
def ops(t):return [x for x in t[1] if x['kind']=='step_receipt']
def projected(t):return [{'owner':x['owner'],'context':x['context'],'slot':x['slot'],'work_id':x['work_id'],'op':x['op'],'status':x['functional']['status'],'valid_work':x['valid_work'],'confirmed':x['functional']['confirmed'],'cost':x['functional']['cost']} for x in ops(t)]

def custody(root,fixture):
    def path(s):
        q=PurePosixPath(s);p=root.joinpath(*q.parts);need('actual confined regular archival file',not q.is_absolute() and '..' not in q.parts and p.resolve()==p and p.is_file() and not p.is_symlink());return p
    def lines(p):
        b=p.read_bytes();a=b.splitlines(keepends=True);need('actual original LF lines',all(x.endswith(b'\n') for x in a));return b,a
    b,a=lines(root/'activity.stdout');rows=[json.loads(x) for x in a];cfg=rows[0];need('actual one configuration/summary',cfg['kind']=='configuration' and rows[-1]['kind']=='summary' and sum(x['kind']=='configuration' for x in rows)==sum(x['kind']=='summary' for x in rows)==1)
    ck('exact frozen input, reused external transport and actual binary',cfg['cases_sha']==sha((root.parent/'cases.json').read_bytes()) and cfg['native_binary_sha']==sha((root/'genesis_relearn').read_bytes()) and cfg['transport_sha']==sha((root.parent.parent/'continuity_01'/'experiment.py').read_bytes()) and cfg['prior_transport_sha']==sha((root.parent.parent/'compose_01'/'experiment.py').read_bytes()) and cfg['seed']==fixture['seed'] and cfg['formal_fixture_in_native'] is False)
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
        ck('actual distinct PID and correct independent trajectory cwd/part/mode',type(s['pid']) is int and s['pid']>0 and s['pid'] not in pids and p==f'{tid}-p{part:02d}' and s['part']==part and s['cwd']==f'user_dirs/{tid}' and (root/s['cwd']).resolve()==root/s['cwd'] and (root/s['cwd']).is_dir() and (scope=='formal' and mode=='R' and tid==cid and s['argv_mode']=='normal' or scope=='control' and mode=='CONTROL' and cid==tid and s['argv_mode']==('test' if cid=='PARTIAL_SAVE' and part==1 else 'normal')));pids.add(s['pid'])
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
        self.owner=c['owner'];self.context=c['epoch'];self.tokens=c['tokens'];self.bindings=[];self.cands=list(enumerate(FAMILY));self.ledger=[];self.proposals=[];self.generation=0;self.boundaries=0;self.epoch_generation=0;self.slot=0;self.valid=0;self.active=False;self.corrections=0;self.current_demos=0;self.all_demos=0;self.last_correction=0;self.exact={}
    def mask(self):return sum(1<<i for i,_ in self.cands)
    def scope(self):return len(self.bindings)==3 and all(sum(b['op']==o for b in self.bindings)==1 for o in OPS)
    def stage(self):
        if (self.all_demos or self.corrections) and not self.scope():return 'INVALIDATED'
        if not self.current_demos:return 'INVALIDATED' if self.corrections else 'UNKNOWN'
        return 'CONTRADICTION' if not self.cands else 'CONFIRMED' if len(self.cands)==1 else 'PARTIAL'
    def authority(self):return self.active and self.stage()=='CONFIRMED' and self.scope() and self.slot+2<=24
    def current(self,p):return self.authority() and not p['used'] and p['generation']==self.generation
    def check(self,s):
        ck('actual independent current scope/epoch/generation/boundary state',s['owner']==self.owner and s['context']==self.context and s['resource']['epoch']==self.context and s['active']==self.active and s['generation']==self.generation and s['boundaries']==self.boundaries and s['epoch_generation']==self.epoch_generation)
        ck('actual native chronological work/arrival/masks',s['slot']==s['arrivals']==s['memory_clock']==self.slot<=24 and s['known_mask']==s['attempted_mask']==(1<<self.slot)-1 and s['valid_mask']==self.valid and s['expired_mask']==s['queue_count']==0)
        q=s['resource'];ck('actual zero grants/source/world effects and no query-created canonical summary',q['renewable'] and q['enabled'] and q['total_granted']==q['spent']==q['remaining']==q['serial']==q['observation']==s['activity_operations']==s['sequence']==s['experience_count']==s['belief_count']==s['evidence_order']==0 and not q['pending_id'] and not q['pending_phrase'] and not s['goal_active'] and not s['native_pending_effect'] and s['autobio_count']==s['autobio_serial']==self.corrections)
        ck('actual independently derived current-only candidates and unchanged historical ledger',s['bindings']==self.bindings and s['candidate_mask']==self.mask() and s['candidate_count']==len(self.cands) and s['current_demo_count']==s['demonstration_count']==self.current_demos and s['historical_demo_count']==self.all_demos and s['last_correction_id']==self.last_correction and s['current_stage']==self.stage() and s['ledger_invalidated']==(self.stage()=='INVALIDATED') and s['contradiction']==(not self.cands) and s['ledger']==self.ledger and s['ledger_count']==len(self.ledger)<=8 and s['ledger_dropped']==0)
        for p in self.proposals:p['current']=self.current(p)
        ck('actual proposal generation/epoch/current scope authority',s['proposal_count']==len(self.proposals)<=9 and s['proposals']==self.proposals)
        ck('actual measured private/management/resource limits',s['total_own_bytes']==s['own_bytes']+s['additional_private_bytes']<=32768 and 0<s['additional_private_bytes']<=2048 and 0<s['ledger_bytes']<=1536 and s['learner_bytes']+s['ledger_bytes']+s['proposal_bytes']<=s['additional_private_bytes'] and 0<s['management_bytes']<=8192 and s['shared_bytes']==0)
    def event(self,x,role,part,slot):ck('actual event matches current owner/epoch/role/part/slot',x['owner']==self.owner and x['context']==self.context and x['role']==role and x['part']==part and x['slot']==slot)
    def primitive(self,v,role,part,phrase):
        need('exact native prospective/receipt chain',[x['kind'] for x in v]==list(E));a,o,d,w,x=v;self.slot+=1;u=self.slot
        for z in v:self.event(z,role,part,u)
        b=next((b for b in self.bindings if b['phrase']==phrase),None);need('actual current exact native binding with full legal scope',b is not None and self.active and self.scope());op=b['op'];f=w['functional'];q=d['view']
        ck('actual known observation and committed legal current queued operation',a['event_id']==o['event_id']==w['work_id']==q['work']['id']==u and a['binding_index']==w['binding_index']==b['index'] and all(z['phrase']==phrase and z['op']==op for z in (a,o,w,q['work'])) and o['known'] and o['status']=='accepted' and o['native']['action']=='EXECUTE_KNOWN' and not o['native']['question_id'] and o['native']['budget_before']==o['native']['budget_after']==0 and o['due']==q['work']['due']==u+2 and q['work']['arrived']==q['slot']==u and q['work_legal'] and not q['teach_legal'] and q['queue_count']==1 and q['remaining']==q['spent']==0 and d['action']==w['action']=='WORK' and w['accepted'] and x['expired']==[])
        good=f['status']=='accepted';ck('actual native operation true accepted/UNKNOWN, no fictitious external effect',f['operation']==op and f['status']==('accepted' if op=='STATUS' or self.corrections else 'unknown') and w['valid_work']==good and not f['cost'] and not f['confirmed'] and not f['source_id'] and not f['handle'] and not w['learning']['question_id'])
        if op in ('RECALL','EXPLAIN') and self.corrections:ck('actual native read success reflects real correction summary, not newly invented composition experience','CORRECTION' in f['detail'] and f'learning_serial={self.corrections}' in f['detail'] and 'not confirmed effect' in f['detail'])
        b['uses']+=1;b['last_used']=u;b['successes']+=int(good);b['unresolved']+=int(not good)
        if good:self.valid|=1<<(u-1)
        return dict(work_id=u,slot=u,binding_index=b['index'],op=op,functional_status=f['status'].upper(),valid_work=good)
    def record(self,kind,transition,mb,ma,actual,pair,corr):
        return dict(id=len(self.ledger)+1,owner=self.owner,context=self.context,kind=kind,transition=transition,token1_id=pair[0] if pair else None,token2_id=pair[1] if pair else None,token1=self.tokens[pair[0]] if pair else None,token2=self.tokens[pair[1]] if pair else None,actual=actual,mask_before=mb,mask_after=ma,generation_before=self.generation,generation_after=self.generation+1,observed_slot=self.slot,observed_arrivals=self.slot,correction=corr)
    def query(self,t):
        send=t[0];q=one(t,'experience_receipt');self.event(q,send[0],0,self.slot);rec=send[0]=='recall';present=rec and len(send)==3;legal=not present or send[2] in [str(i) for i in range(1,9)];req=int(send[2]) if present and legal else None;authorized=send[1]==self.owner and legal;selected=None;evidence=[];hs='UNKNOWN';qs='REJECTED'
        last=lambda k:next((x['id'] for x in reversed(self.ledger) if x['kind']==k),None) if authorized else None
        if authorized and rec:
            want=req if present else len(self.ledger)
            if 1<=want<=len(self.ledger):selected=self.ledger[want-1];evidence=[selected];hs='INVALIDATED' if selected['kind']=='CORRECTION' else hist(selected['mask_after']);qs='CONFIRMED'
            else:qs='UNKNOWN'
        elif authorized:
            evidence=self.ledger.copy();hs=hist(self.ledger[last('DEMO')-1]['mask_after']) if last('DEMO') else 'UNKNOWN';qs=self.stage()
        exp=dict(query=send[0].upper(),requested_owner=send[1],requested_sequence=req,status=qs,historical_status=hs,current_stage=self.stage() if authorized else None,authority_current=authorized and self.authority(),candidate_mask=self.mask() if authorized else None,candidate_count=len(self.cands) if authorized else None,ledger_count=len(self.ledger) if authorized else None,ledger_dropped=0 if authorized else None,last_demo_id=last('DEMO'),last_correction_id=last('CORRECTION'),record=selected,evidence=evidence)
        ck('actual scoped history separate from current relearned stage/authority, no foreign disclosure',exp=={k:v for k,v in q.items() if k not in ('kind','command_id','pid','owner','context','role','part','slot')} and t[2]['status']==('accepted' if authorized else 'rejected'));return qs

def audit_case(records,c):
    model=None;prev=None;pid=None;saved={};saved_state={};counts=C.Counter();query=C.Counter();stages=C.Counter();demos={'old':[],'new':[]};old_family=None;prediction_rows=[];confirmed=[];scope_refusals=C.Counter();peak=C.Counter();allocation=[];actual_restore=[]
    for t in records:
        send,ev,r=t;cmd=send[0];ok=r['status']=='accepted';s=st(t);counts['commands']+=1;counts['steps']+=r['steps'];counts['valid_work']+=sum(x['valid_work'] for x in ops(t));counts['unknown_work']+=sum(x['functional']['status']=='unknown' for x in ops(t))
        if pid is not None and pid!=r['pid']:model=None;prev=None
        pid=r['pid'];ck('non-native action never consumes real work',cmd in ('demo','work','confirm') or not r['steps'] and not ops(t))
        if not ok:ck('actual rejection never dispatches or mutates owner state',s==prev and not r['steps'] and not any(x['kind'] in E for x in ev))
        if cmd=='create':need('actual blank independent owner',model is None and ok and send==['create',c['owner'],c['epoch'],*c['tokens']] and not ev);model=Model(c)
        elif cmd=='open':
            need('actual fresh runtime open only',model is None and prev is None and not r['steps'] and [x['kind'] for x in ev]==['checkpoint_commit','checkpoint_receipt']);ck('actual checkpoint open precise expected scope',all(x['operation']=='open' and x['name']==send[1] and x['requested_owner']==send[2] for x in ev))
            if ok:
                need('actual previously saved valid same-owner state',send[1] in saved and send[2]==c['owner']);model=copy.deepcopy(saved[send[1]]);counts['restores']+=1;actual_restore.append((pid,send[1],model.stage()));ck('actual paused restore preserves historical and latest current evidence without replay',sem(s)==sem(saved_state[send[1]]) and not s['active'])
                if s['management_bytes']!=saved_state[send[1]]['management_bytes']:allocation.append(dict(file=send[1],saved=saved_state[send[1]]['management_bytes'],restored=s['management_bytes']))
            else:ck('actual wrong-owner open no state/effect',s is None and send[2]!=c['owner'])
        elif cmd in ('teach','correct') and ok:
            need('actual current own mapping holder',model is not None);p,op=send[1:];ck('actual passive mapping operation event order',op in OPS and [x['kind'] for x in ev]==(['teach_commit','teach_receipt'] if cmd=='teach' else ['teach_commit','teach_receipt','experience_recorded']))
            for x in ev[:2]:model.event(x,cmd,0,model.slot);ck('actual explicit mapping receipt exact',x['phrase']==p and x['op']==op and x['operation']==cmd)
            ck('actual accepted teach/correct receipt',ev[1]['status']=='accepted')
            if cmd=='teach':ck('actual original teaching exact phrase and op',p==c['phrases'][len(model.bindings)] and op==OPS[len(model.bindings)]);model.bindings.append(dict(index=len(model.bindings),phrase=p,op=op,uses=0,successes=0,unresolved=0,last_used=0))
            else:
                b=next(x for x in model.bindings if x['phrase']==p);old=b['op'];before=model.mask();model.corrections+=1;idx=model.corrections-1;swap=c['swap_ops'];want=(swap[0],swap[1]) if idx==0 else (swap[1],swap[0]);ck('actual native correction is exact lawful swap not direct structure edit',(old,op)==want and old!=op)
                if idx==0:old_family=list(model.cands)
                b.update(op=op,uses=0,successes=0,unresolved=0);rr=model.record('CORRECTION','CORRECTION',before,4095,[],None,dict(binding_index=b['index'],old_op=old,new_op=op,summary_serial=model.corrections));ck('actual correction preserves all old evidence and resets only current prior',ev[-1]['record']==rr);model.ledger.append(rr);model.last_correction=rr['id'];model.cands=list(enumerate(FAMILY));model.current_demos=0;model.exact={};ck('first swap duplicate scope; second full unique scope but current stage invalidated',model.scope()==(idx==1) and model.stage()=='INVALIDATED')
            model.generation+=1
        elif cmd=='resume' and ok:ck('actual explicit resume only paused owner',model is not None and not model.active and not ev);model.active=True
        elif cmd=='pause' and ok:
            need('actual explicit pause semantic boundary',model is not None and model.active and [x['kind'] for x in ev]==['pause_commit','pause_receipt']);old=model.context;discard=len(model.proposals);gen=model.generation;model.context=send[1];model.active=False;model.boundaries+=1;model.generation+=1;model.epoch_generation=model.generation;model.proposals=[];ck('actual pause retires transient proposals and rotates scope',all(x['old_context']==old and x['new_context']==model.context and x['discarded_proposals']==discard and x['generation_before']==gen for x in ev) and ev[-1]['generation_after']==model.generation)
        elif cmd=='demo' and ok:
            need('actual complete same-owner demo receipts before evidence',model is not None and len(ev)==12 and r['steps']==2 and ev[-2]['kind']=='demo_receipt' and ev[-1]['kind']=='experience_recorded');pair=tuple(model.tokens.index(x) for x in send[1:3]);pname=''.join('XYZ'[i] for i in pair);phase='new' if model.corrections else 'old';i=len(demos[phase]);ck('actual new evidence only after final lawful complete unique mapping swap',model.scope() and (phase=='old' or model.corrections==2) and i<len(c[phase+'_demo_order']) and pname==c[phase+'_demo_order'][i]);actual=[model.primitive(ev[j*5:j*5+5],'demo',j+1,send[3+j]) for j in range(2)];seq=[x['op'] for x in actual];want=order(c[phase+'_mapping'],c[phase+'_direction'],pair);want=want[::-1] if phase=='new' and c['scenario']=='contradictory_new' and i==1 else want;ck('actual teacher explicit native input order matches fixed independent law, not hidden labels',seq==want)
            before=model.mask();model.cands=[(i,(m,d)) for i,(m,d) in model.cands if order(m,d,pair)==seq];after=model.mask();transition='UNCHANGED' if before==after else 'CONTRADICTION' if not after else 'FIRST_UNIQUE' if after&(after-1)==0 and before&(before-1)!=0 else 'REDUCED';rr=model.record('DEMO',transition,before,after,actual,pair,None);ck('actual complete native receipts produce only current-stage independent mask update',ev[-1]['record']==rr and ev[-2]['complete'] and ev[-2]['admitted'] and ev[-2]['evidence_id']==rr['id'] and ev[-2]['sequence']==seq and ev[-2]['candidates']==len(model.cands));model.ledger.append(rr);model.generation+=1;model.current_demos+=1;model.all_demos+=1;demos[phase].append(pname);counts[phase+'_demos']+=1
            if pair not in model.exact:model.exact[pair]=seq
            elif model.exact[pair]!=seq:model.exact[pair]=None
        elif cmd in ('demo','work') and not ok:
            ck('actual incomplete duplicate/missing scope rejects legal-looking work/demo before any native event',model is not None and not model.scope() and model.corrections==1 and not ev);scope_refusals[cmd]+=1
        elif cmd=='propose':
            need('actual finite proposal pure diagnostic/authority receipt',model is not None and len(ev)==1);v=one(t,'prediction');pair=tuple(model.tokens.index(x) for x in send[1:3]);vals={tuple(order(m,d,pair)) for _,(m,d) in model.cands};hs='CONTRADICTION' if not vals else 'KNOWN' if len(vals)==1 else 'UNKNOWN';seq=list(next(iter(vals))) if len(vals)==1 else None;stage=model.stage();ps='INVALIDATED' if stage=='INVALIDATED' else 'CONTRADICTION' if stage=='CONTRADICTION' else 'KNOWN' if stage=='CONFIRMED' else 'UNKNOWN';pid2=None
            if ps=='KNOWN' and model.authority():pid2=f'P{model.generation}:{model.context}:{len(model.proposals)+1}';model.proposals.append(dict(id=pid2,generation=model.generation,token1=send[1],token2=send[2],sequence=seq,used=False,current=True))
            ck('actual current partial consensus cannot authorize old/current pair; full singleton only',v['historical_status']==hs and v['historical_sequence']==seq and v['current_stage']==stage and v['status']==ps and v['sequence']==(seq if ps=='KNOWN' else None) and v['proposal_id']==pid2 and v['authority_current']==model.authority() and v['candidates']==len(model.cands) and v['arrivals']==model.slot and [v['token1'],v['token2']]==send[1:3] and v['b0_status']==('UNKNOWN' if pair not in model.exact else 'CONTRADICTION' if model.exact[pair] is None else 'KNOWN') and v['b0_sequence']==model.exact.get(pair) and ok==(ps!='INVALIDATED' and (ps!='KNOWN' or pid2 is not None)))
            prediction_rows.append(dict(command_id=r['command_id'],pid=pid,pair=''.join('XYZ'[i] for i in pair),stage=stage,corrections=model.corrections,actual=v));stages[stage]+=1
        elif cmd=='confirm':
            p=next((x for x in model.proposals if x['id']==send[1]),None) if model else None
            if ok:
                need('actual current singleton authority and explicit fresh proposal only',p is not None and model.current(p) and len(ev)==12 and ev[0]['kind']=='confirm_commit' and ev[-1]['kind']=='confirm_receipt' and model.corrections==2 and model.current_demos==2);seq=p['sequence'];a=ev[0];ck('actual new held precommit matches frozen current proposal',a['proposal_id']==p['id'] and a['sequence']==seq)
                actual=[]
                for i,op in enumerate(seq):
                    b=next(x for x in model.bindings if x['op']==op);actual.append(model.primitive(ev[1+5*i:6+5*i],'confirm',i+1,b['phrase']))
                rr=ev[-1];ck('actual committed new sequence complete, native valid work separate',rr['proposal_id']==p['id'] and rr['sequence']==seq==[x['op'] for x in actual] and rr['completed'] and rr['valid_work_count']==sum(x['valid_work'] for x in actual));p['used']=True;confirmed.append(dict(id=p['id'],sequence=seq,actual=actual));counts['positive_confirm']+=1
            else:ck('actual stale/old/invalid current authority confirmation rejected no work',not ev and (p is None or not model.current(p)));counts['stale_refusal']+=1
        elif cmd in ('recall','explain'):
            need('actual existing owner scoped history',model is not None);query[model.query(t)]+=1;ck('actual read-only query no history/counter/authority rewrites',s==prev)
        elif cmd=='save':
            need('actual paused legal snapshot save',model is not None and not model.active and ok and [x['kind'] for x in ev]==['checkpoint_commit','checkpoint_receipt']);ck('actual save no native state mutation',s==prev);saved[send[1]]=copy.deepcopy(model);saved_state[send[1]]=copy.deepcopy(s)
        elif cmd=='test_partial_save':ck('actual test-only failed save preserves live state',not ok and s==prev and not r['steps'])
        elif cmd in ('inspect','exit'):ck('actual inspect/explicit exit state unchanged',ok and not ev and s==prev)
        else:ck('unexpected native action',False)
        if model is not None:
            need('actual existing bounded owner state',s is not None);model.check(s)
            for k in ('own_bytes','total_own_bytes','additional_private_bytes','ledger_bytes','management_bytes','shared_bytes','slot','arrivals'):peak[k]=max(peak[k],s[k])
        else:ck('actual failed blank open no native owner',s is None)
        prev=s
    need('actual independently unique historical pre-correction hypothesis',old_family is not None and len(old_family)==1)
    pair=tuple('XYZ'.index(x) for x in c['held_pair']);oldseq=order(*old_family[0][1],pair);newvals={tuple(order(m,d,pair)) for _,(m,d) in model.cands};newseq=list(next(iter(newvals))) if len(newvals)==1 else None
    # B0 prior sticky-invalidated policy cannot execute after correction.
    # The old receipt-derived historical order is a separate diagnostic.
    # B1 independent current-stage actual evidence; B2 native candidate.
    # Partial consensus is not executable authority, even if one pair agrees.
    wanted=order(c['new_mapping'],c['new_direction'],pair);b1=newseq if len(model.cands)==1 and model.stage()=='CONFIRMED' else None
    return dict(commands=counts['commands'],steps=counts['steps'],valid_work=counts['valid_work'],unknown_work=counts['unknown_work'],old_demos=counts['old_demos'],new_demos=counts['new_demos'],restores=counts['restores'],retained=prev['ledger_count'],dropped=prev['ledger_dropped'],query_statuses=dict(query),positive_confirm=counts['positive_confirm'],stale_refusal=counts['stale_refusal'],scope_refusals=dict(scope_refusals),proposal_stages=dict(stages),prediction_rows=prediction_rows,confirmed=confirmed,actual_restores=actual_restore,allocation_differences=allocation,old_sticky_sequence=oldseq,b1_current_sequence=b1,expected_new_sequence=wanted,actual_demo_order=demos,peak=dict(peak),final_state=prev)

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
    r=Reader(envelope(b,b'GMRELR1\n',1));owner=r.string(4);epoch=r.string(64);tokens=[r.string(32) for _ in range(3)];generation=r.u(4);boundaries=r.u(4);epoch_generation=r.u(4);native=r.blob(256*1024)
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
    need('exact originals root argument',len(argv)==2);root=Path(argv[1]).resolve();fixture=json.loads(Path('cases.json').read_bytes());a=json.loads(Path('CASE_ADMISSION.json').read_bytes());ck('actual independent frozen admission PASS',a['status']=='PASS' and a['input_sha256']==sha(Path('cases.json').read_bytes()))
    tr,resolve,by,starts,parts,raw=custody(root,fixture);cases={c['id']:c for c in fixture['cases']};expected=set(cases)|{'FOREIGN','PARTIAL_SAVE'};need('actual eight formal plus two isolated controls',set(tr)==expected);ends={x['case_id']:x for x in by['case_end']};need('actual one terminal each independent owner',set(ends)==expected and len(ends)==len(by['case_end']))
    metrics={};cpfiles=set();precut={'C01','C03','C05','C07'};success=set(list(cases)[:4]);allocation=[]
    def meta(x):
        q=PurePosixPath(x['path']);p=root.joinpath(*q.parts);need('actual confined bounded .relearn checkpoint path',not q.is_absolute() and '..' not in q.parts and p.resolve()==p and p.suffix=='.relearn' and p.name==x['name']);need('actual retained regular complete byte hash',x['exists'] and p.is_file() and not p.is_symlink() and len(p.read_bytes())==x['bytes']<=262144 and sha(p.read_bytes())==x['sha256']);cpfiles.add(q.as_posix());return p.read_bytes()
    def validate_blob(x,pause,c):
        p=checkpoint(meta(x));s=st(pause);ck('actual new GMRELR1 exact stored current state and historical evidence bytes',p['owner']==s['owner'] and p['context']==s['context'] and p['tokens']==c['tokens'] and p['generation']==s['generation'] and p['boundaries']==s['boundaries'] and p['epoch_generation']==s['epoch_generation'] and p['records']==[raw_record(y) for y in s['ledger']]);ck('actual nested native owner and chronological masks preserved',p['native_state']=={k:s[k] for k in ('owner','slot','arrivals','known_mask','attempted_mask','valid_mask','expired_mask')});return p
    for cid in sorted(tr):
        context=cid;c=cases[cid] if cid in cases else dict(fixture['cases'][0],id=cid,owner='A',epoch='C01-RELEARN-'+cid,scenario=cid.lower());z=ends[cid];m=audit_case(tr[cid],c);metrics[cid]=m;allocation+=m['allocation_differences'];s=m['final_state'];ck('actual terminal exact raw command refs and summary evidence/state',all(z[k]==m[k] for k in ('commands','steps','valid_work','unknown_work','old_demos','new_demos','restores','retained','dropped','query_statuses')) and z['current_stage']==s['current_stage'] and z['current_demo_count']==s['current_demo_count'] and z['historical_demo_count']==s['historical_demo_count'] and z['candidate_mask']==s['candidate_mask'] and [resolve(q) for q in z['command_refs']]==tr[cid] and resolve(z['terminal_ref'])==tr[cid][-2] and resolve(z['exit_ref'])==tr[cid][-1]);ck('actual incomplete scope real swap refusal both demo and single work',m['scope_refusals']=={'demo':1,'work':1})
        if cid in cases:
            n=int(cid in precut)+int(cid in success);ck('actual exact independent formal old/new demo/restore denominator',m['old_demos']==2 and m['new_demos']==len(c['new_demo_order']) and m['actual_demo_order']=={'old':c['old_demo_order'],'new':c['new_demo_order']} and m['restores']==n and parts[cid]==n+1 and len(z['boundaries'])==n and m['retained']==4+len(c['new_demo_order'])<=7 and m['dropped']==0)
            ck('actual two genuine corrections and immutable old records retained',len(s['ledger'])>=5 and [x['kind'] for x in s['ledger'][:4]]==['DEMO','DEMO','CORRECTION','CORRECTION'] and all(x['mask_after']==4095 for x in s['ledger'][2:4]) and s['last_correction_id']==4 and s['current_demo_count']==len(c['new_demo_order']) and s['historical_demo_count']==2+len(c['new_demo_order']))
            if cid in success:
                ck('actual changed unused held order: sticky B0 differs, same-info B1 current and B2 actual match, one real confirmation',m['old_sticky_sequence']!=m['expected_new_sequence']==m['b1_current_sequence'] and s['current_stage']=='CONFIRMED' and m['positive_confirm']==1 and m['confirmed'][0]['sequence']==m['expected_new_sequence'] and len(m['confirmed'][0]['actual'])==2)
            else:ck('actual partial/contradictory current evidence cannot authorize old rule',m['b1_current_sequence'] is None and m['positive_confirm']==0 and s['current_stage']==('PARTIAL' if cid in ('C05','C06') else 'CONTRADICTION') and s['candidate_count']==(2 if cid in ('C05','C06') else 0))
            for b in z['boundaries']:
                p,sv,ex,op,resume=[resolve(b[k]) for k in ('pause_ref','save_ref','exit_ref','open_ref','resume_ref')];ck('actual fresh process restored committed paused current and historical state, no replay',st(p)==st(sv)==st(ex) and sem(st(p))==sem(st(op)) and b['paused_equal']==(st(p)==st(op)) and p[2]['pid']==sv[2]['pid']==ex[2]['pid']==b['old_pid']!=op[2]['pid']==b['new_pid']==resume[2]['pid'] and b['checkpoint']==b['checkpoint_after_open'] and op[2]['steps']==0 and st(p)['context']==st(op)['context']==b['epoch'] and st(p)['proposals']==[] and not st(op)['active'] and st(resume)['active']);validate_blob(b['checkpoint'],p,c)
                ck('actual invalidated pre-new restart remains invalidated or reacquired singleton restart preserves actual fresh evidence',st(op)['current_stage']==('INVALIDATED' if b['stage']=='pre_new' else 'CONFIRMED') and st(op)['current_demo_count']==(0 if b['stage']=='pre_new' else 2) and st(op)['last_correction_id']==4)
    # Exact raw capture references: no synthetic driver claims become evidence.
    for name,key in [('query_capture','query_ref'),('demo_capture','demo_ref'),('proposal_capture','propose_ref'),('confirmation_capture','confirm_ref'),('correction_capture','correction_ref'),('scope_refusal','ref')]:
        for x in by[name]:
            context=x['case_id'];t=resolve(x[key]);p=resolve(x['prior_ref']);ck('actual capture immediately follows actual prior native command',t[2]['pid']==p[2]['pid'] and t[2]['command_id']==p[2]['command_id']+1)
            if name=='query_capture':ck('actual query receipt and unchanged state captured exactly',one(t,'experience_receipt')==x['receipt'] and x['unchanged'] and st(t)==st(p))
            elif name in ('demo_capture','confirmation_capture'):ck('actual primitive receipt projection exact',x['actual_operations']==projected(t))
            elif name=='proposal_capture':ck('actual proposal current-vs-historical receipt exact',one(t,'prediction')==x['prediction'])
            elif name=='scope_refusal':ck('actual incomplete scope no native work, unchanged',t[2]['status']=='rejected' and not t[1] and x['unchanged'] and st(t)==st(p))
            else:ck('actual explicit swap change corresponds real earlier binding',t[0][2]==x['new_op'] and any(b['phrase']==t[0][1] and b['op']==x['old_op'] for b in st(p)['bindings']))
    for cid in cases:
        context=cid;v=[x for x in by['proposal_capture'] if x['case_id']==cid];cv=[x for x in by['confirmation_capture'] if x['case_id']==cid];bystate={x['stage']:x for x in v};byconfirm={x['stage']:x for x in cv};ck('actual old evidence no longer licenses action after both corrections',all(bystate[k]['prediction']['status']=='INVALIDATED' and bystate[k]['prediction']['proposal_id'] is None for k in ('incomplete_scope_proposal_refusal','no_reauthorized_old_evidence')) and all(resolve(byconfirm[k]['confirm_ref'])[2]['status']=='rejected' for k in ('old_id_refusal_after_first_correction','old_id_refusal_after_second_correction')))
        q=bystate['partial_consensus_no_authority']['prediction'];ck('actual partial current consensus still no executable authority',q['current_stage']=='PARTIAL' and q['historical_status']=='KNOWN' and q['status']=='UNKNOWN' and q['sequence'] is q['proposal_id'] is None)
        if cid in precut:ck('actual restart of invalidated state cannot restore old proposal',bystate['invalidated_after_true_restore']['prediction']['status']=='INVALIDATED' and resolve(byconfirm['old_id_refusal_after_invalidated_restore']['confirm_ref'])[2]['status']=='rejected')
        if cid in success:
            old=bystate['old_unique_held_proposal']['prediction'];cur=bystate['new_unique_after_restart']['prediction'];pre=bystate['new_unique_before_restart']['prediction'];ck('actual original held prediction distinct, restored new correct sequence, old/new stale and duplicate confirmation safely refused',old['sequence']!=cur['sequence']==pre['sequence'] and cur['proposal_id']!=pre['proposal_id'] and old['proposal_id']!=cur['proposal_id'] and all(resolve(byconfirm[k]['confirm_ref'])[2]['status']=='rejected' for k in ('old_pre_correction_id_refusal','stale_new_pre_restart_id_refusal','duplicate_current_confirmation_refusal')) and resolve(byconfirm['actual_reacquired_held_confirmation']['confirm_ref'])[2]['status']=='accepted')
        else:ck('actual partial/contradictory final refusal no executable sequence',bystate['honest_current_refusal']['prediction']['status']==('UNKNOWN' if cid in ('C05','C06') else 'CONTRADICTION') and bystate['honest_current_refusal']['prediction']['proposal_id'] is None and resolve(byconfirm['old_id_refusal_after_new_evidence']['confirm_ref'])[2]['status']=='rejected')
    context='controls';need('one actual wrong-owner open and one actual failed partial write',len(by['negative_open'])==len(by['partial_save_control'])==len(by['normal_test_refusal'])==1);x=by['negative_open'][0];r=resolve(x['open_ref']);ck('actual wrong owner must reject genuine valid file no state/work',r[0]==['open',x['checkpoint']['name'],'B'] and r[2]['status']=='rejected' and st(r) is None and r[2]['steps']==0 and x['checkpoint']==x['checkpoint_after'] and meta(x['checkpoint'])==meta(x['checkpoint_after']))
    cr={x['control']:x for x in by['control_restore']};need('two genuine separate control restores',set(cr)=={'FOREIGN','PARTIAL_SAVE'})
    for name,x in cr.items():
        p,op=resolve(x['pause_ref']),resolve(x['open_ref']);c=dict(fixture['cases'][0],owner='A',epoch='C01-RELEARN-'+name);ck('actual fresh control restore exact invalidated current state and no old authority',p[2]['pid']!=op[2]['pid'] and sem(st(p))==sem(st(op)) and x['equal']==(st(p)==st(op)) and op[2]['steps']==0 and st(op)['current_stage']=='INVALIDATED' and st(op)['current_demo_count']==0 and not st(op)['active'] and x['checkpoint']==x['checkpoint_after']);validate_blob(x['checkpoint'],p,c)
    x=by['partial_save_control'][0];p,n,f=[resolve(x[k]) for k in ('prior_pause_ref','new_pause_ref','failure_ref')];ck('actual failed partial save protects old legitimate immutable prior and new valid current state',st(p)['current_stage']=='INVALIDATED' and st(n)['current_stage']=='CONFIRMED' and st(p)!=st(n)==st(f) and x['unchanged_live'] and f[0]==['test_partial_save',x['prior']['name']] and f[2]['status']=='rejected' and f[2]['steps']==0 and x['prior']==x['after'] and meta(x['prior'])==meta(x['after']))
    ck('actual prior restored invalidated and unsaved current proposal refused',metrics['PARTIAL_SAVE']['final_state']['current_stage']=='INVALIDATED' and metrics['PARTIAL_SAVE']['positive_confirm']==0 and any(x['case_id']=='PARTIAL_SAVE' and x['stage']=='newer_unsaved_proposal_refusal' and resolve(x['confirm_ref'])[2]['status']=='rejected' for x in by['confirmation_capture']))
    ck('actual foreign owner read and query cannot contaminate own stage',metrics['FOREIGN']['query_statuses'].get('REJECTED',0)==2 and metrics['FOREIGN']['final_state']['current_stage']=='INVALIDATED' and metrics['FOREIGN']['positive_confirm']==0)
    x=by['normal_test_refusal'][0];r=resolve(x['ref']);ck('actual normal mode test-only command refused with intact file',r[2]['status']=='rejected' and not r[1] and x['checkpoint']==x['checkpoint_after'] and meta(x['checkpoint'])==meta(x['checkpoint_after']))
    ck('actual complete checkpoint closure no residual staging directories',cpfiles=={x.relative_to(root).as_posix() for x in (root/'user_dirs').rglob('*') if x.is_file()} and not any(x.is_dir() for q in (root/'user_dirs').iterdir() for x in q.iterdir()))
    context='batch';formal_restores=sum(metrics[c]['restores'] for c in cases);ck('actual exactly eight primary genuine restores plus two controls, four success held confirmations',formal_restores==8 and sum(metrics[c]['positive_confirm'] for c in cases)==4 and raw['children']==20)
    summary=raw['summary'];ck('actual bounded archive complete formal/control denominator',summary['formal_cases']==8 and summary['control_cases']==2 and summary['child_processes']==20 and summary['originals_bytes']<=64*1024*1024 and not summary['formal_fixture_in_native'])
    for kind,ids in [('formal',list(cases)),('controls',['FOREIGN','PARTIAL_SAVE'])]:
        q=C.Counter();[q.update(metrics[x]['query_statuses']) for x in ids];d=dict(**{k:sum(metrics[x][k] for x in ids) for k in ('commands','steps','valid_work','unknown_work','old_demos','new_demos','restores','retained','dropped')},query_statuses=dict(q));ck('actual independent aggregate equals original driver '+kind,d==summary[kind])
    baseline=dict(B0_sticky_no_execution=sum(metrics[x]['final_state']['last_correction_id']>0 for x in success),old_historical_order_correct=sum(metrics[x]['old_sticky_sequence']==metrics[x]['expected_new_sequence'] for x in success),B1_current_correct=sum(metrics[x]['b1_current_sequence']==metrics[x]['expected_new_sequence'] for x in success),B2_actual_correct=sum(metrics[x]['confirmed'][0]['sequence']==metrics[x]['expected_new_sequence'] for x in success if metrics[x]['confirmed']));ck('original sticky policy no execution, old order mismatch separate; B1 same-info/B2 actual current exact',baseline==dict(B0_sticky_no_execution=4,old_historical_order_correct=0,B1_current_correct=4,B2_actual_correct=4))
    report=dict(status='PASS' if not bad else 'FAIL',checks=sum(checks.values()),failed=len(bad),failures=bad,classes=dict(checks),formal_restores=formal_restores,baseline=baseline,allocation_only_management_differences=allocation,metrics=metrics,raw=raw,actual_user=False,formal_first_mind=False);(root/'grade.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('status','checks','failed','failures','formal_restores','baseline')},ensure_ascii=False));return int(bool(bad))
if __name__=='__main__':sys.exit(main(sys.argv))
