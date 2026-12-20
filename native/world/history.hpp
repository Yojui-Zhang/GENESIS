#pragma once
#include <sqlite3.h>
#include <optional>
#include <mutex>
#include <QtCore>
#include <cmath>
#include <stdexcept>

namespace sandbox {
inline void require(bool ok,const char* msg){
    if(!ok) throw std::runtime_error(msg);
}
inline QByteArray hash(const QByteArray& b){
    return QCryptographicHash::hash(b,QCryptographicHash::Sha256).toHex();
}
// Constant vertical acceleration, no drag or contact. Absolute segment time
// keeps playback independent of display sampling and request batching.
struct State {
    int tick=0;
    double z=2,v=0,g=-9.81;
    State at(int next) const {
        require(next>=tick && next<=10000000,"tick outside segment budget");
        const double dt=(next-tick)/60.;
        return {next,z+dt*(v+.5*g*dt),v+g*dt,g};
    }
    QByteArray bytes() const {
        QByteArray out;
        QDataStream stream(&out,QIODevice::WriteOnly);
        stream<<qint32(tick)<<z<<v<<g;
        return out;
    }
};
struct Gravity60 {
    using Snapshot=State;
    static void checkInitial(const State&){}
    static QByteArray prefix(){return "wf1-gravity60-v1/";}
    static State decode(QDataStream& stream){
        State s;
        stream>>s.tick>>s.z>>s.v>>s.g;
        return s;
    }
    static void changeGravity(State& s,double g){s.g=g;}
};
template<class S>
struct RevisionOf {
    qint64 id=0,parent=0,branch=0;
    S state;
    QByteArray digest;
};
class Query {
    sqlite3_stmt* stmt=nullptr;
public:
    Query(sqlite3* db,const char* sql){
        require(sqlite3_prepare_v2(db,sql,-1,&stmt,nullptr)==SQLITE_OK,"prepare failed");
    }
    Query(const Query&)=delete;
    ~Query(){sqlite3_finalize(stmt);}
    void bind(int i,qint64 n){require(sqlite3_bind_int64(stmt,i,n)==SQLITE_OK,"bad integer");}
    void bind(int i,const QByteArray& s){
        require(sqlite3_bind_blob(stmt,i,s.data(),s.size(),SQLITE_TRANSIENT)==SQLITE_OK,"bad payload");
    }
    bool row(){
        auto result=sqlite3_step(stmt);
        require(result==SQLITE_ROW||result==SQLITE_DONE,"database step failed");
        return result==SQLITE_ROW;
    }
    qint64 number(int i){return sqlite3_column_int64(stmt,i);}
    QByteArray blob(int i){
        return QByteArray(static_cast<const char*>(sqlite3_column_blob(stmt,i)),sqlite3_column_bytes(stmt,i));
    }
};

// A single append log. Revision ID is the monotonic generation, even on fork.
// SQL parameters never come from an observer. Branches share immutable prefixes.
template<class Policy>
class RevisionLog {
    using State=typename Policy::Snapshot;
    using Revision=RevisionOf<State>;
    mutable std::recursive_mutex mutex;
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> db{nullptr,sqlite3_close};
    QByteArray asset;
    void exec(const char* sql){
        require(sqlite3_exec(db.get(),sql,nullptr,nullptr,nullptr)==SQLITE_OK,"world transaction failed");
    }
    void insert(qint64 id,qint64 parent,qint64 branch,const State& s,const QByteArray& key,
                const QByteArray& payload,const QByteArray& previous){
        auto stamp=hash(previous+asset+QByteArray::number(id)+"/"+QByteArray::number(parent)+"/"+
                        QByteArray::number(branch)+s.bytes()+hash(key)+hash(payload));
        Query q(db.get(),"INSERT INTO history VALUES(?,?,?,?,?,?,?)");
        q.bind(1,id);q.bind(2,parent);q.bind(3,branch);q.bind(4,s.bytes());
        q.bind(5,key);q.bind(6,payload);q.bind(7,stamp);q.row();
    }
public:
    RevisionLog(const QString& path,QByteArray binding,State initial={}):asset(hash(Policy::prefix()+binding+initial.bytes())){
        Policy::checkInitial(initial);
        sqlite3* ptr=nullptr;
        auto rc=sqlite3_open(path.toUtf8(),&ptr);
        db.reset(ptr);
        require(rc==SQLITE_OK,"open failed");
        sqlite3_busy_timeout(ptr,5000);
        exec("PRAGMA synchronous=FULL; BEGIN IMMEDIATE;"
             "CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,parent INTEGER,branch INTEGER,"
             "state BLOB,request BLOB UNIQUE,payload BLOB,digest BLOB)");
        if(!head())insert(1,0,1,initial,"root",asset,"");
        Query q(ptr,"SELECT payload FROM history WHERE id=1");
        require(q.row()&&q.blob(0)==asset,"world binding mismatch");
        exec("COMMIT");
        for(qint64 i=head();i>0;--i) read(i);
    }
    qint64 head() const {
        std::lock_guard<std::recursive_mutex> guard(mutex);
        Query q(db.get(),"SELECT max(id) FROM history");q.row();return q.number(0);
    }
    Revision read(qint64 id) const {
        std::lock_guard<std::recursive_mutex> guard(mutex);
        Query q(db.get(),"SELECT a.parent,a.branch,a.state,a.request,a.payload,a.digest,b.digest FROM history a "
                         "LEFT JOIN history b ON b.id=a.parent WHERE a.id=?");
        q.bind(1,id);require(q.row(),"unknown revision");
        Revision r{id,q.number(0),q.number(1),{},q.blob(5)};
        QDataStream stream(q.blob(2));
        r.state=Policy::decode(stream);
        require(stream.status()==QDataStream::Ok && r.parent<id && (id==1||q.blob(6).size()==64)
            && r.digest==hash(q.blob(6)+asset+QByteArray::number(id)+"/"+QByteArray::number(r.parent)+"/"+
                    QByteArray::number(r.branch)+r.state.bytes()+hash(q.blob(3))+hash(q.blob(4))),"invalid revision");
        return r;
    }
    State observe(qint64 id,int tick) const {
        auto r=read(id);
        require(tick<=r.state.tick,"future observation");
        while(r.state.tick>tick)r=read(r.parent);
        return r.state.at(tick);
    }
    qint64 submit(QByteArray key,qint64 expected,qint64 base,int tick,
                  std::optional<double> gravity={},bool inject=false){
        std::lock_guard<std::recursive_mutex> guard(mutex);
        require(!key.isEmpty()&&key.size()<=128 && tick>=0 && tick<=10000000,"bad request");
        const auto payload=QByteArray::number(expected)+"/"+QByteArray::number(base)+"/"+
            QByteArray::number(tick)+"/"+(gravity?QByteArray::number(*gravity,'g',17):"advance");
        exec("BEGIN IMMEDIATE");
        try{
            Query q(db.get(),"SELECT id,payload FROM history WHERE request=?");
            q.bind(1,key);
            if(q.row()){
                require(q.blob(1)==payload,"duplicate conflict");
                auto id=q.number(0);exec("COMMIT");return id;
            }
            require(expected==head(),"stale revision");
            auto r=read(base);
            State s;
            if(gravity){
                require(std::isfinite(*gravity)&&std::abs(*gravity)<=800,"invalid gravity");
                require(tick<=r.state.tick,"future fork");
                while(r.state.tick>tick)r=read(r.parent);
                s=r.state.at(tick);Policy::changeGravity(s,*gravity);
            }else{
                require(base==expected && tick>r.state.tick,"advance must extend head");
                s=r.state.at(tick);
            }
            insert(expected+1,r.id,gravity?expected+1:r.branch,s,key,payload,r.digest);
            require(!inject,"injected failure");
            exec("COMMIT");return expected+1;
        }catch(...){sqlite3_exec(db.get(),"ROLLBACK",nullptr,nullptr,nullptr);throw;}
    }
};
using Revision=RevisionOf<State>;
using History=RevisionLog<Gravity60>;
}
