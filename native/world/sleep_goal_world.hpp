#pragma once
// Single-authority derivative of O07, with one late teaching event and separately typed external/self impulses.
#include "mounted_linear_body.hpp"
namespace sleep_world {
using namespace world_epoch;using mount_world::Geometry;using mount_world::real;using mount_world::pack;using mount_world::view;
inline const B rule="I2-O08-neutral-body-v1",teacher="registered-teacher",owner=mount_world::owner,body=mount_world::bodyid;
inline B shortGoal(int g){require(g>=0&&g<=2000,"outside goal range");return B(1,char(g>>8))+B(1,char(g));}
inline int goalNumber(const B&g){require(g.size()==2,"invalid goal capsule");int n=256*static_cast<unsigned char>(g[0])+static_cast<unsigned char>(g[1]);require(n>=0&&n<=2000,"invalid taught goal");return n;}
inline B unknownGoal(){return B(2,char(255));}
struct Grant{B actor,bod,root,parent,source;int rev=0;};
struct Event{Revision r;B kind,author,key,pay;int j=0;};
struct Fault{std::array<int,4> witness{};};
class World{
    QString path;const Geometry&g;History&h;Connection c;B instance,asset,epoch;
    sqlite3*d()const{return c.db();}
    B config()const{return pack({rule,instance,asset,h.read(1).digest,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,real(g.mass),owner,body,number(96),"fixed-pose/Gravity60.v1/virtual-plane-z1m"});}
    void active()const{require(h.head()==1&&h.read(1).state.bytes()==State{0,2.,0.,0.}.bytes(),"legacy root modified");
        Query q(d(),"SELECT config,epoch FROM o8_contract WHERE id=1");require(q.row()&&q.blob(0)==config()&&q.blob(1)==epoch,"wrong active authority");
        Query t(d(),"SELECT sql FROM sqlite_master WHERE name='o8_fence'");require(t.row()&&t.blob(0)=="CREATE TRIGGER o8_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O08 retired root writer'); END","old SQL fence missing");}
    B seal(const Event&e,const Revision&p)const{return H({epoch,number(e.r.id),number(e.r.parent),number(e.r.branch),p.digest,e.kind,e.author,number(e.j),e.r.state.bytes(),e.key,e.pay});}
    B instruction(int id,char type,int j,const B&extra)const{return pack({epoch,number(id),B(1,type),number(j),extra});}
    static char kindAt(int id){switch(id){case 2:return 'T';case 3:case 5:return 'D';case 7:case 9:return 'S';case 4:case 6:case 8:case 10:case 11:case 12:return 'C';default:throw std::runtime_error("unregistered stage");}}
    static int tickAt(int id){switch(id){case 2:case 3:return 0;case 4:case 5:return 37;case 6:case 7:return 38;case 8:case 9:return 113;case 10:return 114;case 11:return 125;case 12:return 126;default:throw std::runtime_error("invalid scheduled tick");}}
    B authorAt(char kind)const{return kind=='T'?teacher:kind=='D'?B("environment-test"):kind=='C'?B("clock"):owner;}
    void append(int id,char kind,int j,const B&extra){
        auto p=read(id-1).r;State s=p.state;if(kind=='C')s=p.state.at(tickAt(id));else if(kind=='D'||kind=='S')s.v+=(j/1000.)/g.mass;
        Event e{{id,p.id,1,s,{}},B(1,kind),authorAt(kind),"event-"+B::number(id),instruction(id,kind,j,extra),j};e.r.digest=seal(e,p);
        Query q(d(),"INSERT INTO o8_events VALUES(?,?,?,?,?,?,?,?,?,?)");q.bind(1,id);q.bind(2,id-1);q.bind(3,1);q.bind(4,e.kind);q.bind(5,e.author);q.bind(6,j);q.bind(7,s.bytes());q.bind(8,e.key);q.bind(9,e.pay);q.bind(10,e.r.digest);q.row();}
    B teachSource()const{return H({epoch,h.read(1).digest,teacher,owner,body,"lesson",number(0)});}
    B teachingPayload(const B&cap)const{return pack({teacher,owner,body,teachSource(),cap});}
    B boundB(const B&actor,const B&bod,const B&root,const B&current)const{
        require(actor==owner&&bod==body&&root==h.read(1).digest&&current==read(head()).r.digest,"incorrect memory owner/root/current cursor");
        Query q(d(),"SELECT actor,body,root,source,cap,teaching,digest FROM o8_memory WHERE id=1");
        if(!q.row()){require(head()==1,"missing mandatory taught memory");return unknownGoal();}
        auto cap=q.blob(4);goalNumber(cap);auto event=read(2);
        require(q.blob(0)==owner&&q.blob(1)==body&&q.blob(2)==root&&q.blob(3)==teachSource()&&q.blob(5)==event.r.digest&&
            q.blob(6)==H({epoch,event.r.digest,owner,body,root,teachSource(),cap})&&event.pay==instruction(2,'T',0,teachingPayload(cap)),"invalid private capsule provenance");return cap;}
    B wireAt(int rev)const{return view(g.distance(read(rev).r.state,96,'M'));}
    B sourceAt(int source,int current)const{return H({epoch,read(source).r.digest,read(current).r.digest,number(read(source).r.state.tick),number(read(current).r.state.tick),owner,body,number(96),wireAt(source)});}
    B decisionPayload(const B&five)const{return pack({sourceAt(5,6),owner,body,five});}
public:
    static B binding(){return H({rule,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,body,owner,"neutral-geometry-no-goal/no-disturbance"});}
    World(QString p,const Geometry&gg,History&base,B instance_):path(std::move(p)),g(gg),h(base),c(path,false),instance(std::move(instance_)){
        require(!instance.isEmpty()&&instance.size()<=20&&g2_mass::canon(g.mesh)==mount_world::shapeSHA&&g.mass==400.*sandbox::integrate(g.mesh,1.,1.).volume,"foreign world geometry/material");
        Query q(d(),"SELECT payload FROM history WHERE id=1");require(q.row(),"missing root");asset=q.blob(0);require(asset==sandbox::hash(sandbox::Gravity60::prefix()+binding()+State{0,2.,0.,0.}.bytes()),"wrong original root");
        epoch=H({config()});}
    void activate(){Tx tx(d());require(h.head()==1&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")==1,"not a fresh neutral root");
        sql(d(),"CREATE TABLE o8_contract(id INTEGER PRIMARY KEY,config BLOB NOT NULL,epoch BLOB NOT NULL);"
                "CREATE TABLE o8_events(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,kind BLOB NOT NULL,author BLOB NOT NULL,j INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TABLE o8_memory(id INTEGER PRIMARY KEY,actor BLOB NOT NULL,body BLOB NOT NULL,root BLOB NOT NULL,source BLOB NOT NULL,cap BLOB NOT NULL,teaching BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TRIGGER o8_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O08 retired root writer'); END;"
                "CREATE TRIGGER o8_fence_u BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O08 immutable root'); END;"
                "CREATE TRIGGER o8_fence_d BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O08 immutable root'); END;"
                "CREATE TRIGGER o8_order BEFORE INSERT ON o8_events WHEN NOT EXISTS(SELECT 1 FROM o8_contract WHERE id=1) OR NEW.id!=coalesce((SELECT max(id) FROM o8_events),1)+1 OR NEW.parent!=NEW.id-1 OR NEW.branch!=1 OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O08 single successor required'); END;");
        Query q(d(),"INSERT INTO o8_contract VALUES(1,?,?)");q.bind(1,config());q.bind(2,epoch);q.row();active();tx.commit();}
    int head()const{active();return int(scalar(d(),"SELECT coalesce(max(id),1) FROM o8_events"));}
    Event read(int id)const{
        require(id>=1&&id<=12,"bounded timeline");if(id==1)return {h.read(1),"R","root","root",{},0};
        Query q(d(),"SELECT parent,branch,kind,author,j,state,request,payload,digest FROM o8_events WHERE id=?");q.bind(1,id);require(q.row(),"missing successor");auto p=read(id-1).r;
        char k=kindAt(id);int j=int(q.number(4));B key=q.blob(6),pay=q.blob(7);QDataStream in(q.blob(5));auto s=sandbox::Gravity60::decode(in);Event e{{id,id-1,1,s,q.blob(8)},B(1,k),authorAt(k),key,pay,j};
        require(q.number(0)==id-1&&q.number(1)==1&&q.blob(2)==e.kind&&q.blob(3)==e.author&&key=="event-"+B::number(id)&&in.status()==QDataStream::Ok&&s.bytes()==q.blob(5),"wrong typed successor");
        State expected=p.state;if(k=='C'){require(j==0&&pay==instruction(id,k,0,{}),"wrong clock payload");expected=expected.at(tickAt(id));}
        else if(k=='T'){require(j==0,"lesson cannot move body"); /* cross-validated with B when authorizing or replaying */}
        else{
            require(j==200||j==-200||(k=='S'&&j==0),"illegal impulse menu");if(id==5)require(j==-read(3).j,"mismatched scripted external brake");if(id==9)require(j==-read(7).j,"brake is not earlier committed self-choice opposite");
            if(k=='D')require(pay==instruction(id,k,j,"external-d"),"external source mismatch");
            if(id==9)require(pay==instruction(id,k,j,H({read(7).r.digest,"self-brake"})),"mismatched self-brake provenance");
            expected.v+=(j/1000.)/g.mass;}
        require(s.tick==tickAt(id)&&s.bytes()==expected.bytes()&&g.gap(s)>1.3&&s.z+g.minLocal>1.&&seal(e,p)==e.r.digest,"physical/receipt replay drift");return e;}
    int teach(const B&cap,const B&actor,const B&source,Fault*fail=nullptr){
        Tx tx(d());active();goalNumber(cap);require(actor==teacher&&source==teachSource(),"wrong teacher/parent/source");
        if(head()>=2){require(boundB(owner,body,h.read(1).digest,read(head()).r.digest)==cap,"changed lesson");tx.commit();return 2;}
        append(2,'T',0,teachingPayload(cap));auto e=read(2);
        Query q(d(),"INSERT INTO o8_memory VALUES(1,?,?,?,?,?,?,?)");q.bind(1,owner);q.bind(2,body);q.bind(3,h.read(1).digest);q.bind(4,source);q.bind(5,cap);q.bind(6,e.r.digest);q.bind(7,H({epoch,e.r.digest,owner,body,h.read(1).digest,source,cap}));q.row();
        if(fail){Connection ro(path,true);fail->witness={head(),int(scalar(d(),"SELECT count(*) FROM o8_memory")),int(scalar(ro.db(),"SELECT coalesce(max(id),1) FROM o8_events")),int(scalar(ro.db(),"SELECT count(*) FROM o8_memory"))};
            require(fail->witness==std::array<int,4>{2,1,1,0},"partial teaching visible");throw std::runtime_error("injected teaching rollback");}
        require(boundB(owner,body,h.read(1).digest,e.r.digest)==cap,"private receipt missing");tx.commit();return 2;}
    B teacherGrant()const{return teachSource();}
    B recall(const B&actor,const B&bod,const B&root,const B&cur)const{return boundB(actor,bod,root,cur);}
    B ownGoal()const{return recall(owner,body,h.read(1).digest,read(head()).r.digest);}
    void clock(int id){Tx tx(d());active();require(kindAt(id)=='C',"wrong clock kind");if(head()>=id){require(read(id).kind=="C","wrong clock content");tx.commit();return;}require(head()==id-1,"wrong clock stage");append(id,'C',0,{});read(id);tx.commit();}
    void external(int id,int j){Tx tx(d());active();require(kindAt(id)=='D'&&(j==200||j==-200),"wrong external kind/content");if(head()>=id){require(read(id).j==j,"changed external event");tx.commit();return;}require(head()==id-1,"wrong external stage");append(id,'D',j,"external-d");read(id);tx.commit();}
    Grant grant()const{require(head()==6,"not at wake cursor");return {owner,body,h.read(1).digest,read(6).r.digest,sourceAt(5,6),6};}
    B initial(const Grant&t,int&reads)const{
        if(head()!=6||t.actor!=owner||t.bod!=body||t.root!=h.read(1).digest||t.rev!=6||t.parent!=read(6).r.digest||t.source!=sourceAt(5,6))return world_observer::packet(world_observer::DENY);
        ++reads;return wireAt(5);}
    int choose(const Grant&t,const B&received,int j){
        Tx tx(d());active();require(t.actor==owner&&t.bod==body&&t.root==h.read(1).digest&&t.rev==6&&t.parent==read(6).r.digest&&t.source==sourceAt(5,6)&&received.size()==5&&
                (j==0||j==200||j==-200),"wrong proposal cursor/body/receipt");
        auto b=received.left(2),r=received.mid(2);require((b==ownGoal()||b==unknownGoal())&&(r==wireAt(5)||r==world_observer::packet(world_observer::UNKNOWN)),"unobtained private input");
        const B extra=decisionPayload(received),pay=instruction(7,'S',j,extra);
        if(head()>=7){require(read(7).j==j&&read(7).pay==pay,"conflicting chosen action");tx.commit();return 7;}
        require(head()==6,"late decision");append(7,'S',j,extra);read(7);tx.commit();return 7;}
    void brake(int j){Tx tx(d());active();require(head()>=8&&j==-read(7).j,"brake source or stage mismatch");if(head()>=9){require(read(9).j==j,"changed self-brake");tx.commit();return;}append(9,'S',j,H({read(7).r.digest,"self-brake"}));read(9);tx.commit();}
    B result(int source,int current,int&reads,B*bound=nullptr)const{
        if(head()!=current||!((source==9&&current==10)||(source==11&&current==12)))return world_observer::packet(world_observer::DENY);
        require(read(current).r.state.tick==read(source).r.state.tick+1,"invalid terminal lag");++reads;if(bound){*bound=sourceAt(source,current);}return wireAt(source);}
    void verifyAll()const{int count=head();for(int id=1;id<=count;++id)read(id);auto cap=ownGoal();if(count==1){require(cap==unknownGoal(),"orphaned private memory");return;}
        int j=read(7).j;B g0=cap,r0=wireAt(5);bool match=false;
        for(auto b:{g0,unknownGoal()})for(auto r:{r0,world_observer::packet(world_observer::UNKNOWN)})if(read(7).pay==instruction(7,'S',j,decisionPayload(b+r)))match=true;
        require(match&&count==12,"unbound self-action or incomplete live trajectory");}
};
}
