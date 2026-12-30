"""NC32 independent raw transport and frozen prospective case admission audit.
No imports of driver, candidate, model, or execution of operator commands.
"""
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
import hashlib
import json


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exact(x, y):
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(exact(x[k], y[k]) for k in x)
    if isinstance(x, list):
        return len(x) == len(y) and all(exact(a, b) for a, b in zip(x, y))
    return x == y


def subset(x, y):
    if isinstance(x, dict):
        return isinstance(y, dict) and all(k in y and subset(v, y[k]) for k, v in x.items())
    if isinstance(x, list):
        return isinstance(y, list) and len(x) == len(y) and all(subset(a, b) for a, b in zip(x, y))
    return exact(x, y)


def path_value(x, path):
    try:
        for k in path:
            if isinstance(x, list) and (type(k) is not int or k < 0):
                return False, None
            x = x[k]
        return True, x
    except (KeyError, IndexError, TypeError):
        return False, None


def audit_raw(root, fixture, ck):
    """Return formal actual command tuples, untouched control rows, reference resolver, raw counts.

    resolve(ref) returns (actual TSV fields, actual event rows, actual result),
    and independently checks lineage against captured command/receipt bytes.
    Structural ambiguity preventing further examination raises rather than
    imputing records. Ordinary mismatches are recorded through external ck.
    """
    root = Path(root).resolve()

    def ensure(name, condition):
        ck(name, bool(condition))
        if not condition:
            raise ValueError('NC32 raw custody: ' + name)

    def checked_path(rel):
        p = PurePosixPath(rel)
        ensure('raw relative original path is bounded and confined', bool(p.parts) and not p.is_absolute() and all(v not in ('.', '..') for v in p.parts))
        result = root.joinpath(*p.parts)
        ensure('raw original regular no symlink path', result.resolve() == result and result.is_file() and not result.is_symlink())
        return result

    def read_lines(path):
        b = path.read_bytes(); lines = b.splitlines(keepends=True)
        ensure('raw JSONL/TSV retains all newline boundaries', all(z.endswith(b'\n') for z in lines))
        return b, lines

    activity = root / 'activity.stdout'
    ensure('raw orchestration original <=128MiB', activity.is_file() and not activity.is_symlink() and activity.stat().st_size <= 128*1024*1024)
    raw, raw_lines = read_lines(activity)
    rows = [json.loads(z) for z in raw_lines]
    ensure('raw orchestration typed records', all(isinstance(z, dict) and isinstance(z.get('kind'), str) for z in rows))
    kinds = Counter(z['kind'] for z in rows)
    by = defaultdict(list)
    for pos, z in enumerate(rows): by[z['kind']].append((pos, z))
    ensure('one actual configuration and final summary', kinds['configuration']==kinds['summary']==1 and rows[0]['kind']=='configuration' and rows[-1]['kind']=='summary')
    ck('only known orchestration event types', set(kinds) <= {'configuration','process_start','process_exit','command_commit','command_receipt','case_start','case_end','checkpoint_saved','restart','qid_bound','control_result','summary'})
    config = by['configuration'][0][1]; report = by['summary'][0][1]
    fixture_bytes = (root.parent/'cases.json').read_bytes()
    ck('frozen case SHA and supplied exact fixture', sha(fixture_bytes)==config['cases_sha'] and exact(json.loads(fixture_bytes), fixture))
    binary = root/'genesis_mind'
    ck('actual launched binary SHA matches configuration', binary.is_file() and not binary.is_symlink() and sha(binary.read_bytes())==config['native_binary_sha'])
    ck('fixed actual resource/case envelope', config['formal_cases']==8 and config['max_commands_per_case']==32 and config['max_steps_per_case']==16 and config['checkpoint_cap']==262144 and config['raw_cap']==134217728 and 0<config['stage_cpu_cap']<=600 and config['categories']==['new','correction','persistence','dual'])
    cases = {z['id']:z for z in fixture['cases']}
    ensure('exact eight frozen ordered cases', len(cases)==8 and list(cases)==[f'C{i:02}' for i in range(1,9)])

    starts, ends, commits, receipts = {}, {}, {}, {}
    start_pos, end_pos, commit_pos, receipt_pos = {}, {}, {}, {}
    ordered = defaultdict(list); live = None; pending = None; counts = Counter()
    for pos, r in enumerate(rows):
        k=r['kind']
        if k=='process_start':
            p=r['process_id'];ensure('unique sequential actual child launch', live is None and pending is None and p not in starts)
            starts[p]=r;start_pos[p]=pos;live=p
            ck('child archived isolated actual scope and argv mode', r['scope'] in ('formal','control') and ((r['case_id'] in cases and r['argv_mode']=='normal') if r['scope']=='formal' else (r['case_id'] in ('codec-partial','capacity') and r['argv_mode']==('test' if r['case_id']=='codec-partial' else 'normal'))))
            ck('child bounded actual PID CPU and unique part name', type(r['pid']) is int and r['pid']>0 and type(r['part']) is int and r['part']>=1 and p==f"{r['case_id']}-p{r['part']:02d}" and 0<r['child_cpu_cap']<=config['stage_cpu_cap'] and 0<=r['cumulative_cpu_at_launch']<config['stage_cpu_cap'])
            ck('single independent dedicated user directory', r['cwd']==f"user_dirs/{r['case_id']}" and (root/r['cwd']).resolve()==root/r['cwd'] and (root/r['cwd']).is_dir())
        elif k=='command_commit':
            key=(r['process_id'],r['command_id']);ensure('one actual current command prior to receipt', live==key[0] and pending is None and key not in commits)
            counts[live]+=1;ensure('actual increasing per-process command index', key[1]==counts[live])
            commits[key]=r;commit_pos[key]=pos;pending=key;ordered[r['case_id']].append(key)
        elif k=='command_receipt':
            key=(r['process_id'],r['command_id']);ensure('actual receipt follows exactly its pending commitment', live==key[0] and pending==key and key not in receipts)
            receipts[key]=r;receipt_pos[key]=pos;pending=None
        elif k=='process_exit':
            p=r['process_id'];ensure('actual exit/wait before next child', live==p and pending is None and p not in ends)
            ends[p]=r;end_pos[p]=pos;live=None
    ensure('no missing child/command exit or receipt', live is None and pending is None and set(starts)==set(ends) and set(commits)==set(receipts))

    commands={};native_kinds=Counter();archive_paths=set()
    for p,s in starts.items():
        e=ends[p]
        for field,suffix in [('commands_path','.commands.tsv'),('stdout_path','.stdout.jsonl'),('stderr_path','.stderr'),('exit_path','.exit.json')]:
            expected=f'processes/{p}{suffix}';ensure('unique exact process archive path', s[field]==expected and expected not in archive_paths);archive_paths.add(expected)
        cp=checked_path(s['commands_path']);op=checked_path(s['stdout_path']);ep=checked_path(s['stderr_path']);xp=checked_path(s['exit_path'])
        cb,cl=read_lines(cp);ob,ol=read_lines(op);eb=ep.read_bytes();xr=json.loads(xp.read_bytes())
        ck('every real process exact retained command/stdout/stderr hashes and exit evidence', e['commands_sha']==sha(cb) and e['stdout_sha']==sha(ob) and e['stderr_sha']==sha(eb) and e['commands']==len(cl)==counts[p] and e['stdout_lines']==len(ol) and e['trailing_bytes']==0 and e['returncode']==0 and e['normal_exit_requested'] and exact(xr,{k:v for k,v in e.items() if k not in ('kind','exit_path')}) and e['exit_path']==s['exit_path'] and all(e[k]==s[k] for k in ('case_id','scope','process_id','pid','part')))
        ck('actual child cumulative CPU receipt stays in stage authorization', s['cumulative_cpu_at_launch']<=e['cumulative_cpu_after_wait']<config['stage_cpu_cap'] and e['elapsed_ns']>=0)
        at=0
        for n,line in enumerate(cl,1):
            key=p,n;c=commits[key];r=receipts[key]
            text=line[:-1].decode('utf-8');send=text.split('\t')
            ensure('actual complete bounded original TSV command', len(line)<=8193 and bool(send) and not any(x in text for x in ('\0','\r','\n')))
            first=r['stdout_first_line'];last=r['stdout_last_line'];ensure('exact contiguous native line partition', first==at+1 and first<=last<=len(ol) and last-first<128);seg=ol[first-1:last];at=last
            parsed=[json.loads(z) for z in seg];result=parsed[-1];events=parsed[:-1]
            native_kinds.update(z['kind'] for z in parsed)
            ck('actual prior commitment and exact receipt metadata', c['command_sha']==r['command_sha']==sha(line) and all(r.get(k)==v for k,v in c.items() if k!='kind') and c['command']==send[0] and all(c[k]==s[k] for k in ('case_id','scope','process_id','pid')) and start_pos[p]<commit_pos[key]<receipt_pos[key]<end_pos[p])
            ck('actual stdout slice/result byte hashes and every native event attribution', sha(b''.join(seg))==r['stdout_slice_sha'] and sha(seg[-1])==r['result_line_sha'] and all(z['command_id']==n and z['pid']==s['pid'] for z in parsed) and result['kind']=='result' and all(z['kind']!='result' for z in events) and result['command']==send[0] and result['status']==r['status'] and result['steps']==r['steps'] and result['status'] in ('accepted','rejected','idle') and type(result['steps']) is int and 0<=result['steps']<=16 and isinstance(result['reason_zh'],str) and bool(result['reason_zh']))
            ck('normal user case never invokes test-only entry', s['scope']!='formal' or send[0] not in ('test_save_fail','test_mutate'))
            commands[key]=(send,events,result)
        ensure('all actual native lines retained without hidden tail', at==len(ol))
        final=commands[p,len(cl)];ck('actual child exit was explicitly commanded', final[0]==['exit'] and final[2]['status']=='accepted' and not final[1])
    ck('all captured command receipts independently resolved', set(commands)==set(receipts))
    observed_paths={x.relative_to(root).as_posix() for x in (root/'processes').iterdir()}
    ck('no extra unaccounted process archives', observed_paths==archive_paths)

    def resolve(ref):
        ensure('actual archived command reference exists', isinstance(ref,dict) and (ref.get('process_id'),ref.get('command_id')) in commands)
        key=ref['process_id'],ref['command_id'];ck('referenced original command receipt exact metadata', exact(ref,{k:v for k,v in receipts[key].items() if k!='kind'}))
        return commands[key]

    def checkpoint(meta, expected):
        ensure('checkpoint metadata exact dedicated relative path', isinstance(meta,dict) and meta.get('path')==expected)
        b=checked_path(expected).read_bytes()
        ck('actual retained bounded native checkpoint exact SHA and bytes', type(meta['bytes']) is int and 0<meta['bytes']==len(b)<=262144 and sha(b)==meta['sha256'])
        return meta

    def one_by_case(kind):
        d={}
        for pos,z in by[kind]:
            ensure('unique actual '+kind+' case record', z['case_id'] in cases and z['case_id'] not in d)
            d[z['case_id']]=(pos,z)
        ensure('exact eight '+kind+' case records', set(d)==set(cases));return d

    bcases=one_by_case('case_start');ecases=one_by_case('case_end')
    case_order=list(cases)
    ck('all formal cases actually run sequentially without case interleave', all(ecases[a][0]<bcases[b][0] for a,b in zip(case_order,case_order[1:])))
    saved_meta=defaultdict(list); bound_meta=defaultdict(list); restart_meta=defaultdict(list)
    for pos,x in by['checkpoint_saved']:saved_meta[x['case_id']].append((pos,x))
    for pos,x in by['qid_bound']:bound_meta[x['case_id']].append((pos,x))
    for pos,x in by['restart']:restart_meta[x['case_id']].append((pos,x))
    ck('all formal-only auxiliary records belong to frozen case', (set(saved_meta)|set(bound_meta)|set(restart_meta))<=set(cases) and all(z['scope']=='formal' for kind in ('checkpoint_saved','qid_bound','restart') for _,z in by[kind]))
    case_records={};valid_cases=[];formal_commands=formal_steps=formal_restarts=0
    for cid,case in cases.items():
        keys=ordered[cid];want=case['commands'];ensure('exact case command denominator and no adaptive commands', len(keys)==len(want)<=32)
        a0,begin=bcases[cid];a1,end=ecases[cid]
        ck('actual case boundaries and frozen category', begin['scope']==end['scope']=='formal' and begin['category']==end['category']==case['category'] and begin['case_commands']==len(want) and a0<commit_pos[keys[0]]<=receipt_pos[keys[-1]]<a1)
        pids=[];qids={};paid_symbols=set();saved={};case_steps=0;case_ok=True;records=[];lastkey=None;restart_count=0;save_i=bind_i=restart_i=0
        for i,(key,row) in enumerate(zip(keys,want),1):
            p,n=key;cm=commits[key];send,events,res=commands[key];records.append((send,events,res));
            if not pids or pids[-1]!=p:
                pids.append(p)
                ck('actual formal process part is sequential and same isolated case', starts[p]['part']==len(pids) and starts[p]['case_id']==cid and starts[p]['argv_mode']=='normal')
            fields=[]
            for j,s in enumerate(row['send']):
                if s.startswith('$'):
                    ensure('actual previously paid symbol not fabricated', j==1 and row['send'][0] in ('answer','decline') and s[1:] in qids);fields.append(qids[s[1:]])
                else:fields.append(s)
            ck('exact frozen authored command and actual bound qid transported once', send==fields and cm['send_requested']==row['send'] and cm['case_command_index']==i and cm['purpose']=='independent_operator' and cm['scope']=='formal')
            if lastkey is not None and lastkey[0]!=p:
                old=lastkey[0];prev=want[i-2];ensure('only intended actual external restart between commands', prev.get('restart') is True and commands[lastkey][0]==['exit'] and send[0]=='open' and n==1 and p!=old)
                ensure('actual restart proof retained', restart_i<len(restart_meta[cid]));pos,x=restart_meta[cid][restart_i];restart_i+=1;restart_count+=1
                ck('genuine exited old PID before opening a new native process', starts[old]['pid']!=starts[p]['pid'] and receipt_pos[lastkey]<end_pos[old]<start_pos[p]<commit_pos[key]<receipt_pos[key]<pos and x['old_process_id']==old and x['new_process_id']==p and x['old_pid']==starts[old]['pid'] and x['new_pid']==starts[p]['pid'] and x['actual_status']==res['status'] and resolve(x['exit_ref'])==commands[lastkey] and resolve(x['open_ref'])==commands[key] and send[1] in saved and x['checkpoint']==saved[send[1]])
                checkpoint(x['checkpoint'],f'user_dirs/{cid}/{send[1]}')
            elif lastkey is not None:ck('no missing intended restart/new process', not want[i-2].get('restart'))
            if send[0]=='save' and res['status']=='accepted':
                ensure('actual save record available', save_i<len(saved_meta[cid]));pos,x=saved_meta[cid][save_i];save_i+=1
                ck('save metadata follows actual checkpoint command', receipt_pos[key]<pos and resolve(x['save_ref'])==commands[key] and x['process_id']==p and x['pid']==starts[p]['pid']);saved[send[1]]=checkpoint(x['checkpoint'],f'user_dirs/{cid}/{send[1]}')
            if 'bind_qid' in row:
                paid=[z for z in events if z['kind']=='step_receipt' and z['action']=='TEACH' and z['accepted'] and z['learning']['action']=='REQUEST_TEACHING' and z['learning']['question_id'] and z['learning']['budget_before']==z['learning']['budget_after']+1]
                ensure('one actual eligible paid native question for bound symbol', len(paid)==1 and row['bind_qid'] not in qids and paid[0]['learning']['question_id'] not in paid_symbols)
                sym=row['bind_qid'];qids[sym]=paid[0]['learning']['question_id'];paid_symbols.add(qids[sym]);ensure('actual qid binding metadata retained', bind_i<len(bound_meta[cid]));pos,x=bound_meta[cid][bind_i];bind_i+=1
                ck('actual paid question symbol provenance exact', receipt_pos[key]<pos and x['symbol']==sym and x['actual_qid']==qids[sym] and x['owner']==paid[0]['owner'] and x['phrase']==paid[0]['phrase'] and x['process_id']==p and resolve(x['receipt_ref'])==commands[key])
            ex=row['expect'];checks=[('actual prospectively expected result status',res['status']==ex['status'])]
            if 'steps' in ex:checks.append(('actual prospectively expected step count',res['steps']==ex['steps']))
            checks.extend(('actual required native event subset',any(subset(x,z) for z in events)) for x in ex.get('events',[]))
            checks.extend(('actual prohibited native event absent',not any(subset(x,z) for z in events)) for x in ex.get('forbid_events',[]))
            for x in ex.get('state',[]):
                found,v=path_value(res,x['path']);checks.append(('actual exact prospective native state predicate',found and exact(x['equals'],v)))
            for name,value in checks:ck(name,value);case_ok &= bool(value)
            case_steps+=res['steps'];lastkey=key
        ck('all actual case save/restart/qid metadata reconciled', save_i==len(saved_meta[cid]) and bind_i==len(bound_meta[cid]) and restart_i==len(restart_meta[cid])==sum(bool(x.get('restart')) for x in want))
        ck('actual case start and end enclose all native processes', start_pos[pids[0]]<a0<commit_pos[keys[0]] and end_pos[pids[-1]]<a1)
        ck('actual case end exact completed denominator and terminal ref', end['commands']==len(want) and end['steps']==case_steps<=16 and end['process_ids']==pids and end['checkpoint_count']==len(saved) and end['bound_qids']==len(qids) and resolve(end['terminal_ref'])==commands[keys[-1]] and commands[keys[-1]][0]==['exit'] and commands[keys[-1]][2]['status']=='accepted')
        case_records[cid]=records;formal_commands+=len(records);formal_steps+=case_steps;formal_restarts+=restart_count
        if case_ok:valid_cases.append(cid)
    ck('actual eight prospective operation cases satisfy fixed predicates', len(valid_cases)==8)
    ck('case execution order exact, no cross-case interleave', [k for k in ordered if k in cases]==list(cases))
    controls={}
    for pos,x in by['control_result']:
        ensure('unique bounded control result', x['control_id'] not in controls and x['scope']=='control' and x['case_id'] in ('codec-partial','capacity'));controls[x['control_id']]=x
    ensure('exact two isolated controls and no extra cases', set(controls)=={'PARTIAL_SAVE','CAPACITY'} and set(ordered)==set(cases)|{'codec-partial','capacity'})
    ctrl_pass=sum(r['status']=='PASS' for r in controls.values())
    ck('actual orchestration summary matches reconstructed counts', report['formal_cases']==len(case_records)==8 and report['formal_commands']==formal_commands and report['formal_steps']==formal_steps and report['actual_formal_restarts']==formal_restarts and report['child_processes']==len(starts) and report['control_passed']==ctrl_pass and report['control_failed']==2-ctrl_pass and report['formal_fixture_in_native'] is False and report['originals_bytes']<=config['raw_cap'] and report['cumulative_cpu']<config['stage_cpu_cap'])
    summary={'formal_cases':len(case_records),'formal_commands':formal_commands,'formal_steps':formal_steps,'actual_formal_restarts':formal_restarts,'child_processes':len(starts),'command_count':len(commands),'orchestration_rows':len(rows),'raw_kinds':dict(kinds),'native_kinds':dict(native_kinds),'valid_case_ids':valid_cases,'control_passed':ctrl_pass,'control_failed':2-ctrl_pass,'configuration':config,'driver_summary':report,'activity_sha256':sha(raw),'activity_bytes':len(raw)}
    return case_records,controls,resolve,summary
