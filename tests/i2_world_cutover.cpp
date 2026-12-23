// Trusted test harness: uses the unmodified History constructor, normal submit, read and observe.
#include "world_coast_cutover.hpp"
#include <iostream>
#include <sqlite3ext.h>
#undef sqlite3_exec
#undef sqlite3_open_v2
#undef sqlite3_auto_extension
#undef sqlite3_trace_v2
#undef sqlite3_reset_auto_extension
#include <unistd.h>
#include <sys/stat.h>
namespace {
using namespace world_epoch;using J=QJsonObject;
inline B b(const J&j,const char*k){return j[k].toString().toLatin1();}
inline QString st(const B&u){return QString::fromLatin1(u);}
struct Trace{bool armed=false;int statements=0,trigger=0;};
Trace* attaching=nullptr;
int trace(unsigned kind,void*user,void*,void*detail){if(kind!=SQLITE_TRACE_STMT||!detail)return 0;auto&t=*static_cast<Trace*>(user);
    if(!t.armed)return 0;
    B text(static_cast<const char*>(detail));if(text.startsWith("INSERT INTO history VALUES"))++t.statements;
    if(text.startsWith("-- TRIGGER o2_fence_add"))++t.trigger;
    return 0;}
int registerReadTrace(sqlite3*d,char**,const sqlite3_api_routines*){if(attaching)sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace,attaching);return SQLITE_OK;}
struct Original{
    Trace monitor;std::unique_ptr<History> h;
    Original(const QString&p,const B&binding,State i){attaching=&monitor;try{h=std::make_unique<History>(p,binding,i);}catch(...){attaching=nullptr;throw;}attaching=nullptr;}
    J forbid(const B&key){monitor.armed=true;bool failed=false;B msg;auto a=monitor.statements,b=monitor.trigger;
        try{h->submit(key,6,6,66);}catch(const std::runtime_error&e){msg=e.what();failed=true;}monitor.armed=false;
        require(failed&&msg=="database step failed"&&monitor.statements==a+1&&monitor.trigger==b+1&&h->head()==6,"legacy did not reach fenced SQL INSERT");
        return {{"ordinary_insert",1},{"observed_o2_fence_trigger",1},{"legacy_api_error",st(msg)}};}
};
template<typename F> void reject(F&&fn,const char*why){bool ok=false;try{fn();}catch(const std::runtime_error&e){ok=(B(e.what())==why);}require(ok,"wrong rejection reason");}
J rev(const Revision&r){return {{"id",int(r.id)},{"parent",int(r.parent)},{"branch",int(r.branch)},{"state",st(r.state.bytes().toHex())},{"digest",st(r.digest)}};}
J replayOld(const History&h){QJsonArray rows,views;require(h.head()>=6,"missing legacy prefix");
    for(int i=1;i<=6;++i)rows.append(rev(h.read(i)));
    for(int b:{4,6})for(int t:{0,30,42,48,54,60})views.append(st(h.observe(b,t).bytes().toHex()));
    return {{"root_and_both_old_branches",rows},{"old_solver_12_views",views}};}
J witness(const Authority::Witness&w){return {{"tentative_schema_objects",w.tentative},{"concurrent_schema_objects",w.concurrent_schemas},
    {"concurrent_legacy_rows",w.concurrent_legacy},{"concurrent_prefix_exact",w.concurrent_anchor}};}
