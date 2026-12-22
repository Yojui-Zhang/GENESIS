"""R5d opt-in Linux v1 probe: own visible controller chain only, no reservation.

Python 3.8+ stdlib. Fractional CPU is nominal steady CFS bandwidth, not idle
cores. RAM cap and fuzzy, non-atomic reported headroom are separate. The
native 64-bit ABIs supported here are x86-64 (4KiB) and AArch64 (4/16/64KiB).
There is deliberately no fallback from an unverified memory ABI to a guessed limit.
"""
import json
import os
import re
import stat
import struct
import sys
from fractions import Fraction
from typing import NamedTuple

from . import resource_probe as v2   # existing bounded readers/arithmetic; v2 behavior unchanged

CPU = ('cpu.cfs_quota_us', 'cpu.cfs_period_us')
RAM = ('memory.limit_in_bytes', 'memory.usage_in_bytes', 'memory.use_hierarchy')
SUPPORTED = {'x86_64': (4096,), 'aarch64': (4096, 16384, 65536)}
SCHEMA = 'r5d.resource_probe.v1'


class System(v2._System):
    @staticmethod
    def abi():
        # Use only the kernel architecture member. Never export any uname field.
        return struct.calcsize('l')*8, os.sysconf('SC_PAGE_SIZE'), os.uname().machine

    def control(self, path, name):
        if (name not in CPU+RAM or not isinstance(path, tuple) or len(path)>128
                or any(not isinstance(x,str) or x in ('','.','..') or '/' in x or '\x00' in x for x in path)):
            raise v2._Problem('unsafe_path')
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        d = os.open('/', flags)
        try:
            for part in path:
                child = os.open(part, flags, dir_fd=d)
                os.close(d); d = child
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=d)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode): raise v2._Problem('unsafe_path')
            except BaseException:
                os.close(fd)
                raise
            return self._read(fd, 256)  # takes ownership of the fd
        finally:
            os.close(d)


class Mount(NamedTuple):
    number: str
    parent: str
    root_text: str
    point: tuple
    fs: str
    opts: frozenset


def _text(reader, field):
    s = reader.proc(field)
    if not isinstance(s, str): raise v2._Problem('malformed')
    if len(s.encode('utf-8'))>v2._PROC[field][1]: raise v2._Problem('read_limit')
    rows = s.splitlines()
    if len(rows)>8192: raise v2._Problem('read_limit')
    return rows


def _tables(reader):
    members = {'cpu': [], 'memory': []}
    hierarchy_rows = {}
    for line in _text(reader,'membership'):
        fields = line.split(':',2)
        if len(fields)!=3: raise v2._Problem('malformed')
        n, controllers, name = fields
        if n=='0' and not controllers: continue  # never interpret unified membership as v1
        names = controllers.split(',')
        if (not re.fullmatch(r'[1-9][0-9]{0,19}',n)
                or not all(re.fullmatch(r'(?:name=)?[A-Za-z0-9_.-]+',k) for k in names)):
            raise v2._Problem('malformed')
        hierarchy_rows[n] = hierarchy_rows.get(n, 0) + 1
        for want in members:
            if want in names: members[want].append((n, tuple(names), name))
    mounts = {}
    for line in _text(reader,'mounts'):
        left, sep, right = line.partition(' - ')
        fields, rest = left.split(), right.split()
        if (not sep or len(fields)<6 or len(rest)!=3 or not re.fullmatch(r'[0-9]{1,20}',fields[0])
                or not re.fullmatch(r'[0-9]{1,20}',fields[1])):
            raise v2._Problem('malformed')
        if fields[0] in mounts: raise v2._Problem('ambiguous_mapping')
        m = Mount(fields[0],fields[1],fields[3],v2._mount_path(fields[4]),rest[0],frozenset(rest[2].split(',')))
        mounts[m.number] = m
    return members,mounts,hierarchy_rows


def _mapping(tables, dim):
    members, mounts, hierarchy_rows = tables
    candidates = members[dim]
    if not candidates: raise v2._Problem('v1_unavailable')
    if len(candidates)!=1: raise v2._Problem('ambiguous_mapping')
    hid, names, raw = candidates[0]
    if hierarchy_rows[hid] != 1 or len(set(names)) != len(names): raise v2._Problem('ambiguous_mapping')
    names = frozenset(names)
    member = v2._components(raw)
    matched = []
    for m in mounts.values():
        if m.fs!='cgroup' or not names.issubset(m.opts): continue
        root = v2._mount_path(m.root_text)
        if member[:len(root)]==root: matched.append((m,root,member[len(root):]))
    if not matched: raise v2._Problem('unmapped')
    if len(matched)!=1: raise v2._Problem('ambiguous_mapping')
    mount,root,suffix = matched[0]
    levels = [mount.point+suffix[:n] for n in range(len(suffix),-1,-1)]
    names = CPU if dim=='cpu' else RAM
    blocked = set()
    ancestry = {mount.number}
    parent = mount.parent
    while parent in mounts:
        if parent in ancestry: raise v2._Problem('ambiguous_mapping')
        ancestry.add(parent); parent = mounts[parent].parent
    for other in mounts.values():
        if other.number==mount.number: continue
        point = other.point
        # Ordinary ancestor mounts are in the mount tree. A different stacked
        # ancestor, matching mountpoint, or nested mount over a control is unsafe.
        if len(point)<len(mount.point) and mount.point[:len(point)]==point and other.number in ancestry:
            continue
        for level in levels:
            for name in names:
                if (level+(name,))[:len(point)]==point:
                    blocked.add((level,name))
    return levels,blocked,bool(root)


