"""Build B41c's two isolated native checkers from the pinned originals; no input geometry.
Usage: python -B -m scripts.build_b41_static_distance NEWDIR. nodes/axes research is not linked.
distance-check takes the original CLI and GENESIS_B41_STATIC_TRACE=/fresh/absolute/file.
An existing isolated jsoncpp 1.7.4 can be selected via GENESIS_B41C_JSONCPP_PREFIX.
"""
import argparse
import difflib
import hashlib
import json
import os
import platform
import resource
import shlex
import shutil
import subprocess
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];N=ROOT/'native/runtime';PROTO=ROOT/'docs/G2_B41C_PROTOCOL.md'
HELPER=N/'sheet_static_distance.hpp';SHEET=N/'sheet_contact.cpp';TREE=N/'contact_tree.hpp'
PINS={PROTO:'a59b37ef3d114ce4fd13b01cfc567bde59e9df0418ed9031c21cd914f056a8d9',
      SHEET:'5a07f3525ea9dc84df8f18846bcdf361044132d5dc386767ace39d74dba76569',
      TREE:'9d362f76c851f8ed7792bd593ad59e04566aa123a4be0d4833f3887c01892e5e'}
FLAGS=['-std=c++17','-O2','-fno-fast-math','-ffp-contract=off','-frounding-math','-Wall','-Wextra']
SCHEMA='b41c.private-matched-build.v1'
DECL='    double speed=0;\n'
GLOBAL='    check(start.points.size()==end.points.size() && start.faces==end.faces,"changed sheet topology");\n'
VIEW='        auto& layer=layers[k++];\n'
BLOCK='            uncertain=true;\n'
EDITS=[(DECL,DECL+'    ::b41c::Source original;\n'),
       (GLOBAL,GLOBAL+'    const bool b41c_stationary=::b41c::same(start.points,end.points);\n'),
       (VIEW,VIEW+'        layer.original={b41c_stationary,start.points.data()+v,bounds.lo,bounds.hi,opt.clearance,span*eps};\n'),
       (BLOCK,'            if(half==0 && a.original.stationary && b.original.stationary){\n'
        '                const auto z=::b41c::examine(a,b,i,j,t,gap,tolerance,unit,work.tests,work.probes,pair,x,y);\n'
        '                if(z==::b41c::Outcome::clear)return false;\n'
        '                if(z==::b41c::Outcome::close){found=true;return true;}\n'
        '            }\n'+BLOCK)]
def require(v,why):
    if not v:raise ValueError(why)
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(262144),b''):h.update(b)
    return h.hexdigest()
