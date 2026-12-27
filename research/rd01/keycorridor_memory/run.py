"""E53-B bounded isolated native worker. No dynamic preflight."""
from hashlib import sha256
from pathlib import Path
import json
import os
import resource
import sys
import time
import traceback
import zlib

ROOT = Path('/src')
STAGE = ROOT/'research/rd01/keycorridor_memory'
GUARD = 'research/i1_cloud_integration_review/run_passive_check.py'
GUARD_SHA = '6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1'
RAW_CAP = 8*1024*1024
Z_CAP = 700000
ROW_CAP = 4096
FINAL_RESERVE = 16384
FINAL_Z_RESERVE = FINAL_RESERVE + 8192
PURE = Path('/pure')
SELECTED = Path('/selected')


def check_hash(path, digest, size=None):
    assert path.is_file() and not path.is_symlink()
    if size is not None:
        assert path.stat().st_size == size
    assert len(digest)==64 and all(c in '0123456789abcdef' for c in digest)
    assert sha256(path.read_bytes()).hexdigest() == digest


def exact_files(base, expected):
    actual=set()
    for p in base.rglob('*'):
        assert not p.is_symlink()
        if p.is_dir():
            continue
        assert p.is_file()
        actual.add(str(p.relative_to(base)))
    assert actual==set(expected)


def source_check():
    manifest=STAGE/'SOURCE_SHA256'
    rows={}
    for line in manifest.read_text(encoding='ascii').splitlines():
        h,n=line.split('  ')
        assert not Path(n).is_absolute() and '..' not in Path(n).parts and n not in rows
        check_hash(ROOT/n,h)
        rows[n]=h
    required={GUARD,*[str((STAGE/n).relative_to(ROOT)) for n in
        ('PREREG.md','run.py','run_batch.sh','experiment.py','DEPENDENCIES.json')]}
    optional={str((STAGE/n).relative_to(ROOT)) for n in ('FREEZE.md','STATIC_BUDGET.md')}
    assert required<=set(rows)<=required|optional
    assert rows[GUARD]==GUARD_SHA
    actual=set()
    for p in ROOT.rglob('*'):
        assert not p.is_symlink()
        if p.is_dir():continue
        assert p.is_file()
        actual.add(str(p.relative_to(ROOT)))
    assert required<=actual<=required|optional|{'.git',str(manifest.relative_to(ROOT))}
    assert set(rows)<=actual


def dep_check():
    dep=json.loads((STAGE/'DEPENDENCIES.json').read_text(encoding='ascii'))
    assert set(dep)=={'selected','pure','system'}
    assert tuple(map(len,(dep['selected'],dep['pure'],dep['system'])))==(220,3,9)
    for base, rows in ((SELECTED,dep['selected']),(PURE,dep['pure'])):
        assert os.statvfs(base).f_flag & os.ST_RDONLY
        exact_files(base,rows)
        for n,x in rows.items():
            assert not Path(n).is_absolute() and '..' not in Path(n).parts
            check_hash(base/n,x['sha256'],x['bytes'])
    for n,x in dep['system'].items():
        assert n.startswith('/usr/lib/x86_64-linux-gnu/') and Path(n).resolve()==Path(n)
        check_hash(Path(n),x['sha256'],x['bytes'])
    mask=Path('/usr/local/lib')
    assert mask.is_dir() and not mask.is_symlink() and not list(mask.iterdir())
    assert os.statvfs(mask).f_flag & os.ST_RDONLY
    assert any(line.split(' ')[4]=='/usr/local/lib' and 'ro' in line.split(' ')[5].split(',')
               for line in Path('/proc/self/mountinfo').read_text().splitlines())
    return dep


def no_third_party():
    for n in ('pygame','minigrid','gymnasium','numpy','cloudpickle','farama_notifications','experiment','genesis_lite'):
        assert not any(k==n or k.startswith(n+'.') for k in sys.modules)


_CANONICAL_MAP_PATHS={}

def mappings():
    result=set()
    for line in Path('/proc/self/maps').read_text().splitlines():
        fields=line.split(maxsplit=5)
        if len(fields)==6 and fields[-1].startswith('/'):
            n=fields[-1]
            assert not n.endswith(' (deleted)')
            if n not in _CANONICAL_MAP_PATHS:
                _CANONICAL_MAP_PATHS[n]=str(Path(n).resolve(strict=True))
            result.add(_CANONICAL_MAP_PATHS[n])
    return result


