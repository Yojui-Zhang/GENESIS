#pragma once
// Research-only authority: a fresh original gravity root, one typed successor, no second physical store.
#include "g2_body_properties.hpp"
#include "world_coast_cutover.hpp"
#include "bounded_world_observer.hpp"
namespace mount_world {
using namespace world_epoch;
inline const B rule="GENESIS.I2-O07.linear-mounted-body.v1",owner="own-pin-observer",bodyid="O07-derived-29-flat-0-short-uniform-400";
inline const B matSHA="7bd73b0d69639c825a5fe2d229e04d7775f5cca141039e25dfe3684091fdaedb",roleSHA="7d36a3a71799177dd39e1385f8cd70449b91b0a39bed9353d963165f78e0e60a",shapeSHA="947d999f26225469d9a64cc330addac1ae04f667f03a53b198bb9f6ec7497cf1";
inline const B rep="8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c",gauge="343d51540eeb1f1d2866421b5c57c1bc44db98402c561cb698d6da09e20b3e44",sleeve="c77c9d5a2cfeed49c8e7ea48184ec14f2122f58da4fbbcf740d1e48830a1c15a",geomReport="9f6017b924d324b6c5b64db4856c7366e7a3b54fc3ab7a5b16367498c2c2349d";
inline B real(double v){B b;QDataStream out(&b,QIODevice::WriteOnly);out<<v;return b;}
inline B pack(std::initializer_list<B> cols){B ret;for(auto&col:cols)ret+=length(col);return ret;}
inline B view(double distance){require(std::isfinite(distance)&&distance>=0,"invalid local range");return distance>2.?world_observer::packet(world_observer::UNKNOWN):world_observer::packet(world_observer::OK,int(std::floor(distance*1000.+.5)));}
struct Geometry{
private:
    Geometry()=default;
public:
    Mesh mesh;Vec center;double mass=0,volume=0,minLocal=0,maxLocal=0,sleeveTop=0;
    static Geometry load(const QString&root,const QString&mat,const QString&geometryReceipt,const B&claim,const B&material){
        require(claim==roleSHA&&material==matSHA&&fileHash(mat)==matSHA&&fileHash(geometryReceipt)==geomReport,"unbound original or foreign material/part");
        QFile f(mat);require(f.open(QIODevice::ReadOnly),"material registry");auto def=QJsonDocument::fromJson(f.readAll()).object();
        require(def["body"].toString().toLatin1()==bodyid&&def["owner"].toString().toLatin1()==owner&&def["density_kg_m3"]==400&&def["meters_per_model_unit"]==1&&
            def["part_registration"].toString().toLatin1()==roleSHA&&def["shape_sha"].toString().toLatin1()==shapeSHA&&def["source_report_sha"].toString().toLatin1()==rep&&
            def["source_gauge_sha"].toString().toLatin1()==gauge&&def["geometry_receipt_sha"].toString().toLatin1()==geomReport,"wrong authored source");
        require(QDir::setCurrent(root),"frozen asset root");QJsonObject row;for(auto x:sandbox::samples())if(x.toObject()["id"]=="29-flat-0"){require(row.isEmpty(),"duplicate registered body");row=x.toObject();}
        require(!row.isEmpty(),"missing registered body");sandbox::Bore bo(row,1.,1000.); // loader's 1000 applies exclusively to stationary housing.
        require(bo.receipt==rep&&bo.gaugeHash==gauge&&bo.meshHash==sleeve&&bo.pin.points.size()==98&&g2_mass::canon(bo.pin)==shapeSHA,"bad native shaped body");
        g2_mass::Part part{"short_moving_pin",gauge,"registered_xy__z_times_0.15",shapeSHA,rep,"WF2_Bore_explicit_1_m_per_unit_not_intrinsic",1.};
        require(g2_mass::tag(part)==claim,"part source/transform/scale mismatch");auto p=sandbox::integrate(bo.pin,1.,1.);
        auto qualified=g2_mass::eligibility(part,part,p.volume,g2_mass::Material{claim,material,def["density_kg_m3"].toDouble()},material);
        require(qualified.conditional_mass&&*qualified.conditional_mass>0,"missing moving part mass");
        Geometry g;g.mesh=bo.pin;g.center=p.center;g.volume=p.volume;g.mass=*qualified.conditional_mass;
        g.minLocal=std::numeric_limits<double>::infinity();g.maxLocal=-g.minLocal;g.sleeveTop=-g.minLocal;
        for(auto v:bo.pin.points){g.minLocal=std::min(g.minLocal,v[2]-p.center[2]);g.maxLocal=std::max(g.maxLocal,v[2]-p.center[2]);}
        for(auto v:bo.body.points)g.sleeveTop=std::max(g.sleeveTop,v[2]);
        for(int i:{96,97}){auto v=g.mesh.points.at(i);require(std::abs(v[0]-p.center[0])<1e-10&&std::abs(v[1]-p.center[1])<1e-10&&
                  std::abs((v[2]-p.center[2])-(i==96?g.minLocal:g.maxLocal))<1e-10,"wrong material mount");}
        return g;}
    double distance(const State&s,int vertex,char mode)const{
        require(vertex==96||vertex==97,"unknown installed mount");double dz=0;
        if(mode=='M')dz=mesh.points.at(size_t(vertex))[2]-center[2];
        else if(mode=='S')dz=(vertex==96?-.165:.165);
        else require(mode=='C',"unrecognized projection");
        return std::abs((s.z+dz)-1.);}
    double gap(const State&s)const{return s.z+minLocal-sleeveTop;}
};
struct Ticket{B actor,bod,source,parentTag,key;int branch=1,parent=2,at=1,j=0;};
struct Fault{std::array<int,4> rows{};};
class World{
    QString path;const Geometry&g;History&h;int mount,goal;char mode;Connection c;
    B asset,epoch,instance;
    sqlite3*d()const{return c.db();}
    B config()const{return pack({rule,binding(mount,instance),h.read(1).digest,asset,roleSHA,matSHA,real(g.mass),owner,bodyid,number(mount),number(goal),B(1,mode)});}
    void active()const{
        require(h.head()==1&&h.read(1).state.bytes()==State{0,2.,0.,0.}.bytes(),"lost archived root");
        Query q(d(),"SELECT config,epoch FROM o7_contract WHERE id=1");require(q.row()&&q.blob(0)==config()&&q.blob(1)==epoch,"wrong active world");
        Query t(d(),"SELECT sql FROM sqlite_master WHERE name='o7_fence'");require(t.row()&&t.blob(0)=="CREATE TRIGGER o7_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O07 retired writer'); END","old writer is not fenced");}
    B eTag(const Revision&p,int id,char kind,int j,const State&s,const B&key,const B&payload)const{return H({epoch,number(id),number(p.id),number(p.branch),p.digest,B(1,kind),number(j),s.bytes(),key,payload});}
    B initialWire()const{if(mode=='U')return world_observer::packet(world_observer::UNKNOWN);return view(g.distance(h.read(1).state,mount,mode));}
    B firstSource()const{return H({epoch,h.read(1).digest,read(2).digest,number(0),number(1),number(mount),number(goal),initialWire()});}
    B intent(const Ticket&t)const{return pack({epoch,t.actor,t.bod,t.source,t.parentTag,t.key,number(t.branch),number(t.parent),number(t.at),number(t.j),number(goal),"mN.s"});}
    void put(const Revision&p,char kind,int j,const State&s,const B&key,const B&pay){
        int id=int(p.id+1);require(id<=6,"short world scope");Query q(d(),"INSERT INTO o7_tail VALUES(?,?,?,?,?,?,?,?,?)");
        q.bind(1,id);q.bind(2,p.id);q.bind(3,p.branch);q.bind(4,B(1,kind));q.bind(5,j);q.bind(6,s.bytes());q.bind(7,key);q.bind(8,pay);q.bind(9,eTag(p,id,kind,j,s,key,pay));q.row();}
    B clockPayload(int parent,int tick)const{return pack({epoch,"clock",number(parent),number(tick)});}
public:
    static B binding(int mount,const B&specimen){require(!specimen.isEmpty()&&specimen.size()<100,"unbound instance");require(mount==96||mount==97,"unregistered mount");return H({rule,specimen,roleSHA,shapeSHA,matSHA,bodyid,owner,number(mount),"fixed-pose/z=1m/COM-line/Gravity60.v1"});}
    World(QString p,const Geometry&gg,History&base,int ix,int tar,char mode_,B inst):path(std::move(p)),g(gg),h(base),mount(ix),goal(tar),mode(mode_),c(path,false),instance(std::move(inst)){
        require(g2_mass::canon(g.mesh)==shapeSHA&&g.mass==400.*sandbox::integrate(g.mesh,1.,1.).volume,"unbound mutable geometry or derived material");
        require(goal>=0&&goal<=2000&&B("MSCU").contains(mode),"unregistered task or sensor");Query q(d(),"SELECT payload FROM history WHERE id=1");
        require(q.row(),"missing original asset");asset=q.blob(0);require(asset==sandbox::hash(sandbox::Gravity60::prefix()+binding(mount,instance)+State{0,2.,0.,0.}.bytes()),"unbound root");
        epoch=H({config()});}
    void activate(){Tx tx(d());require(h.head()==1&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")==1,"not a fresh research root");
        sql(d(),"CREATE TABLE o7_contract(id INTEGER PRIMARY KEY,config BLOB NOT NULL,epoch BLOB NOT NULL);"
                "CREATE TABLE o7_tail(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,kind BLOB NOT NULL,j INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TABLE o7_decision(id INTEGER PRIMARY KEY,key BLOB UNIQUE NOT NULL,posted BLOB NOT NULL,revision INTEGER NOT NULL,observation BLOB NOT NULL,flux BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TRIGGER o7_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O07 retired writer'); END;"
                "CREATE TRIGGER o7_protect_update BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O07 frozen root'); END;"
                "CREATE TRIGGER o7_protect_delete BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O07 frozen root'); END;"
                "CREATE TRIGGER o7_one BEFORE INSERT ON o7_tail WHEN NOT EXISTS(SELECT 1 FROM o7_contract WHERE id=1) OR NEW.id!=coalesce((SELECT max(id) FROM o7_tail),1)+1 OR NEW.parent!=NEW.id-1 OR NEW.branch!=1 OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O07 invalid live continuation'); END;");
        Query q(d(),"INSERT INTO o7_contract VALUES(1,?,?)");q.bind(1,config());q.bind(2,epoch);q.row();active();tx.commit();}
    int head()const{active();return int(scalar(d(),"SELECT coalesce(max(id),1) FROM o7_tail"));}
    Revision read(int id)const{
        require(id>0&&id<=6,"revision out of bound");if(id==1)return h.read(1);
        Query q(d(),"SELECT parent,branch,kind,j,state,request,payload,digest FROM o7_tail WHERE id=?");q.bind(1,id);require(q.row(),"missing live row");
        auto p=read(id-1);B b=q.blob(2);int j=int(q.number(3));B k=q.blob(5),pay=q.blob(6);QDataStream in(q.blob(4));auto s=sandbox::Gravity60::decode(in);
        require(q.number(0)==p.id&&q.number(1)==1&&in.status()==QDataStream::Ok&&s.bytes()==q.blob(4),"bad canonical state");auto next=p.state;
        if(b=="C"){require(j==0&&((p.state.tick==0&&s.tick==1)||(p.state.tick==1&&s.tick==76)||(p.state.tick==76&&s.tick==77))&&pay==clockPayload(id-1,s.tick),"incorrect coast");next=p.state.at(s.tick);}
        else{require(b=="J"&&id==3&&p.state.tick==1&&(j==200||j== -200),"invalid impulse row");next.v+=(j/1000.)/g.mass;auto t=proposal(j);t.key=k;require(pay==intent(t),"unbound action source");}
        require(next.bytes()==s.bytes()&&g.gap(s)>1.3&&q.blob(7)==eTag(p,id,b[0],j,s,k,pay),"world replay drift");
        return {id,p.id,1,s,q.blob(7)};}
    B incoming()const{require(head()==2&&read(2).state.tick==1,"not owed r0 yet");return initialWire();}
    Ticket proposal(int j)const{return {owner,bodyid,firstSource(),read(2).digest,"self-action",1,2,1,j};}
    int decide(const Ticket&t,Fault*fail=nullptr){
        Tx tx(d());active();require(t.actor==owner&&t.bod==bodyid&&t.parent==2&&t.branch==1&&t.at==1&&t.parentTag==read(2).digest&&
            t.source==firstSource()&&t.key=="self-action"&&(t.j==0||t.j==200||t.j== -200),"unauthorized or unbound action/measurement");
        const B pay=intent(t);Query old(d(),"SELECT posted,revision FROM o7_decision WHERE id=1");
        if(old.row()){require(old.blob(0)==pay,"changed or second decision");int rid=int(old.number(1));verifyDecision();tx.commit();return rid;}
        require(head()==2,"stale physics head");auto p=read(2);auto s=p.state;int rid=2;
        if(t.j){s.v+=(t.j/1000.)/g.mass;put(p,'J',t.j,s,t.key,pay);rid=3;}
        auto f=pack({real(t.j/1000.),real(g.mass*(s.v-p.state.v)),real(.5*g.mass*(s.v*s.v-p.state.v*p.state.v))});
        auto r=read(rid);B receipt=H({epoch,r.digest,pay,initialWire(),f});
        Query drow(d(),"INSERT INTO o7_decision VALUES(1,?,?,?,?,?,?)");drow.bind(1,t.key);drow.bind(2,pay);drow.bind(3,rid);drow.bind(4,initialWire());drow.bind(5,f);drow.bind(6,receipt);drow.row();
        if(fail){Connection ro(path,true);fail->rows={head(),int(scalar(d(),"SELECT count(*) FROM o7_decision")),int(scalar(ro.db(),"SELECT coalesce(max(id),1) FROM o7_tail")),int(scalar(ro.db(),"SELECT count(*) FROM o7_decision"))};
            require(fail->rows==std::array<int,4>{3,1,2,0},"uncommitted visibility");throw std::runtime_error("injected atomically uncommitted impulse");}
        verifyDecision();tx.commit();return rid;}
    int verifyDecision()const{
        Query q(d(),"SELECT key,posted,revision,observation,flux,digest FROM o7_decision WHERE id=1");require(q.row(),"no decision receipt");int id=int(q.number(2));auto after=read(id),before=read(2);int j=0;
        if(id!=2){require(id==3,"invalid decision revision");Query v(d(),"SELECT j FROM o7_tail WHERE id=3 AND kind=X'4a'");require(v.row(),"missing actual impulse");j=int(v.number(0));}
        auto t=proposal(j);auto pay=intent(t);const auto&v=after.state;const auto&u=before.state;
        B flux=pack({real(j/1000.),real(g.mass*(v.v-u.v)),real(.5*g.mass*(v.v*v.v-u.v*u.v))});
        require(q.blob(0)==t.key&&q.blob(1)==pay&&q.blob(3)==initialWire()&&q.blob(4)==flux&&q.blob(5)==H({epoch,after.digest,pay,initialWire(),flux}),"bad physical or skip receipt");return j;}
    int coast(int expected,int tick){Tx tx(d());active();B k="clock-"+B::number(tick),pay=clockPayload(expected,tick);Query q(d(),"SELECT id,payload FROM o7_tail WHERE request=?");q.bind(1,k);
        if(q.row()){require(q.blob(1)==pay,"clock duplicate conflict");int id=int(q.number(0));read(id);tx.commit();return id;}
        require(expected==head(),"stale clock");auto p=read(expected);require((p.state.tick==0&&tick==1)||(p.state.tick==1&&tick==76)||(p.state.tick==76&&tick==77),"unregistered clock");
        if(tick>1){verifyDecision();}auto s=p.state.at(tick);put(p,'C',0,s,k,pay);read(expected+1);tx.commit();return expected+1;}
    B result(int&count,B*outer=nullptr)const{auto r=read(head());if(r.state.tick!=77)return world_observer::packet(world_observer::DENY);
        auto prev=read(int(r.parent));require(prev.state.tick==76,"wrong terminal source");++count;B raw=view(g.distance(prev.state,mount,'M'));if(outer){*outer=H({epoch,prev.digest,r.digest,number(76),number(77),number(mount),"M",raw});}return raw;}
};
}