J run(const QString&path,const J&q,const std::string&arm){
    require(QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink()&&QFileInfo(path).size()>0,"existing named copy only");
    State init{0,q["z"].toDouble(),q["v"].toDouble(),q["g"].toDouble()};B binding=b(q,"binding");
    Manifest m{b(q,"instance"),b(q,"file_sha"),b(q,"root"),b(q,"tip"),b(q,"prefix"),b(q,"asset"),b(q,"solver")};
    if(arm!="resume")require(fileHash(path)==m.file_sha,"wrong closed snapshot");
    Original old(path,binding,init);auto&h=*old.h;Authority v2(path,h,m);J out;QJsonArray blocked;auto initial=replayOld(h);
    Authority::Witness w;const B beforeKey="preopened-v1-request"; // ordinary request could have been prepared before the cutover.
    auto last2=[&]{return QJsonArray{rev(v2.read(7)),rev(v2.read(8))};};
    if(arm=="v1_reference"){require(h.submit("v1-native-66",6,6,66)==7&&h.submit("v1-native-72",7,7,72)==8,"true v1 reference");
        out["physical"]=QJsonArray{rev(h.read(7)),rev(h.read(8))};}
    else if(arm=="fault"){reject([&]{v2.migrate(true,w);},"injected uncommitted cutover");
        Connection ro(path,true);require(fileHash(path)==m.file_sha&&scalar(ro.db(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o2_%'")==0&&prefix(ro.db())==m.prefix,"rollback failed to restore old world");
        require(h.submit("post-rollback",6,6,66)==7,"legitimate legacy court");out["physical"]=QJsonArray{rev(h.read(7))};out["witness"]=witness(w);}
    else if(arm=="v1_first"){require(h.submit("prior-v1",6,6,66)==7,"legacy first win");auto id=h.read(7);const B oldbytes=fileHash(path);
        reject([&]{v2.migrate(false,w);},"stale legacy generation");Connection ro(path,true);
        require(fileHash(path)==oldbytes&&scalar(ro.db(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o2_%'")==0&&h.read(7).digest==id.digest,"winning old append lost");out["physical"]=QJsonArray{rev(id)};}
    else if(arm=="empty_sealed"||arm=="active"){
        v2.migrate(false,w);out["witness"]=witness(w);require(v2.head()==6,"wrong initial joined head");
        const B sealed=fileHash(path);blocked.append(old.forbid(beforeKey));Original fresh(path,binding,init);blocked.append(fresh.forbid("newly-open-v1-request"));
        require(replayOld(*fresh.h)==initial&&fileHash(path)==sealed,"old clients changed sealed database or old history");
        // The old API may replay an identical preexisting request without making any fresh revision.
        require(h.submit("right-clock",5,5,60)==6&&fileHash(path)==sealed,"existing v1 read-only replay");
        if(arm=="empty_sealed"){reject([&]{v2.downgrade();},"in-place downgrade permanently refused");blocked.append(old.forbid(beforeKey));
            require(v2.head()==6&&fileHash(path)==sealed,"empty-tail ABA");out["no_legacy_ABA"]=true;}
        else {require(v2.coast("v2-coast-66",6,66)==7,"current writer made no prediction-independent physical step");
            auto committed=fileHash(path);require(v2.coast("v2-coast-66",6,66)==7,"current same-request replay");
            reject([&]{v2.coast("v2-coast-66",6,67);},"current duplicate conflict");
            reject([&]{v2.coast("new-key-stale",6,72);},"stale current head");
            reject([&]{v2.coast("right-clock",7,72);},"legacy key already owned");
            reject([&]{v2.downgrade();},"in-place downgrade permanently refused");blocked.append(old.forbid("after-v2-step-v1-request"));
            require(v2.head()==7&&fileHash(path)==committed,"old writer or rejected current request changed history");out["physical"]=QJsonArray{rev(v2.read(7))};
            out["current_duplicate_replayed"]=true;out["current_negative_controls"]=4;}}
    else if(arm=="resume"){require(h.head()==6&&v2.head()==7,"old head mistaken for current after real reopen");
        const B before=fileHash(path);blocked.append(old.forbid("restarted-v1-request"));
        require(v2.coast("v2-coast-66",6,66)==7&&fileHash(path)==before,"wrong replay after reopen");
        require(v2.coast("v2-coast-72",7,72)==8&&v2.head()==8,"failed new authority continuation");
        out["physical"]=last2();out["old_archive_head"]=int(h.head());out["current_head"]=int(v2.head());}
    else throw std::runtime_error("unknown experiment arm");
    auto after=replayOld(h);require(after==initial,"old solver replay changed");out["old_native_replay"]=after;out["legacy_fences"]=blocked;
    out["writer_pid"]=int(getpid());return out;}
}
int main(int n,char**a){umask(0077);try{require(n==3,"ARM DB");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(registerReadTrace))==SQLITE_OK,"passive SQL observability");
    std::string data((std::istreambuf_iterator<char>(std::cin)),{});require(data.size()<8192,"fixture request size");auto q=QJsonDocument::fromJson(B::fromStdString(data)).object();
    auto out=run(QString::fromLocal8Bit(a[2]),q,a[1]);std::cout<<QJsonDocument(out).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O02: "<<e.what()<<"\n";return 2;}}
