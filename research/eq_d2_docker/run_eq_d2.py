"""EQ-D2 one source-free Docker qualification; host control plane is not research cgroup."""
import hashlib, json, os, re, resource, subprocess, sys, time
from pathlib import Path

HERE=Path('/tmp/genesis-eq-d2-20261230/research/eq_d2_docker')
BUNDLE=Path('/tmp/genesis-eqd1-runtime-20261230')
PROBE=HERE/'probe.py'; FREEZE=HERE/'FREEZE_SHA256'; OUT=HERE/'originals'
NAME='genesis-eqd2-20261230'; IMAGE='sha256:8ea4cbcf3a26ffe08ba1fa548831bc318beb1a689e921b70c0c47cac329e96fd'
MEM=256*1024**2; FS=512*1024; CAP=8*1024**2; LABEL='org.genesis.eq-d2.freeze'
THREADS=('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS')
ENTRY='ulimit -v 262144 && exec /opt/eq-runtime/bin/python3.12 -I -S -B /eq/probe.py'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def pins(expected):
    if sha(FREEZE)!=expected or BUNDLE.is_symlink() or not BUNDLE.is_dir():
        raise RuntimeError('freeze or bundle root mismatch')
    names=set(); bundle_files=set()
    for line in FREEZE.read_text().splitlines():
        digest,name=line.split('  ',1)
        p=Path(name) if name.startswith('/') else HERE/name
        if not p.is_file() or p in names or sha(p)!=digest:
            raise RuntimeError('pin mismatch/duplicate: '+name)
        names.add(p)
        if p.is_relative_to(BUNDLE):
            if p.is_symlink() or not p.resolve().is_relative_to(BUNDLE):
                raise RuntimeError('bundle link forbidden: '+name)
            bundle_files.add(p)
    actual=set()
    for p in BUNDLE.rglob('*'):
        if p.is_symlink() or (not p.is_dir() and not p.is_file()):
            raise RuntimeError('unexpected bundle entry: '+str(p))
        if p.is_file(): actual.add(p)
    if actual!=bundle_files or not {HERE/'run_eq_d2.py',PROBE,HERE/'PREREG.md'}<=names:
        raise RuntimeError('bundle inventory or harness pins mismatch')
    if (BUNDLE/'RUNTIME_MANIFEST.json' not in names or
            sha(BUNDLE/'RUNTIME_MANIFEST.json')!='b71e8ded9797cc29827c5698007358b4518363bd396a3bb40120c4484d713849'):
        raise RuntimeError('immutable D1 bundle manifest mismatch')


def sizes():
    paths=(OUT,*OUT.rglob('*'))
    logical=sum(p.lstat().st_size for p in paths)
    allocated=sum(p.lstat().st_blocks*512 for p in paths)
    if max(logical,allocated)>CAP: raise RuntimeError('host evidence cap')
    return logical,allocated


def one_inspect(path):
    records=json.loads(path.read_text())
    if not isinstance(records,list) or len(records)!=1: raise RuntimeError('inspect shape')
    return records[0]


def owned(record, expected):
    cid=record.get('Id','')
    if (not re.fullmatch(r'[a-f0-9]{64}',cid) or record.get('Name')!='/'+NAME
            or record.get('Image')!=IMAGE or record['Config']['Labels'].get(LABEL)!=expected):
        raise RuntimeError('private container identity not verified')
    return cid


def config_check(record, expected, cid):
    if owned(record,expected)!=cid: raise RuntimeError('CID mismatch')
    h,c=record['HostConfig'],record['Config']
    limits={x['Name']:(x['Soft'],x['Hard']) for x in h.get('Ulimits',[])}
    checks=[h['Memory']==MEM,h['MemorySwap']==MEM,h['MemorySwappiness']==0,
            h['NanoCpus']==600000000,h['CpusetCpus']=='0',h['PidsLimit']==1,
            h['CgroupnsMode']=='private',h['Runtime']=='runc',h['NetworkMode']=='none',
            h['IpcMode']=='none',not h['PidMode'],not h['Privileged'],h['ReadonlyRootfs'],
            h['LogConfig']['Type']=='none','ALL' in h['CapDrop'],
            any(x in ('no-new-privileges','no-new-privileges=true') for x in h['SecurityOpt']),
            not h.get('Devices'),not h.get('DeviceRequests'),not h.get('Binds'),
            h['RestartPolicy']['Name'] in ('','no'),c['User']=='65534:65534',
            not c['AttachStdin'],not c['Tty'],c['Entrypoint']==['/bin/bash'],c['Cmd']==['-c',ENTRY],
            limits.get('cpu')==(120,120),limits.get('core')==(0,0),limits.get('fsize')==(FS,FS)]
    binds={(m['Source'],m['Destination'],m['RW']) for m in record['Mounts'] if m['Type']=='bind'}
    checks.append(binds=={(str(BUNDLE),'/opt/eq-runtime',False),(str(PROBE),'/eq/probe.py',False)})
    checks.append(all(m['Type'] in ('bind','tmpfs') for m in record['Mounts']))
    tmpfs=h.get('Tmpfs',{})
    checks.append(set(tmpfs)=={'/scratch'})
    scratch_options=set(tmpfs.get('/scratch','').split(','))
    required_options={'rw','noexec','nosuid','nodev','nr_inodes=256','uid=65534','gid=65534','mode=0700'}
    checks.append(scratch_options in (required_options|{'size=8m'},required_options|{'size=8388608'}))
    env=dict(x.split('=',1) for x in c.get('Env',[]))
    wanted={'PATH':'/opt/eq-runtime/bin:/usr/bin:/bin','HOME':'/scratch','TMPDIR':'/scratch','LC_ALL':'C','LD_LIBRARY_PATH':'/opt/eq-runtime/lib',**{k:'1' for k in THREADS}}
    checks.append(env==wanted)
    if not all(checks): raise RuntimeError('exact container config mismatch: '+str([i for i,x in enumerate(checks) if not x]))


