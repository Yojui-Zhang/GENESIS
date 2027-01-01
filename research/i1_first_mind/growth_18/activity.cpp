#include "activity.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace gnle16 {
namespace {
using Action=gnle::Action;
using Body=gnle11::Carry;
using P=gnle11::Point;
constexpr int N=gnle11::CarryOwn::N, K=N*N, R=N/2;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
void need(bool yes,const char* why){if(!yes)throw std::logic_error(why);}
bool eq(P a,P b){return a.x==b.x&&a.y==b.y;}
bool token_ok(int token){return token==1||token==2;}
int idx(P p){return p.x < -R || p.y < -R || p.x > R || p.y > R ? -1 : (p.y+R)*N+p.x+R;}
P coord(int i){return {i%N-R,i/N-R};}
P neighbor(P p,int d){return {p.x+dx[d],p.y+dy[d]};}
P front(const Body& c){const auto s=c.scene();return neighbor(s.body,s.heading);}
bool live(const Body& c){return !c.pending()&&!c.done()&&c.view().remaining>0;}

// This service accepts coordinates, NOT object IDs, goals, held status, stage,
// terminal command, or a selected policy. Read only the actor's map (GCA1 v1).
// Exactly the same free-cell BFS / stance tiebreak for every coordinate and arm.
struct OwnRoute {
    static constexpr std::size_t Header=62;
    const gnle7::Bytes map;
    std::array<std::int16_t,K> d{},q{};
    std::array<std::int8_t,K> first{};
    explicit OwnRoute(const Body& c):map(c.actor_bytes()){
        need(map.size()==Header+4*K&&map[0]=='G'&&map[1]=='C'&&map[2]=='A'&&map[3]=='1'&&
            map[4]==1&&!map[5]&&!map[6]&&!map[7],"wrong owner map format");
        d.fill(-1);first.fill(-1);const int z=idx(c.scene().body);
        need(floor(z),"owner body not on observed floor");
        int h=0,t=0;q[t++]=std::int16_t(z);d[z]=0;
        while(h<t){int j=q[h++];for(int k=0;k<4;++k){
            int i=idx(neighbor(coord(j),k));if(!floor(i)||d[i]!=-1)continue;
            d[i]=std::int16_t(d[j]+1);first[i]=std::int8_t(j==z?k:first[j]);q[t++]=std::int16_t(i);
        }}
    }
    bool floor(int i)const{return i>=0&&map[Header+4*std::size_t(i)]==1;}
    bool ordinary(int i)const{return floor(i)&&map[Header+4*std::size_t(i)+1]==0;}
    int object(int i)const{return map[Header+4*std::size_t(i)+2];}
    std::pair<int,int> stance(P p)const{
        int at=-1,face=-1;
        for(int k=0;k<4;++k){const int i=idx(neighbor(p,(k+2)%4));
            if(i>=0&&d[i]>=0&&(at<0||d[i]<d[at]||(d[i]==d[at]&&i<at))){at=i;face=k;}
        }
        return {at,face};
    }
    std::vector<P> pool(P source)const{
        std::vector<P> out;out.reserve(K);
        for(int i=0;i<K;++i){auto p=coord(i);
            if(ordinary(i)&&!object(i)&&!eq(source,p)&&stance(p).first>=0)out.push_back(p);
        }
        return out;
    }
};
static_assert(2*gnle11::Carry::ActorWireLimit+sizeof(OwnRoute)+K*sizeof(P)<16*1024,
              "GNLE16 generic known-cell service scratch exceeded its reserve");

const char* face_coord(Body& c,P p,const gnle12::Hooks& sink){
    if(idx(p)<0)return "UNKNOWN_LOCATION";
    while(live(c)){
        const OwnRoute m(c);if(!m.floor(idx(p)))return "UNKNOWN_LOCATION";
        if(eq(front(c),p))return nullptr;
        const auto a=m.stance(p);if(a.first<0)return "NO_KNOWN_ROUTE";
        const int want=m.d[a.first]==0?a.second:m.first[a.first];
        const int from=c.scene().heading;
        need(want>=0&&want<4&&from>=0&&from<4,"invalid observed heading");
        const Action move=from==want?Action::Forward:((want-from+4)%4==3?Action::Left:Action::Right);
        need(!(m.d[a.first]==0&&from==want),"already faced at transit node");
        gnle12::paid_action(c,move,sink);
    }
    // The final available paid motion can legitimately finish the request.
    return eq(front(c),p)?nullptr:"CLOCK_EXPIRED";
}
bool legal_hand(const Body& c,int code){
    if(!live(c)||(code!=3&&code!=4))return false;
    // Enforce the ORIGINAL Carry restriction on an effectful drop at a
    // station or its own Pick origin. Never replace the policy's choice.
    if(code!=int(Action::Drop)||!c.view().holding)return true;
    const auto cell=c.view().cells[17];if(cell.wall!=0||cell.object)return true;
    auto origin=c.held_origin();
    return origin&&!cell.station&&!eq(front(c),*origin);
}
} // anonymous

