"""Read-only independent EXPERIENCE-01 actual command/event custody. No native/driver import."""
import collections,hashlib,json
from pathlib import Path,PurePosixPath

def sha(b):return hashlib.sha256(b).hexdigest()
def audit_raw(root,fixture,ck):
    root=Path(root).resolve()
    def need(n,v):
        ck(n,bool(v))
        if not v:raise ValueError('raw custody '+n)
    def path(s):
        q=PurePosixPath(s);p=root.joinpath(*q.parts);need('exact confined regular original',not q.is_absolute() and '..' not in q.parts and p.resolve()==p and p.is_file() and not p.is_symlink());return p
    def lines(p):
        b=p.read_bytes();a=b.splitlines(keepends=True);need('exact original newline boundaries',all(x.endswith(b'\n') for x in a));return b,a
    b,a=lines(root/'activity.stdout');rows=[json.loads(x) for x in a];need('one actual configuration and final summary',rows[0]['kind']=='configuration' and rows[-1]['kind']=='summary' and sum(x['kind']=='configuration' for x in rows)==sum(x['kind']=='summary' for x in rows)==1)
    config=rows[0];summ=rows[-1];ck('actual frozen fixture and launched native binary hashes',config['cases_sha']==sha((root.parent/'cases.json').read_bytes()) and config['native_binary_sha']==sha((root/'genesis_experience').read_bytes()))
    starts={};ends={};commits={};receipts={};startp={};endp={};commitp={};receiptp={};ordered=collections.defaultdict(list);counts=collections.Counter();live=None;pending=None
    by=collections.defaultdict(list)
    for i,z in enumerate(rows):
        k=z['kind'];by[k].append((i,z))
        if k=='process_start':
            pid=z['process_id'];need('actual unique sequential child launch before sends',live is None and pending is None and pid not in starts);starts[pid]=z;startp[pid]=i;live=pid
        elif k=='command_commit':
            key=(z['process_id'],z['command_id']);need('actual commitment before native send',live==key[0] and pending is None and key not in commits);counts[live]+=1;need('actual command chronology',key[1]==counts[live]);commits[key]=z;commitp[key]=i;pending=key;ordered[z['case_id']].append(key)
        elif k=='command_receipt':
            key=(z['process_id'],z['command_id']);need('actual receipt follows exact current command',live==key[0] and pending==key and key not in receipts);receipts[key]=z;receiptp[key]=i;pending=None
        elif k=='process_exit':
            p=z['process_id'];need('actual exit before next child',live==p and pending is None and p not in ends);ends[p]=z;endp[p]=i;live=None
    need('no omitted child/receipt',live is None and pending is None and set(starts)==set(ends) and set(commits)==set(receipts))
    commands={};native_kinds=collections.Counter();files=set();pids=set();formal=set(x['id'] for x in fixture['cases'])
    for p,s in starts.items():
        e=ends[p];scope=s['scope'];cid=s['case_id'];ck('genuine independent one process and fresh isolated cwd',type(s['pid'])is int and s['pid']>0 and s['pid'] not in pids and p==cid+'-p01' and s['cwd']==f'user_dirs/{cid}' and (root/s['cwd']).resolve()==root/s['cwd'] and (root/s['cwd']).is_dir() and s['argv_mode']=='normal' and s['part']==1 and ((scope=='formal')==(cid in formal)));pids.add(s['pid'])
        for key,suffix in [('commands_path','.commands.tsv'),('stdout_path','.stdout.jsonl'),('stderr_path','.stderr'),('exit_path','.exit.json')]:
            expected=f'processes/{p}{suffix}';need('exact unique process archive path',s[key]==expected and expected not in files);files.add(expected)
        cb,cl=lines(path(s['commands_path']));ob,ol=lines(path(s['stdout_path']));eb=path(s['stderr_path']).read_bytes();ex=json.loads(path(s['exit_path']).read_bytes())
        ck('actual exact raw exit/command/stdout/stderr SHA and normal clean process',e['commands_sha']==sha(cb) and e['stdout_sha']==sha(ob) and e['stderr_sha']==sha(eb) and not eb and e['commands']==len(cl)==counts[p] and e['stdout_lines']==len(ol) and e['trailing_bytes']==0 and e['returncode']==0 and e['normal_exit_requested'] and ex=={k:v for k,v in e.items() if k not in ('kind','exit_path')} and e['exit_path']==s['exit_path'] and all(e[k]==s[k] for k in ('case_id','scope','process_id','pid')))
        ck('stage CPU provenance',0<s['child_cpu_cap']<=config['stage_cpu_cap']<=300 and 0<=s['cumulative_cpu_at_launch']<=e['cumulative_cpu_after_wait']<config['stage_cpu_cap'] and e['elapsed_ns']>=0)
        at=0
        for n,line in enumerate(cl,1):
            key=(p,n);c=commits[key];r=receipts[key];send=line[:-1].decode('utf8').split('\t');first=r['stdout_first_line'];last=r['stdout_last_line'];need('contiguous exact native stdout partition',first==at+1 and first<=last<=len(ol));seg=ol[first-1:last];at=last;vals=[json.loads(x) for x in seg];result=vals[-1];events=vals[:-1];native_kinds.update(x['kind'] for x in vals)
            ck('prior command exact hash and native receipt ref',c['command_sha']==r['command_sha']==sha(line) and all(r.get(k)==v for k,v in c.items() if k!='kind') and c['command']==send[0] and c['send_requested']==send and all(c[k]==s[k] for k in ('case_id','scope','process_id','pid')) and startp[p]<commitp[key]<receiptp[key]<endp[p])
            ck('actual native rows exact bytes and PID/command attribution',sha(b''.join(seg))==r['stdout_slice_sha'] and sha(seg[-1])==r['result_line_sha'] and all(x['command_id']==n and x['pid']==s['pid'] for x in vals) and result['kind']=='result' and all(x['kind']!='result' for x in events) and result['command']==send[0] and result['status']==r['status'] and result['steps']==r['steps'] and result['status'] in ('accepted','rejected','idle') and type(result['steps'])is int and 0<=result['steps']<=2)
            commands[key]=(send,events,result)
        need('no hidden trailing native lines',at==len(ol));last=commands[p,len(cl)];ck('explicit actual clean exit',last[0]==['exit'] and last[2]['status']=='accepted')
    ck('all actual archive files match exact manifests',set(commands)==set(receipts) and files=={p.relative_to(root).as_posix() for p in (root/'processes').iterdir()})
    def resolve(ref):
        key=(ref['process_id'],ref['command_id']);need('actual referenced exact retained command',key in commands);ck('actual full receipt reference metadata',ref=={k:v for k,v in receipts[key].items() if k!='kind'});return commands[key]
    exact_cases={cid:[commands[x] for x in xs] for cid,xs in ordered.items()};ck('formal 8 distinct case denominator and no more than 4 independent controls',set(formal)<=set(exact_cases) and len(exact_cases)-len(formal)<=4 and len(starts)==len(exact_cases))
    control_rows=[x for _,x in by['case_end'] if x['scope']=='control'];controls={x['case_id']:x for x in control_rows};ck('each actual control end unique',len(controls)==len(control_rows))
    return exact_cases,controls,resolve,by,{'actual_rows':len(rows),'activity_bytes':len(b),'activity_sha256':sha(b),'actual_children':len(starts),'command_count':len(commands),'native_kinds':dict(native_kinds),'driver_summary':summ,'configuration':config}
