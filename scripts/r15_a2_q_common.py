"""Independent A2A0 audit primitives; no native imports, external dependencies or writable SQLite."""
import collections,hashlib,itertools,json,math,os,re,sqlite3,stat,struct
from pathlib import Path
from urllib.parse import quote
FIX='e5b23374fadb167f252c926aa462a06110a74a2170f83fd79c279239d44996e9'
BIND='54ebb47bfb522b28453234b5c924834f61d60e06e0a4d18e4cf045dfe7090ca1'
NAMES=('physical','probes','current','memory','terminals','admin')
NROWS=(454,80,40,176,136,48)
RELAY=('relay-stream.bin','relay-frames.jsonl','relay-process.jsonl')
TOOLS=tuple('r15_a2_q_'+x+'.py' for x in ('common','core','data','ipc','hydraulic','identity','custody','rights','controls','entry','envelope'))
class Hold(Exception):pass
def need(a,why):
    if not a:raise Hold(why)
def same(a,b):
    if type(a) is not type(b):return False
    if isinstance(a,dict):return set(a)==set(b) and all(same(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)):return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b
def eq(a,b,why):need(same(a,b),why)
def keys(o,ks,why,exact=False):
    need(type(o) is dict and (set(o)==set(ks) if exact else set(ks)<=set(o)),why)
def integer(a,why):need(type(a) is int,why);return a
def pos(a,why):need(integer(a,why)>0,why);return a
def fp(x,why):need(type(x) in (int,float) and math.isfinite(x),why);return x
def no_dups(pairs):
    out={}
    for k,v in pairs:need(k not in out,'duplicate_json_key');out[k]=v
    return out
def unjson(b):
    def bad(x):raise Hold('nonfinite_json')
    return json.loads(b,object_pairs_hook=no_dups,parse_constant=bad)
def raw(p,maximum=64<<20):
    p=Path(p);s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_size<=maximum,'bounded_regular_original');return p.read_bytes()
def child(root,name):
    root=Path(root);name=Path(name);need(not root.is_symlink() and not name.is_absolute() and '..' not in name.parts and name.parts,'safe_relative_path')
    p=root
    for x in name.parts:p=p/x;need(not p.is_symlink(),'original_symlink')
    return p
def dig(b):return hashlib.sha256(b).hexdigest()
def pin(x):need(type(x) is str and re.fullmatch('[0-9a-f]{64}',x),'invalid_digest');return x
def inventory(root,names):
    names=list(names);need(len(names)==len(set(names)),'duplicate_original')
    return ''.join(dig(raw(child(root,n)))+'  '+n+'\n' for n in sorted(names)).encode('ascii')
def index(rows,*fn):
    out={}
    for row in rows:
        k=tuple(row[c] for c in fn);k=k[0] if len(k)==1 else k
        need(k not in out,'duplicate_record_key');out[k]=row
    return out
def lines(b,n):
    need(b.endswith(b'\n') and len(b.splitlines())==n,'wrong_line_count_or_termination')
    return [unjson(x) for x in b.splitlines()]
def H(*p):
    h=hashlib.sha256()
    for i in p:
        if isinstance(i,str):i=i.encode('utf8')
        need(type(i) is bytes,'original_framing');h.update(struct.pack('>I',len(i)));h.update(i)
    return h.hexdigest()
def I(x):return struct.pack('>i',integer(x,'i32'))
def optI(v):return b'' if v is None else I(v)
def write_new(path,obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,sort_keys=True,separators=(',',':'),allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
def dbcon(path):
    for ext in ('-wal','-shm','-journal'):need(not os.path.lexists(str(path)+ext),'live_db_sidecar')
    raw(path)
    con=sqlite3.connect('file:'+quote(str(path.resolve()),safe='/')+'?mode=ro&immutable=1',uri=True)
    con.execute('pragma query_only=on');con.execute('pragma trusted_schema=off')
    need(con.execute('pragma quick_check').fetchall()==[('ok',)],'database_invalid')
    return con
def tool_manifest():return dig(inventory(Path(__file__).resolve().parent,TOOLS))
def science_names(parents):
    return ['run.json']+[a+'.jsonl' for a in NAMES]+['db/'+p+'.sqlite' for p in parents]+['seals/'+p+'/'+str(o)+'.bin' for p in parents for o in (0,1)]
def exact_names(root,allowed):
    got=set()
    for p in root.rglob('*'):
        need(not p.is_symlink(),'original_symlink')
        if p.is_file():got.add(str(p.relative_to(root)))
    eq(sorted(got),sorted(allowed),'unauthorized_or_missing_original')
def grouped(rows,*fields):
    d=collections.defaultdict(list)
    for r in rows:
        k=tuple(r[f] for f in fields);d[k[0] if len(k)==1 else k].append(r)
    return d
class Meter:
    def __init__(self):self.mx={};self.n=collections.Counter()
    def test(self,k,a,b,atol,rtol=0):
        a=fp(a,'nonfinite_measurement');b=fp(b,'nonfinite_theory');e=abs(a-b);self.mx[k]=max(e,self.mx.get(k,0));self.n[k]+=1
        need(e<=max(atol,rtol*abs(b)),k+'_outside_original_tolerance')
# Prospective C2: compare the running kernel executable and flags with the one permitted interpreter.
TRUSTED_RUNTIME={'implementation':'cpython','version':[3,12,2],'sqlite_runtime':'3.41.2','executable_sha256':'58dd63ddd5d3b1b3976653591e62725d51f54c6e56e9bc90522cd84056a81c24','flags':{'isolated':1,'no_site':1,'dont_write_bytecode':1}}
def trusted_runtime():
    import sys
    proc=Path('/proc/self/exe');exe=Path(sys.executable).resolve(strict=True)
    need(proc.exists() and os.path.samefile(proc,exe),'kernel_executable_is_not_requested_interpreter')
    h=hashlib.sha256()
    with proc.open('rb') as original:
        for block in iter(lambda:original.read(131072),b''):h.update(block)
    got={'implementation':sys.implementation.name,'version':list(sys.version_info[:3]),'sqlite_runtime':sqlite3.sqlite_version,'executable_sha256':h.hexdigest(),'flags':{k:getattr(sys.flags,k) for k in ('isolated','no_site','dont_write_bytecode')}}
    eq(got,TRUSTED_RUNTIME,'unauthorized_interpreter_version_bytes_or_flags')
    return got