namespace {
Own own_input(const Body& c,FinalGoal g){
    Own o{};
    const auto s=c.scene();
    o.local=gnle15::capture(c.view(),s.body);
    for(int j=0;j<2;++j)if(s.object_seen[j])o.item[j]=s.object[j];
    o.held_origin=c.held_origin();
    o.at_dest=c.item_at(g.dest);
    return o;
}
bool achieved(const Body& c,FinalGoal g){
    return token_ok(g.token)&&!c.view().holding&&c.item_at(g.dest)==g.token;
}
} // anonymous

gnle15::Result prefix(Carry& c,gnle15::Learner& hands,Skill& skill,
                      const gnle15::Task& t,const Signals& sinks){
    need(!skill.frozen(),"skill must not start locked");
    auto h=sinks.guided;
    std::optional<gnle15::OwnObs> before;
    int before_step=-1,before_code=-1;
    h.native.on_before=[&](const Body& b,Action a){
        need(!before.has_value(),"interleaved public action");
        if(sinks.guided.native.on_before)sinks.guided.native.on_before(b,a);
        before=gnle15::capture(b.view(),b.scene().body);
        before_step=b.step();before_code=int(a);
    };
    h.native.on_paid=[&](const Body& b,const gnle11::Paid& r,P f){
        need(before&&before_step==r.commit.step&&before_code==int(r.commit.action)&&
            b.step()==before_step+1&&r.cost>0,"missing paid public transition");
        if(sinks.guided.native.on_paid)sinks.guided.native.on_paid(b,r,f);
        // No expected phase, requested action, native flags, full map, external
        // selector, future receipt or truth is passed into the new skill.
        const auto after=gnle15::capture(b.view(),b.scene().body);
        skill.observe(b.step(),*before,before_code,after,r.cost);
        before.reset();
    };
    const auto r=gnle15::prefix(c,hands,t,h);
    need(!before,"unmatched first-object receipt");
    if(r.placed){
        const auto s=c.scene();
        need(hands.frozen()&&s.object_seen[t.first-1]&&!c.view().holding,
             "guided prefix did not end with a real observed placed item");
        FinalGoal g{t.first,s.object[t.first-1]};
        need(achieved(c,g),"unconfirmed first whole goal");
        (void)skill.freeze(g); // no imitation from desired-but-unachieved task
    }
    return r;
}

