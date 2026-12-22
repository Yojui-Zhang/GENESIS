"""Synthetic-only fixtures for the optional R5d reader. Never sample real controllers here."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys

import pytest

from genesis_lite import resource_probe_v1 as p

M = 1024**2
C, CP, CL = ("c",), ("c","unit"), ("c","unit","job")
R, RP, RL = ("m",), ("m","team"), ("m","team","job")
CF = ("cpu.cfs_quota_us","cpu.cfs_period_us")
MF = ("memory.limit_in_bytes","memory.usage_in_bytes","memory.use_hierarchy")
SENTINEL = 9223372036854771712


class Fake:
    linux = True
    def __init__(self):
        self.a = 8; self.arch = (64,4096,"x86_64")
        self.data = {"membership":"0::/h\n7:cpu,cpuacct:/unit/job\n8:memory:/team/job\n9:name=systemd:/else\n",
                     "mounts":"1 6 0:1 / / rw - tmpfs tmpfs rw\n2 1 0:2 / /c rw - cgroup none rw,cpuacct,cpu\n3 1 0:3 / /m rw - cgroup none rw,memory\n4 1 0:4 / /v2 rw - cgroup2 none rw\n",
                     "mem":"MemAvailable:\t2097152 kB\n"}
        self.files={}; self.calls=[]
        for level,q,period in ((CL,150000,100000),(CP,75000,100000),(C,-1,100000)):
            self.at(level,CF,(q,period))
        for level,cap,usage in ((RL,512*M,128*M),(RP,1024*M,960*M),(R,SENTINEL,0)):
            self.at(level,MF,(cap,usage,1))
    def at(self,path,fields,values):
        for k,v in zip(fields,values): self.files[path,k]=str(v)+"\n"
    def val(self,key,v):
        self.calls.append(key)
        if isinstance(v,Exception): raise v
        return v
    def proc(self,k): return self.val(k,self.data[k])
    def affinity(self): return self.val("affinity",self.a)
    def abi(self): return self.val("abi",self.arch)
    def control(self,path,k):
        assert k in CF+MF
        return self.val((path,k),self.files.get((path,k),FileNotFoundError("private-tag")))


def output(f=None): return p.snapshot(f or Fake())
def cpu(d):
    a,b=d['cpu']['visible_capacity_num'],d['cpu']['visible_capacity_den']
    return Fraction(a,b) if a is not None else None


def check(r):
    assert set(r)=={'scope','schema','ram','cpu'} and r['scope']=='visible_only' and r['schema']=='r5d.resource_probe.v1'
    both={'status','reason','mapped','visible_levels','finite_levels','finite_ancestors'}
    assert set(r['cpu'])==both|{'affinity_count','visible_capacity_num','visible_capacity_den'}
    assert set(r['ram'])==both|{'proc_available_bytes','visible_cap_bytes','visible_fuzzy_headroom_bytes','advisory_bytes'}
    assert r['ram']['advisory_bytes'] is None
    for d in ('cpu','ram'):
        assert r[d]['status'] in {'observed','partial','unknown'}
        assert r[d]['reason'] in {'finite_visible_limit','no_finite_visible_limit','unsupported_os','unsupported_abi',
                   'unmapped','ambiguous_mapping','malformed','v1_unavailable','hidden_ancestors','nonhierarchical',
                   'unrecognized_limit','unsafe_path','read_error','read_limit','read_denied','unavailable'}
        assert type(r[d]['mapped']) is bool
        for k,v in r[d].items():
            if k not in ('mapped','status','reason'): assert v is None or type(v) is int and v>=0
    assert 'private-tag' not in json.dumps(r)


def test_known_hierarchy_and_read_whitelist():
    f=Fake(); r=output(f); check(r)
    assert cpu(r)==Fraction(3,4) and r['cpu']['finite_levels']==2 and r['cpu']['finite_ancestors']==1
    assert r['ram']['proc_available_bytes']==2048*M and r['ram']['visible_cap_bytes']==512*M
    assert r['ram']['visible_fuzzy_headroom_bytes']==64*M and r['ram']['finite_ancestors']==1
    assert r['cpu']['status']==r['ram']['status']=='observed'
    assert set(f.calls)==set(f.files)|{'membership','mounts','affinity','mem','abi'}


def test_distinct_periods_affinity_and_no_observed_local_finite_limit():
    f=Fake();f.at(CP,CF,(54000,30000)); assert cpu(output(f))==Fraction(3,2)
    f.a=1; assert cpu(output(f))==1
    for lv in (CL,CP,C): f.at(lv,CF,(-1,44000))
    for lv in (RL,RP,R): f.at(lv,MF,(SENTINEL,8965,1))
    r=output(f); check(r)
    assert r['cpu']['reason']==r['ram']['reason']=='no_finite_visible_limit'
    assert cpu(r)==1 and r['ram']['visible_cap_bytes'] is r['ram']['visible_fuzzy_headroom_bytes'] is None


@pytest.mark.parametrize('field,val', [(CF[0],'0'),(CF[0],'-2'),(CF[1],'0'),(CF[1],'-1'),(CF[0],'1.5'),
                                        (CF[0],PermissionError('private-tag')),(CF[1],FileNotFoundError())])
def test_partial_cpu_not_whole_machine(field,val):
    f=Fake(); f.files[CP,field]=val; r=output(f); check(r)
    assert r['cpu']['status']=='partial' and cpu(r)==Fraction(3,2)
    assert r['ram']['status']=='observed' and r['ram']['visible_fuzzy_headroom_bytes']==64*M


@pytest.mark.parametrize('field,val',[(MF[0],'-1'),(MF[0],'18446744073709551615'),(MF[1],'-3'),
 (MF[1],PermissionError('private-tag')),(MF[2],FileNotFoundError()),(MF[2],'0'),(MF[2],'2')])
def test_partial_ancestor_ram_never_exports_whole_chain_estimate(field,val):
    f=Fake(); f.files[RP,field]=val; r=output(f); check(r)
    assert r['cpu']['status']=='observed' and r['ram']['status']=='partial'
    assert r['ram']['visible_fuzzy_headroom_bytes'] is None and r['ram']['visible_cap_bytes']==512*M


def test_nonhierarchical_parent_hard_cap_not_applied_to_child():
    f=Fake(); f.at(RP,MF,(32*M,30*M,0)); r=output(f); check(r)
    assert r['ram']['visible_cap_bytes']==512*M and not r['ram']['finite_ancestors']
    assert r['ram']['visible_fuzzy_headroom_bytes'] is None


def test_zero_different_from_missing_or_unlimited_even_with_small_proc():
    f=Fake(); f.at(RL,MF,(512*M,513*M,1)); f.data['mem']='MemAvailable: 1 kB';r=output(f)
    assert r['ram']['visible_fuzzy_headroom_bytes']==0 and r['ram']['proc_available_bytes']==1024
    assert r['ram']['status']=='observed' and r['ram']['advisory_bytes'] is None


@pytest.mark.parametrize('arch,page,unbounded', [('x86_64',4096,SENTINEL),('aarch64',65536,9223372036854710272)])
def test_exact_abi_sentinel_and_actual_adjacent_finite_value(arch,page,unbounded):
    f=Fake(); f.arch=(64,page,arch)
    for lv in (R,RP,RL): f.at(lv,MF,(unbounded,0,1))
    r=output(f); assert r['ram']['reason']=='no_finite_visible_limit'
    f.at(RL,MF,(unbounded-page,2*page,1)); r=output(f)
    assert r['ram']['visible_cap_bytes']==unbounded-page and r['ram']['visible_fuzzy_headroom_bytes']==unbounded-3*page


@pytest.mark.parametrize('abi',[(32,4096,'x86_64'),(32,4096,'i686'),(64,4096,'mystery'),(64,12345,'aarch64'),
                                (64,4096,'i686'),PermissionError('private-tag')])
def test_unsupported_kernel_user_abi_is_not_assumed(abi):
    f=Fake(); f.arch=abi; r=output(f); check(r)
    assert r['ram']['status']=='partial' and r['ram']['visible_cap_bytes'] is r['ram']['visible_fuzzy_headroom_bytes'] is None
    assert r['cpu']['status']=='observed'


@pytest.mark.parametrize('change,why', [('none','v1_unavailable'),('cpuacct','v1_unavailable'),('similar','v1_unavailable'),
 ('duplicate-member','ambiguous_mapping'),('duplicate-mount','ambiguous_mapping'),('wrong-fs','unmapped'),
 ('prefix','unmapped'),('wrong-super','unmapped'),('traversal','unsafe_path')])
def test_per_controller_mapping_never_guesses(change,why):
    f=Fake(); m=f.data['membership']; mt=f.data['mounts']
    if change=='none': m=m.replace('7:cpu,cpuacct:/unit/job\n','')
    elif change=='cpuacct': m=m.replace('7:cpu,cpuacct:', '7:cpuacct:')
    elif change=='similar': m=m.replace('7:cpu,cpuacct:', '7:cpu_extra:')
    elif change=='duplicate-member': m+='12:cpu:/private-tag\n'
    elif change=='duplicate-mount': mt+='12 1 3:2 /unit /extra rw - cgroup none rw,cpu,cpuacct\n'
    elif change=='wrong-fs': mt=mt.replace(' - cgroup none rw,cpuacct,cpu',' - cgroup2 cpu rw,cpuacct,cpu')
    elif change=='wrong-super': mt=mt.replace(' - cgroup none rw,cpuacct,cpu',' - cgroup cpu rw,cpuacct')
    elif change=='prefix': mt=mt.replace('0:2 / /c','0:2 /uni /c')
    else: m=m.replace('/unit/job','/unit/../private-tag')
    f.data.update(membership=m,mounts=mt); r=output(f); check(r)
    assert r['cpu']['reason']==why and not r['cpu']['mapped'] and cpu(r)==8
    assert r['ram']['status']=='observed' and r['ram']['visible_cap_bytes']==512*M
    assert not any(isinstance(z,tuple) and z[1] in CF for z in f.calls)


def test_positive_matching_with_pure_v1_and_separately_available_memory():
    f=Fake(); f.data['membership']=f.data['membership'].replace('0::/h\n',''); assert output(f)['cpu']['status']=='observed'
    f.data['membership']='0::/v2/leaf\n'; r=output(f); check(r)
    assert r['cpu']['reason']==r['ram']['reason']=='v1_unavailable' and not r['cpu']['mapped']


def test_visible_submount_stops_at_root_and_redacts_paths():
    f=Fake(); f.data['membership']=f.data['membership'].replace('/team/job','/private-tag family/job')
    f.data['mounts']=f.data['mounts'].replace('0:3 / /m',r'0:3 /private-tag\040family /my\040mount');
    pt=('my mount',); f.at(pt,MF,(1024*M,960*M,1)); f.at(pt+('job',),MF,(512*M,128*M,1));r=output(f); check(r)
    assert r['ram']['mapped'] and r['ram']['reason']=='hidden_ancestors' and r['ram']['visible_levels']==2
    assert r['ram']['visible_cap_bytes']==512*M and r['ram']['visible_fuzzy_headroom_bytes'] is None
    assert set(v for v in f.calls if isinstance(v,tuple) and v[1] in MF)=={(x,k) for x in (pt,pt+('job',)) for k in MF}
    assert 'my mount' not in json.dumps(r)


@pytest.mark.parametrize('where', ['/m/team/memory.usage_in_bytes','/m/team/job','/m'])
def test_covering_mount_does_not_allow_access_to_hidden_controls(where):
    f=Fake();f.data['mounts']+=f'29 3 0:11 / {where} rw - tmpfs none rw\n';r=output(f);check(r)
    assert r['ram']['status']=='partial' and r['ram']['visible_fuzzy_headroom_bytes'] is None
    blocked=tuple(where[1:].split('/')); reads=[v[0]+(v[1],) for v in f.calls if isinstance(v,tuple)]
    assert not any(v[:len(blocked)]==blocked for v in reads)
    assert r['cpu']['status']=='observed'


def test_real_fd_reader_only_with_fixture_no_symlink_or_unapproved_files(tmp_path):
    s=p.System(); parts=tuple(tmp_path.parts[1:]); (tmp_path/CF[0]).write_text('75000\n')
    assert s.control(parts,CF[0])=='75000\n'; (tmp_path/CF[1]).symlink_to(tmp_path/CF[0]);
    with pytest.raises((OSError,ValueError,p.v2._Problem)): s.control(parts,CF[1])
    (tmp_path/'link').symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises((OSError,ValueError,p.v2._Problem)): s.control(parts+('link',),CF[0])
    with pytest.raises((ValueError,p.v2._Problem)): s.control(parts,'cgroup.procs')
    (tmp_path/MF[0]).write_bytes(b'7'*257)
    assert p.v2._value(s.control,parts,MF[0])==(None,'read_limit')


def test_cli_fake_once_anonymous_and_actual_cli_invalid_argument_never_samples(capsys):
    f=Fake(); assert p.main([],f)==0; s=capsys.readouterr().out; check(json.loads(s))
    assert s.count('\n')==1 and len(s.encode())<16384
    r=subprocess.run([sys.executable,'-B','-m','genesis_lite.resource_probe_v1','/private-tag'],
                     cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=10)
    assert r.returncode==2 and not r.stdout and 'private-tag' not in r.stderr


def test_no_linux_or_invalid_proc_never_fabricate_resources():
    f=Fake();f.linux=False;r=output(f);check(r);assert not f.calls
    assert r['cpu']['status']==r['ram']['status']=='unknown'
    f=Fake(); f.data['membership']=PermissionError('private-tag'); f.data['mem']='MemFree: 3 kB';f.a=PermissionError('private-tag')
    r=output(f);check(r);assert r['cpu']['status']==r['ram']['status']=='unknown'
    assert not any(isinstance(v,tuple) for v in f.calls)


@pytest.mark.parametrize('replacement', ['7:cpu,cpuacct,cpu:/unit/job','7:cpu,cpuacct:/unit/job\n7:cpuacct:/else'])
def test_repeated_hierarchy_or_controller_tokens_fail_per_dimension(replacement):
    f=Fake();f.data['membership']=f.data['membership'].replace('7:cpu,cpuacct:/unit/job',replacement)
    r=output(f); check(r)
    assert r['cpu']['reason']=='ambiguous_mapping' and not r['cpu']['mapped'] and r['ram']['status']=='observed'


def test_missing_true_root_not_treated_as_explicit_unbounded():
    f=Fake();del f.files[C,CF[0]]; del f.files[R,MF[1]]
    r=output(f);check(r)
    assert r['cpu']['status']==r['ram']['status']=='partial' and cpu(r)==Fraction(3,4)
    assert r['ram']['visible_cap_bytes']==512*M and r['ram']['visible_fuzzy_headroom_bytes'] is None


def test_missing_memavailable_does_not_conceal_complete_visible_controller_measurement():
    f=Fake();f.data['mem']='SomethingElse: 999 kB';r=output(f);check(r)
    assert r['ram']['status']=='partial' and r['ram']['proc_available_bytes'] is None
    assert r['ram']['visible_fuzzy_headroom_bytes']==64*M and r['ram']['advisory_bytes'] is None


def test_covered_nonparent_ancestor_root_not_walked():
    f=Fake();f.data['mounts']=f.data['mounts'].replace('0:3 / /m','0:3 / /nested/m')+'15 1 0:9 / /nested rw - tmpfs none rw\n'
    r=output(f);check(r)
    assert r['ram']['reason']=='ambiguous_mapping' and r['ram']['visible_cap_bytes'] is None
    assert not any(isinstance(z,tuple) and z[1] in MF for z in f.calls)
    assert r['cpu']['status']=='observed'


def test_parent_is_same_mount_or_same_device_name_alone_is_not_enough():
    f=Fake(); f.data['mounts']=f.data['mounts'].replace('0:2 / /c rw - cgroup none rw,cpuacct,cpu',
                                              '0:2 / /cpu rw - cgroup cpu rw,cpuacct,cpuset')
    r=output(f);check(r)
    assert r['cpu']['reason']=='unmapped' and r['ram']['status']=='observed'


def test_malformed_controls_and_topology_dont_leak_or_guess():
    f=Fake();f.files[RL,MF[0]]='9'*301;r=output(f);check(r)
    assert r['ram']['reason']=='read_limit' and r['ram']['visible_fuzzy_headroom_bytes'] is None
    f=Fake();f.data['mounts']+='bad private-tag line';r=output(f);check(r)
    assert r['cpu']['reason']==r['ram']['reason']=='malformed' and not any(isinstance(z,tuple) for z in f.calls)
