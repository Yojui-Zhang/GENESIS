#include "learner.hpp"
#include <stdexcept>

namespace gnle15 {
namespace {
constexpr unsigned Empty=1u,Hand=2u,Front=4u;
constexpr std::uint32_t Magic=0x35314c47u; // little-endian bytes GL15
constexpr std::uint8_t Version=1;
void require(bool yes,const char* why){if(!yes)throw std::invalid_argument(why);}
bool code_ok(int x){return x==3||x==4;} // opaque, unordered public menu
bool id_ok(int x){return x==1||x==2;}
bool kind_ok(GoalKind k){return k==GoalKind::InHand||k==GoalKind::AtFront;}
void validate(Goal g){require(kind_ok(g.kind)&&id_ok(g.token),"invalid desired observation");}
void validate(const OwnObs& s){
    require(s.hand>=0&&s.hand<=2&&s.front>=0&&s.front<=2&&s.wall>=-1&&s.wall<=1&&
        s.station>=0&&s.station<=2&&(s.wall==0||(!s.station&&!s.front))&&
        s.x>=-13&&s.x<=13&&s.y>=-13&&s.y<=13,"invalid own hand/front observation");
}
bool exact(const OwnObs& a,const OwnObs& b){ // B1 only
    return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;
}
bool fulfilled(int h,int f,Goal g){
    return g.kind==GoalKind::InHand ? h==g.token : (h==0&&f==g.token);
}
// A law key is entirely actor-local and invariant to renaming every token or
// moving the entire scene. Wall is known obstruction, not unknown or empty.
int law_key(const OwnObs& s,int code){
    if(s.wall<0||s.station!=0)return -1;
    const int cls=s.wall==1?2:(s.front!=0?1:0);
    return ((s.hand!=0?1:0)*3+cls)*2+(code==4?1:0);
}
unsigned roles(int observed,const OwnObs& before){
    if(observed==0)return Empty;
    return (observed==before.hand?Hand:0u)|(observed==before.front?Front:0u);
}
int bind(unsigned mask,const OwnObs& q){
    if(mask==Empty)return 0;
    if(mask==0u||(mask&Empty)!=0u)return -1;
    int result=-1;
    if((mask&Hand)!=0u){if(!q.hand)return -1;result=q.hand;}
    if((mask&Front)!=0u){
        if(q.wall!=0||!q.front||(result>=0&&result!=q.front))return -1;
        result=q.front;
    }
    return result;
}
Guess fallback(int cold,int supported=-1){return {supported==-1?cold:supported,supported};}
Guess choose_unique(bool first,bool second,int cold){
    if(first==second)return fallback(cold);
    return fallback(cold,first?3:4);
}
void put_obs(gnle7::Writer& w,const OwnObs& s){
    w.u8(static_cast<std::uint8_t>(s.hand));w.u8(static_cast<std::uint8_t>(s.front));
    w.u8(static_cast<std::uint8_t>(s.wall+1));w.u8(static_cast<std::uint8_t>(s.station));
    w.u8(static_cast<std::uint8_t>(s.x+16));w.u8(static_cast<std::uint8_t>(s.y+16));
}
OwnObs get_obs(gnle7::Reader& r){
    OwnObs s{};s.hand=r.u8();s.front=r.u8();s.wall=int(r.u8())-1;s.station=r.u8();
    s.x=int(r.u8())-16;s.y=int(r.u8())-16;validate(s);return s;
}
void put_choice(gnle7::Writer& w,int code){w.u8(static_cast<std::uint8_t>(code==-1?0:code));}
std::int8_t get_choice(gnle7::Reader& r){
    const int v=r.u8();require(v==0||code_ok(v),"bad frozen association");
    return static_cast<std::int8_t>(v==0?-1:v);
}
} // namespace

OwnObs capture(const gnle8::PublicObs& v,gnle8::Point body){
    constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
    require(v.dir>=0&&v.dir<4&&body.x>=-12&&body.x<=12&&body.y>=-12&&body.y<=12,
            "invalid own observation pose");
    const auto& c=v.cells[17]; // +1 egocentric forward, lateral zero in actual settled view
    OwnObs s{v.holding,c.object,c.wall,c.station,body.x+dx[v.dir],body.y+dy[v.dir]};
    validate(s);return s;
}
bool meets(const OwnObs& s,Goal g){
    validate(s);validate(g);
    // A censored front cannot satisfy a front goal. A known held token alone
    // suffices for an in-hand goal; pose/destination is checked by the activity.
    return fulfilled(s.hand,s.wall==0?s.front:-1,g);
}

Learner::Learner(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world){
    require(owner&&world,"missing learner owner/world binding");
}

void Learner::learn_raw(const OwnObs& pre,int code,const OwnObs& post,int cost){
    const int key=law_key(pre,code);
    if(key<0)return; // still retained in the exact receipt log, never imputed
    auto& cell=law_[static_cast<std::size_t>(key)];
    if(!cell.n)cell.cost=static_cast<std::int8_t>(cost);
    else if(cell.cost!=cost)cell.cost=-1; // unknown price does not falsify a demonstrated effect
    ++cell.n;
    const unsigned h=roles(post.hand,pre);
    const unsigned f=post.wall<0?0u:roles(post.front,pre);
    if(!h||!f){cell.incomplete=true;return;}
    if(!cell.projected){
        cell.hand_roles=static_cast<std::uint8_t>(h);
        cell.front_roles=static_cast<std::uint8_t>(f);cell.projected=true;return;
    }
    cell.hand_roles=static_cast<std::uint8_t>(cell.hand_roles&h);
    cell.front_roles=static_cast<std::uint8_t>(cell.front_roles&f);
    if(!cell.hand_roles||!cell.front_roles)cell.conflict=true;
}

void Learner::observe(const OwnObs& pre,int code,const OwnObs& post,int cost,Goal goal){
    require(!locked_&&used_<HistoryCap,"learning frozen or own prefix evidence full");
    validate(pre);validate(post);validate(goal);
    require(code_ok(code)&&cost>=1&&cost<=6,"not a paid public hand-menu receipt");
    history_[used_]={pre,post,code,cost,goal};++used_;
    learn_raw(pre,code,post,cost);
    // Only these simple association projections may receive the external demand.
    // Never infer success from the submitted action or an engine result flag.
    if(!meets(pre,goal)&&meets(post,goal)){
        last_=static_cast<std::int8_t>(code);
        by_goal_[static_cast<std::size_t>(goal.kind)]=last_;
    }
}
void Learner::freeze(){
    require(!locked_&&used_>=2&&code_ok(by_goal_[0])&&code_ok(by_goal_[1]),
            "no two observed first-relocation objectives to freeze");locked_=true;
}

Prediction Learner::predict(const OwnObs& q,int code) const{
    validate(q);require(code_ok(code),"non-menu prediction");
    Prediction p{};const int key=law_key(q,code);if(key<0)return p;
    const auto& cell=law_[static_cast<std::size_t>(key)];p.support=cell.n;p.conflicting=cell.conflict;
    if(!cell.n||!cell.projected||cell.incomplete||cell.conflict)return p;
    const int h=bind(cell.hand_roles,q),f=bind(cell.front_roles,q);
    if(h<0||f<0)return p;
    p.known=true;p.hand=h;p.front=f;p.cost=cell.cost;return p;
}
Choices Learner::choose(const OwnObs& q,Goal g,int cold) const{
    validate(q);validate(g);require(code_ok(cold),"invalid frozen fallback");
    Choices c{};c.b0=fallback(cold);
    bool seen[2]{},miss[2]{},positive[2]{};
    for(std::size_t i=0;i<used_;++i){
        const auto& r=history_[i];
        if(!exact(r.pre,q))continue;
        const auto j=static_cast<unsigned>(r.code-3);seen[j]=true;
        if(!meets(r.post,g))miss[j]=true;
    }
    c.b1=choose_unique(seen[0]&&!miss[0],seen[1]&&!miss[1],cold);
    c.b2=fallback(cold,last_);c.b2a=fallback(cold,by_goal_[static_cast<std::size_t>(g.kind)]);
    for(int code=3;code<=4;++code){
        const auto p=predict(q,code);
        positive[code-3]=p.known&&fulfilled(p.hand,p.front,g);
    }
    c.b34=choose_unique(positive[0],positive[1],cold);
    // Deliberately DO NOT compute/populate c.b5: querying a learned controller
    // can never reveal the extra-prior rule, even while the chooser is blank.
    return c;
}

// This sole comparator is not inferred. The dispatcher calls it separately
// only on the labelled upper-bound arm, after checking both choices payable.
Guess known_engine_upper(const OwnObs& q,Goal g,int cold){
    validate(q);validate(g);require(code_ok(cold),"invalid upper-bound fallback");
    if(q.wall!=0||q.station!=0)return fallback(cold);
    if(g.kind==GoalKind::InHand&&q.hand==0&&q.front==g.token)return fallback(cold,3);
    if(g.kind==GoalKind::AtFront&&q.hand==g.token&&q.front==0)return fallback(cold,4);
    return fallback(cold);
}
std::size_t Learner::permission_bytes(int arm) const{
    switch(arm){
    case 0: case 5:return 0;
    case 1:return sizeof(used_)+used_*(2*sizeof(OwnObs)+sizeof(int));
    case 2:return sizeof(last_);
    case 3:return sizeof(by_goal_);
    case 4:return sizeof(law_);
    default:throw std::invalid_argument("unknown learner comparator");
    }
}

gnle7::Bytes Learner::save() const{
    gnle7::Writer w;w.u32(Magic);w.u8(Version);w.u64(owner_);w.u64(world_);
    w.boolean(locked_);w.u8(used_);
    for(std::size_t i=0;i<used_;++i){
        const auto& r=history_[i];put_obs(w,r.pre);w.u8(static_cast<std::uint8_t>(r.code));
        put_obs(w,r.post);w.u8(static_cast<std::uint8_t>(r.cost));
        w.u8(static_cast<std::uint8_t>(r.desired.kind));w.u8(static_cast<std::uint8_t>(r.desired.token));
    }
    put_choice(w,last_);for(auto v:by_goal_)put_choice(w,v);
    for(const auto& c:law_){
        w.u8(c.n);w.u8(c.hand_roles);w.u8(c.front_roles);w.boolean(c.projected);
        w.boolean(c.incomplete);w.boolean(c.conflict);w.u8(static_cast<std::uint8_t>(int(c.cost)+1));
    }
    w.u64(gnle7::checksum(w.bytes));require(w.bytes.size()<=WireCap,"learner wire cap");
    return w.bytes;
}
Learner Learner::restore(const gnle7::Bytes& bytes,std::uint64_t owner,std::uint64_t world){
    require(bytes.size()>=118&&bytes.size()<=WireCap,"invalid learner envelope size");
    gnle7::Reader r(bytes);
    require(r.u32()==Magic&&r.u8()==Version,"invalid learner wire kind/version");
    const auto wire_owner=r.u64();const auto wire_world=r.u64();
    require(wire_owner==owner&&wire_world==world,"foreign learner owner/world");
    Learner out(owner,world);out.locked_=r.boolean();out.used_=r.u8();
    require(out.locked_&&out.used_>=2&&out.used_<=HistoryCap&&bytes.size()==118u+16u*out.used_,
            "not a canonical frozen learning cut");
    for(std::size_t i=0;i<out.used_;++i){
        auto& h=out.history_[i];h.pre=get_obs(r);h.code=r.u8();h.post=get_obs(r);
        h.cost=r.u8();h.desired.kind=static_cast<GoalKind>(r.u8());h.desired.token=r.u8();validate(h.desired);
        require(code_ok(h.code)&&h.cost>=1&&h.cost<=6,"invalid stored prefix receipt");
    }
    out.last_=get_choice(r);for(auto& v:out.by_goal_)v=get_choice(r);
    require(code_ok(out.last_)&&code_ok(out.by_goal_[0])&&code_ok(out.by_goal_[1]),"partial frozen associations");
    unsigned total=0;
    for(auto& c:out.law_){
        c.n=r.u8();c.hand_roles=r.u8();c.front_roles=r.u8();c.projected=r.boolean();
        c.incomplete=r.boolean();c.conflict=r.boolean();const int price=int(r.u8())-1;
        require(c.n<=out.used_&&c.hand_roles<=7&&c.front_roles<=7&&
            (price==-1||(price>=1&&price<=6)),"invalid frozen conditional cell");
        c.cost=static_cast<std::int8_t>(price);total+=c.n;
        if(!c.n)require(!c.projected&&!c.incomplete&&!c.conflict&&!c.hand_roles&&!c.front_roles&&
                       c.cost==-1,"nonempty unused conditional cell");
    }
    require(total<=out.used_,"conditional support exceeds actual history");
    const auto stored=r.u64();r.end();
    require(gnle7::checksum(gnle7::Bytes(bytes.begin(),bytes.end()-8))==stored,"learner checksum mismatch");
    // Direct deserialize of learned table & simple projections; NO observe,
    // learn_raw, engine call, teacher callback, replay or suffix mutation.
    return out;
}
} // namespace gnle15