Prep prepare(Carry& c,int first,int kind,std::uint64_t draw,
             const gnle15::Learner& hands,const Signals& sinks){
    need(token_ok(first)&&kind>=1&&kind<=3&&hands.frozen()&&!c.pending()&&
         !c.view().holding&&c.step()>0,"invalid fresh first-task reopening");
    const auto& h=sinks.guided.native;
    Prep out;const int id=3-first;out.goal.token=id;
    auto stop=[&](const char* s){out.status=s;return out;};
    if(!live(c))return stop("FIRST_CUT_EXPIRED");
    const auto s=c.scene();
    if(!s.object_seen[id-1])return stop("SECOND_OBJECT_UNKNOWN");
    out.source=s.object[id-1];
    {
        OwnRoute m(c);int i=idx(out.source);
        if(!m.ordinary(i)||m.object(i)!=id||m.stance(out.source).first<0)
            return stop("SECOND_ORIGIN_NOT_ADMITTED");
    }
    if(kind==2){
        // Trusted T2 preparation, not instruction to a candidate or training.
        // Pay for all travel and the genuinely supported prior hand choice.
        if(h.on_decision)h.on_decision(id,out.source,"T2_PREPARATION_FACE");
        if(auto why=face_coord(c,out.source,h))return stop(why);
        if(!live(c))return stop("EXPIRED_DURING_PREP");
        auto local=gnle15::capture(c.view(),c.scene().body);
        if(local.wall!=0||local.station||local.front!=id||local.hand)return stop("UNQUALIFIED_PREP_CUE");
        const int code=hands.choose(local,{gnle15::GoalKind::InHand,id},3).b2a.preferred;
        if(!legal_hand(c,code))return stop("PREP_ACTION_UNKNOWN");
        if(h.on_decision)h.on_decision(id,out.source,code==3?"T2_PREPARATION_CODE_3":"T2_PREPARATION_CODE_4");
        const auto paid=gnle12::paid_action(c,static_cast<Action>(code),h);
        const auto origin=c.held_origin();
        if(!paid.picked||paid.picked_id!=id||c.view().holding!=id||!origin||
           !eq(*origin,out.source)||c.item_at(out.source)!=0) return stop("PREP_NOT_HELD");
        if(!live(c))return stop("EXPIRED_DURING_PREP");
    }
    if(kind==3){
        // Whole requested relation already physically true. No hand submission
        // or hidden placement and no new transfer credit is possible here.
        out.goal.dest=out.source;
        if(h.on_sites)h.on_sites(2,id,draw,std::vector<P>{out.source},out.source);
        if(!achieved(c,out.goal))return stop("ALREADY_GOAL_NOT_OBSERVED");
    }else{
        OwnRoute m(c);const auto sites=m.pool(out.source);
        std::optional<P> chosen;
        if(!sites.empty())chosen=sites[draw%sites.size()];
        if(h.on_sites)h.on_sites(2,id,draw,sites,chosen);
        if(!chosen)return stop("NO_KNOWN_DISTINCT_DESTINATION");
        out.goal.dest=*chosen;
        need(!eq(out.source,*chosen)&&c.item_at(*chosen)==0&&
            c.view().holding==(kind==2?id:0),"unqualified source/target at common cut");
    }
    out.eligible=true;return stop("READY");
}

Outcome run_arm(Carry& c,const FinalGoal& goal,const Skill& skill,
                const gnle15::Learner& hands,int arm,const Signals& sinks){
    need(!c.pending()&&hands.frozen()&&skill.frozen()&&token_ok(goal.token)&&
         idx(goal.dest)>=0&&arm>=0&&arm<=5,"invalid common cut or arm");
    Outcome out;
    auto finish=[&](const char* why){out.physical=achieved(c,goal);out.status=why;return out;};
    std::optional<Request> no_change;
    unsigned cursor=0;
    for(;;){
        const Own o=own_input(c,goal);
        const Request q=skill.choose(static_cast<Arm>(arm),o,goal,cursor);
        if(sinks.on_request)sinks.on_request(c,arm,goal,o,q,cursor);
        if(q.op==Op::Unknown)return finish("UNKNOWN");
        if(q.op==Op::Done){out.claim=true;return finish(achieved(c,goal)?"DONE":"FALSE_CLAIM");}
        if(!live(c))return finish("CLOCK_EXPIRED");
        if(q.op==Op::Face){
            ++out.faces;const int before=c.step();
            if(auto why=face_coord(c,q.point,sinks.guided.native))return finish(why);
            if(c.step()==before)return finish("REPEATED_FACE");
            no_change.reset();continue;
        }
        need(q.op==Op::Hand,"unknown operation outside admitted menu");
        if(!eq(front(c),q.point))return finish("REQUEST_NOT_FACING");
        if(!legal_hand(c,q.code))return finish("REFUSED_HAND");
        if(no_change&&no_change->node==q.node&&no_change->code==q.code&&
           eq(no_change->point,q.point))return finish("REPEATED_NO_EFFECT");
        // A legitimately ineffective choice still consumes one actual native
        // action and its native charge. No rescue action is supplied.
        const auto r=gnle12::paid_action(c,static_cast<Action>(q.code),sinks.guided.native);
        ++out.hands;++cursor;
        if(r.next.holding==o.local.hand&&r.next.cells[17].object==o.local.front){
            ++out.no_effects;no_change=q;
        }else no_change.reset();
    }
}
} // namespace gnle16