def encode(o):return (json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n').encode()
def fresh(path,b):
    with path.open('xb') as f:f.write(b)
def inside(path,base):
    try:path.relative_to(base);return True
    except ValueError:return False
def overlay(s):
    t=s
    for old,new in EDITS:
        require(t.count(old)==1 and new not in t,'missing or ambiguous source anchor')
        t=t.replace(old,new,1)
    undo=t
    for old,new in reversed(EDITS):
        require(undo.count(new)==1,'non-reversible edits');undo=undo.replace(new,old,1)
    require(undo==s,'changed original outside the registered patches')
    return t
def build(path):
    t=time.monotonic();out=Path(path).absolute()
    for p,h in PINS.items():require(p.is_file() and not p.is_symlink() and digest(p)==h,'frozen source mismatch '+p.name)
    require(HELPER.is_file() and not HELPER.is_symlink(),'missing B41c opt-in header')
    require(out.parent.is_dir() and not out.exists() and not out.is_symlink(),'fresh build directory needed')
    gcc=shutil.which('g++');pkg=shutil.which('pkg-config');require(gcc and pkg,'existing g++/pkg-config needed')
    out.mkdir(mode=0o700);(out/'compiler-tmp').mkdir(mode=0o700)
    raw=SHEET.read_text();new=overlay(raw);copy=out/'sheet_contact.b41c.cpp';fresh(copy,new.encode())
    fresh(out/'overlay.diff',''.join(difflib.unified_diff(raw.splitlines(True),new.splitlines(True),fromfile='original/sheet_contact.cpp',tofile='private/sheet_contact.cpp',n=3)).encode())
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','TZ','LC_CTYPE')}
    env.update(TMPDIR=str(out/'compiler-tmp'),LC_ALL='C',OMP_NUM_THREADS='1')
    prefix_env=os.environ.get('GENESIS_B41C_JSONCPP_PREFIX');prefix=None
    if prefix_env:
        prefix=Path(prefix_env).resolve();require(Path(prefix_env).is_absolute() and prefix.is_dir(),'needs existing absolute private jsoncpp prefix')
        pcs=list(prefix.glob('lib*/pkgconfig/jsoncpp.pc'))+list(prefix.glob('lib/*/pkgconfig/jsoncpp.pc'))+list(prefix.glob('share/pkgconfig/jsoncpp.pc'))
        require(len(pcs)==1 and inside(pcs[0].resolve(),prefix),'ambiguous private jsoncpp')
        env['PKG_CONFIG_LIBDIR']=str(pcs[0].parent);env['PKG_CONFIG_PATH']=''
    def query(cmd):return subprocess.check_output(list(map(str,cmd)),cwd=out,env=env,text=True,timeout=15).strip()
    version=query([pkg,'--modversion','jsoncpp']);cf=shlex.split(query([pkg,'--cflags','jsoncpp']));libs=shlex.split(query([pkg,'--libs','jsoncpp']))
    if prefix:
        libdir=Path(query([pkg,'--variable=libdir','jsoncpp'])).resolve()
        require(version=='1.7.4' and Path(query([pkg,'--variable=prefix','jsoncpp'])).resolve()==prefix and inside(libdir,prefix),'invalid private jsoncpp version/prefix')
        require((prefix/'include/jsoncpp/json/json.h').is_file(),'missing private jsoncpp header')
        cf=['-I'+str(prefix/'include')]+cf;libs=['-L'+str(libdir),'-Wl,-rpath,'+str(libdir)]+libs
    proj={};sysdeps={};cmds=[]
    def portable(q):return str(q).replace(str(out),'$OUT').replace(str(ROOT),'$ROOT')
    def mark(p):
        p=Path(p);p=p.resolve() if p.is_absolute() else (out/p).resolve()
        if inside(p,out):proj['$OUT/'+str(p.relative_to(out))]=digest(p)
        elif inside(p,ROOT):proj[str(p.relative_to(ROOT))]=digest(p)
        else:sysdeps[str(p)]=digest(p)
    def call(args,tag):
        cmds.append({'stage':tag,'argv':[portable(a) for a in args]})
        with (out/(tag+'.log')).open('xb') as f:subprocess.run(list(map(str,args)),cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=150,check=True)
    def cc(src,tag,cand=False):
        ob=out/(tag+'.o');deps=out/(tag+'.d');args=[gcc,*FLAGS,'-I',N,*cf,'-MD','-MF',deps]
        if cand:args.extend(['-include',HELPER])
        call([*args,'-c',src,'-o',ob],tag)
        files={Path(x).resolve() if Path(x).is_absolute() else (out/x).resolve() for x in shlex.split(deps.read_text().replace('\\\n',' ').partition(':')[2])}
        require(files and (HELPER.resolve() in files)==cand and not any(x.name in ('sheet_swept_nodes.hpp','sheet_interval_axes.hpp') for x in files),'mixed native studies')
        if tag!='check':require({q for q in files if q.name==TREE.name}=={TREE.resolve()},'incorrect or missing original BVH source')
        if cand:require(any(q.as_posix().endswith('/boost/multiprecision/cpp_int.hpp') for q in files) and any(q.as_posix().endswith('/boost/rational.hpp') for q in files),'existing header-only exact arithmetic unavailable')
        if prefix:require((prefix/'include/jsoncpp/json/json.h').resolve() in files and all(inside(q,prefix) for q in files if 'jsoncpp' in q.parts and q.suffix=='.h'),'unverified private include origin')
        for q in files:mark(q)
        return ob
    common=[cc(N/'check.cpp','check'),cc(N/'contact.cpp','contact')];old=cc(SHEET,'old-sheet');candidate=cc(copy,'distance-sheet',True);linked={}
    for tag,ob in [('old-check',old),('distance-check',candidate)]:
        call([gcc,*FLAGS,*common,ob,*libs,'-o',out/tag],'link-'+tag)
        ld=shutil.which('ldd')
        if ld:
            matches=[Path(s.split('=>')[1].split()[0]).resolve() for s in query([ld,out/tag]).splitlines() if 'libjsoncpp' in s and '=>' in s]
            if len(matches)==1:
                q=matches[0];require(q.is_file() and (not prefix or inside(q,prefix)),'unverified dynamic dependency');mark(q);linked[tag]=digest(q)
            elif prefix:
                q=libdir/'libjsoncpp.a';require(q.is_file() and not (libdir/'libjsoncpp.so').exists(),'unverified static dependency');mark(q);linked[tag]=digest(q)
        elif prefix:raise ValueError('cannot identify private linked jsoncpp')
    if linked:require(linked.get('old-check')==linked.get('distance-check'),'different jsoncpp')
    for p,h in PINS.items():require(digest(p)==h,'original changed during private build')
    for p in [*PINS,HELPER,Path(__file__),Path(gcc).resolve(),Path(pkg).resolve()]:mark(p)
    cc1=Path(query([gcc,'-print-prog-name=cc1plus']))
    if cc1.is_file():mark(cc1)
    if prefix:mark(pcs[0])
    data=dict(schema=SCHEMA,protocol_sha256=PINS[PROTO],original_source_sha256=PINS[SHEET],tree_sha256=PINS[TREE],
              overlay_source_sha256=digest(copy),overlay_diff_sha256=digest(out/'overlay.diff'),registered_edit_count=len(EDITS),
              binaries={k:digest(out/k) for k in ('old-check','distance-check')},common_compile_flags=FLAGS,project_sources=proj,system_dependencies=sysdeps,
              sources_sha256=hashlib.sha256(encode(proj)).hexdigest(),system_closure_sha256=hashlib.sha256(encode(sysdeps)).hexdigest(),
              commands=cmds,compiler=query([gcc,'--version']).splitlines()[0],target=query([gcc,'-dumpmachine']),jsoncpp_version=version,
              private_jsoncpp=bool(prefix),linked_jsoncpp_sha256=linked,kernel=platform.release(),machine=platform.machine(),python=platform.python_version(),
              candidate_trace_env='GENESIS_B41_STATIC_TRACE',stable_cli='ASSET_DIR --sheet-from START.obj --sheet-self --clearance 1e-5 --max-tests 5000000',
              wall_s=time.monotonic()-t,max_single_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    fresh(out/'build.json',encode(data));return data
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=SCHEMA);p.add_argument('newdir',type=Path);a=p.parse_args()
    os.umask(0o077);j=build(a.newdir);print(json.dumps(dict(schema=SCHEMA,binaries=j['binaries'],build_sha256=digest(a.newdir/'build.json')),sort_keys=True))
if __name__=='__main__':main()