def headless(pg):
    assert not pg.get_init() and not pg.display.get_init()
    assert pg.mixer.get_init() is None and not pg.joystick.get_init()
    assert not pg.freetype.get_init() and not pg.font.get_init()
    assert pg.display.get_surface() is None


class BudgetCensor(Exception):
    pass


def encode(obj):
    assert type(obj) is dict
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')+b'\n'


def bound(n):
    # zlib compressBound formula with extra 64 bytes for per-row sync flush,
    # compressor wrapper, and alignment. Actual emitted delta is checked.
    return n+(n>>12)+(n>>14)+(n>>25)+13+64


class Trace:
    def __init__(self,fd):
        self.output=os.fdopen(fd,'wb',buffering=0)
        self.z=zlib.compressobj(6,zlib.DEFLATED,31)
        self.raw=0
        self.compressed=0
        self.rows=0
        self.raw_hash=sha256()
        self.rowmax=0
        self.held=0
        self.limit=0
        self.guard=lambda:None
        self.censor_requested=False
        self.late_mappings=set()
    def reserve(self,max_row,rows):
        self.guard()
        assert type(max_row) is int and type(rows) is int
        assert 0<max_row<=ROW_CAP and 0<rows<=4 and self.held==0
        if (self.raw+max_row*rows+FINAL_RESERVE>RAW_CAP or
            self.compressed+bound(max_row)*rows+FINAL_Z_RESERVE>Z_CAP):
            self.censor_requested=True
            raise BudgetCensor('raw_or_compressed_reservation')
        self.limit=max_row
        self.held=rows
    def _write(self,data,limit):
        assert len(data)<=limit
        block=self.z.compress(data)+self.z.flush(zlib.Z_SYNC_FLUSH)
        assert len(block)<=bound(limit)
        assert self.raw+len(data)<=RAW_CAP and self.compressed+len(block)<=Z_CAP
        assert self.output.write(block)==len(block)
        self.raw+=len(data)
        self.compressed+=len(block)
        self.rows+=1
        self.rowmax=max(self.rowmax,len(data))
        self.raw_hash.update(data)
    def emit(self,obj):
        self.guard()
        data=encode(obj)
        if not self.held:
            self.reserve(len(data),1)
        assert self.held>0 and len(data)<=self.limit
        self._write(data,self.limit)
        self.held-=1
    def finish(self,status,start,detail):
        # Unconsumed reservation can only survive a censor/invalid exception.
        assert status!='COMPLETE' or self.held==0
        late=[encode(dict(kind='runtime_mapping',phase='late',path=n)) for n in sorted(self.late_mappings)]
        assert sum(map(len,late))+ROW_CAP<=FINAL_RESERVE
        assert sum(bound(len(row)) for row in late)+bound(ROW_CAP)+64<=FINAL_Z_RESERVE
        for row in late:
            self._write(row,len(row))
        row=encode(dict(kind='runtime_footer',status=status,detail=detail,
                        records_before_footer=self.rows,raw_before_footer=self.raw,
                        compressed_before_footer=self.compressed,
                        raw_sha256_before_footer=self.raw_hash.hexdigest(),
                        row_max_before_footer=self.rowmax,held_rows=self.held,
                        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        elapsed_ns=time.monotonic_ns()-start))
        assert len(row)<=ROW_CAP
        self._write(row,ROW_CAP)
        b=self.z.flush(zlib.Z_FINISH)
        assert self.compressed+len(b)<=Z_CAP
        assert self.output.write(b)==len(b)
        self.compressed+=len(b)
        self.output.close()


