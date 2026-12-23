#pragma once
// Opt-in coast-only cutover. The legacy authority sources/schema definitions are not patched.
#include "history.hpp"
#include <filesystem>
namespace world_epoch {
using B=QByteArray;using sandbox::Query;using sandbox::History;using sandbox::State;using sandbox::Revision;using sandbox::require;
inline B length(const B&v){B b(4,0);for(int i=0;i<4;++i)b[i]=char(unsigned(v.size())>>(24-8*i));return b+v;}
inline B number(qint64 x){B b(8,0);for(int i=0;i<8;++i)b[i]=char(quint64(x)>>(56-8*i));return b;}
inline B H(std::initializer_list<B>parts){B b;for(const B&s:parts)b+=length(s);return sandbox::hash(b);}
inline void sql(sqlite3*d,const char*s){require(sqlite3_exec(d,s,nullptr,nullptr,nullptr)==SQLITE_OK,"authority SQL");}
inline qint64 scalar(sqlite3*d,const char*s){Query q(d,s);require(q.row(),"expected scalar");return q.number(0);}
inline B fileHash(const QString&path){QFile f(path);require(f.open(QIODevice::ReadOnly)&&f.size()>0&&f.size()<=1048576,"read physical copy");return sandbox::hash(f.readAll());}
struct Connection{
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> handle{nullptr,sqlite3_close};
    Connection(const QString&p,bool ro){sqlite3*z=nullptr;int r=sqlite3_open_v2(p.toUtf8(),&z,ro?SQLITE_OPEN_READONLY:SQLITE_OPEN_READWRITE,nullptr);handle.reset(z);
        require(r==SQLITE_OK&&sqlite3_db_readonly(z,"main")==int(ro),"open existing world");sqlite3_busy_timeout(z,2000);
        sql(z,"PRAGMA temp_store=MEMORY");if(ro)sql(z,"PRAGMA query_only=ON");else sql(z,"PRAGMA synchronous=FULL");}
    sqlite3* db()const{return handle.get();}
};
struct Tx{sqlite3*d;bool done=false;explicit Tx(sqlite3*p):d(p){sql(d,"BEGIN IMMEDIATE");}
    void commit(){sql(d,"COMMIT");done=true;}~Tx(){if(!done)sqlite3_exec(d,"ROLLBACK",nullptr,nullptr,nullptr);}};
struct Manifest{B instance,file_sha,root,tip,prefix,asset,solver;};
inline B prefix(sqlite3*d){B all="native-world-v1-prefix.rows.1";
    Query q(d,"SELECT id,parent,branch,state,request,payload,digest FROM history ORDER BY id");
    while(q.row()){for(int i=0;i<3;++i)all+=number(q.number(i));for(int i=3;i<7;++i)all+=length(q.blob(i));}
    return sandbox::hash(all);}
inline B payload(qint64 expected,int tick){return "I2O02/v2/coast/"+B::number(expected)+"/"+B::number(tick);}
class Authority{
    QString path;History& legacy;Manifest m;Connection c;const B rule="Gravity60.v1.coast/60Hz/epoch-2";
    sqlite3* d()const{return c.db();}
    B tag()const{return H({rule,m.instance,m.file_sha,m.root,m.tip,m.prefix,m.asset,m.solver,number(6),number(5),number(2)});}
    void original()const{
        require(scalar(d(),"SELECT COUNT(*) FROM history")==6&&scalar(d(),"SELECT MAX(id) FROM history")==6,"stale legacy generation");
        require(legacy.read(1).digest==m.root&&legacy.read(6).digest==m.tip&&legacy.read(6).branch==5&&legacy.read(4).branch==3&&
            prefix(d())==m.prefix,"original revision/asset/digest mismatch");
        Query q(d(),"SELECT payload FROM history WHERE id=1");require(q.row()&&q.blob(0)==m.asset,"original binding mismatch");}
    void active()const{
        original();Query q(d(),"SELECT version,epoch,ceiling,branch,instance,file_sha,root,tip,prefix,asset,solver,rule,seal FROM o2_handoff WHERE epoch=2");
        require(q.row()&&q.number(0)==2&&q.number(1)==2&&q.number(2)==6&&q.number(3)==5&&q.blob(4)==m.instance&&
            q.blob(5)==m.file_sha&&q.blob(6)==m.root&&q.blob(7)==m.tip&&q.blob(8)==m.prefix&&q.blob(9)==m.asset&&
            q.blob(10)==m.solver&&q.blob(11)==rule&&q.blob(12)==tag(),"wrong activated authority epoch");
        require(scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name IN('o2_fence_add','o2_fence_change','o2_fence_remove','o2_one_tail')")==4,"missing epoch guard");
        Query g(d(),"SELECT sql FROM sqlite_master WHERE type='trigger' AND name='o2_fence_add'");
        require(g.row()&&g.blob(0)=="CREATE TRIGGER o2_fence_add BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O02 legacy append fenced'); END","changed admission fence");}
    B eventTag(const Revision&r,const State&s,const B&key,const B&pay)const{
        return H({tag(),number(r.id+1),number(r.id),number(r.branch),r.digest,s.bytes(),key,pay});}
public:
    struct Witness{int tentative=0,concurrent_schemas=0,concurrent_legacy=0;bool concurrent_anchor=false;};
    Authority(QString path_,History&h,Manifest manifest):path(std::move(path_)),legacy(h),m(std::move(manifest)),c(path,false){}
    void migrate(bool inject,Witness&w){
        Tx tx(d());original();
        require(m.solver=="fcd0fafeb25298598ba9c21febacebaf9e131e63b7cc9395f09ef400f5d55c81"&&!m.instance.isEmpty()&&m.instance.size()<=80&&
                fileHash(path)==m.file_sha&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")==1&&
                scalar(d(),"SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'o2_%'")==0,"unsupported source/snapshot/schema");
        sql(d(),"CREATE TABLE o2_handoff(version INTEGER NOT NULL,epoch INTEGER PRIMARY KEY,ceiling INTEGER NOT NULL,branch INTEGER NOT NULL,instance BLOB NOT NULL,file_sha BLOB NOT NULL,root BLOB NOT NULL,tip BLOB NOT NULL,prefix BLOB NOT NULL,asset BLOB NOT NULL,solver BLOB NOT NULL,rule BLOB NOT NULL,seal BLOB NOT NULL);"
            "CREATE TABLE o2_tail(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL);"
            "CREATE TRIGGER o2_fence_add BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O02 legacy append fenced'); END;"
            "CREATE TRIGGER o2_fence_change BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O02 legacy prefix immutable'); END;"
            "CREATE TRIGGER o2_fence_remove BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O02 legacy prefix immutable'); END;"
            "CREATE TRIGGER o2_one_tail BEFORE INSERT ON o2_tail WHEN (SELECT count(*) FROM o2_handoff WHERE version=2 AND epoch=2)!=1 OR NEW.id!=coalesce((SELECT max(id) FROM o2_tail),6)+1 OR NEW.parent!=NEW.id-1 OR NEW.branch!=5 OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O02 version or parent conflict'); END;");
        {Query q(d(),"INSERT INTO o2_handoff VALUES(2,2,6,5,?,?,?,?,?,?,?,?,?)");
            int j=1;for(const auto&b:{m.instance,m.file_sha,m.root,m.tip,m.prefix,m.asset,m.solver,rule,tag()})q.bind(j++,b);q.row();}
        active();w.tentative=int(scalar(d(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o2_%'"));
        Connection ro(path,true);w.concurrent_schemas=int(scalar(ro.db(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o2_%'"));
        w.concurrent_legacy=int(scalar(ro.db(),"SELECT count(*) FROM history"));w.concurrent_anchor=prefix(ro.db())==m.prefix;
        require(w.tentative==6&&w.concurrent_schemas==0&&w.concurrent_legacy==6&&w.concurrent_anchor,"uncommitted cutover became visible");
        if(inject)throw std::runtime_error("injected uncommitted cutover");
        tx.commit();}
    qint64 head()const{active();return scalar(d(),"SELECT coalesce(max(id),6) FROM o2_tail");}
    Revision read(qint64 id)const{
        require(id>0&&id<=64,"fixture revision scope");if(id<=6)return legacy.read(id);
        Query q(d(),"SELECT parent,branch,state,request,payload,digest FROM o2_tail WHERE id=?");q.bind(1,id);require(q.row(),"unknown current revision");
        auto prev=read(id-1);Revision r{id,q.number(0),q.number(1),{},q.blob(5)};
        QDataStream in(q.blob(2));r.state=sandbox::Gravity60::decode(in);
        require(in.status()==QDataStream::Ok&&r.parent==prev.id&&r.branch==prev.branch&&r.state.tick>prev.state.tick&&
            r.state.bytes()==q.blob(2)&&r.state.bytes()==prev.state.at(r.state.tick).bytes()&&q.blob(4)==payload(prev.id,r.state.tick)&&
            r.digest==eventTag(prev,r.state,q.blob(3),q.blob(4)),"replay failed current coast transition");return r;}
    qint64 coast(const B&key,qint64 expected,int tick){
        require(!key.isEmpty()&&key.size()<=128&&tick>=0&&tick<=10000000,"invalid coast request");Tx tx(d());active();auto pay=payload(expected,tick);
        {Query q(d(),"SELECT id FROM history WHERE request=?");q.bind(1,key);require(!q.row(),"legacy key already owned");}
        {Query q(d(),"SELECT id,payload FROM o2_tail WHERE request=?");q.bind(1,key);if(q.row()){
            require(q.blob(1)==pay,"current duplicate conflict");auto id=q.number(0);read(id);tx.commit();return id;}}
        auto live=head();require(live==expected,"stale current head");require(live<64,"bounded revision capacity");auto prev=read(live);require(tick>prev.state.tick,"coast must advance");
        auto s=prev.state.at(tick);Query q(d(),"INSERT INTO o2_tail VALUES(?,?,?,?,?,?,?)");q.bind(1,live+1);q.bind(2,live);q.bind(3,prev.branch);
        q.bind(4,s.bytes());q.bind(5,key);q.bind(6,pay);q.bind(7,eventTag(prev,s,key,pay));q.row();tx.commit();return live+1;}
    void downgrade(){Tx tx(d());active();throw std::runtime_error("in-place downgrade permanently refused");}
};
} // namespace world_epoch
