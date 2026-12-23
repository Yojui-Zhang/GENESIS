#include "branching_mount_world.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
#include <optional>
#include <deque>
#include <sys/stat.h>
#include <unistd.h>
using namespace fork_world;using J=QJsonObject;using A=QJsonArray;
QString st(const B&x){return QString::fromLatin1(x);}
B word(const J&q,const char*k){return q[k].toString().toLatin1();}
B short2(int x){B b(2,0);b[0]=char(unsigned(x)>>8);b[1]=char(x);return b;}
B Hmat="674ee20bcbafeb6d44b83b661a9f7c87e7abf34ab127a47255f567108da15e0d";
B teacherPacket(const J&cmd){
    require(cmd["goals"].isArray()&&cmd["goals"].toArray().size()==2,"typed V02 commitments");
    auto exact=[&](const J&v,const char*field,int lo,int hi){auto x=v[field];require(x.isDouble()&&x.toDouble()==x.toInt()&&x.toInt()>=lo&&x.toInt()<=hi,"invalid typed commitment value");return x.toInt();};
    B payload;for(auto item:cmd["goals"].toArray()){require(item.isObject(),"invalid commitment object");auto g=item.toObject();
        payload+=short2(exact(g,"id",1,65535))+short2(exact(g,"goal",600,1200))+short2(exact(g,"deadline",1,300))+short2(exact(g,"value",1,1000));}
    payload+=short2(exact(cmd,"quota",400,800));canonicalTeacher(payload);return payload;
}

bool tracing=false;int attempts=0,fences=0;
int trace(unsigned k,void*,void*,void*x){if(tracing&&k==SQLITE_TRACE_STMT&&x){B s(static_cast<char*>(x));if(s.startsWith("INSERT INTO history VALUES"))++attempts;if(s.startsWith("-- TRIGGER o9_fence"))++fences;}return 0;}
int regTrace(sqlite3*d,char**,const sqlite3_api_routines*){sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace,nullptr);return SQLITE_OK;}
class Actor {
    QProcess p;int pid_=0;A&logs;
    void send(const B&a){require(p.write(a)==a.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"individual IPC send");}
    B receive(int n){B out;while(out.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"individual IPC receive");out+=p.read(n-out.size());}return out;}
    void log(const B&in,const B&out){logs.append(J{{"pid",pid_},{"in",st(in.toHex())},{"out",st(out.toHex())}});}
