#pragma once
// O09 research-only branch authority: existing History root, one SQLite append log, immutable divergent successors.
#include "mounted_linear_body.hpp"
#include <functional>
#include "continuous_individual.hpp"
#include "commitment_individual.hpp"
namespace fork_world {
using namespace world_epoch;using mount_world::Geometry;using mount_world::real;using mount_world::pack;using mount_world::view;
inline const B rule="I2O09.single-native-branch.v1",body=mount_world::bodyid,world="O09-one-world";
inline B peer(int b){if(b==1)return "research-root";if(b==3)return "private-A";if(b==4)return "private-B";throw std::runtime_error("unknown branch port");}
inline B session(int b){return "registered-port-v1/"+peer(b);}
struct Ticket{B worldId,actor,bod,sessionId,root,parentDigest,tag;int branch,generation,head,tick;int brev=0,ee=0,ge=0;B bd{};};
inline B bbytes(const individual::BState&s){return B(reinterpret_cast<const char*>(s.data()),40);}
inline individual::BState bstate(const B&v){require(v.size()==40,"bad bounded B bytes");individual::BState s{};std::memcpy(s.data(),v.constData(),40);require(individual::valid(s),"bad B state");return s;}
struct VProfile{
    B instance,bodyId,material;int density;int version=1;
    B domain()const{return version==2?B("V02"):B("V01");}
    B protocol()const{return version==2?B("I2V02.two-commitments.v1"):B("I2V01.single-native-bounded.v1");}
    B owner()const{return domain()+"-person/"+instance;} B session()const{return domain()+"-private/"+instance;}
    B binding()const{return H({protocol(),instance,bodyId,material,number(density),mount_world::roleSHA,mount_world::shapeSHA,"96/1m/world-z/Gravity60.v1"});}
};
inline B b2bytes(const commitment::BState&s){return B(reinterpret_cast<const char*>(s.data()),96);}
inline commitment::BState b2state(const B&v){require(v.size()==96,"bad V02 bounded B bytes");commitment::BState s{};std::memcpy(s.data(),v.constData(),96);require(commitment::valid(s),"bad V02 B state");return s;}
inline int teacherID(const B&b,int at){return (int(uint8_t(b[at]))<<8)|uint8_t(b[at+1]);}
inline auto teacherOrder(const B&b,int at){
    auto p=reinterpret_cast<const individual::U*>(b.constData())+at;
    return std::make_tuple(individual::i16(p+4),individual::i16(p+2),individual::i16(p+6),teacherID(b,at));
}
inline B canonicalTeacher(B a){
    require(a.size()==18&&teacherID(a,0)>0&&teacherID(a,8)>0&&teacherID(a,0)!=teacherID(a,8),"invalid commitment identities");
    for(int at:{0,8}){auto p=reinterpret_cast<const individual::U*>(a.constData())+at;
        require(commitment::legalGoal({individual::i16(p+2),individual::i16(p+4),individual::i16(p+6)}),"invalid typed commitment");}
    int quota=individual::i16(reinterpret_cast<const individual::U*>(a.constData())+16);
    require(quota==400||quota==800,"invalid typed target quota");
    if(teacherOrder(a,8)<teacherOrder(a,0))a=a.mid(8,8)+a.left(8)+a.mid(16,2);
    return a;
}
struct VBelief{int rev=0,ee=1,ge=0;B raw,tag,peak;};
struct VRequest{Ticket t;char op;int value;B key,principal,source;}; // C clocks, R read, T teach, X withdraw, P propose.
struct VPrepared{VRequest request;B frame,candidate;bool historical=false;};
struct VResult{int w=0,b=0;B receipt;bool historical=false;};
struct VFault{std::array<int,8>witness{};};
struct VRecord{int seq,ow,nw,ob,nb,ee,ge;B key,op,principal,source,intent,candidate,raw,bd,peak,digest,parent;int value;};
struct Row{Revision r;B kind,key,payload,receipt;int impulse=0;};
struct Fault{std::array<int,8> witness{};};
// A short consistent read snapshot, never held while an actor subprocess is running.
struct ReadSnap{sqlite3*d;explicit ReadSnap(sqlite3*db):d(db){sql(d,"BEGIN");}~ReadSnap(){sqlite3_exec(d,"ROLLBACK",nullptr,nullptr,nullptr);}};
class World{
    QString path;const Geometry&geometry;History&legacy;Connection c;B asset,epoch;const VProfile* vprofile;
    sqlite3*d()const{return c.db();}
    B cfg()const{
        if(vprofile)return pack({vprofile->protocol(),vprofile->binding(),asset,legacy.read(1).digest,mount_world::roleSHA,mount_world::shapeSHA,vprofile->material,real(geometry.mass),vprofile->bodyId,number(96),"fixed-pose/wf1-gravity60-v1/plane-z1m"});
        return pack({rule,world,asset,legacy.read(1).digest,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,real(geometry.mass),body,number(96),"fixed-pose/wf1-gravity60-v1/plane-z1m"});}
    int limit()const{return vprofile?32:10;}
    bool v2()const{return vprofile&&vprofile->version==2;}
    B domain()const{return vprofile->domain();}
    B who(int b)const{if(!vprofile)return peer(b);require(b==1,"V01 private branch");return vprofile->owner();}
    B sid(int b)const{if(!vprofile)return session(b);require(b==1,"V01 private session");return vprofile->session();}
    B wid()const{return vprofile?vprofile->instance:world;}
    B bod()const{return vprofile?vprofile->bodyId:body;}
    B rawW(int id)const{if(id==1)return legacy.read(1).digest;Query q(d(),"SELECT digest FROM o9_events WHERE id=?");q.bind(1,id);require(q.row(),"missing W digest");return q.blob(0);}
    VBelief belief(int rev)const{
        require(vprofile&&rev>=0&&rev<=64,"invalid private revision");
        if(!rev){B raw=v2()?b2bytes(commitment::initial()):bbytes(individual::initial());return {0,1,0,raw,H({epoch,domain()+".B0",raw}),{}};}
        Query q(d(),"SELECT ee,ge,raw,bd,peak FROM v01_commit WHERE nb=? AND nb>ob");q.bind(1,rev);require(q.row(),"missing private revision");VBelief b{rev,int(q.number(0)),int(q.number(1)),q.blob(2),q.blob(3),q.blob(4)};require(!q.row(),"ambiguous private revision");if(v2())b2state(b.raw);else bstate(b.raw);return b;
    }
    VBelief liveB()const{return belief(int(scalar(d(),"SELECT coalesce(max(nb),0) FROM v01_commit")));}
    VRecord record(Query&q)const{return {int(q.number(0)),int(q.number(1)),int(q.number(2)),int(q.number(3)),int(q.number(4)),int(q.number(5)),int(q.number(6)),q.blob(7),q.blob(8),q.blob(9),q.blob(10),q.blob(11),q.blob(12),q.blob(13),q.blob(14),q.blob(15),q.blob(16),q.blob(17),int(q.number(18))};}
    VRecord forW(int id)const{Query q(d(),"SELECT * FROM v01_commit WHERE nw=? AND nw>ow");q.bind(1,id);require(q.row(),"missing composite physical receipt");auto r=record(q);require(!q.row(),"ambiguous composite W");return r;}
    B combinedHead()const{Query q(d(),"SELECT digest FROM v01_commit ORDER BY seq DESC LIMIT 1");return q.row()?q.blob(0):H({epoch,domain()+".commit-root"});}
    B intent(const VRequest&r)const{return pack({ticketMaterial(r.t),r.t.tag,B(1,r.op),number(r.value),r.principal,r.source,r.key});}
    B vPayload(const VRecord&r)const{return pack({domain()+".physical-intent",r.intent,sandbox::hash(r.candidate),sandbox::hash(r.raw),number(r.nb),r.op});}
    B newBTag(const VRecord&r,const VBelief&b)const{return H({epoch,b.tag,r.raw,rawW(r.ow),rawW(r.nw),r.key,r.op,r.source,r.peak,number(r.nb),number(r.ee),number(r.ge)});}
    B vReceipt(const VRecord&r,const B&wReceipt)const{return H({epoch,r.parent,number(r.seq),r.key,r.intent,sandbox::hash(r.candidate),rawW(r.ow),rawW(r.nw),wReceipt,number(r.ob),number(r.nb),r.bd,number(r.ee),number(r.ge),r.peak});}

