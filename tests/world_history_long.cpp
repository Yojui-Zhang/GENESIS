// Opt-in WF2-L1 instrument: original History<Gravity60> writes, an external process grants.
// No production mutation, SQL writer hook, answer generator, bulk commit, or geometry loader.
#include "history.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

namespace {
using sandbox::History;
using sandbox::Revision;
using sandbox::State;
using sandbox::require;
using Clock = std::chrono::steady_clock;
const QByteArray binding("8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c/1/1000");
const State init{0, 1.15, 0, -1};
constexpr int last_limit=36000;
int integer(const char *s) {
    const QByteArray b(s); bool ok=false;
    const int n=b.toInt(&ok,10);
    require(ok && n>=0 && n<=last_limit && QByteArray::number(n)==b, "invalid tick argument");
    return n;
}
QByteArray key(const char (&prefix)[9], quint64 n) {
    QByteArray ret(prefix,8);
    for(int j=7;j>=0;--j) ret.append(char((n>>(8*j)) & 255));
    return ret;
}
void regular(const QByteArray& path, bool must_exist, bool must_absent) {
    struct stat st{};
    if(::lstat(path.constData(),&st)!=0) {
        require(errno==ENOENT && !must_exist,"database file is absent or inaccessible"); return;
    }
    require(!must_absent && S_ISREG(st.st_mode) && st.st_nlink==1 &&
            st.st_uid==::geteuid(),"existing, linked or nonregular database file");
}
// Pre-create only a new empty file, exclusively; SQLite constructs the actual database.
QString database(const char* arg,const QByteArray& mode) {
    const QString s=QString::fromLocal8Bit(arg);
    QFileInfo info(s);
    const QString name=mode=="controls" ? "controls.db" : mode=="fork" ? "branch.db" : "history.db";
    require(info.isAbsolute() && !s.contains(QChar('\0')) && QDir::cleanPath(s)==s &&
            info.fileName()==name && QFileInfo(info.absolutePath()).canonicalFilePath()==info.absolutePath(),
            "not a canonical private database path");
    const QByteArray p=QFile::encodeName(s), d=QFile::encodeName(info.absolutePath());
    struct stat st{}; struct statfs fs{};
    require(::lstat(d.constData(),&st)==0 && S_ISDIR(st.st_mode) && st.st_uid==::geteuid() &&
            (st.st_mode & 0777)==0700,"database parent must be an owned 0700 directory");
    require(::statfs(d.constData(),&fs)==0,"unverified filesystem");
    // A positive local filesystem allowlist; tmpfs, ramfs, overlay and network are not inferred.
    const auto fs_magic=static_cast<unsigned long>(fs.f_type) & 0xffffffffUL;
    require(fs_magic==0xef53UL || fs_magic==0x58465342UL || fs_magic==0x9123683eUL ||
            fs_magic==0x2fc12fc1UL || fs_magic==0xf2f52010UL,"unverified local filesystem type");
    const bool create=mode=="create";
    regular(p,!create,create);
    if(!create) {
        // An empty/foreign path must not let the constructor initialize a fresh root in error.
        QFile existing(s);
        require(existing.open(QIODevice::ReadOnly) &&
                existing.read(16)==QByteArray("SQLite format 3\0",16),"invalid existing database header");
    }
    for(const char* suffix:{"-journal","-wal","-shm"}) regular(p+suffix,false,create);
    if(create) {
        const int fd=::open(p.constData(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        require(fd>=0,"cannot create new private database"); require(::close(fd)==0,"database close failed");
    }
    return s;
}
void output(const QJsonObject& o) {
    const auto bytes=QJsonDocument(o).toJson(QJsonDocument::Compact);
    std::cout.write(bytes.constData(),bytes.size()); std::cout.put('\n'); std::cout.flush();
    require(bool(std::cout),"protocol output failed");
}
struct Channel {
    int seq=0;
    void offer(const char* event,const Revision& r,QJsonObject extra={}) {
        const QByteArray bytes=r.state.bytes();
        require(bytes.size()==28 && r.digest.size()==64,"invalid native revision format");
        extra.insert("event",event); extra.insert("seq",seq); extra.insert("id",int(r.id));
        extra.insert("tick",r.state.tick); extra.insert("parent",int(r.parent)); extra.insert("branch",int(r.branch));
        extra.insert("digest",QString::fromLatin1(r.digest));
        extra.insert("state_hex",QString::fromLatin1(bytes.toHex())); output(extra);
        char line[160]; std::cin.getline(line,sizeof line);
        require(bool(std::cin) && !std::cin.eof() && std::cin.gcount()>0,"missing or oversized ACK");
        const QByteArray got(line,int(std::cin.gcount()-1));
        const auto want=QByteArray("ACK ")+QByteArray::number(seq)+" "+QByteArray::number(r.id)+" "+r.digest;
        require(got==want,"invalid ACK"); ++seq;
    }
};
template<class F> int timed(F&& f, QJsonObject& fields) {
    const auto s=Clock::now(); const auto id=f();
    const auto dt=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-s).count();
    fields.insert("submit_ns",static_cast<double>(dt)); return int(id);
}
template<class F> void rejects(const char* reason,F&& f) {
    try { f(); } catch(const std::exception& ex) {
        require(std::strcmp(reason,ex.what())==0,"unexpected rejection reason"); return;
    }
    throw std::runtime_error("control unexpectedly accepted");
}
struct Options {QByteArray mode; int before=0, last=0;};
Options options(int argc,char** argv) {
    require(argc>=3,"usage: history-long create|resume DB FROM TO / reopen|controls|fork DB END");
    Options x{argv[1]};
    if(x.mode=="create" || x.mode=="resume") {
        require(argc==5,"need DB FROM TO"); x.before=integer(argv[3]); x.last=integer(argv[4]);
        require(x.before<x.last && (x.mode=="create" ? x.before==0 : x.before>0),"invalid writer interval");
    } else {
        require(argc==4 && (x.mode=="reopen" || x.mode=="controls" || x.mode=="fork"),"unknown mode/arguments");
        x.before=x.last=integer(argv[3]);
        require((x.mode!="controls" || x.last>=2) && (x.mode!="fork" || x.last>=90),"insufficient control prefix");
    }
    return x;
}
int operate(const Options& x,const QString& path,Channel& ch) {
    History h(path,binding,init);
    const int n=x.before;
    require(h.head()==n+1,"wrong starting head");
    const auto ready=h.read(n+1);
    require(ready.state.tick==n && ready.branch==1 && ready.parent==n,"wrong starting revision");
    ch.offer("ready",ready,{{"mode",QString::fromLatin1(x.mode)},{"binding",QString::fromLatin1(binding)},
                           {"qt_version",qVersion()},{"sqlite_version",sqlite3_libversion()}});
    if(x.mode=="create" || x.mode=="resume") {
        for(int t=n+1;t<=x.last;++t) {
            QJsonObject fields;
            const int id=timed([&]{return h.submit(key("WF2L1KEY",quint64(t)),t,t,t);},fields);
            const auto r=h.read(id);
            require(id==t+1 && r.state.tick==t && r.parent==t && r.branch==1,"unexpected appended revision");
            ch.offer("commit",r,fields);
        }
    } else if(x.mode=="reopen") {
        std::set<int> ticks{0,60,90,600,3600,18000,35999,36000,n};
        for(const int t:ticks) if(t<=n) {
            const auto r=h.read(t+1);
            require(r.state.tick==t && r.branch==1 && r.parent==t,"unexpected historical revision");
            ch.offer("snapshot",r);
        }
    } else if(x.mode=="controls") {
        const int id=int(h.submit(key("WF2L1KEY",1),1,1,1));
        require(id==2 && h.head()==n+1,"retry changed head or receipt");
        ch.offer("retry",h.read(n+1),{{"returned_id",id}});
        auto rejected=[&](const char* event,const char* reason,auto&& f) {
            rejects(reason,f); require(h.head()==n+1,"rejection changed head");
            ch.offer(event,h.read(n+1),{{"reason",reason}});
        };
        rejected("duplicate","duplicate conflict",[&]{h.submit(key("WF2L1KEY",1),1,1,2);});
        rejected("stale","stale revision",[&]{h.submit(key("WF2L1CTL",1),n,n,n+1);});
        rejected("injected","injected failure",[&]{h.submit(key("WF2L1CTL",2),n+1,n+1,n+1,{},true);});
        rejected("wrong_binding","world binding mismatch",[&]{History other(path,binding+"/wrong",init);});
        QJsonObject fields;
        const int added=timed([&]{return h.submit(key("WF2L1CTL",2),n+1,n+1,n+1);},fields);
        require(added==n+2 && h.head()==added,"recovery did not append once");
        ch.offer("recovered",h.read(added),fields);
    } else {
        const auto base=h.read(61);
        require(base.state.tick==60 && base.branch==1,"wrong branch origin");
        QJsonObject fields;
        const int fork_id=timed([&]{return h.submit(key("WF2L1FRK",60),n+1,61,60,-.25);},fields);
        const auto rr=h.read(fork_id);
        State expect=base.state; expect.g=-.25;
        require(fork_id==n+2 && rr.parent==61 && rr.branch==fork_id && rr.state.bytes()==expect.bytes(),"wrong fork");
        ch.offer("forked",rr,fields);
        int previous=fork_id;
        for(int t=61;t<=90;++t) {
            QJsonObject tick_fields;
            const int next=timed([&]{return h.submit(key("WF2L1FRK",quint64(t)),previous,previous,t);},tick_fields);
            const auto r=h.read(next);
            require(next==previous+1 && r.parent==previous && r.branch==fork_id && r.state.tick==t,"wrong fork step");
            ch.offer("fork_step",r,tick_fields); previous=next;
        }
        ch.offer("original90",h.read(91)); ch.offer("branch90",h.read(previous));
    }
    return int(h.head());
}
} // namespace
int main(int argc,char** argv) {
    try {
        const auto x=options(argc,argv);
        const auto p=database(argv[2],x.mode);
        Channel channel;
        const int last=operate(x,p,channel); // original SQLite handle destroyed before announcing done
        output({{"event","done"},{"seq",channel.seq},{"id",last}});
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"history-long: "<<e.what()<<'\n'; return 2;
    }
}
