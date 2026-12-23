#pragma once
#include "world_coast_cutover.hpp"
#include "bounded_world_observer.hpp"
namespace impulse {
using namespace world_epoch;
struct Body{B name,owner,frame,register_sha;int grams;};
inline Body body(const QString&path,const B&id,int offeredGrams){
    const B digest=fileHash(path);require(digest=="aaa34414f16f0bd1078d6d117aab28540017d89c7e8da3c33edac842c471e195","wrong body definition file");
    QFile f(path);require(f.open(QIODevice::ReadOnly),"registry");const auto j=QJsonDocument::fromJson(f.readAll()).object();
    require(j["unit_mass"]=="g"&&j["unit_impulse"]=="mN.s"&&j["source"]=="experiment_designer_declared_parameter_not_measurement","untrusted body origin");
    for(const auto&v:j["bodies"].toArray()){auto b=v.toObject();if(b["body_id"].toString().toLatin1()!=id)continue;
        const int grams=b["mass_g"].toInt();require(grams>0&&grams==offeredGrams,"missing or mismatched authored body mass");
        return {id,b["owner"].toString().toLatin1(),j["frame"].toString().toLatin1(),digest,grams};}
    throw std::runtime_error("unregistered body");
}
inline B scalar64(double x){B b;QDataStream o(&b,QIODevice::WriteOnly);o<<x;return b;}
inline double real(const B&b){QDataStream s(b);double x;s>>x;require(s.status()==QDataStream::Ok&&scalar64(x)==b,"invalid SI scalar");return x;}
inline B pack(std::initializer_list<B> fields){B x;for(const auto&b:fields)x+=length(b);return x;}
struct Request{B key,owner,body_name,session,unit,parent_tag,source;int epoch=3,branch=5,parent=8,tick=72,j=0;};
struct Fault{int writer_events=0,writer_receipts=0,concurrent_events=0,concurrent_receipts=0;};
struct Local{B packet,source;int revision,tick;};
const B schema="I2O03.Gravity60.SI.v3",unit="mN.s";
class World{
    QString path;Authority&old2;Connection c;Body b;B instance,old_file,old_tip,session,epoch_tag;Manifest m;
    sqlite3*d()const{return c.db();}
    B registration()const{return pack({schema,instance,old_file,m.root,m.tip,old_tip,m.prefix,m.asset,m.solver,b.register_sha,b.name,b.owner,b.frame,number(b.grams),unit,"ideal_external_short_impulse"});}
    void old()const{require(old2.head()==8&&old2.read(8).digest==old_tip&&old2.read(8).state.tick==72&&old2.read(8).branch==5,"old sourced epoch no longer frozen");}
    void live()const{old();Query q(d(),"SELECT material,digest FROM o3_contract WHERE epoch=3");
        require(q.row()&&q.blob(0)==registration()&&q.blob(1)==epoch_tag,"body or authority epoch changed");
        Query t(d(),"SELECT sql FROM sqlite_master WHERE type='trigger' AND name='o3_v2_add'");
        require(t.row()&&t.blob(0)=="CREATE TRIGGER o3_v2_add BEFORE INSERT ON o2_tail BEGIN SELECT RAISE(ABORT,'O03 v2 append fenced'); END","missing old epoch fence");}
    B eventTag(const Revision&p,int id,const B&kind,int j,const State&s,const B&key,const B&pay)const{
        return H({epoch_tag,number(id),number(p.id),number(p.branch),p.digest,kind,number(j),s.bytes(),key,pay});}
    B material(const Request&r)const{return pack({schema,"act",r.key,r.owner,r.body_name,r.unit,number(r.epoch),number(r.branch),number(r.parent),
            r.parent_tag,number(r.tick),r.source,number(r.j)});}
    B clockPay(qint64 parent,int tick)const{return pack({schema,"clock",number(parent),number(tick)});}
    struct Flux{double j,p,k;};Flux flux(const State&before,const State&after,int milli)const{
        double mkg=b.grams/1000.;return {milli/1000.,mkg*(after.v-before.v),.5*mkg*(after.v*after.v-before.v*before.v)};}
    B receiptTag(const Revision&e,const Flux&f)const{return H({epoch_tag,e.digest,b.name,b.owner,number(b.grams),scalar64(f.j),scalar64(f.p),scalar64(f.k)});}
    void put(const Revision&p,const B&kind,int j,const State&s,const B&key,const B&pay){
        auto id=p.id+1;require(id<=32,"bounded world horizon");auto tag=eventTag(p,int(id),kind,j,s,key,pay);
        Query q(d(),"INSERT INTO o3_tail VALUES(?,?,?,?,?,?,?,?,?)");q.bind(1,id);q.bind(2,p.id);q.bind(3,p.branch);q.bind(4,kind);q.bind(5,qint64(j));q.bind(6,s.bytes());q.bind(7,key);q.bind(8,pay);q.bind(9,tag);q.row();
        if(kind=="impulse"){auto f=flux(p.state,s,j);Query r(d(),"INSERT INTO o3_receipt VALUES(?,?,?,?,?,?,?,?,?)");r.bind(1,id);r.bind(2,key);r.bind(3,b.name);r.bind(4,b.owner);r.bind(5,qint64(b.grams));
            r.bind(6,scalar64(f.j));r.bind(7,scalar64(f.p));r.bind(8,scalar64(f.k));r.bind(9,receiptTag({id,p.id,p.branch,s,tag},f));r.row();}}
    void bind(const Request&r)const{
        require(r.owner==b.owner&&r.body_name==b.name&&r.session==session,"unbound peer/body/session");
        require(r.epoch==3&&r.branch==5&&r.parent==8&&r.parent_tag==old_tip&&r.tick==72&&r.source==initial().source,"wrong published source or cursor");
        require(!r.key.isEmpty()&&r.key.size()<=80&&r.unit==unit,"invalid request or unit");}
    void reserved(const B&key)const{Query q(d(),"SELECT id FROM history WHERE request=? UNION ALL SELECT id FROM o2_tail WHERE request=?");q.bind(1,key);q.bind(2,key);
        require(!q.row(),"request already in retired writer");}
public:
    World(QString p,Authority&v,Manifest oldM,Body bd,B specimen,B sha,B tip,B round):path(std::move(p)),old2(v),c(path,false),b(std::move(bd)),
        instance(std::move(specimen)),old_file(std::move(sha)),old_tip(std::move(tip)),session(std::move(round)),m(std::move(oldM)){epoch_tag=H({registration()});}
    void activate(){Tx tx(d());old();require(fileHash(path)==old_file&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o3_%'")==0,
                "foreign source or existing transition");
        sql(d(),"CREATE TABLE o3_contract(epoch INTEGER PRIMARY KEY,material BLOB NOT NULL,digest BLOB NOT NULL);"
            "CREATE TABLE o3_tail(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,kind BLOB NOT NULL,milliJ INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL);"
            "CREATE TABLE o3_receipt(revision INTEGER PRIMARY KEY,request BLOB UNIQUE NOT NULL,body BLOB NOT NULL,owner BLOB NOT NULL,grams INTEGER NOT NULL,external_impulse_Ns BLOB NOT NULL,delta_p BLOB NOT NULL,signed_work_J BLOB NOT NULL,digest BLOB NOT NULL);"
            "CREATE TRIGGER o3_v2_add BEFORE INSERT ON o2_tail BEGIN SELECT RAISE(ABORT,'O03 v2 append fenced'); END;"
            "CREATE TRIGGER o3_v2_change BEFORE UPDATE ON o2_tail BEGIN SELECT RAISE(ABORT,'O03 frozen prefix'); END;"
            "CREATE TRIGGER o3_v2_remove BEFORE DELETE ON o2_tail BEGIN SELECT RAISE(ABORT,'O03 frozen prefix'); END;"
            "CREATE TRIGGER o3_single BEFORE INSERT ON o3_tail WHEN (SELECT count(*) FROM o3_contract WHERE epoch=3)!=1 OR NEW.id!=coalesce((SELECT max(id) FROM o3_tail),8)+1 OR NEW.parent!=NEW.id-1 OR NEW.branch!=5 OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) OR EXISTS(SELECT 1 FROM o2_tail WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O03 inactive epoch or invalid parent'); END;");
        Query q(d(),"INSERT INTO o3_contract VALUES(3,?,?)");q.bind(1,registration());q.bind(2,epoch_tag);q.row();live();tx.commit();}
    qint64 head()const{live();return scalar(d(),"SELECT coalesce(max(id),8) FROM o3_tail");}
    Local initial()const{auto start=old2.read(7),end=old2.read(8);require(start.id==end.parent&&start.state.tick==66&&end.state.tick==72,"uncovered history");
        auto s=start.state.at(71);double range=std::abs(s.z);
        auto wire=range>2.?world_observer::packet(world_observer::UNKNOWN):world_observer::packet(world_observer::OK,int(std::floor(1000*range+.5)));
        return {wire,H({epoch_tag,start.digest,end.digest,number(71),wire}),7,71};}
    Request propose(int j)const{return {"authored-intent",b.owner,b.name,session,unit,old_tip,initial().source,3,5,8,72,j};}
    Revision read(qint64 id)const{
        require(id>0&&id<=32,"unknown revision domain");if(id<=8)return old2.read(id);
        Query q(d(),"SELECT parent,branch,kind,milliJ,state,request,payload,digest FROM o3_tail WHERE id=?");q.bind(1,id);require(q.row(),"missing v3 state");
        auto prev=read(id-1);auto kind=q.blob(2);int j=int(q.number(3));State s;QDataStream in(q.blob(4));s=sandbox::Gravity60::decode(in);
        require(in.status()==QDataStream::Ok&&s.bytes()==q.blob(4)&&q.number(0)==prev.id&&q.number(1)==prev.branch,"invalid v3 record");
        B key=q.blob(5);State expected=prev.state;
        if(kind=="impulse"){require(prev.id==8&&prev.state.tick==72&&(j==200||j== -200),"unsupported impulse history");
            expected.v+=double(j)/b.grams;auto req=propose(j);req.key=key;require(q.blob(6)==material(req),"wrong impulse source");}
        else{require(kind=="coast"&&j==0&&s.tick>prev.state.tick&&q.blob(6)==clockPay(prev.id,s.tick),"unknown clock event");expected=prev.state.at(s.tick);}
        Revision e{id,prev.id,prev.branch,s,q.blob(7)};
        require(s.bytes()==expected.bytes()&&e.digest==eventTag(prev,int(id),kind,j,s,key,q.blob(6)),"v3 physical/event replay drift");
        Query r(d(),"SELECT request,body,owner,grams,external_impulse_Ns,delta_p,signed_work_J,digest FROM o3_receipt WHERE revision=?");r.bind(1,id);bool got=r.row();
        if(kind=="impulse"){auto f=flux(prev.state,s,j);require(got&&r.blob(0)==key&&r.blob(1)==b.name&&r.blob(2)==b.owner&&r.number(3)==b.grams&&
            real(r.blob(4))==f.j&&real(r.blob(5))==f.p&&real(r.blob(6))==f.k&&r.blob(7)==receiptTag(e,f),"impulse receipt mismatch");}
        else require(!got,"coast cannot own an impulse receipt");
        return e;}
    qint64 act(const Request&r,bool skip,Fault*inject=nullptr){Tx tx(d());live();bind(r);reserved(r.key);
        if(skip){require(r.j==0&&head()==r.parent,"bad skip");tx.commit();return r.parent;}
        require(r.j==200||r.j== -200,"unregistered or zero typed impulse");
        B pay=material(r);{Query q(d(),"SELECT id,payload FROM o3_tail WHERE request=?");q.bind(1,r.key);if(q.row()){
            require(q.blob(1)==pay,"duplicate content conflict");auto id=q.number(0);read(id);tx.commit();return id;}}
        require(head()==r.parent,"stale physical parent");auto prev=read(r.parent);State next=prev.state;next.v+=double(r.j)/b.grams;put(prev,"impulse",r.j,next,r.key,pay);
        if(inject){inject->writer_events=int(scalar(d(),"SELECT count(*) FROM o3_tail"));inject->writer_receipts=int(scalar(d(),"SELECT count(*) FROM o3_receipt"));
            Connection ro(path,true);inject->concurrent_events=int(scalar(ro.db(),"SELECT count(*) FROM o3_tail"));inject->concurrent_receipts=int(scalar(ro.db(),"SELECT count(*) FROM o3_receipt"));
            require(inject->writer_events==1&&inject->writer_receipts==1&&!inject->concurrent_events&&!inject->concurrent_receipts,"uncommitted force escaped");throw std::runtime_error("injected post-receipt failure");}
        tx.commit();return r.parent+1;}
    qint64 coast(qint64 parent,int t,const B&key){Tx tx(d());live();require(!key.isEmpty()&&key.size()<=80,"invalid clock key");reserved(key);
        const B pay=clockPay(parent,t);{Query old(d(),"SELECT id,kind,payload FROM o3_tail WHERE request=?");old.bind(1,key);
            if(old.row()){require(old.blob(1)=="coast"&&old.blob(2)==pay,"duplicate clock content conflict");const auto id=old.number(0);read(id);tx.commit();return id;}}
        require(parent==head(),"stale clock parent");auto prev=read(parent);
        require((prev.state.tick==72&&t==78)||(prev.state.tick==78&&t==79),"wrong registered clock window");auto next=prev.state.at(t);
        put(prev,"coast",0,next,key,pay);tx.commit();return parent+1;}
    Local result(const B&owner,const B&bodyid,int&modelReads)const{
        auto cur=read(head());if(owner!=b.owner||bodyid!=b.name||cur.state.tick<79)return {world_observer::packet(world_observer::DENY),{},0,78};
        require(cur.state.tick==79,"undefined observation window");auto r=read(cur.parent);require(r.state.tick==78&&r.branch==5,"wrong exact range source");++modelReads;
        double range=std::abs(r.state.z);auto wire=range>2.?world_observer::packet(world_observer::UNKNOWN):world_observer::packet(world_observer::OK,int(std::floor(1000*range+.5)));
        return {wire,H({epoch_tag,r.digest,number(78),wire}),int(r.id),78};}
};
} // namespace impulse