def _control(reader,level,name,blocked):
    if (level,name) in blocked: raise v2._Problem('ambiguous_mapping')
    value = reader.control(level,name)
    if not isinstance(value,str): raise v2._Problem('malformed')
    if len(value.encode('utf-8'))>256: raise v2._Problem('read_limit')
    return value.strip()


def _quota(reader,level,blocked):
    q = _control(reader,level,CPU[0],blocked)
    period = v2._num(_control(reader,level,CPU[1],blocked),positive=True)
    if period>(1<<63)-1: raise v2._Problem('malformed')
    if q=='-1': return None
    integral = v2._num(q,positive=True)
    if integral>(1<<63)-1: raise v2._Problem('malformed')
    return Fraction(integral,period)


def _sentinel(reader):
    abi = reader.abi()
    if not isinstance(abi,(tuple,list)) or len(abi)!=3: raise v2._Problem('unsupported_abi')
    bits,page,machine = abi
    if (type(bits) is not int or bits!=64 or type(page) is not int or not isinstance(machine,str)
            or page not in SUPPORTED.get(machine,())):
        raise v2._Problem('unsupported_abi')
    return (((1<<63)-1)//page)*page


def _limit(reader,level,blocked,sentinel):
    v = v2._num(_control(reader,level,RAM[0],blocked))
    if v>sentinel: raise v2._Problem('unrecognized_limit')
    return None if v==sentinel else v


def _usage(reader,level,blocked):
    v = v2._num(_control(reader,level,RAM[1],blocked))
    if v>(1<<64)-1: raise v2._Problem('malformed')
    return v


def _hierarchy(reader,level,blocked):
    v = _control(reader,level,RAM[2],blocked)
    if v=='0': raise v2._Problem('nonhierarchical')
    if v!='1': raise v2._Problem('malformed')
    return True


def _tree(tables, table_issue, dim):
    if table_issue: return None,table_issue
    return v2._value(_mapping,tables,dim)


def _base(tree,issue,known,caps):
    known = known or tree is not None
    status,reason = v2._state(issue,known,bool(caps))
    return dict(status=status,reason=reason,mapped=tree is not None,
                visible_levels=len(tree[0]) if tree is not None else 0,
                finite_levels=len(caps),finite_ancestors=sum(i>0 for i,_ in caps))


def snapshot(reader):
    """Fixtures inject a read-only reader; production CLI accepts no path/PID arguments."""
    if reader.linux:
        affinity,ae = v2._value(v2._affinity,reader)
        proc,pe = v2._value(v2._proc_memory,reader)
        tables,error = v2._value(_tables,reader)
    else:
        affinity=proc=tables=None
        ae=pe=error='unsupported_os'
    ct,ce = _tree(tables,error,'cpu')
    mt,me = _tree(tables,error,'memory')
    quotas = []
    if ct is not None:
        levels,blocked,hidden = ct
        if hidden: ce='hidden_ancestors'
        for i,level in enumerate(levels):
            val,err = v2._value(_quota,reader,level,blocked)
            ce = ce or err
            if val is not None: quotas.append((i,val))
    bounds = [v for _,v in quotas] + ([Fraction(affinity)] if affinity is not None else [])
    cap = min(bounds,default=None)
    cpu = _base(ct,ce or ae,cap is not None,quotas)
    cpu.update(affinity_count=affinity,visible_capacity_num=cap.numerator if cap is not None else None,
               visible_capacity_den=cap.denominator if cap is not None else None)
    caps,rooms = [],[]
    if mt is not None:
        levels,blocked,hidden = mt
        sentinel,abi_error = v2._value(_sentinel,reader)
        me = abi_error or ('hidden_ancestors' if hidden else None)
        if abi_error is None:
            linked = True
            for i,level in enumerate(levels):
                # A leaf limit applies to that group. To use any ancestor cap,
                # establish hierarchical accounting along the visible path.
                _,he = v2._value(_hierarchy,reader,level,blocked)
                linked = linked and he is None
                me = me or he
                if i and not linked: continue
                val,le = v2._value(_limit,reader,level,blocked,sentinel)
                used,ue = v2._value(_usage,reader,level,blocked)
                me = me or le or ue
                if val is not None:
                    caps.append((i,val))
                    if used is not None: rooms.append(max(0,val-used))
    ram = _base(mt,me or pe,proc is not None or bool(caps),caps)
    ram.update(proc_available_bytes=proc,visible_cap_bytes=min((v for _,v in caps),default=None),
               visible_fuzzy_headroom_bytes=min(rooms,default=None) if me is None else None,
               advisory_bytes=None)
    return {'schema':SCHEMA,'scope':'visible_only','cpu':cpu,'ram':ram}


def main(argv=None,reader=None):
    if argv is None: argv=sys.argv[1:]
    if argv:
        print('resource_probe_v1 takes no arguments',file=sys.stderr)
        return 2
    print(json.dumps(snapshot(System() if reader is None else reader),allow_nan=False,separators=(',',':')))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
