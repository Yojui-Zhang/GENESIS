#include "grounded.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <fcntl.h>
#include <stdexcept>
#include <sys/stat.h>
#include <system_error>
#include <unistd.h>
#include <utility>

namespace gnle10 {
namespace {
using gnle7::Reader;using gnle7::Writer;using gnle8::OwnScene;using gnle8::Point;
using gnle8::PublicObs;using gnle8::PublicReceipt;using gnle::Action;
const Bytes magic{'G','M','G','R','O','U','N','D','1'};
constexpr std::size_t mask_a_offset=9+4+8+8;
constexpr int H=128;
void req(bool x,const char* why){if(!x)throw std::runtime_error(why);}
[[noreturn]] void sys(const char* why){throw std::system_error(errno,std::generic_category(),why);}
bool token(int x){return x==1||x==2;}
bool eqcell(const gnle::Cell& a,const gnle::Cell& b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object;}
bool same_obs(const PublicObs& a,const PublicObs& b){
    return a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.holding==b.holding&&a.remaining==b.remaining&&
      a.reference==b.reference&&a.surface==b.surface&&std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),eqcell);
}
PublicObs project(const gnle3::TerrainObs& in,int reference){
    // The only restore bridge: identical whitelist to growth_10/adapter.cpp redact.
    // Native task, target IDs, success, map, cost law, evaluator hash never cross to Explorer/Meaning.
    PublicObs o{};o.cells=in.base.cells;o.surface=in.surface;o.dir=in.base.dir;
    o.initial_dir=in.base.initial_dir;o.holding=in.base.holding;o.remaining=in.base.remaining;
    o.reference=reference;return o;
}
void put_view(Writer& w,const PublicObs& o){
    for(std::size_t i=0;i<25;++i){
        const auto& c=o.cells[i];w.u8(static_cast<std::uint8_t>(c.wall+1));
        w.u8(static_cast<std::uint8_t>(c.station));w.u8(static_cast<std::uint8_t>(c.object));
        w.u8(static_cast<std::uint8_t>(o.surface[i]+1));
    }
    w.u8(static_cast<std::uint8_t>(o.dir));w.u8(static_cast<std::uint8_t>(o.initial_dir));
    w.u8(static_cast<std::uint8_t>(o.holding));w.u8(static_cast<std::uint8_t>(o.remaining));
    w.u8(static_cast<std::uint8_t>(o.reference));
}
PublicObs get_view(Reader& r){
    PublicObs o{};
    for(std::size_t i=0;i<25;++i){auto& c=o.cells[i];c.wall=int(r.u8())-1;c.station=r.u8();
        c.object=r.u8();o.surface[i]=int(r.u8())-1;}
    o.dir=r.u8();o.initial_dir=r.u8();o.holding=r.u8();o.remaining=r.u8();o.reference=r.u8();return o;
}
void put_point(Writer& w,Point p){w.i32(p.x);w.i32(p.y);}
Point get_point(Reader& r){int x=r.i32(),y=r.i32();req(x>=-12&&x<=12&&y>=-12&&y<=12,"saved relative position");return{x,y};}
void put_scene(Writer& w,const OwnScene& s){
    for(auto p:s.object)put_point(w,p);
    put_point(w,s.station);put_point(w,s.body);w.i32(s.heading);
    for(bool b:s.object_seen)w.boolean(b);
    w.boolean(s.station_seen);w.i32(s.reference_station);
}
OwnScene get_scene(Reader& r){
    OwnScene s{};for(auto& p:s.object)p=get_point(r);s.station=get_point(r);s.body=get_point(r);
    s.heading=r.i32();for(auto& b:s.object_seen)b=r.boolean();s.station_seen=r.boolean();s.reference_station=r.i32();
    req(s.heading>=0&&s.heading<4&&token(s.reference_station),"saved decision frame");return s;
}
std::uint64_t prefix_sum(const Bytes& b,std::size_t end){
    // Existing GNLE7 nonsecurity corruption checksum over all preceding bytes, without extra copy.
    req(end<=b.size(),"checksum length");std::uint64_t h=14695981039346656037ULL;
    for(std::size_t i=0;i<end;++i){h^=b[i];h*=1099511628211ULL;}return h;
}
void close_sum(Bytes& data){
    const std::size_t at=data.size()-8;const auto sum=prefix_sum(data,at);
    for(std::size_t i=0;i<8;++i)data[at+i]=static_cast<std::uint8_t>(sum>>(8*i));
}
bool checksum_ok(const Bytes& data){
    if(data.size()<8)return false;
    std::uint64_t h=0;for(int i=0;i<8;++i)h|=std::uint64_t(data[data.size()-8+i])<<(8*i);
    return h==prefix_sum(data,data.size()-8);
}
void write_all(int fd,const std::uint8_t* b,std::size_t n){
    for(std::size_t at=0;at<n;){const auto wr=::write(fd,b+at,n-at);
        if(wr<0&&errno==EINTR)continue;
        if(wr<0)sys("stage write");
        req(wr>0,"stage incomplete");at+=static_cast<std::size_t>(wr);}
}
bool equal_commit(const gnle::Commit& a,const gnle::Commit& b){
    return a.owner==b.owner&&a.action==b.action&&a.step==b.step&&a.observation==b.observation;
}
} // namespace