def main():
    if len(sys.argv)!=2 or not re.fullmatch(r'[a-f0-9]{64}',sys.argv[1]): raise RuntimeError('expected freeze SHA256')
    expected=sys.argv[1]; began=time.monotonic(); deadline=began+175
    pins(expected)
    resource.setrlimit(resource.RLIMIT_FSIZE,(FS,FS)); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    OUT.mkdir(mode=0o700,exist_ok=False); (OUT/'docker-config').mkdir(mode=0o700)
    (OUT/'ACTUAL_ONCE').open('x').write(expected+'\n')
    docker=['/usr/bin/docker','--host','unix:///var/run/docker.sock','--config',str(OUT/'docker-config')]
    env={'PATH':'/usr/bin:/bin','HOME':str(OUT/'docker-config'),'LC_ALL':'C'}
    metrics=[]; cid=None; verified_cid=None; problem=None; final=None; start_ok=False; removed=False; create_attempted=False
    def cmd(label,args,horizon=8,attach=False,cleanup=False):
        # Host CLI files are bounded too; no pipes or Docker daemon log copy.
        before=time.monotonic(); cap=FS if attach else 128*1024
        limit=before+horizon if cleanup else min(before+horizon,deadline-25)
        if before>=limit: raise RuntimeError('host deadline before '+label)
        stdout=OUT/(label+'.stdout'); stderr=OUT/(label+'.stderr')
        argv=docker+args; usage=None; timed_out=False
        def child_cap(): resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
        with stdout.open('xb') as out,stderr.open('xb') as err:
            p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                               env=env,close_fds=True,preexec_fn=child_cap)
            while True:
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid:
                    p.returncode=os.waitstatus_to_exitcode(status);break
                if time.monotonic()>=limit:
                    timed_out=True; p.kill()
                    _,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status);break
                time.sleep(.02)
        metrics.append({'label':label,'argv':argv,'exit':p.returncode,'timed_out':timed_out,
                        'wall_s':time.monotonic()-before,'user_s':usage.ru_utime,'system_s':usage.ru_stime,
                        'maxrss_kib':usage.ru_maxrss,'stdout_sha256':sha(stdout),'stderr_sha256':sha(stderr)})
        sizes()
        return p.returncode,stdout,stderr,timed_out
    def ok(result,label):
        if result[0]!=0 or result[3]: raise RuntimeError(label+' failed')
        return result[1]
    try:
        absent=cmd('absent',['container','inspect',NAME])
        if absent[0]==0 or absent[3] or 'No such container' not in absent[2].read_text():
            raise RuntimeError('name not positively absent; no create')
        env_args=[]
        for key,value in {'PATH':'/opt/eq-runtime/bin:/usr/bin:/bin','HOME':'/scratch','TMPDIR':'/scratch','LC_ALL':'C','LD_LIBRARY_PATH':'/opt/eq-runtime/lib',**{k:'1' for k in THREADS}}.items():
            env_args+=['--env',key+'='+value]
        create=['container','create','--pull','never','--platform','linux/amd64','--runtime','runc',
                '--name',NAME,'--label',LABEL+'='+expected,'--cidfile',str(OUT/'CID'),
                '--user','65534:65534','--read-only','--network','none','--ipc','none','--cap-drop','ALL',
                '--security-opt','no-new-privileges=true','--cgroupns','private','--pids-limit','1',
                '--memory','256m','--memory-swap','256m','--memory-swappiness','0','--cpuset-cpus','0','--cpus','0.60',
                '--ulimit','cpu=120:120','--ulimit','core=0:0','--ulimit','fsize=524288:524288',
                '--log-driver','none','--restart','no','--stop-timeout','1',
                '--mount','type=bind,source='+str(BUNDLE)+',target=/opt/eq-runtime,readonly,bind-propagation=rprivate',
                '--mount','type=bind,source='+str(PROBE)+',target=/eq/probe.py,readonly,bind-propagation=rprivate',
                '--tmpfs','/scratch:rw,noexec,nosuid,nodev,size=8m,nr_inodes=256,uid=65534,gid=65534,mode=0700',
                *env_args,'--entrypoint','/bin/bash',IMAGE,'-c',ENTRY]
        create_attempted=True
        created=cmd('create',create,horizon=12)
        if (OUT/'CID').is_file():
            value=(OUT/'CID').read_text().strip()
            if re.fullmatch(r'[a-f0-9]{64}',value):cid=value
        if created[0]!=0 or created[3] or cid is None:
            # Recover only a positively labelled private container, never by name alone.
            recovered=cmd('recover_inspect',['container','inspect',NAME],cleanup=True)
            if recovered[0]==0 and not recovered[3]:
                recovered_cid=owned(one_inspect(recovered[1]),expected)
                if cid is not None and recovered_cid!=cid: raise RuntimeError('recovered CID conflicts with cidfile')
                cid=verified_cid=recovered_cid
            raise RuntimeError('create failed; no start')
        if created[1].read_text().strip()!=cid: raise RuntimeError('create stdout/CID mismatch')
        before=one_inspect(ok(cmd('before_inspect',['container','inspect',cid]),'before inspect'))
        if owned(before,expected)!=cid: raise RuntimeError('prestart ownership/CID mismatch')
        verified_cid=cid
        config_check(before,expected,cid)
        if before['State']['Running']: raise RuntimeError('container already running')
        start=cmd('attach',['container','start','--attach',cid],horizon=140,attach=True)
        start_ok=start[0]==0 and not start[3]
        if not start_ok: raise RuntimeError('source-free child failed or timed out')
    except Exception as e:
        problem=type(e).__name__+': '+str(e)
    finally:
        if verified_cid is None and create_attempted:
            try:
                if cid is None and (OUT/'CID').is_file():
                    value=(OUT/'CID').read_text().strip()
                    if re.fullmatch(r'[a-f0-9]{64}',value):cid=value
                # A cidfile alone is never sufficient: obtain an independent
                # Docker inspection and require the exact image/name/label.
                recovered=cmd('cleanup_recover_inspect',['container','inspect',cid or NAME],horizon=4,cleanup=True)
                if recovered[0]==0 and not recovered[3]:
                    recovered_cid=owned(one_inspect(recovered[1]),expected)
                    if cid is not None and recovered_cid!=cid:raise RuntimeError('cleanup CID mismatch')
                    cid=verified_cid=recovered_cid
                elif cid is not None or recovered[3] or 'No such container' not in recovered[2].read_text():
                    raise RuntimeError('private container existence/ownership unverified; no deletion')
            except Exception as e:
                problem=(problem+'; ' if problem else '')+type(e).__name__+': '+str(e)
        if verified_cid is not None:
            cid=verified_cid
            try:
                if not start_ok:
                    # Client timeout alone cannot stop the daemon-owned process.
                    cmd('kill',['container','kill','--signal','KILL',cid],horizon=4,cleanup=True)
                final=one_inspect(ok(cmd('final_inspect',['container','inspect',cid],horizon=4,cleanup=True),'final inspect'))
                if owned(final,expected)!=cid: raise RuntimeError('final identity mismatch')
                if final['State']['Running']:
                    cmd('kill_running',['container','kill','--signal','KILL',cid],horizon=4,cleanup=True)
                    final=one_inspect(ok(cmd('stopped_inspect',['container','inspect',cid],horizon=4,cleanup=True),'stopped inspect'))
                if owned(final,expected)!=cid or final['State']['Running']:
                    raise RuntimeError('container stop unverified')
                if start_ok and (final['State']['ExitCode']!=0 or final['State']['OOMKilled']):
                    raise RuntimeError('container status failed')
            except Exception as e:
                problem=(problem+'; ' if problem else '')+type(e).__name__+': '+str(e)
            try:
                # Exact CID only; force is safety fallback if earlier kill/inspect failed.
                result=cmd('remove',['container','rm','--force',cid],horizon=4,cleanup=True)
                removed=result[0]==0 and not result[3] and result[1].read_text().strip()==cid
                if not removed: raise RuntimeError('cleanup unverified (exact CID '+cid+')')
            except Exception as e:
                problem=(problem+'; ' if problem else '')+type(e).__name__+': '+str(e)
    try:pins(expected)
    except Exception as e:problem=(problem+'; ' if problem else '')+str(e)
    own=resource.getrusage(resource.RUSAGE_SELF)
    summary={'freeze_sha256':expected,'container':cid,'verified_container':verified_cid,'removed':removed,'start_ok':start_ok,
             'problem':problem,'control_plane_host_only':True,'host_wall_s':time.monotonic()-began,
             'launcher_user_s':own.ru_utime,'launcher_system_s':own.ru_stime,'launcher_maxrss_kib':own.ru_maxrss,
             'host_evidence_before_summary':sizes(),'commands':metrics}
    with (OUT/'ACCOUNTING.json').open('x') as f:json.dump(summary,f,indent=2,sort_keys=True)
    sizes()
    if problem or not start_ok or not removed or time.monotonic()>deadline:
        raise RuntimeError(problem or 'qualification scope or cleanup incomplete')
    print('EQ-D2 exact source-free child stopped and removed; independent audit required',flush=True)


if __name__=='__main__':
    try:main()
    except Exception as e:
        print(type(e).__name__+': '+str(e),file=sys.stderr,flush=True);sys.exit(125)
