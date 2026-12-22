"""Build B41b's new private matched checkers. Does not read assets or run a study.

python -B -m scripts.build_b41_swept_nodes NEWDIR
Run old-check / nodes-check with the original CLI. For nodes-check provide an absolute
fresh GENESIS_B41_NODE_TRACE file. Optional GENESIS_B41B_JSONCPP_PREFIX selects an
already available, isolated jsoncpp 1.7.4; this tool does not download or install it.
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

ROOT=Path(__file__).resolve().parents[1]
N=ROOT/'native/runtime'
PROTO=ROOT/'docs/G2_B41B_PROTOCOL.md'
HEADER=N/'sheet_swept_nodes.hpp'
TREE='contact_tree.hpp'
SHEET='sheet_contact.cpp'
BASE={TREE:'9d362f76c851f8ed7792bd593ad59e04566aa123a4be0d4833f3887c01892e5e',
      SHEET:'5a07f3525ea9dc84df8f18846bcdf361044132d5dc386767ace39d74dba76569'}
PINS={N/k:v for k,v in BASE.items()}
PINS[PROTO]='0de99ac8cd83acd22312cfe4dcea138a85deec6472dadeb8b1cecbbdbcea5be5'
FLAGS=['-std=c++17','-O2','-fno-fast-math','-ffp-contract=off','-frounding-math','-Wall','-Wextra']
SCHEMA='b41b.private-matched-build.v1'
T_INCLUDE='#include "contact.hpp"\n'
T_OLD='        if(a.box.apart(b.box,margin))return false;\n'
S_DECL='    double speed=0;\n'
S_BIND='        auto& layer=layers[k++];\n'
S_VISIT='        a.tree.pairs(b.tree,bound,possible,work);\n'
EDITS={
 TREE:[(T_INCLUDE,T_INCLUDE+'#include "sheet_swept_nodes.hpp"\n'),
       (T_OLD,'        if constexpr(::b41b::guarded<Visit>::value)visit.old_check();\n'+T_OLD+
        '        if constexpr(::b41b::guarded<Visit>::value){\n'
        '            visit.old_survive();\n'
        '            if((a.left>=0||b.left>=0) && visit.guard(i,j,nodes,indices,other.nodes,other.indices))return false;\n'
        '        }\n')],
 SHEET:[(S_DECL,S_DECL+'    ::b41b::SourceView physical;\n'),
        (S_BIND,S_BIND+'        layer.physical=::b41b::source(k-1,rec["id"].asString(),f,n,start.points.data()+v,end.points.data()+v,bounds.lo,bounds.hi,opt.clearance);\n'),
        (S_VISIT,'        if(half>0){\n'
         '            auto guarded=::b41b::visitor(possible,a,b,t,half,gap,tolerance,bound,work.probes);\n'
         '            a.tree.pairs(b.tree,bound,guarded,work);\n'
         '        }else{\n'+S_VISIT+'        }\n')]}
def require(value,message):
    if not value:raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(262144),b''):h.update(block)
    return h.hexdigest()
def canonical(q):
    return (json.dumps(q,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode()
def fresh(p,data):
    with p.open('xb') as f:f.write(data)
def inside(p,base):
    try:p.relative_to(base);return True
    except ValueError:return False
def overlay(name,source):
    text=source
    for old,new in EDITS[name]:
        require(text.count(old)==1 and new not in text,'missing or ambiguous original anchor '+name)
        text=text.replace(old,new,1)
    undo=text
    for old,new in reversed(EDITS[name]):
        require(undo.count(new)==1,'overlay not reversible '+name)
        undo=undo.replace(new,old,1)
    require(undo==source,'outside the registered edit '+name)
    return text
def build(output):
    start=time.monotonic();out=Path(output).absolute()
    require(out.parent.is_dir() and not out.exists() and not out.is_symlink(),'requires a fresh build directory')
    for p,want in PINS.items():require(p.is_file() and not p.is_symlink() and digest(p)==want,'frozen source mismatch '+p.name)
    require(HEADER.is_file() and not HEADER.is_symlink(),'missing B41b helper')
    gcc=shutil.which('g++');pkg=shutil.which('pkg-config')
    require(gcc and pkg,'needs an existing C++17 compiler and pkg-config')
    out.mkdir(mode=0o700);(out/'compiler-tmp').mkdir(mode=0o700);private=out/'candidate';private.mkdir(mode=0o700)
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','TZ','LC_CTYPE')}
    env.update(TMPDIR=str(out/'compiler-tmp'),LC_ALL='C',OMP_NUM_THREADS='1')
    explicit=os.environ.get('GENESIS_B41B_JSONCPP_PREFIX');prefix=None
    if explicit:
        prefix=Path(explicit).resolve()
        require(Path(explicit).is_absolute() and prefix.is_dir(),'requires an absolute existing private jsoncpp prefix')
        candidates=[*prefix.glob('lib/pkgconfig/jsoncpp.pc'),*prefix.glob('lib/*/pkgconfig/jsoncpp.pc'),
                    *prefix.glob('lib64/pkgconfig/jsoncpp.pc'),*prefix.glob('share/pkgconfig/jsoncpp.pc')]
        require(len(candidates)==1 and inside(candidates[0].resolve(),prefix),'ambiguous or external jsoncpp.pc')
        env['PKG_CONFIG_LIBDIR']=str(candidates[0].parent);env['PKG_CONFIG_PATH']=''
    def query(args):
        return subprocess.check_output([str(z) for z in args],cwd=out,env=env,text=True,timeout=15).strip()
    version=query([pkg,'--modversion','jsoncpp'])
    cflags=shlex.split(query([pkg,'--cflags','jsoncpp']));libs=shlex.split(query([pkg,'--libs','jsoncpp']))
    libdir=Path(query([pkg,'--variable=libdir','jsoncpp'])).resolve()
    if prefix:
        require(version=='1.7.4' and Path(query([pkg,'--variable=prefix','jsoncpp'])).resolve()==prefix and inside(libdir,prefix),
                'private jsoncpp version/path does not match protocol')
        require((prefix/'include/jsoncpp/json/json.h').is_file() and inside((prefix/'include/jsoncpp/json/json.h').resolve(),prefix),'missing private include/jsoncpp/json/json.h')
        cflags=['-I',str(prefix/'include')]+cflags
        libs=['-L'+str(libdir),'-Wl,-rpath,'+str(libdir)]+libs
    systems={};project={};commands=[];dep_selection={};source_overlay={};diffs=[]
    def portable(s):return str(s).replace(str(out),'$OUT').replace(str(ROOT),'$ROOT')
    def touch(p):
        p=Path(p)
        if not p.is_absolute():p=out/p
        p=p.resolve()
        if inside(p,out):project['$OUT/'+str(p.relative_to(out))]=digest(p)
        elif inside(p,ROOT):project[str(p.relative_to(ROOT))]=digest(p)
        else:systems[str(p)]=digest(p)
    def call(args,tag):
        commands.append({'stage':tag,'argv':[portable(a) for a in args]})
        with (out/(tag+'.log')).open('xb') as log:subprocess.run(list(map(str,args)),cwd=out,env=env,
            stdout=log,stderr=subprocess.STDOUT,timeout=150,check=True)
    for filename in (TREE,SHEET):
        orig=(N/filename).read_text();new=overlay(filename,orig);target=private/filename;fresh(target,new.encode())
        source_overlay[filename]=digest(target)
        diffs.extend(difflib.unified_diff(orig.splitlines(True),new.splitlines(True),fromfile='original/'+filename,tofile='private/'+filename,n=3))
    for filename in ('check.cpp','contact.cpp'):fresh(private/filename,(N/filename).read_bytes())
    fresh(out/'overlay.diff',''.join(diffs).encode())
    def cc(source,tag,side):
        obj=out/(tag+'.o');dep=out/(tag+'.d')
        args=[gcc,*FLAGS,'-I',str(N),*cflags,'-MD','-MF',str(dep),'-c',str(source),'-o',str(obj)]
        call(args,tag)
        files={Path(q).resolve() if Path(q).is_absolute() else (out/q).resolve() for q in shlex.split(dep.read_text().replace('\\\n',' ').partition(':')[2])}
        require(files,'empty dependency closure')
        sel={q for q in files if q.name==TREE}
        need=source.name in (SHEET,'contact.cpp')
        require(sel==({((private if side=='B' else N)/TREE).resolve()} if need else set()),'mixed/missing Tree definition '+tag)
        require((HEADER.resolve() in files)==(need and side=='B'),'mixed research source '+tag)
        require(not any(q.name=='sheet_interval_axes.hpp' for q in files),'B41a linked into B41b')
        if prefix:
            require(all(inside(q,prefix) for q in files if 'jsoncpp' in q.parts and q.suffix=='.h'),'external jsoncpp header')
            require((prefix/'include/jsoncpp/json/json.h').resolve() in files,'did not select private jsoncpp')
        dep_selection[tag]=[portable(q) for q in sorted(sel)]
        for q in files:touch(q)
        return obj
    link_libs={}
    for side,tag,src in (('A','old-check',N),('B','nodes-check',private)):
        objects=[cc(src/z,side+'-'+z.split('.')[0],side) for z in ('check.cpp','contact.cpp',SHEET)]
        call([gcc,*FLAGS,*objects,*libs,'-o',out/tag],'link-'+tag)
        ldd=shutil.which('ldd')
        if ldd:
            lines=query([ldd,out/tag]).splitlines()
            resolved=[Path(y.split('=>',1)[1].split()[0]).resolve() for y in lines if 'libjsoncpp' in y and '=>' in y]
            if len(resolved)==1:
                require(resolved[0].is_file() and (not prefix or inside(resolved[0],prefix)),'external/unresolved jsoncpp linked')
                touch(resolved[0]);link_libs[tag]=digest(resolved[0])
            elif prefix:
                # An official private static archive is also allowed, but do not infer it from an absent ldd entry.
                require((libdir/'libjsoncpp.a').is_file() and not (libdir/'libjsoncpp.so').exists(),'cannot identify private static jsoncpp')
                touch(libdir/'libjsoncpp.a');link_libs[tag]=digest(libdir/'libjsoncpp.a')
        elif prefix:raise ValueError('cannot verify private linked jsoncpp without ldd')
    require(not link_libs or link_libs.get('old-check')==link_libs.get('nodes-check'),'different linked jsoncpps')
    for p,want in PINS.items():require(digest(p)==want,'frozen original changed while building')
    for p in [PROTO,HEADER,Path(__file__),Path(gcc).resolve(),Path(pkg).resolve(),N/TREE,N/SHEET]:touch(p)
    if prefix:touch(candidates[0])
    cc1=Path(query([gcc,'-print-prog-name=cc1plus']))
    if cc1.is_file():touch(cc1)
    data={'schema':SCHEMA,'protocol_sha256':PINS[PROTO],'original_sha256':BASE,'overlay_sha256':source_overlay,
          'overlay_diff_sha256':digest(out/'overlay.diff'),'edit_counts':{k:len(v) for k,v in EDITS.items()},
          'common_compile_flags':FLAGS,'project_sources':project,'system_dependencies':systems,'commands':commands,
          'system_closure_sha256':hashlib.sha256(canonical(systems)).hexdigest(),'sources_sha256':hashlib.sha256(canonical(project)).hexdigest(),
          'tree_definition_by_translation_unit':dep_selection,'binaries':{k:digest(out/k) for k in ('old-check','nodes-check')},
          'compiler':query([gcc,'--version']).splitlines()[0],'target':query([gcc,'-dumpmachine']),'jsoncpp_version':version,
          'linked_jsoncpp_sha256':link_libs,'private_jsoncpp':bool(prefix),'kernel':platform.release(),'machine':platform.machine(),
          'python':platform.python_version(),'candidate_trace_env':'GENESIS_B41_NODE_TRACE','stable_cli':'ASSET_DIR --sheet-from START.obj --sheet-self --clearance 1e-5 --max-tests 5000000',
          'wall_s':time.monotonic()-start,'max_single_child_rss_kib':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}
    fresh(out/'build.json',canonical(data));return data
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',action='version',version=SCHEMA);parser.add_argument('newdir',type=Path);args=parser.parse_args()
    os.umask(0o077);x=build(args.newdir)
    print(json.dumps(dict(schema=SCHEMA,binaries=x['binaries'],build_sha256=digest(args.newdir/'build.json')),sort_keys=True))
if __name__=='__main__':main()