public:
    Actor(const char*exe,A&l,const QStringList&args={}):logs(l){QProcessEnvironment env;env.insert("LC_ALL","C");p.setProcessEnvironment(env);p.setWorkingDirectory("/");p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setArguments(args);p.start();require(p.waitForStarted(3000),"genuine person startup");pid_=int(p.processId());require(pid_>0&&pid_!=getpid(),"genuine separate PID");}
    B call(const B&in,int n){send(in);B out=receive(n);log(in,out);return out;}
    void ack(bool yes){B a(1,yes?1:0);send(a);log(a,{});}
    int pid()const{return pid_;}
    void close(){p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitCode()==0&&p.exitStatus()==QProcess::NormalExit&&p.readAllStandardError().isEmpty()&&p.readAllStandardOutput().isEmpty(),"person did not actually exit");}
    ~Actor(){if(p.state()!=QProcess::NotRunning){p.kill();p.waitForFinished();}}
};
VProfile material(const QString&file,const B&label,const B&instance){
    require(fileHash(file)==Hmat&&!instance.isEmpty()&&instance.size()<=48,"unlicensed new material or instance");QFile f(file);require(f.open(QIODevice::ReadOnly),"authored source");
    auto j=QJsonDocument::fromJson(f.readAll()).object();auto m=j["labels"].toObject()[st(label)].toObject();
    require(j["schema"]=="I2.V01.authored-uniform-body.v1"&&word(j,"role")==mount_world::roleSHA&&word(j,"shape")==mount_world::shapeSHA&&word(j,"geometry_receipt")==mount_world::geomReport&&word(j,"source_geometry_material")==mount_world::matSHA&&j["original_material_mass"]=="UNKNOWN"&&j["meters_per_model_unit"].toInt()==1,"wrong authored geometry binding");
    int density=m["density_kg_m3"].toInt();require((label=="uniform-400"&&density==400)||(label=="uniform-800"&&density==800),"invalid authored body");return {instance,word(m,"body"),Hmat,density};
}
void preflight(const QString&db,const B&binding,bool v){
    require(QFileInfo(db).isFile()&&!QFileInfo(db).isSymLink(),"missing closed world");
    Connection ro(db,true);auto d=ro.db();if(v)World::verifyVSchema(d);else require(scalar(d,"SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN('history','o9_contract','o9_events')")==3&&scalar(d,"SELECT count(*) FROM sqlite_master WHERE name='v01_commit'")==0,"foreign legacy profile");
    auto init=State{0,2.,0.,0.}.bytes();B asset=sandbox::hash(sandbox::Gravity60::prefix()+binding+init);
    Query a(d,"SELECT parent,branch,state,request,payload,digest FROM history WHERE id=1");
    require(scalar(d,"SELECT count(*) FROM history")==1&&a.row()&&a.number(0)==0&&a.number(1)==1&&a.blob(2)==init&&a.blob(3)=="root"&&a.blob(4)==asset&&
        a.blob(5)==sandbox::hash(asset+"1/0/1"+init+sandbox::hash("root")+sandbox::hash(asset))&&scalar(d,"SELECT count(*) FROM o9_contract")==1,"wrong root profile");
}
J token(const VRequest&r){const auto&t=r.t;return {{"world",st(t.worldId)},{"owner",st(t.actor)},{"body",st(t.bod)},{"session",st(t.sessionId)},{"root",st(t.root)},{"parent",st(t.parentDigest)},{"tag",st(t.tag)},{"branch",t.branch},{"gen",t.generation},{"head",t.head},{"tick",t.tick},{"brev",t.brev},{"ee",t.ee},{"ge",t.ge},{"bd",st(t.bd)},{"operation",QString(QChar(r.op))},{"value",r.value},{"key",st(r.key)},{"principal",st(r.principal)},{"source",st(r.source)}};}
VRequest parseToken(const J&q){
    B k=word(q,"operation");require(k.size()==1,"typed replay token");
    Ticket t{word(q,"world"),word(q,"owner"),word(q,"body"),word(q,"session"),word(q,"root"),word(q,"parent"),word(q,"tag"),q["branch"].toInt(),q["gen"].toInt(),q["head"].toInt(),q["tick"].toInt(),q["brev"].toInt(),q["ee"].toInt(),q["ge"].toInt(),word(q,"bd")};
    return {t,k[0],q["value"].toInt(),word(q,"key"),word(q,"principal"),word(q,"source")};
}
J snapshot(World&w,const VProfile&vp){
    auto t=w.ticket(1,vp.owner());auto b=w.currentBelief();auto p=w.read(t.head).r;
    return {{"W",t.head},{"Wgen",t.generation},{"tick",t.tick},{"Wdigest",st(t.parentDigest)},{"B",t.brev},{"Bdigest",st(t.bd)},{"evidence_epoch",t.ee},{"goal_epoch",t.ge},{"private",st(b.raw.toHex())},
            {"peak",st(b.peak)},{"z",p.state.z},{"v",p.state.v},{"g",p.state.g}};
}
J run(const QString&db,const QString&assetRoot,const QString&oldMat,const QString&geo,const QString&mat,const char*exe,const J&q){
    auto vp=material(mat,word(q,"material"),word(q,"instance"));
    if(q.contains("profile")){require(q["profile"]=="V01"||q["profile"]=="V02","unknown explicit profile");vp.version=q["profile"]=="V02"?2:1;}
    const bool v2=vp.version==2;const int bsize=v2?96:40;
    bool create=q["create"].toBool();require(q["create"].isBool()&&q["ops"].isArray(),"typed batch");
    if(create)require(!QFileInfo::exists(db)&&!QFileInfo(db).isSymLink(),"existing V01 path");else preflight(db,vp.binding(),true);
    // Use the exact certified O07 native geometry loader once before qualifying the new authored density.
    auto geometry=Geometry::load(assetRoot,oldMat,geo,mount_world::roleSHA,mount_world::matSHA);geometry.mass=vp.density*geometry.volume;
    History legacy(db,vp.binding(),State{0,2.,0.,0.});World w(db,geometry,legacy,&vp);
    if(create){w.activate();}w.verifyV();
    A wires,ops;std::unique_ptr<Actor> person;std::optional<VPrepared> staged;std::map<B,VRequest> prior;bool mustStop=false;
    J out{{"writer_pid",int(getpid())},{"mass",geometry.mass},{"volume",geometry.volume},{"min_local",geometry.minLocal},{"sleeve_top",geometry.sleeveTop},{"profile",st(vp.binding())},{"initial",snapshot(w,vp)}};
    auto actor=[&](const B&frame){require(bool(person),"individual not resident");return person->call(frame,frame[0]=='P'?5+bsize:bsize);};
    std::deque<J> queue;for(const auto&o:q["ops"].toArray())queue.push_back(o.toObject());
    int processed=0;
    auto nextOps=[&](const std::vector<J>&x){for(auto i=x.rbegin();i!=x.rend();++i)queue.push_front(*i);};
    while(!queue.empty()){
        require(++processed<=100,"bounded typed batch operations");J cmd=queue.front();queue.pop_front();B k=word(cmd,"op"),key=word(cmd,"key");J result{{"op",st(k)},{"key",st(key)},{"before",snapshot(w,vp)},{"success",true}};
        try{
            require(!mustStop||k=="stop"||(k=="submit-prepared"&&staged.has_value()),"revoked resident must exit/rebind");
            if(k=="serve-next"||k=="fault-serve-next"){
                require(v2&&person&&!staged,"V02 serve-next requires resident ready person");
                auto b=b2state(w.currentBelief().raw);
                require(b[commitment::PH]==1&&!commitment::pending(b),"V02 serve-next requires ready service phase");
            }
            if(k=="boot"){require(!person&&!staged,"individual already resident");person=std::make_unique<Actor>(exe,wires,v2?QStringList{"v02"}:QStringList{});require(person->call("B"+w.currentBelief().raw,1)==B(1,1),"bad private resume");result["born_pid"]=person->pid();}
            else if(k=="stop"){require(person&&!staged,"unresolved private candidate");result["exited_pid"]=person->pid();person->close();person.reset();mustStop=false;}
            else if(k=="inspect"){w.verifyV();}
            else if(k=="finish-service"){
                require(v2&&person&&!staged,"V02 finish-service requires resident individual");auto b=b2state(w.currentBelief().raw);
                require(b[commitment::PH]==4||(b[commitment::PH]==1&&b[commitment::LEGS]>0&&commitment::get(b,commitment::G)>0),"V02 finish-service requires closed state or completed service leg");
                int end=cmd["tick"].toInt();require(cmd["tick"].isDouble()&&cmd["tick"].toDouble()==end&&end<=300&&end>=w.ticket(1,vp.owner()).tick,"invalid service closure horizon");
                if(b[commitment::PH]==4){nextOps({J{{"op","clock-until"},{"key",st(key+"-end")},{"tick",end}}});result["more"]=false;}
                else if(b[commitment::PH]==1&&commitment::reward(b,b[commitment::DONE])>=commitment::get(b,commitment::G)){
                    nextOps({J{{"op","propose"},{"key",st(key+"-close")}},J{{"op","clock-until"},{"key",st(key+"-end")},{"tick",end}}});result["more"]=false;
                }else {require(b[commitment::PH]==1,"service leg not stopped");result["more"]=true;}
            }
            else if(k=="legacy-fence"){
                tracing=true;try{legacy.submit("legitimate-old-v1",1,1,1);}catch(const std::runtime_error&){tracing=false;require(attempts==1&&fences==1,"not true legacy SQL rejection");result["legacy_insert_attempts"]=attempts;result["legacy_trigger_hits"]=fences;throw std::runtime_error("retired legacy writer fenced");}
                tracing=false;throw std::runtime_error("OLD WRITER BROKE FENCE");}
            else if(k=="legacy-profile"){
                try{preflight(db,World::binding(),false);}catch(const std::runtime_error&e){require(B(e.what())=="foreign legacy profile"||B(e.what())=="wrong root profile","unexpected legacy preflight failure");result["legacy_profile_denied"]=true;throw std::runtime_error("incompatible legacy profile refused");}
                throw std::runtime_error("OLD PROFILE ACCEPTED V01");}
            else if(k=="other-profile"){
                auto other=vp;other.version=v2?1:2;
                bool rejected=false;try{preflight(db,other.binding(),true);}catch(const std::runtime_error&e){require(B(e.what())=="wrong root profile","unexpected cross-profile preflight failure");rejected=true;}
                require(rejected,"cross-profile accepted");throw std::runtime_error("incompatible private profile refused");}
            else if(k=="conflict-commitments"){
                require(v2&&cmd["token"].isObject(),"typed historical V02 conflict");
                auto r=parseToken(cmd["token"].toObject());require(r.op=='T',"historical teacher required");
                const auto old=r.source;auto packet=canonicalTeacher(teacherPacket(cmd));r.source=packet.toHex();
                r.value=individual::i16(reinterpret_cast<const individual::U*>(packet.constData())+16);
                require(old!=r.source,"must change lawful teacher material");result["request_token"]=token(r);
                auto p=w.prepare(r,[&](const B&)->B{throw std::runtime_error("conflict produced actor");});w.submit(p);
                throw std::runtime_error("changed teacher material was accepted");
            }
            else if(k=="duplicate"||k=="conflict"||k=="replay-exact"){
                VRequest r;if(k=="replay-exact")r=parseToken(cmd["token"].toObject());else{require(prior.count(word(cmd,"of")),"unknown prior request");r=prior.at(word(cmd,"of"));}if(k=="conflict")++r.value;
                auto p=w.prepare(r,[&](const B&)->B{throw std::runtime_error("duplicate produced actor");});auto z=w.submit(p);
                require(z.historical,"not a historical receipt");result["receipt"]=st(z.receipt);result["historical"]=true;}
            else if(k=="submit-prepared"){
                require(staged.has_value()&&person,"no stale candidate");try{auto z=w.submit(*staged);person->ack(true);staged.reset();result["receipt"]=st(z.receipt);}
                catch(...){person->ack(false);staged.reset();throw;}}
            else{
                auto t=w.ticket(1,vp.owner());VRequest r{t,'P',0,key,vp.owner(),{}};
                if(k=="clock"||k=="clock-until"||k=="follow-deadline"||(v2&&k=="clock-lag")){
                    r.op='C';r.principal="clock";r.value=k=="follow-deadline"?(v2?commitment::deadline(b2state(w.currentBelief().raw)):individual::get(bstate(w.currentBelief().raw),individual::DEADLINE)):k=="clock-lag"?t.tick+1:cmd["tick"].toInt();
                    if(k=="clock-until"&&r.value==t.tick){result["already_at_tick"]=true;result["after"]=snapshot(w,vp);ops.append(result);continue;}
                }
                else if(k=="sense"||k=="sense-only"
#ifdef V01_DISJOINT_UNIT
                    ||k=="wrong-source"
#endif
                ){
                    B src;int count=0;auto raw=w.observe(1,vp.owner(),t,count,&src);result["packet"]=st(raw.toHex());result["source"]=st(src);result["projection_count"]=count;
                    require(count==1&&raw[0]==char(world_observer::OK),"no legal new sample");if(k=="sense-only"){result["after"]=snapshot(w,vp);ops.append(result);continue;}
                    r.op='R';r.source=src;
#ifdef V01_DISJOINT_UNIT
                    if(k=="wrong-source")r.source=B(64,'0');
#endif
                }else if(k=="teach-commitments"){
                    require(v2&&person,"typed V02 teacher");
                    B payload=teacherPacket(cmd);
                    Actor teacher(exe,wires,{"teacher2"});B supplied=teacher.call(payload,18);result["teacher_pid"]=teacher.pid();teacher.close();
                    require(supplied==payload,"external teacher did not supply its terms");
                    B canonical=canonicalTeacher(supplied);r.op='T';r.principal="teacher/"+vp.instance;
                    r.source=canonical.toHex();r.value=individual::i16(reinterpret_cast<const individual::U*>(canonical.constData())+16);
                }else if(k=="teach"){
                    require(!v2&&person&&cmd["goal"].isDouble()&&cmd["goal"].toDouble()==cmd["goal"].toInt(),"typed teacher");r.op='T';r.principal="teacher/"+vp.instance;
                    Actor teacher(exe,wires,{"teacher"});B supplied=teacher.call(short2(cmd["goal"].toInt()),2);result["teacher_pid"]=teacher.pid();teacher.close();r.value=individual::i16(reinterpret_cast<const individual::U*>(supplied.constData()));}
                else if(k=="revoke"){r.op='X';r.principal="steward/"+vp.instance;r.source=w.currentBelief().peak;}
                else if(k=="bad-scope"){r.principal="other-owner";}
                else require(k=="propose"||k=="prepare"||k=="fault-propose"||(v2&&(k=="serve-next"||k=="fault-serve-next"))
#ifdef V01_DISJOINT_UNIT
                    ||k=="forge-zero"
#endif
                    ,"unknown typed operation");
                auto p=w.prepare(r,actor);require(!p.historical,"unexpected duplicate");prior[r.key]=r;
#ifdef V01_DISJOINT_UNIT
                if(k=="forge-zero"){require(p.candidate.size()==5+bsize&&p.candidate[0]==char(1)&&person,"unit expects actual nonzero proposal");p.candidate[1]=p.candidate[2]=0;
                    try{w.submit(p);}catch(...){person->ack(false);throw;}throw std::runtime_error("FORGED ZERO COMMITTED");}
#endif
                if(k=="prepare"){require(!staged&&person,"pending candidate");staged=p;result["prepared"]=true;}
                else{
                    VResult z;
                    if(k=="fault-propose"||k=="fault-serve-next"){
                        VFault fault;auto old=snapshot(w,vp);
                        bool failed=false;try{w.submit(p,&fault);}catch(const std::runtime_error&e){require(B(e.what())=="injected V01 composite before commit","unexpected fault");failed=true;}
                        require(failed&&old==snapshot(w,vp),"fault escaped atomic rollback");A a;for(auto x:fault.witness)a.append(x);result["rollback_witness"]=a;result["rollback_preserved"]=true;z=w.submit(p);
                    }else{try{z=w.submit(p);}catch(...){if(!p.frame.isEmpty())person->ack(false);throw;}}
                    if(!p.frame.isEmpty())person->ack(true);
                    result["receipt"]=st(z.receipt);result["historical"]=z.historical;result["request_token"]=token(r);if(r.op=='X'&&person)mustStop=true;
                    if(r.op=='P'){result["proposal_kind"]=int(uint8_t(p.candidate[0]));result["proposal_J_mNs"]=individual::i16(reinterpret_cast<const individual::U*>(p.candidate.constData())+1);result["proposal_dwell"]=individual::i16(reinterpret_cast<const individual::U*>(p.candidate.constData())+3);
                        if(k=="serve-next"||k=="fault-serve-next"){
                            require(v2,"serve-next only V02");
                            if(uint8_t(p.candidate[0])){
                                require(result["proposal_dwell"].toInt()>0,"serve must begin a complete leg");
                                nextOps({J{{"op","follow-deadline"},{"key",st(key+"-dwell")}},J{{"op","propose"},{"key",st(key+"-brake")}},
                                    J{{"op","clock-lag"},{"key",st(key+"-lag")}},J{{"op","sense"},{"key",st(key+"-stop-read")}}});
                            }
                        }}
                }
            }
        }catch(const std::runtime_error&e){result["success"]=false;result["rejected"]=QString::fromLatin1(e.what());}
        result["after"]=snapshot(w,vp);ops.append(result);
    }
    require(!person&&!staged,"batch must close real person");w.verifyV();out["ops"]=ops;out["wires"]=wires;out["final"]=snapshot(w,vp);return out;
}
int main(int n,char**a){umask(0077);try{
    require(n==7,"V01 DB assetRoot O07mat O06geom V01materials actor");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(regTrace))==SQLITE_OK,"trace setup");std::string s((std::istreambuf_iterator<char>(std::cin)),{});require(s.size()<=8192,"typed batch bound");
    auto q=QJsonDocument::fromJson(B::fromStdString(s)).object();std::cout<<QJsonDocument(run(a[1],a[2],a[3],a[4],a[5],a[6],q)).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"V01: "<<e.what()<<"\n";return 2;}}