    void active()const{require(legacy.head()==1&&legacy.read(1).state.bytes()==State{0,2.,0.,0.}.bytes(),"original history root changed");
        Query q(d(),"SELECT config,epoch FROM o9_contract WHERE id=1");require(q.row()&&q.blob(0)==cfg()&&q.blob(1)==epoch,"wrong active branch world");
        Query t(d(),"SELECT sql FROM sqlite_master WHERE name='o9_fence'");require(t.row()&&t.blob(0)=="CREATE TRIGGER o9_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O09 retired writer'); END","unfenced legacy writer");if(vprofile)verifyVSchema(d());}
    static int tip(sqlite3*c,int b,int gen){Query q(c,"SELECT max(id) FROM o9_events WHERE branch=? AND id<=?");q.bind(1,b);q.bind(2,gen);require(q.row(),"branch tip query");int v=int(q.number(0));return v?v:b==1?1:0;}
    B ticketMaterial(const Ticket&t)const{B out=pack({epoch,t.worldId,t.actor,t.bod,t.sessionId,t.root,t.parentDigest,number(t.branch),number(t.generation),number(t.head),number(t.tick)});
        if(vprofile){out+=pack({number(t.brev),t.bd,number(t.ee),number(t.ge)});}return out;}
    Ticket create(const Revision&p,int gen,int brev=-1)const{int br=int(p.branch);Ticket t{wid(),who(br),bod(),sid(br),legacy.read(1).digest,p.digest,{},br,gen,int(p.id),p.state.tick};
        if(vprofile){auto b=brev<0?liveB():belief(brev);t.brev=b.rev;t.bd=b.tag;t.ee=b.ee;t.ge=b.ge;}t.tag=H({ticketMaterial(t)});return t;}
    bool auth(const Ticket&t,int port,const B&principal)const{
        if(t.branch!=port||t.worldId!=wid()||t.actor!=principal||principal!=who(port)||t.sessionId!=sid(port)||t.bod!=bod()||t.root!=legacy.read(1).digest||
           t.head<1||t.head>limit()||t.generation<t.head||t.generation>generation()||t.head!=tip(d(),port,t.generation))return false;
        auto p=read(t.head).r;if(p.branch!=t.branch||p.digest!=t.parentDigest||p.state.tick!=t.tick)return false;
        if(vprofile){auto b=belief(t.brev);if(b.tag!=t.bd||b.ee!=t.ee||b.ge!=t.ge)return false;}
        return t.tag==H({ticketMaterial(t)});}
    B content(const Ticket&t,char kind,int change,const B&key)const{return pack({ticketMaterial(t),t.tag,B(1,kind),number(change),key});}
    B eTag(const Row&e,const Revision&p)const{return H({epoch,number(e.r.id),number(e.r.parent),number(e.r.branch),p.digest,e.kind,number(e.impulse),e.r.state.bytes(),e.key,e.payload});}
    B receipt(const Row&r,const Revision&p)const{double j=r.impulse/1000.,dp=geometry.mass*(r.r.state.v-p.state.v),work=.5*geometry.mass*(r.r.state.v*r.r.state.v-p.state.v*p.state.v);
        return H({epoch,r.r.digest,r.payload,real(j),real(dp),real(work)});}
    State next(const Revision&p,int generation,int branch,char type,int k)const{
        State s=p.state;
        if(vprofile){require(branch==1&&p.branch==1&&generation<=32&&((type=='C'&&k>p.state.tick&&k<=300)||(type=='J'&&(k==200||k==-200))),"invalid V01 typed physics");}
        else if(type=='F'){require(p.branch==1&&p.id==2&&p.state.tick==1&&branch==generation&&(branch==3||branch==4)&&k==0,"invalid bounded fork");}
        else if(type=='C'){require(branch==p.branch&&((branch==1&&p.id==1&&k==1)||(branch!=1&&((p.state.tick==1&&k==76&&read(int(p.id)).kind=="J")||(p.state.tick==76&&k==77)))),"invalid registered clock");}
        else{require(type=='J'&&(branch==3||branch==4)&&p.id==branch&&p.state.tick==1&&(k==200||k==-200),"zero/outside typed J or bad parent");}
        // One physical reducer for both profiles; the legacy profile's expression/order is unchanged.
        if(type=='C')s=p.state.at(k);else if(type=='J')s.v+=(k/1000.)/geometry.mass;
        require(geometry.gap(s)>1.3&&s.z+geometry.minLocal>1.,"unverified physical free-space scope");return s;}
    Row appendW(const Revision&p,int id,int br,char kind,int change,const B&key,const B&pay){
        auto state=next(p,id,br,kind,change);int j=kind=='J'?change:0;
        Row e{{id,p.id,br,state,{}},B(1,kind),key,pay,{},j};e.r.digest=eTag(e,p);e.receipt=receipt(e,p);
        Query q(d(),"INSERT INTO o9_events VALUES(?,?,?,?,?,?,?,?,?,?)");q.bind(1,id);q.bind(2,p.id);q.bind(3,br);q.bind(4,e.kind);q.bind(5,j);q.bind(6,state.bytes());q.bind(7,key);q.bind(8,pay);q.bind(9,e.r.digest);q.bind(10,e.receipt);q.row();return e;
    }
    B projection(const Ticket&t,B*source=nullptr)const{
        auto here=read(t.head),p=read(int(here.r.parent));require(here.kind=="C"&&p.r.branch==t.branch&&p.r.state.tick==t.tick-1,"invalid branch-specific exact source");
        auto r=view(geometry.distance(p.r.state,96,'M'));
        if(source){*source=H({epoch,t.tag,p.r.digest,here.r.digest,number(t.tick-1),number(t.tick),r});}return r;
    }
    bool vACL(const VRequest&r)const{
        if(!vprofile||r.t.branch!=1||!auth(r.t,1,vprofile->owner())||r.key.isEmpty()||r.key.size()>64||r.key=="root")return false;
        if(r.op=='C')return r.principal=="clock"&&r.source.isEmpty();
        if(r.op=='T')return r.principal=="teacher/"+vprofile->instance&&(v2()?!r.source.isEmpty():r.source.isEmpty());
        if(r.op=='X')return r.principal=="steward/"+vprofile->instance&&!r.source.isEmpty();
        if(r.op=='P')return r.principal==vprofile->owner()&&r.source.isEmpty()&&r.value==0;
        return r.op=='R'&&r.principal==vprofile->owner()&&!r.source.isEmpty()&&r.value==0;
    }
    bool dup(const VRequest&r,VResult&out)const{Query q(d(),"SELECT * FROM v01_commit WHERE request=?");q.bind(1,r.key);if(!q.row())return false;
        auto z=record(q);require(z.principal==r.principal&&z.intent==intent(r),"duplicate changed private material");out={z.nw,z.nb,z.digest,true};return true;}
    void checkCurrent(const VRequest&r)const{require(r.t.generation==generation()&&r.t.head==head(1)&&r.t.brev==liveB().rev&&r.t.bd==liveB().tag,"stale W/B cursor");}
    static B small(int x){B b(2,char(0));b[0]=char(unsigned(x)>>8);b[1]=char(x);return b;}
    static int shortAt(const B& x,int at){require(x.size()>=at+2,"short proposal cell");return individual::i16(reinterpret_cast<const individual::U*>(x.constData())+at);}
    B frame(const VRequest&r)const{
        if(r.op=='C'||r.op=='X')return {};
        if(r.op=='P'){
            if(v2()){auto s=b2state(belief(r.t.brev).raw);auto a=commitment::warm(s);
                if(!s[commitment::PH])require(a[1]==1||a[1]==4||((a[1]==2||a[1]==5)&&individual::get(a,individual::DEADLINE)==r.t.tick),"V02 calibration proposal not ready");
                else require((s[commitment::PH]==2&&r.t.tick==commitment::get(s,commitment::BRAKE))||
                    (s[commitment::PH]==1&&(s[commitment::NS]>0||r.t.tick==commitment::get(s,commitment::REST))),"V02 service proposal not ready");
                require(!commitment::needsFresh(s,r.t.tick),"fresh post-teaching R required for already-at-goal commitment");}
            return "P"+small(r.t.tick);}
        if(r.op=='T'){
            if(v2()){B raw=B::fromHex(r.source);require(raw.toHex()==r.source&&canonicalTeacher(raw)==raw&&shortAt(raw,16)==r.value,"invalid canonical commitment material");B sem=raw.mid(2,6)+raw.mid(10,6)+raw.mid(16,2);auto s=b2state(belief(r.t.brev).raw);
                require(commitment::teach(s,reinterpret_cast<const individual::U*>(sem.constData()),r.t.tick),"V02 teacher not in legal context");
                return "T"+sem;}
            require(r.value>=0&&r.value<=2000,"invalid typed goal");return "T"+small(r.value);}
        require(r.op=='R'&&r.t.tick>=1,"invalid sense tick");B src;auto p=projection(r.t,&src);require(src==r.source&&p[0]==char(world_observer::OK),"wrong/unknown legal sample");
        if(v2()){auto s=b2state(belief(r.t.brev).raw);auto w=read(r.t.head);auto prior=read(int(w.r.parent));auto a=commitment::warm(s);
            require(std::abs(w.r.state.v)<1e-12&&std::abs(prior.r.state.v)<1e-12&&
                (!(a[1]==3||a[1]==6||s[commitment::PH]==3)||(prior.kind=="J"&&prior.impulse!=0))&&
                commitment::sense(s,shortAt(p,1),r.t.tick),"V02 sample not legal in current stopped context");}
        return "R"+p+small(r.t.tick);
    }
    struct Change{B raw,peak;int ee,ge;char kind=0;int value=0;};
    Change transitionV2(const VRequest&r,const VBelief&b,const B&f,const B&candidate)const{
        auto s=b2state(b.raw);Change z{{},b.peak,b.ee,b.ge};
        if(r.op=='C'){require(candidate.isEmpty()&&r.value>r.t.tick&&r.value<=300&&commitment::clockAllowed(s,r.value),"clock crossed private brake/read horizon");z.kind='C';z.value=r.value;return z;}
        if(r.op=='R'){auto w=read(r.t.head);auto source=read(int(w.r.parent));require(std::abs(w.r.state.v)<1e-12&&std::abs(source.r.state.v)<1e-12,"not a true stopped local reading");
            auto a=commitment::warm(s);
            if(a[1]==3||a[1]==6||s[commitment::PH]==3)require(source.kind=="J"&&source.impulse!=0,"not actual post-brake revision");
            require(commitment::sense(s,shortAt(f,2),r.t.tick)&&candidate==b2bytes(s),"private V02 sample mismatch");
            if(a[1]==3)z.peak=r.source;}
        else if(r.op=='T'){require(b.ge==0&&f.size()==15&&std::abs(read(r.t.head).r.state.v)<1e-12&&commitment::teach(s,reinterpret_cast<const individual::U*>(f.constData())+1,r.t.tick)&&candidate==b2bytes(s),"not legal two-commitment teaching");++z.ge;}
        else if(r.op=='X'){require(r.source==b.peak&&!b.peak.isEmpty()&&candidate.isEmpty()&&commitment::revoke(s),"wrong V02 withdrawn source scope");z.peak.clear();++z.ee;}
        else{individual::Proposal p;auto before=s[commitment::PH];require(r.op=='P'&&commitment::propose(s,r.t.tick,p)&&candidate==B(1,char(p.kind))+small(p.j)+small(p.dwell)+b2bytes(s),"bad private V02 candidate");
            if(p.kind){require(p.j==200||p.j==-200,"zero/outside typed J");if(before==1)require(std::abs(read(r.t.head).r.state.v)<1e-12,"not a stopped service start");z.kind='J';z.value=p.j;}}
        z.raw=b2bytes(s);return z;
    }
    Change transition(const VRequest&r,const VBelief&b,const B&f,const B&candidate)const{
        if(v2())return transitionV2(r,b,f,candidate);
        auto s=bstate(b.raw);Change z{{},b.peak,b.ee,b.ge};
        if(r.op=='C'){require(candidate.isEmpty()&&r.value>r.t.tick&&r.value<=300&&(!individual::get(s,individual::PENDING)||r.value<=individual::get(s,individual::DEADLINE)),"clock crossed private brake horizon");
            z.kind='C';z.value=r.value;return z;}
        if(r.op=='R'){require(individual::sense(s,shortAt(f,2),r.t.tick)&&candidate==bbytes(s),"private sample projection mismatch");if(s[1]==4)z.peak=r.source;}
        else if(r.op=='T'){require(b.ge==0&&individual::teach(s,r.value)&&candidate==bbytes(s),"not one legal teacher value");++z.ge;}
        else if(r.op=='X'){require(r.source==b.peak&&!b.peak.isEmpty()&&candidate.isEmpty()&&individual::revoke(s),"wrong revoked source scope");z.peak.clear();++z.ee;}
        else{individual::Proposal p;require(r.op=='P'&&individual::propose(s,r.t.tick,p)&&candidate==B(1,char(p.kind))+small(p.j)+small(p.dwell)+bbytes(s),"bad private action candidate");
            if(p.kind){require(p.j==200||p.j==-200,"zero/outside typed J");z.kind='J';z.value=p.j;}}
        z.raw=bbytes(s);return z;
    }
    void verifyRecord(const VRecord&r,const B&prev,int ow,int ob)const{
        require(r.ow==ow&&r.ob==ob&&r.parent==prev&&r.op.size()==1&&r.seq>0,"composite sequence mismatch");
        auto p=read(ow).r;auto t=create(p,ow,ob);
        VRequest req{t,r.op[0],r.value,r.key,r.principal,r.source};require(vACL(req)&&r.intent==intent(req),"historical private authorization");
        auto b=belief(ob);auto z=transition(req,b,frame(req),r.candidate);
        require(r.nb==ob+int(!z.raw.isEmpty())&&r.ee==z.ee&&r.ge==z.ge&&r.peak==z.peak&&r.raw==z.raw&&r.nw==ow+int(z.kind!=0),"replay W/B advancement mismatch");
        B wr;
        if(z.kind){auto w=read(r.nw);require(w.kind==B(1,z.kind)&&w.key==r.key&&w.payload==vPayload(r)&&(z.kind=='C'?w.r.state.tick==z.value:w.impulse==z.value),"replay typed action/clock mismatch");wr=w.receipt;}
        require(r.bd==(z.raw.isEmpty()?b.tag:newBTag(r,b))&&r.digest==vReceipt(r,wr),"composite receipt hash mismatch");
    }
public:
    static void verifyVSchema(sqlite3* db){
        require(scalar(db,"SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN('history','o9_contract','o9_events','v01_commit')")==4&&scalar(db,"SELECT count(*) FROM history")==1,"foreign V01 schema");
        const std::array<std::pair<B,B>,8> fences{{
            {"o9_fence","CREATE TRIGGER o9_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O09 retired writer'); END"},
            {"o9_fence_u","CREATE TRIGGER o9_fence_u BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END"},
            {"o9_fence_d","CREATE TRIGGER o9_fence_d BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END"},
            {"o9_append","CREATE TRIGGER o9_append BEFORE INSERT ON o9_events WHEN NOT EXISTS(SELECT 1 FROM o9_contract WHERE id=1) OR NEW.id!=coalesce((SELECT max(id) FROM o9_events),1)+1 OR NEW.parent>=NEW.id OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O09 invalid global successor'); END"},
            {"o9_tail_u","CREATE TRIGGER o9_tail_u BEFORE UPDATE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END"},
            {"o9_tail_d","CREATE TRIGGER o9_tail_d BEFORE DELETE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END"},
            {"v01_immutable_u","CREATE TRIGGER v01_immutable_u BEFORE UPDATE ON v01_commit BEGIN SELECT RAISE(ABORT,'V01 append only'); END"},
            {"v01_immutable_d","CREATE TRIGGER v01_immutable_d BEFORE DELETE ON v01_commit BEGIN SELECT RAISE(ABORT,'V01 append only'); END"}}};
        // name in sqlite_master is TEXT; explicit CAST compares the bound canonical blob.
        for(auto& x:fences){Query q(db,"SELECT sql FROM sqlite_master WHERE CAST(name AS BLOB)=?");q.bind(1,x.first);require(q.row()&&q.blob(0)==x.second,"unfenced V01 history");}
        Query q(db,"SELECT sql FROM sqlite_master WHERE name='v01_sequence'");require(q.row()&&q.blob(0)=="CREATE TRIGGER v01_sequence BEFORE INSERT ON v01_commit WHEN NEW.seq!=coalesce((SELECT max(seq) FROM v01_commit),0)+1 BEGIN SELECT RAISE(ABORT,'V01 receipt order'); END","unfenced V01 sequence");
    }
    static B binding(){return H({rule,world,mount_world::roleSHA,mount_world::shapeSHA,mount_world::matSHA,body,"96/1m/world-z/Gravity60.v1"});}
    World(QString p,const Geometry&g,History&h,const VProfile* vp=nullptr):path(std::move(p)),geometry(g),legacy(h),c(path,false),vprofile(vp){
        require(g2_mass::canon(g.mesh)==mount_world::shapeSHA&&g.mass==(vprofile?vprofile->density:400)*sandbox::integrate(g.mesh,1.,1.).volume&&(!vprofile||((vprofile->density==400||vprofile->density==800)&&(vprofile->version==1||vprofile->version==2))),"not the licensed authored derivative");
        Query q(d(),"SELECT payload FROM history WHERE id=1");require(q.row(),"missing original native root");asset=q.blob(0);
        require(asset==sandbox::hash(sandbox::Gravity60::prefix()+(vprofile?vprofile->binding():binding())+State{0,2.,0.,0.}.bytes()),"wrong registered root");epoch=H({cfg()});if(vprofile){sql(d(),"PRAGMA max_page_count=64");require(scalar(d(),"PRAGMA page_size")<=4096&&scalar(d(),"PRAGMA max_page_count")==64,"V01 database bound");}}
    void activate(){Tx tx(d());require(legacy.head()==1&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")==1,"not fresh world");
        sql(d(),"CREATE TABLE o9_contract(id INTEGER PRIMARY KEY,config BLOB NOT NULL,epoch BLOB NOT NULL);"
                "CREATE TABLE o9_events(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,branch INTEGER NOT NULL,kind BLOB NOT NULL,milliJ INTEGER NOT NULL,state BLOB NOT NULL,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,digest BLOB NOT NULL,receipt BLOB NOT NULL);"
                "CREATE TRIGGER o9_fence BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'O09 retired writer'); END;"
                "CREATE TRIGGER o9_fence_u BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END;"
                "CREATE TRIGGER o9_fence_d BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT,'O09 frozen original'); END;"
                "CREATE TRIGGER o9_append BEFORE INSERT ON o9_events WHEN NOT EXISTS(SELECT 1 FROM o9_contract WHERE id=1) OR NEW.id!=coalesce((SELECT max(id) FROM o9_events),1)+1 OR NEW.parent>=NEW.id OR EXISTS(SELECT 1 FROM history WHERE request=NEW.request) BEGIN SELECT RAISE(ABORT,'O09 invalid global successor'); END;"
                "CREATE TRIGGER o9_tail_u BEFORE UPDATE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END;"
                "CREATE TRIGGER o9_tail_d BEFORE DELETE ON o9_events BEGIN SELECT RAISE(ABORT,'O09 immutable successor'); END;");
        Query q(d(),"INSERT INTO o9_contract VALUES(1,?,?)");q.bind(1,cfg());q.bind(2,epoch);q.row();
        if(vprofile){sql(d(),"CREATE TABLE v01_commit(seq INTEGER PRIMARY KEY,ow INTEGER NOT NULL,nw INTEGER NOT NULL,ob INTEGER NOT NULL,nb INTEGER NOT NULL,ee INTEGER NOT NULL,ge INTEGER NOT NULL,request BLOB UNIQUE NOT NULL,op BLOB NOT NULL,principal BLOB NOT NULL,source BLOB NOT NULL,intent BLOB NOT NULL,candidate BLOB NOT NULL,raw BLOB NOT NULL,bd BLOB NOT NULL,peak BLOB NOT NULL,digest BLOB NOT NULL,parent BLOB NOT NULL,value INTEGER NOT NULL);"
            "CREATE TRIGGER v01_immutable_u BEFORE UPDATE ON v01_commit BEGIN SELECT RAISE(ABORT,'V01 append only'); END;"
            "CREATE TRIGGER v01_immutable_d BEFORE DELETE ON v01_commit BEGIN SELECT RAISE(ABORT,'V01 append only'); END;"
            "CREATE TRIGGER v01_sequence BEFORE INSERT ON v01_commit WHEN NEW.seq!=coalesce((SELECT max(seq) FROM v01_commit),0)+1 BEGIN SELECT RAISE(ABORT,'V01 receipt order'); END;");
            sql(d(),"PRAGMA max_page_count=64");}
        active();tx.commit();}
    int generation()const{active();return int(scalar(d(),"SELECT coalesce(max(id),1) FROM o9_events"));}
    int head(int b)const{who(b);return tip(d(),b,generation());}
    Row read(int id)const{
        require(id>=1&&id<=limit(),"bounded revision count");if(id==1)return {legacy.read(1),"R","root",{}, {},0};
        Query q(d(),"SELECT parent,branch,kind,milliJ,state,request,payload,digest,receipt FROM o9_events WHERE id=?");q.bind(1,id);require(q.row(),"missing revision");
        int pa=int(q.number(0)),br=int(q.number(1));B kind=q.blob(2);int j=int(q.number(3));QDataStream in(q.blob(4));auto state=sandbox::Gravity60::decode(in);
        require(pa>=1&&pa<id&&kind.size()==1&&in.status()==QDataStream::Ok&&state.bytes()==q.blob(4),"invalid row codec");auto p=read(pa).r;
        require(tip(d(),int(p.branch),id-1)==pa,"not actual branch parent at commit generation");
        int k=kind=="C"?state.tick:kind=="F"?0:j;
        auto expected=next(p,id,br,kind[0],k);Row e{{id,pa,br,state,q.blob(7)},kind,q.blob(5),q.blob(6),q.blob(8),j};
        require((kind=="J"?j!=0:j==0)&&state.bytes()==expected.bytes()&&e.payload==(vprofile?vPayload(forW(id)):content(create(p,id-1),kind[0],k,e.key))&&e.r.digest==eTag(e,p)&&e.receipt==receipt(e,p),"typed state, receipt or ancestry replay mismatch");return e;}
    Ticket ticket(int b,const B&principal)const{ReadSnap snapshot(d());require(principal==who(b),"unregistered actor port");auto gen=generation(),id=head(b);require(id>0,"unborn branch");return create(read(id).r,gen);}
    int submit(int port,const B&principal,const Ticket&t,char kind,int change,const B&key,const std::function<int(int)>&actor,Fault*fail=nullptr){
        require(!vprofile,"legacy external cue cannot operate V01");const B pay=content(t,kind,change,key);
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
        const int gen=generation(),id=gen+1;auto p=read(t.head).r;int br=kind=='F'?id:port;require(kind!='J'||j==change,"bad committed cue");appendW(p,id,br,kind,change,key,pay);read(id);
        if(fail){Connection ro(path,true);auto getGen=[](sqlite3*p){return int(scalar(p,"SELECT coalesce(max(id),1) FROM o9_events"));};int outer=getGen(ro.db());
            Query in(d(),"SELECT count(*) FROM o9_events WHERE request=? AND length(receipt)=64");in.bind(1,key);require(in.row(),"tentative receipt");Query ext(ro.db(),"SELECT count(*) FROM o9_events WHERE request=?");ext.bind(1,key);require(ext.row(),"exterior receipt");
            fail->witness={generation(),head(3),head(4),outer,tip(ro.db(),3,outer),tip(ro.db(),4,outer),int(in.number(0)),int(ext.number(0))};
            require(fail->witness==std::array<int,8>{5,5,4,4,3,4,1,0}&&scalar(ro.db(),"SELECT count(*) FROM o9_events WHERE kind=X'4a'")==0,"uncommitted authority split");throw std::runtime_error("injected branch action before commit");}
        tx.commit();return id;}
    VBelief currentBelief()const{require(vprofile,"not the V01 profile");return liveB();}
    void verifyV()const{
        require(vprofile,"not V01 profile");active();
        int w=1,b=0,seq=0;B prev=H({epoch,domain()+".commit-root"});
        Query q(d(),"SELECT * FROM v01_commit ORDER BY seq");while(q.row()){
            auto r=record(q);require(r.seq==++seq,"receipt sequence");verifyRecord(r,prev,w,b);w=r.nw;b=r.nb;prev=r.digest;}
        require(w==generation()&&b==liveB().rev&&prev==combinedHead(),"inconsistent current W/B heads");
    }
    VPrepared prepare(const VRequest&r,const std::function<B(const B&)>&actor){
        B f;VBelief b;
        {ReadSnap snap(d());require(vACL(r),"wrong V01 scope/owner");VResult old;if(dup(r,old))return {r,{}, {},true};
            checkCurrent(r);b=belief(r.t.brev);f=frame(r);}
        // No transaction is open while an individual is thinking.
        B a=f.isEmpty()?B():actor(f);transition(r,b,f,a);return {r,f,a,false};
    }
    VResult submit(const VPrepared&prep,VFault*fail=nullptr){
        const auto&r=prep.request;Tx tx(d());require(vACL(r),"wrong V01 scope/owner");VResult old;
        if(dup(r,old)){tx.commit();return old;}
        require(!prep.historical,"unknown historical request");checkCurrent(r);auto b=belief(r.t.brev);auto f=frame(r);require(f==prep.frame,"changed current observation");
        auto z=transition(r,b,f,prep.candidate);
        VRecord v{int(scalar(d(),"SELECT count(*) FROM v01_commit"))+1,r.t.head,r.t.head+int(z.kind!=0),b.rev,b.rev+int(!z.raw.isEmpty()),z.ee,z.ge,r.key,B(1,r.op),r.principal,r.source,intent(r),prep.candidate,z.raw,{},z.peak,{},combinedHead(),r.value};
        require(v.nb<=64&&v.nw<=limit()&&v.seq<=80,"bounded composite history");B wr;
        if(z.kind){auto e=appendW(read(v.ow).r,v.nw,1,z.kind,z.value,r.key,vPayload(v));wr=e.receipt;}
        v.bd=z.raw.isEmpty()?b.tag:newBTag(v,b);v.digest=vReceipt(v,wr);
        Query q(d(),"INSERT INTO v01_commit VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)");int col=1;for(int x:{v.seq,v.ow,v.nw,v.ob,v.nb,v.ee,v.ge})q.bind(col++,x);
        for(const auto&x:{v.key,v.op,v.principal,v.source,v.intent,v.candidate,v.raw,v.bd,v.peak,v.digest,v.parent})q.bind(col++,x);
        q.bind(col,v.value);q.row();
        verifyRecord(v,v.parent,v.ow,v.ob);
        if(fail){require(z.kind=='J',"fault must follow real attempted J");Connection ro(path,true);auto rdb=ro.db();Query ext(rdb,"SELECT count(*) FROM v01_commit WHERE request=?");ext.bind(1,r.key);require(ext.row(),"outside receipt");
            Query in(d(),"SELECT count(*) FROM v01_commit WHERE request=?");in.bind(1,r.key);require(in.row(),"inside receipt present");
            fail->witness={generation(),liveB().rev,int(scalar(d(),"SELECT count(*) FROM v01_commit")),int(in.number(0)),int(scalar(rdb,"SELECT coalesce(max(id),1) FROM o9_events")),int(scalar(rdb,"SELECT coalesce(max(nb),0) FROM v01_commit")),int(scalar(rdb,"SELECT count(*) FROM v01_commit")),int(ext.number(0))};
            require(fail->witness==std::array<int,8>{v.nw,v.nb,v.seq,1,v.ow,v.ob,v.seq-1,0},"non-atomic W/B receipt visibility");throw std::runtime_error("injected V01 composite before commit");}
        tx.commit();return {v.nw,v.nb,v.digest,false};
    }
    B observe(int port,const B&principal,const Ticket&t,int&count,B*source=nullptr)const{
        ReadSnap snapshot(d());if(!auth(t,port,principal)||t.generation!=generation()||t.head!=head(port)||(!vprofile&&(port==1||t.tick!=77))||(vprofile&&(t.tick<1||t.brev!=liveB().rev)))return world_observer::packet(world_observer::DENY);
        if(vprofile){try{auto r=projection(t,source);++count;return r;}catch(const std::runtime_error&){return world_observer::packet(world_observer::DENY);}}
        ++count;return projection(t,source);}
};
}
