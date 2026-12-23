#pragma once
// O09 research-only branch authority: existing History root, one SQLite append log, immutable divergent successors.
#include "mounted_linear_body.hpp"
#include <functional>
namespace fork_world {
using namespace world_epoch;using mount_world::Geometry;using mount_world::real;using mount_world::pack;using mount_world::view;
inline const B rule="I2O09.single-native-branch.v1",body=mount_world::bodyid,world="O09-one-world";
inline B peer(int b){if(b==1)return "research-root";if(b==3)return "private-A";if(b==4)return "private-B";throw std::runtime_error("unknown branch port");}
inline B session(int b){return "registered-port-v1/"+peer(b);}
struct Ticket{B worldId,actor,bod,sessionId,root,parentDigest,tag;int branch,generation,head,tick;};
struct Row{Revision r;B kind,key,payload,receipt;int impulse=0;};
struct Fault{std::array<int,8> witness{};};
// A short consistent read snapshot, never held while an actor subprocess is running.
struct ReadSnap{sqlite3*d;explicit ReadSnap(sqlite3*db):d(db){sql(d,"BEGIN");}~ReadSnap(){sqlite3_exec(d,"ROLLBACK",nullptr,nullptr,nullptr);}};
class World{
    QString path;const Geometry&geometry;History&legacy;Connection c;B asset,epoch;
    sqlite3*d()const{return c.db();}
    B cfg()const{return pack({rule,world,asset,legacy.read(1).digest,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,real(geometry.mass),body,number(96),"fixed-pose/wf1-gravity60-v1/plane-z1m"});}
    void active()const{require(legacy.head()==1&&legacy.read(1).state.bytes()==State{0,2.,0.,0.}.bytes(),"original history root changed");
        Query q(d(),"SELECT config,epoch FROM o9_contract WHERE id=1");require(q.row()&&q.blob(0)==cfg()&&q.blob(1)==epoch,"wrong active branch world");
        Query t(d(),"SELECT sql FROM sqlite_master WHERE name='o9_fence'");require(t.row()&&t.blob(0)=="CREATE TRIGGER o9_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O09 retired writer'); END","unfenced legacy writer");}
    static int tip(sqlite3*c,int b,int gen){Query q(c,"SELECT max(id) FROM o9_events WHERE branch=? AND id<=?");q.bind(1,b);q.bind(2,gen);require(q.row(),"branch tip query");int v=int(q.number(0));return v?v:b==1?1:0;}
    B ticketMaterial(const Ticket&t)const{return pack({epoch,t.worldId,t.actor,t.bod,t.sessionId,t.root,t.parentDigest,number(t.branch),number(t.generation),number(t.head),number(t.tick)});}
    Ticket create(const Revision&p,int gen)const{int br=int(p.branch);Ticket t{world,peer(br),body,session(br),legacy.read(1).digest,p.digest,{},br,gen,int(p.id),p.state.tick};t.tag=H({ticketMaterial(t)});return t;}
    bool auth(const Ticket&t,int port,const B&principal)const{
        if(t.branch!=port||t.worldId!=world||t.actor!=principal||principal!=peer(port)||t.sessionId!=session(port)||t.bod!=body||t.root!=legacy.read(1).digest||
           t.head<1||t.head>10||t.generation<t.head||t.generation>generation()||t.head!=tip(d(),port,t.generation))return false;
        auto p=read(t.head).r;if(p.branch!=t.branch||p.digest!=t.parentDigest||p.state.tick!=t.tick)return false;
        return t.tag==H({ticketMaterial(t)});}
    B content(const Ticket&t,char kind,int change,const B&key)const{return pack({ticketMaterial(t),t.tag,B(1,kind),number(change),key});}
    B eTag(const Row&e,const Revision&p)const{return H({epoch,number(e.r.id),number(e.r.parent),number(e.r.branch),p.digest,e.kind,number(e.impulse),e.r.state.bytes(),e.key,e.payload});}
    B receipt(const Row&r,const Revision&p)const{double j=r.impulse/1000.,dp=geometry.mass*(r.r.state.v-p.state.v),work=.5*geometry.mass*(r.r.state.v*r.r.state.v-p.state.v*p.state.v);
        return H({epoch,r.r.digest,r.payload,real(j),real(dp),real(work)});}
    State next(const Revision&p,int generation,int branch,char type,int k)const{
        State s=p.state;
        if(type=='F'){require(p.branch==1&&p.id==2&&p.state.tick==1&&branch==generation&&(branch==3||branch==4)&&k==0,"invalid bounded fork");}
        else if(type=='C'){require(branch==p.branch&&((branch==1&&p.id==1&&k==1)||(branch!=1&&((p.state.tick==1&&k==76&&read(int(p.id)).kind=="J")||(p.state.tick==76&&k==77)))),"invalid registered clock");s=p.state.at(k);}
        else{require(type=='J'&&(branch==3||branch==4)&&p.id==branch&&p.state.tick==1&&(k==200||k==-200),"zero/outside typed J or bad parent");s.v+=(k/1000.)/geometry.mass;}
        require(geometry.gap(s)>1.3&&s.z+geometry.minLocal>1.,"unverified physical free-space scope");return s;}
public:
    static B binding(){return H({rule,world,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,body,"96/1m/world-z/Gravity60.v1"});}
    World(QString p,const Geometry&g,History&h):path(std::move(p)),geometry(g),legacy(h),c(path,false){
        require(g2_mass::canon(g.mesh)==mount_world::shapeSHA&&g.mass==400.*sandbox::integrate(g.mesh,1.,1.).volume,"not the licensed authored derivative");
        Query q(d(),"SELECT payload FROM history WHERE id=1");require(q.row(),"missing original native root");asset=q.blob(0);
        require(asset==sandbox::hash(sandbox::Gravity60::prefix()+binding()+State{0,2.,0.,0.}.bytes()),"wrong registered root");epoch=H({cfg()});}
    void activate(){Tx tx(d());require(legacy.head()==1&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")==1,"not fresh world");
        sql(d(),"CREATE TABLE o9_contract(id INTEGER PRIMARY KEY,config BLOB NOT NULL,epoch BLOB NOT NULL);"
                "CREATE TABLE o9_events(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,kind BLOB NOT NULL,milliJ INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL,receipt BLOB NOT NULL);"
                "CREATE TRIGGER o9_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O09 retired writer'); END;"
                "CREATE TRIGGER o9_fence_u BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END;"
                "CREATE TRIGGER o9_fence_d BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END;"
                "CREATE TRIGGER o9_append BEFORE INSERT ON o9_events WHEN NOT EXISTS(SELECT 1 FROM o9_contract WHERE id=1) OR NEW.id!=coalesce((SELECT max(id) FROM o9_events),1)+1 OR NEW.parent>=NEW.id OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O09 invalid global successor'); END;"
                "CREATE TRIGGER o9_tail_u BEFORE UPDATE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END;"
                "CREATE TRIGGER o9_tail_d BEFORE DELETE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END;");
        Query q(d(),"INSERT INTO o9_contract VALUES(1,?,?)");q.bind(1,cfg());q.bind(2,epoch);q.row();active();tx.commit();}
    int generation()const{active();return int(scalar(d(),"SELECT coalesce(max(id),1) FROM o9_events"));}
    int head(int b)const{peer(b);return tip(d(),b,generation());}
    Row read(int id)const{
        require(id>=1&&id<=10,"bounded revision count");if(id==1)return {legacy.read(1),"R","root",{}, {},0};
        Query q(d(),"SELECT parent,branch,kind,milliJ,state,request,payload,digest,receipt FROM o9_events WHERE id=?");q.bind(1,id);require(q.row(),"missing revision");
        int pa=int(q.number(0)),br=int(q.number(1));B kind=q.blob(2);int j=int(q.number(3));QDataStream in(q.blob(4));auto state=sandbox::Gravity60::decode(in);
        require(pa>=1&&pa<id&&kind.size()==1&&in.status()==QDataStream::Ok&&state.bytes()==q.blob(4),"invalid row codec");auto p=read(pa).r;
        require(tip(d(),int(p.branch),id-1)==pa,"not actual branch parent at commit generation");
        auto t=create(p,id-1);int k=kind=="C"?state.tick:kind=="F"?0:j;
        auto expected=next(p,id,br,kind[0],k);Row e{{id,pa,br,state,q.blob(7)},kind,q.blob(5),q.blob(6),q.blob(8),j};
        require((kind=="J"?j!=0:j==0)&&state.bytes()==expected.bytes()&&e.payload==content(t,kind[0],k,e.key)&&e.r.digest==eTag(e,p)&&e.receipt==receipt(e,p),"typed state, receipt or ancestry replay mismatch");return e;}
    Ticket ticket(int b,const B&principal)const{ReadSnap snapshot(d());require(principal==peer(b),"unregistered actor port");auto gen=generation(),id=head(b);require(id>0,"unborn branch");return create(read(id).r,gen);}
    int submit(int port,const B&principal,const Ticket&t,char kind,int change,const B&key,const std::function<int(int)>&actor,Fault*fail=nullptr){
        const B pay=content(t,kind,change,key);
        // Authorize before receipt lookup. Generate the bounded external proposal outside the writer lock.
        auto check=[&](){
            active();require(auth(t,port,principal)&&!key.isEmpty()&&key.size()<=64&&key!="root","wrong branch/owner/body/source grant");
            require((kind=='C'||kind=='F'||kind=='J')&&(kind!='J'||change==200||change==-200),"unknown kind or zero typed impulse");
            Query q(d(),"SELECT id,payload FROM o9_events WHERE request=?");q.bind(1,key);if(q.row()){require(q.blob(1)==pay,"duplicate changed material");int n=int(q.number(0));read(n);return n;}
            int gen=generation();require(t.generation==gen&&t.head==head(port)&&gen<10,"stale global or branch cursor");
            auto p=read(t.head).r;next(p,gen+1,kind=='F'?gen+1:port,kind,change);return 0;};
        if(int old=check())return old;
        int j=kind=='J'?actor(change):0;require(kind!='J'||j==change,"actor proposal differs from approved external cue");
        Tx tx(d());if(int old=check()){tx.commit();return old;}
        const int gen=generation(),id=gen+1;auto p=read(t.head).r;int br=kind=='F'?id:port;auto state=next(p,id,br,kind,change);
        Row e{{id,p.id,br,state,{}},B(1,kind),key,pay,{},j};e.r.digest=eTag(e,p);e.receipt=receipt(e,p);
        Query q(d(),"INSERT INTO o9_events VALUES(?,?,?,?,?,?,?,?,?,?)");q.bind(1,id);q.bind(2,p.id);q.bind(3,br);q.bind(4,e.kind);q.bind(5,j);q.bind(6,state.bytes());q.bind(7,key);q.bind(8,pay);q.bind(9,e.r.digest);q.bind(10,e.receipt);q.row();read(id);
        if(fail){Connection ro(path,true);auto getGen=[](sqlite3*p){return int(scalar(p,"SELECT coalesce(max(id),1) FROM o9_events"));};int outer=getGen(ro.db());
            Query in(d(),"SELECT count(*) FROM o9_events WHERE request=? AND length(receipt)=64");in.bind(1,key);require(in.row(),"tentative receipt");Query ext(ro.db(),"SELECT count(*) FROM o9_events WHERE request=?");ext.bind(1,key);require(ext.row(),"exterior receipt");
            fail->witness={generation(),head(3),head(4),outer,tip(ro.db(),3,outer),tip(ro.db(),4,outer),int(in.number(0)),int(ext.number(0))};
            require(fail->witness==std::array<int,8>{5,5,4,4,3,4,1,0}&&scalar(ro.db(),"SELECT count(*) FROM o9_events WHERE kind=X'4a'")==0,"uncommitted authority split");throw std::runtime_error("injected branch action before commit");}
        tx.commit();return id;}
    B observe(int port,const B&principal,const Ticket&t,int&count,B*source=nullptr)const{
        ReadSnap snapshot(d());if(!auth(t,port,principal)||t.generation!=generation()||t.head!=head(port)||port==1||t.tick!=77)return world_observer::packet(world_observer::DENY);
        auto here=read(t.head),p=read(int(here.r.parent));require(here.kind=="C"&&p.r.branch==port&&p.r.state.tick==76,"invalid branch-specific exact source");
        ++count;auto r=view(geometry.distance(p.r.state,96,'M'));if(source)*source=H({epoch,t.tag,p.r.digest,here.r.digest,number(76),number(77),r});return r;}
};
}