Grounded::Grounded(gnle3::TerrainWorld&& w,int r,const Lineage& l)
 :world_(std::move(w)),reference_(r),lineage_(l),meaning_(lineage_.rebuild()){
    req(l.owner==owner()&&l.count==4&&owner()>=1&&owner()<=4&&world_id()&&token(r),"lineage/world binding");
    req(own_bytes()<=65536,"owner memory cap");
}
Grounded::Ptr Grounded::birth(const gnle8::MapSpec& s,int goal,const gnle3::Law& law,
                             const Lineage& lineage,std::uint64_t id){
    // Use the accepted original goal binding; no map generation here or at open.
    gnle8::BoundWorld birth(s,goal,law,lineage.owner,id);
    gnle3::TerrainWorld world=birth.evaluator();
    Ptr p(new Grounded(std::move(world),s.reference,lineage));p->actor_.observe(p->observe());return p;
}
gnle8::PublicObs Grounded::observe() const{return project(world_.observe(),reference_);}
OwnScene Grounded::scene() const{
    const auto s=actor_.sight();auto cv=[](gnle::Pos p){return Point{p.x,p.y};};
    OwnScene o;o.object={{cv(s.objects[0]),cv(s.objects[1])}};o.object_seen=s.object_seen;
    o.station=cv(s.station);o.body=cv(s.body);o.heading=s.heading;o.station_seen=s.station_seen;o.reference_station=s.reference;return o;
}
std::size_t Grounded::own_bytes() const{
    // Conservative bound on one private owner; no second live Navigator allocation.
    // Includes live owner, own evidence working copy + rebuilt meaning, 2 lineage wire regions,
    // simultaneous navigator export cap4096 & 2 prepared Explorer buffers, control/public scalar scratch.
    // Authoritative media/physical world, process image and externally held read-only raw evidence are distinct.
    return sizeof(gnle8::Explorer)+2*sizeof(Lineage)+2*sizeof(gnle8::Meaning)+sizeof(Intent)
      +sizeof(OwnScene)+2*LineageBytesLimit+4096+2*gnle8::Explorer::CheckpointLimit+1536;
}
void Grounded::request(gnle8::Symbol x){
    req(!blank_&&(x==lineage_.words[0]||x==lineage_.words[1])&&x&&!symbol_&&choice_==-1&&
        !pending_&&!halted_&&steps()==0,"only an original unresolved request at birth");symbol_=x;
}
void Grounded::pause(){req(!pending_,"pending action cannot pause");paused_=true;}
void Grounded::resume(){req(!pending_&&symbol_,"no settled symbol request");paused_=false;}
int Grounded::decide(){
    req(!paused_&&!pending_&&symbol_&&choice_==-1,"no undecided live request");
    req(ready()||halted_,"must obtain real cue or finish scouting");
    decision_scene_=scene();decision_live_=!halted_;
    choice_=decision_live_?meaning_.predict(symbol_,decision_scene_):0;return choice_;
}
Intent Grounded::begin(){
    req(!paused_&&!pending_&&symbol_&&!finished(),"no live operation or pending work");
    req(choice_>=0||!ready(),"stable decision boundary: decide before directing");
    const auto ob=observe();int target=choice_>0?choice_:0;
    auto a=actor_.choose(ob,target);
    req(target||a!=Action::Pick,"scout cannot manipulate");
    auto p=gnle8::commit(owner(),world_id(),ob,a);
    auto raw=world_.observe();
    req(same_obs(ob,project(raw,reference_))&&p.step==H-raw.base.remaining,"stale public observation");
    gnle3::TerrainCommit nc{{p.owner,p.step,gnle::obs_hash(raw.base),p.action},gnle3::obs_hash(raw)};
    intent_={ob,p,nc,target};pending_=true;return intent_;
}
Outcome Grounded::finish(){
    req(!paused_&&pending_,"no committed pending operation");const auto& i=intent_;auto prev=world_.total_cost();
    req(i.pub.owner==owner()&&i.pub.world==world_id()&&i.pub.step==steps()&&
        same_obs(observe(),i.before)&&i.pub.observation==gnle8::public_hash(i.before),"stale commitment");
    const auto r=world_.apply(i.native); // sole native action-bearing operation
    const auto next=project(r.next,reference_);
    req(r.base.accepted&&equal_commit(r.base.commit,i.native.base)&&equal_commit(r.commit.base,i.native.base)&&
        i.native.observation==r.commit.observation&&same_obs(next,observe())&&
        r.total==world_.total_cost()&&r.total==prev+r.cost&&world_.invariant(),"native receipt mismatch");
    PublicReceipt out{};out.commit=i.pub;out.next=next;out.accepted=r.base.accepted;
    out.moved=r.base.moved;out.cost=r.cost;out.total=r.total;
    out.picked=i.pub.action==Action::Pick&&!i.before.holding&&token(next.holding);
    out.picked_id=out.picked?next.holding:0;out.halted=out.picked||!next.remaining||i.pub.action==Action::Stop;
    req(!r.base.terminal||out.halted,"unexpected authority terminal");
    req(i.pub.action!=Action::Pick||(out.picked&&i.target==out.picked_id),"first Pick receipt not matched");
    actor_.confirm(i.before,out,i.target); // validates exact local transfer, instruction and cumulative expense
    halted_=out.halted;pending_=false;intent_={};
    return {out,r.base.success,r.base.terminal,r.base.accepted};
}
void Grounded::validate_pair(const Bytes& ex) const{
    req(!pending_&&!blank_&&symbol_!=0&&(symbol_==lineage_.words[0]||symbol_==lineage_.words[1])&&
        lineage_.owner==owner()&&owner()>=1&&owner()<=4&&
        world_id()!=0&&world_.invariant(),"not a settled bound research pair");
    req(ex.size()==2585&&token(reference_)&&choice_>=-1&&choice_<=2,"private snapshot shape");
    const auto ob=observe();const auto st=world_.state();const auto body=actor_.sight();
    Reader er(ex);req(er.u8()==8&&er.u8()==1,"Explorer schema");
    const int tick=er.i32();const auto obs_hash=er.u64();const int cost=er.i32();
    const auto eo=er.u64(),ew=er.u64();const bool exhalt=er.boolean();
    req(tick==st.steps&&tick==H-ob.remaining&&cost==expense()&&obs_hash==gnle8::public_hash(ob)
        &&exhalt==halted_&&(tick?(eo==owner()&&ew==world_id()):(!eo&&!ew)),"observer/world clock, cost or identity");
    req(st.layout.task==gnle::Task::Pick&&token(st.layout.target_object)&&st.layout.target_station==0&&
        body.body.x==st.pos.x-st.layout.start.x&&body.body.y==st.pos.y-st.layout.start.y&&
        body.heading==st.dir&&body.reference==reference_&&body.heading==ob.dir&&
        halted_==(st.terminal||st.holding!=0)&&(!st.holding||st.holding==choice_),"observer/world physical pairing");
    auto cell=[&](gnle::Pos p)->const gnle::Cell&{
        const int x=st.layout.start.x+p.x,y=st.layout.start.y+p.y,n=st.layout.n;
        req(x>=0&&x<n&&y>=0&&y<n,"observed marker outside world");return st.layout.cells.at(y*n+x);
    };
    if(body.station_seen)req(cell(body.station).station==reference_,"observed reference/world mismatch");
    for(int k=0;k<2;++k)if(body.object_seen[k]){
        if(st.holding!=k+1){req(cell(body.objects[k]).object==k+1,"observed object/world mismatch");}
        else{
            constexpr int dx[]{0,1,0,-1},dy[]{-1,0,1,0};
            req(body.objects[k].x==body.body.x+dx[body.heading]&&body.objects[k].y==body.body.y+dy[body.heading]&&
                cell(body.objects[k]).object==0,"held object/settled last transfer mismatch");
        }
    }
    if(choice_>=0){
        req(decision_scene_.reference_station==reference_&&
            (decision_live_?meaning_.predict(symbol_,decision_scene_):0)==choice_,"saved decision/cognition mismatch");
    }
}
Bytes Grounded::pack() const{
    req(!pending_&&!blank_&&symbol_,"cannot save pending/blank/no-request state");
    const auto ex=actor_.checkpoint();validate_pair(ex);
    const auto l=encode_lineage(lineage_);const auto phys=world_.export_state(world_id());
    req(l.size()<=LineageBytesLimit&&ex.size()<=gnle8::Explorer::CheckpointLimit&&phys.size()<=1024,
        "subrecord exceeds registered bound");
    Writer w;w.bytes.reserve(512+l.size()+ex.size()+phys.size());
    w.blob(magic);w.u32(1);w.u64(owner());w.u64(world_id());req(w.bytes.size()==mask_a_offset,"mask offset");
    for(auto word:lineage_.words)w.u8(meaning_.mask(word));
    for(auto word:lineage_.words)w.u8(static_cast<std::uint8_t>(meaning_.confirmed(word)));
    w.u64(meaning_.fingerprint());w.u64(symbol_);w.i32(choice_);
    w.u8(static_cast<std::uint8_t>(reference_));w.i32(steps());w.i32(expense());w.boolean(halted_);
    w.boolean(false); // settled marker; no pending action or cached planner work is serialized
    if(choice_>=0){w.boolean(decision_live_);put_scene(w,decision_scene_);}
    put_view(w,observe());
    w.u32(static_cast<std::uint32_t>(phys.size()));w.u32(static_cast<std::uint32_t>(l.size()));
    w.u32(static_cast<std::uint32_t>(ex.size()));w.blob(phys);w.blob(l);w.blob(ex);
    w.u64(gnle7::checksum(w.bytes));req(w.bytes.size()<=GroundFileLimit,"joint media cap");return std::move(w.bytes);
}
Grounded::Ptr Grounded::open(const Bytes& input,std::uint64_t eo,std::uint64_t ew){
    req(input.size()>=8+magic.size()+64 && input.size()<=GroundFileLimit&&checksum_ok(input),"joint media shape or checksum");
    Reader r(input);req(r.blob(magic.size())==magic&&r.u32()==1,"unknown GMGROUND1 schema");
    const auto owner=r.u64(),world=r.u64();req(owner==eo&&world==ew&&owner>=1&&owner<=4&&world,"wrong expected binding");
    const std::array<std::uint8_t,2> masks{r.u8(),r.u8()}, confirms{r.u8(),r.u8()};
    const auto fp=r.u64(),word=r.u64();const int choice=r.i32(),ref=r.u8(),steps=r.i32(),cost=r.i32();
    const bool halted=r.boolean();req(!r.boolean()&&word&&choice>=-1&&choice<=2&&token(ref)&&steps>=0&&steps<=128&&
      cost>=steps&&cost<=6*steps,"pending or invalid joint fields");
    bool dl=false;OwnScene ds{};if(choice>=0){dl=r.boolean();ds=get_scene(r);}
    const auto saved_view=get_view(r);
    const auto nphys=r.u32(),nhist=r.u32(),nex=r.u32();
    req(nphys>0&&nphys<=1024&&nhist>0&&nhist<=LineageBytesLimit&&nex==2585&&
        std::uint64_t(nphys)+nhist+nex+8==input.size()-r.pos,"joint section lengths");
    // Authority decodes only its own region, from actual bytes, never the seed or generator.
    auto physics=gnle3::TerrainWorld::restore_state(r.blob(nphys),world,owner);
    auto hist=decode_lineage(r.blob(nhist),owner); // reconstruct+validate original own receipts
    auto ex=r.blob(nex);(void)r.u64();r.end();
    Ptr out(new Grounded(std::move(physics),ref,hist));
    out->symbol_=word;out->choice_=choice;out->decision_scene_=ds;out->decision_live_=dl;out->halted_=halted;
    for(int k=0;k<2;k++)req(out->meaning_.mask(hist.words[k])==masks[k]&&
        out->meaning_.confirmed(hist.words[k])==confirms[k],"saved hypothesis does not follow from own evidence");
    req(out->meaning_.fingerprint()==fp,"saved evidence fingerprint mismatch");
    req(out->steps()==steps&&out->expense()==cost&&same_obs(out->observe(),saved_view),"restored physical state differs");
    out->actor_.resume(ex);out->actor_.observe(out->observe());
    req(out->actor_.checkpoint()==ex,"noncanonical or unmatched body/observation");
    out->validate_pair(ex);return out; // fresh coordinator paused, no decision/training/paid act
}
Grounded::Ptr Grounded::open_blank_cut(const Bytes& input,std::uint64_t owner,std::uint64_t world){
    auto p=open(input,owner,world);req(p->choice_==-1&&!p->pending_&&(p->ready()||p->halted_),"C2 needs undecided cut");
    p->lineage_=Lineage{};p->meaning_=gnle8::Meaning{};p->decision_scene_={};p->decision_live_=false;
    p->intent_={};p->blank_=true;return p; // no learned intent or decision; cannot pack/overwrite legitimate state
}
void Grounded::save(const std::string& path) const{atomic_grounded(path,pack());}
Bytes inconsistent_candidate_for_control(const Bytes& valid){
    req(valid.size()>mask_a_offset+8&&valid.size()<=GroundFileLimit&&checksum_ok(valid)&&
      std::equal(magic.begin(),magic.end(),valid.begin()),"not a valid bounded input to logical negative control");
    Bytes altered=valid;altered[mask_a_offset]^=1;close_sum(altered);return altered;
}
Bytes read_grounded(const std::string& path){
    int f=::open(path.c_str(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);if(f<0)sys("open joint");
    try{struct stat s{};if(::fstat(f,&s))sys("stat joint");
        req(S_ISREG(s.st_mode)&&s.st_size>0&&std::uint64_t(s.st_size)<=GroundFileLimit,"joint input type/size");
        Bytes b(static_cast<std::size_t>(s.st_size));std::size_t at=0;
        while(at<b.size()){const auto n=::read(f,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;
            if(n<0)sys("read joint");
            req(n>0,"input shortened");at+=static_cast<std::size_t>(n);}
        std::uint8_t tail;ssize_t n;do{n=::read(f,&tail,1);}while(n<0&&errno==EINTR);
        if(n<0)sys("read eof");
        req(n==0,"input grew");::close(f);return b;
    }catch(...){::close(f);throw;}
}
void atomic_grounded(const std::string& path,const Bytes& b,int stop_after_first_write_fd){
    req(b.size()<=GroundFileLimit&&b.size()>1&&checksum_ok(b),"invalid joint save bytes");
    auto part=path+".new";int f=::open(part.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(f<0)sys("stage joint");
    try{
        const std::size_t part_len=b.size()/2;
        write_all(f,b.data(),part_len);
        if(stop_after_first_write_fd>=0){
            // Dedicated disposable control: real file contains only the first half; no rename yet.
            if(::fsync(f))sys("sync partial joint");
            const std::uint8_t one='R';write_all(stop_after_first_write_fd,&one,1);
            if(::raise(SIGSTOP))sys("stop at real partial write");
        }
        write_all(f,b.data()+part_len,b.size()-part_len);
        if(::fsync(f))sys("sync completed joint");
        int tmp=f;f=-1;if(::close(tmp))sys("close joint");
        if(::rename(part.c_str(),path.c_str()))sys("publish joint");
    }catch(...){if(f>=0)::close(f);::unlink(part.c_str());throw;}
}
} // namespace gnle10