def main():
    start=time.monotonic_ns()
    args=sys.argv[1:]
    assert args in (['--preflight'],['--run'])
    actual=args==['--run']
    trace=None
    if actual:
        # All Python and native incidental output remains separate from gzip.
        stream_fd=os.dup(sys.stdout.fileno())
        os.dup2(sys.stderr.fileno(),sys.stdout.fileno())
        trace=Trace(stream_fd)
    try:
        sys.path.insert(0,str(ROOT/Path(GUARD).parent))
        from run_passive_check import boundary
        boundary()
        assert __debug__ and sys.version_info[:3]==(3,12,16) and os.sched_getaffinity(0)=={0}
        assert not any(k.startswith('LD_') or k in ('DISPLAY','WAYLAND_DISPLAY','PULSE_SERVER','DBUS_SESSION_BUS_ADDRESS') for k in os.environ)
        assert os.environ['SDL_VIDEODRIVER']==os.environ['SDL_AUDIODRIVER']=='dummy'
        no_third_party()
        source_check()
        dep=dep_check()
        if not actual:
            print('PREFLIGHT ONLY; no third-party imports; verified 220 selected,3 pure,9 system')
            return 0
        sys.path[:0]=[str(PURE/n) for n in sorted(dep['pure'])]
        import numpy
        import gymnasium
        import cloudpickle
        import farama_notifications
        assert numpy.__version__=='2.3.5' and gymnasium.__version__=='1.2.3' and cloudpickle.__version__=='3.1.2'
        assert all(str(m.__file__).startswith(str(PURE)+'/') for m in (gymnasium,cloudpickle,farama_notifications))
        assert not any(n=='pygame' or n.startswith('pygame.') or n=='minigrid' or n.startswith('minigrid.') for n in sys.modules)
        baseline=mappings()
        sys.path[:0]=[str(SELECTED/'minigrid'),str(SELECTED/'pygame'),str(STAGE)]
        import pygame
        import pygame.freetype
        import minigrid
        from minigrid.envs.keycorridor import KeyCorridorEnv
        assert pygame.version.ver=='2.5.9' and minigrid.__version__=='3.3.0'
        assert Path(pygame.__file__)==SELECTED/'pygame/pygame/__init__.py'
        assert Path(minigrid.__file__)==SELECTED/'minigrid/minigrid/__init__.py'
        permitted={str(SELECTED/n) for n in dep['selected']
                   if n.endswith('.so') or '.so.' in Path(n).name}|set(dep['system'])
        initial_native=mappings()-baseline
        # Bound final late-map custody without spending step-reserved capacity.
        possible=[encode(dict(kind='runtime_mapping',phase='late',path=n)) for n in permitted]
        assert sum(map(len,possible))+ROW_CAP<=FINAL_RESERVE
        assert sum(bound(len(row)) for row in possible)+bound(ROW_CAP)+64<=FINAL_Z_RESERVE
        def check_native():
            headless(pygame)
            mapped=mappings()-baseline
            assert mapped<=permitted, 'unregistered newly mapped provider'
            trace.late_mappings.update(mapped-initial_native)
        check_native()
        trace.guard=check_native
        trace.emit(dict(kind='runtime_sources',baseline_count=len(baseline),
                        new_count=len(initial_native),pygame=pygame.version.ver,
                        minigrid=minigrid.__version__,gymnasium=gymnasium.__version__,
                        numpy=numpy.__version__,headless=True))
        for name in sorted(baseline):
            trace.emit(dict(kind='runtime_mapping',phase='baseline',path=name))
        for name in sorted(initial_native):
            trace.emit(dict(kind='runtime_mapping',phase='native',path=name))
        import experiment
        assert Path(experiment.__file__)==STAGE/'experiment.py'
        result=experiment.run(trace.emit,trace.reserve,KeyCorridorEnv,pygame)
        check_native()
        assert type(result) is dict and result.get('status') in ('COMPLETE','INVALID','RESOURCE_CENSOR')
        status=result['status']
        keys={'status','actual_steps','resets'}
        if status!='RESOURCE_CENSOR':
            keys.add('positive')
            assert type(result.get('positive')) is bool
        assert set(result)==keys and type(result['actual_steps']) is int and 0<=result['actual_steps']<=4320
        assert type(result['resets']) is int and 0<=result['resets']<=9
        assert status=='RESOURCE_CENSOR' or result['resets']==9
        assert status!='INVALID' or result['positive'] is False
        # reserve raises on capacity. A fallback censor return is valid only
        # if that same guard actually observed exhaustion, never policy error.
        if status=='RESOURCE_CENSOR':
            if trace.censor_requested:
                trace.finish('RESOURCE_CENSOR',start,result)
                return 0
            trace.finish('INVALID_INCOMPLETE',start,result)
            return 1
        assert not trace.censor_requested
        trace.finish('COMPLETE' if status=='COMPLETE' else 'INVALID_INCOMPLETE',start,result)
        return 0 if status=='COMPLETE' else 1
    except BudgetCensor as e:
        assert actual and trace is not None and trace.censor_requested
        try:
            trace.guard()
        except BaseException as guard_error:
            traceback.print_exc(file=sys.stderr)
            trace.finish('INVALID_INCOMPLETE',start,type(guard_error).__name__)
            return 1
        trace.finish('RESOURCE_CENSOR',start,str(e))
        return 0
    except BaseException as e:
        traceback.print_exc(file=sys.stderr)
        if trace is not None:
            trace.finish('INVALID_INCOMPLETE',start,type(e).__name__)
        return 1


if __name__=='__main__':
    sys.exit(main())
