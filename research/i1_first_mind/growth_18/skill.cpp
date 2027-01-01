#include "skill.hpp"
#include <stdexcept>

namespace gnle16 {
namespace {
constexpr std::uint8_t Absent=0,ItemSite=1,GoalSite=2,Held=3;
constexpr std::uint32_t Magic=0x36315347u; // GS16, little endian
void need(bool b,const char* s){if(!b)throw std::invalid_argument(s);}
bool id(int n){return n==1||n==2;}
bool hand_code(int n){return n==3||n==4;} // unordered menu only, not semantics
bool eqp(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool inside(Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
bool facing(const Own& v,Point p){return eqp({v.local.x,v.local.y},p);}
bool done(const Own& v,FinalGoal g){return v.local.hand==0&&v.at_dest&&*v.at_dest==g.token;}
Request yes(){return {Op::Done,{},-1,-1};}
Request request(const Own& v,Point p,int code,unsigned i){
    if(!inside(p)||!hand_code(code))return {};
    const bool aligned=facing(v,p);
    return {aligned?Op::Hand:Op::Face,p,aligned?code:-1,static_cast<int>(2*i+unsigned(aligned))};
}
std::optional<Point> bind(std::uint8_t role,const Own& v,FinalGoal g,bool nonskip){
    if(role==GoalSite)return g.dest;
    if(role!=ItemSite)return {};
    if(nonskip&&v.local.hand==g.token)return v.held_origin;
    return v.item[static_cast<unsigned>(g.token-1)];
}
// Infer token location in one concrete hand/front receipt *at its own contact*.
// Positions/states are equality predicates; no action code or name appears here.
std::uint8_t observed(const gnle15::OwnObs& s,int token,std::uint8_t role){
    if(s.wall!=0||s.station!=0)return Absent;
    if(s.hand==token&&s.front==0)return Held;
    if(s.hand==0&&s.front==token)return role;
    return Absent; // censored, other token, no witness or ambiguous
}
// These two scripted obligations belong ONLY to the labelled pragmatic and
// extra-prior comparators. Unlike compose(), this code knows the work order.
Request scripted(const Own& v,FinalGoal g,int take,int put){
    if(v.local.hand==0){
        const auto p=v.item[static_cast<unsigned>(g.token-1)];
        if(!p||!hand_code(take))return {};
        if(facing(v,*p)&&(v.local.wall!=0||v.local.station||v.local.front!=g.token))return {};
        return request(v,*p,take,0);
    }
    if(v.local.hand!=g.token||!v.at_dest||*v.at_dest!=0||!hand_code(put))return {};
    if(facing(v,g.dest)&&(v.local.wall!=0||v.local.station||v.local.front!=0))return {};
    return request(v,g.dest,put,1);
}
}

Skill::Seen Skill::pack(const gnle15::OwnObs& s){
    need(s.hand>=0&&s.hand<=2&&s.front>=0&&s.front<=2&&s.wall>=-1&&s.wall<=1&&
         s.station>=0&&s.station<=2&&(s.wall==0||(!s.front&&!s.station))&&
         s.x>=-13&&s.x<=13&&s.y>=-13&&s.y<=13,"invalid own observation");
    return {std::uint8_t(s.hand|(s.front<<2)|((s.wall+1)<<4)|(s.station<<6)),
            std::uint8_t(s.x+16),std::uint8_t(s.y+16)};
}
gnle15::OwnObs Skill::unpack(Seen s){
    return {int(s.facts&3),int((s.facts>>2)&3),int((s.facts>>4)&3)-1,
            int(s.facts>>6),int(s.x)-16,int(s.y)-16};
}
bool Skill::eq(Seen a,Seen b){return a.facts==b.facts&&a.x==b.x&&a.y==b.y;}
void Skill::check_step(const gnle15::OwnObs& a,int code,const gnle15::OwnObs& b,int cost){
    need(code>=0&&code<=4&&cost>=1&&cost<=6,"not a paid observation in the public action menu");
    if(hand_code(code))need(a.x==b.x&&a.y==b.y,"unmatched hand contact");
    else need(a.hand==b.hand,"locomotion discontinuity");
}
Skill::Skill(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world){
    need(owner&&world,"missing owner/world binding");
}
void Skill::observe(int step,const gnle15::OwnObs& a,int code,const gnle15::OwnObs& b,int cost){
    need(!sealed_&&step==int(n_)+1&&step<=int(StepCap),"not next paid first-prefix receipt");
    const auto p=pack(a),q=pack(b);check_step(a,code,b,cost);
    if(n_)need(eq(raw_[n_-1].after,p),"broken own observation chain");
    else {need(a.hand==0,"not blank birth");first_=p;}
    raw_[n_++]={std::uint8_t((cost<<4)|code),q};
}
void Skill::derive_edges(){
    Point origin{};bool have_origin=false,linear=true;
    std::array<bool,4> visited{};std::uint8_t previous=Absent;
    for(unsigned i=0;i<n_;++i){
        const auto a=unpack(i?raw_[i-1].after:first_),b=unpack(raw_[i].after);
        const auto code=std::uint8_t(raw_[i].code_cost&15);
        if(!hand_code(code)||(a.hand==b.hand&&a.front==b.front))continue;
        // Every paid effect, not just a blessed action label; never truncate a
        // longer sketch to make it appear complete. All full receipts remain saved.
        if(used_==EffectCap){used_=0;edges_={};return;}
        const Point p{a.x,a.y};std::uint8_t role=Absent;
        if(eqp(p,demo_.dest))role=GoalSite;
        else {
            // The demonstrated token's own observed former location, not a site
            // nominated by the source program. No fixed order of action codes.
            if(!have_origin&&a.wall==0&&a.front==demo_.token&&!a.hand){origin=p;have_origin=true;}
            if(have_origin&&eqp(p,origin))role=ItemSite;
        }
        const auto from=observed(a,demo_.token,role),to=observed(b,demo_.token,role);
        const bool first=used_==0;
        edges_[used_++]={std::uint8_t(i+1),role,from,to,code,std::uint8_t(a.x+16),std::uint8_t(a.y+16),
                         std::uint8_t(a.hand),std::uint8_t(a.front)};
        if(first&&from)visited[from]=true;
        if(!role||!from||!to||from==to||(first?from!=ItemSite:from!=previous)||visited[to])linear=false;
        if(to)visited[to]=true;
        previous=to;
    }
    if(linear&&used_>=2&&previous==GoalSite)graph_=used_; // unique actual directed chain
}
void Skill::derive_scaffold_association(){
    // Projection ONLY for B2a. GNLE15's externally supplied on-hand/at-front
    // objectives were in fact met in this guided prefix; no model receives such
    // obligations from the second-item evaluator. Its scripted() intentionally supplies them.
    for(unsigned i=0;i<n_;++i){
        const int code=raw_[i].code_cost&15;if(!hand_code(code))continue;
        const auto a=unpack(i?raw_[i-1].after:first_),b=unpack(raw_[i].after);
        if(a.hand!=demo_.token&&b.hand==demo_.token)assoc_[0]=std::uint8_t(code);
        if(a.hand==demo_.token&&b.hand==0&&b.wall==0&&b.front==demo_.token&&
           eqp({b.x,b.y},demo_.dest))assoc_[1]=std::uint8_t(code);
    }
}
bool Skill::freeze(FinalGoal achieved){
    need(!sealed_&&n_&&id(achieved.token)&&inside(achieved.dest),"invalid first-task freeze");
    const auto s=unpack(raw_[n_-1].after);
    need(s.hand==0&&s.wall==0&&s.station==0&&s.front==achieved.token&&
         eqp({s.x,s.y},achieved.dest),"first completion lacks actual terminal observation");
    demo_=achieved;derive_edges();derive_scaffold_association();sealed_=true;return graph_!=0;
}
Request Skill::replay(const Own& v,FinalGoal g,unsigned cursor,bool literal) const{
    if(cursor>=used_)return {}; // common exact terminal test has already failed
    const auto& e=edges_[cursor];std::optional<Point> p;
    if(literal)p=Point{int(e.x)-16,int(e.y)-16};else p=bind(e.role,v,g,true);
    if(!p)return {};
    if(literal&&facing(v,*p)&&(v.local.wall!=0||v.local.station||
                               v.local.hand!=e.hand||v.local.front!=e.front))return {};
    // Fixed parameterized replay does not gate on progress. Genuine held origin
    // is available if its first event is unnecessarily replayed while holding.
    return request(v,*p,e.code,cursor);
}
Request Skill::compose(const Own& v,FinalGoal g) const{
    if(!graph_)return {}; // archived evidence and comparator-only priors never read here
    std::uint8_t state=Absent;
    if(v.local.hand==g.token)state=Held;
    else if(!v.local.hand){
        const auto p=v.item[static_cast<unsigned>(g.token-1)];
        if(p&&v.at_dest&&*v.at_dest==0&&!eqp(*p,g.dest))state=ItemSite;
    }
    if(!state)return {};
    for(unsigned i=0;i<graph_;++i){
        const auto& e=edges_[i];if(e.from!=state)continue;
        const auto p=bind(e.role,v,g,false);if(!p)return {};
        if(e.role==GoalSite&&(!v.at_dest||(*v.at_dest!=0&&*v.at_dest!=g.token)))return {};
        if(facing(v,*p)&&observed(v.local,g.token,e.role)!=e.from)return {};
        return request(v,*p,e.code,i);
    }
    return {};
}
Request Skill::choose(Arm arm,const Own& v,FinalGoal g,unsigned cursor) const{
    need(id(g.token)&&inside(g.dest),"invalid final relation");
    if(done(v,g))return yes(); // fair shared terminal check, including B0/B2
    switch(arm){
    case Arm::B0:return {};
    case Arm::B1:return sealed_?replay(v,g,cursor,true):Request{};
    case Arm::B2:return sealed_?replay(v,g,cursor,false):Request{};
    case Arm::B2a:return sealed_?scripted(v,g,assoc_[0],assoc_[1]):Request{};
    case Arm::B34:return sealed_?compose(v,g):Request{};
    case Arm::B5:return scripted(v,g,3,4); // extra prior ONLY, never inspected by another controller
    }
    throw std::invalid_argument("unregistered comparator");
}
std::size_t Skill::permission_bytes(Arm a)const{
    // Declared data fields available for decisions, excluding shared own state,
    // goal, sealed guard, immutable program and ephemeral cursor. Not heap usage.
    switch(a){
    case Arm::B0:case Arm::B5:return 0;
    case Arm::B1:return 1u+5u*used_; // count, x, y, literal hand, literal front, code
    case Arm::B2:return 1u+2u*used_; // count, site role, code
    case Arm::B2a:return 2;
    case Arm::B34:return 1u+4u*graph_; // admitted graph length, role, from, to, code
    }
    throw std::invalid_argument("unregistered comparator");
}

gnle7::Bytes Skill::save() const{
    gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);
    w.boolean(sealed_);w.u8(n_);
    auto obs=[&](Seen s){w.u8(s.facts);w.u8(s.x);w.u8(s.y);};
    obs(first_);for(unsigned i=0;i<n_;++i){w.u8(raw_[i].code_cost);obs(raw_[i].after);}
    w.u8(std::uint8_t(demo_.token));w.u8(std::uint8_t(demo_.dest.x+16));w.u8(std::uint8_t(demo_.dest.y+16));
    w.u8(used_);w.u8(graph_);
    for(unsigned i=0;i<used_;++i){const auto& e=edges_[i];
        w.u8(e.step);w.u8(e.role);w.u8(e.from);w.u8(e.to);w.u8(e.code);
        w.u8(e.x);w.u8(e.y);w.u8(e.hand);w.u8(e.front);
    }
    w.u8(assoc_[0]);w.u8(assoc_[1]);w.u64(gnle7::checksum(w.bytes));
    need(w.bytes.size()==41u+4u*n_+9u*used_&&w.bytes.size()<=WireCap,"skill wire size");return w.bytes;
}
Skill Skill::restore(const gnle7::Bytes& blob,std::uint64_t owner,std::uint64_t world){
    need(blob.size()>=41&&blob.size()<=41+4*StepCap+9*EffectCap,"invalid skill envelope length");
    gnle7::Reader r(blob);need(r.u32()==Magic&&r.u8()==1,"invalid skill type/version");
    const auto wire_owner=r.u64();const auto wire_world=r.u64();
    need(wire_owner==owner&&wire_world==world,"foreign owner/world skill");
    Skill s(owner,world);s.sealed_=r.boolean();s.n_=r.u8();
    need(s.sealed_&&s.n_>0&&s.n_<=StepCap,"invalid/unsealed first-completion checkpoint");
    auto read_seen=[&](){Seen v{r.u8(),r.u8(),r.u8()};need(eq(pack(unpack(v)),v),"noncanonical own observation");return v;};
    s.first_=read_seen();auto before=unpack(s.first_);need(!before.hand,"nonblank owner origin");
    for(unsigned i=0;i<s.n_;++i){
        auto& rec=s.raw_[i];rec.code_cost=r.u8();rec.after=read_seen();const auto after=unpack(rec.after);
        check_step(before,rec.code_cost&15,after,rec.code_cost>>4);before=after;
    }
    s.demo_.token=r.u8();s.demo_.dest.x=int(r.u8())-16;s.demo_.dest.y=int(r.u8())-16;
    need(id(s.demo_.token)&&inside(s.demo_.dest)&&!before.hand&&before.wall==0&&!before.station&&
         before.front==s.demo_.token&&eqp({before.x,before.y},s.demo_.dest),"unconfirmed saved completion");
    s.used_=r.u8();s.graph_=r.u8();
    need(s.used_<=EffectCap&&(s.graph_==0||(s.graph_==s.used_&&s.graph_>=2))&&
         blob.size()==41u+4u*s.n_+9u*s.used_,"invalid saved sketch length");
    unsigned last=0;std::array<bool,4> reached{};std::uint8_t prior=Absent;
    for(unsigned i=0;i<s.used_;++i){
        auto& e=s.edges_[i];e={r.u8(),r.u8(),r.u8(),r.u8(),r.u8(),r.u8(),r.u8(),r.u8(),r.u8()};
        need(e.step>last&&e.step<=s.n_&&e.role<=GoalSite&&e.from<=Held&&e.to<=Held,"invalid witnessed edge");
        const auto pre=unpack(e.step==1?s.first_:s.raw_[e.step-2].after);
        const auto& receipt=s.raw_[e.step-1];const auto post=unpack(receipt.after);
        need(hand_code(e.code)&&e.code==(receipt.code_cost&15)&&e.x==pre.x+16&&e.y==pre.y+16&&
             e.hand==pre.hand&&e.front==pre.front&&(pre.hand!=post.hand||pre.front!=post.front)&&
             e.from==observed(pre,s.demo_.token,e.role)&&e.to==observed(post,s.demo_.token,e.role)&&
             ((e.role==GoalSite)==eqp({pre.x,pre.y},s.demo_.dest)),"edge contradicts its literal receipt");
        if(s.graph_){
            if(i==0)reached[ItemSite]=true;
            need(e.role&&e.from&&e.to&&e.from==(i==0?ItemSite:prior)&&!reached[e.to],"not a unique saved chain");
            reached[e.to]=true;prior=e.to;
        }
        last=e.step;
    }
    need(!s.graph_||prior==GoalSite,"saved graph does not reach the terminal state");
    for(auto& v:s.assoc_){v=r.u8();need(v==0||hand_code(v),"invalid simple association");}
    const auto check=r.u64();r.end();
    need(check==gnle7::checksum(gnle7::Bytes(blob.begin(),blob.end()-8)),"skill checksum mismatch");
    // Copy of the actual saved projections/edges; validation never calls observe,
    // derive_edges, freeze, an engine, or a teacher. Unsupported sealed graph is valid.
    return s;
}
} // namespace gnle16
