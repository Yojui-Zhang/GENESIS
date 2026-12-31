#include "activity.hpp"
#include <stdexcept>

namespace gnle15 {
namespace {
using Action=gnle::Action;
void need(bool b,const char* why){if(!b)throw std::logic_error(why);}
bool id_ok(int n){return n==1||n==2;}
bool code_ok(int n){return n==3||n==4;}
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
void check_task(const Task& t){
    need(id_ok(t.first),"GNLE15 task id outside observed token alphabet");
    for(int x:t.cold) need(code_ok(x),"GNLE15 frozen order outside public hand menu");
}
Point ahead(const Carry& c){
    constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
    const auto scene=c.scene();need(scene.heading>=0&&scene.heading<4,"bad public heading");
    return {scene.body.x+dx[scene.heading],scene.body.y+dy[scene.heading]};
}
bool live(const Carry& c){return !c.pending()&&!c.done()&&c.view().remaining>0;}
bool motion(Action a){return a==Action::Forward||a==Action::Left||a==Action::Right;}
Result finish(Result r,const char* status){r.status=status;return r;}

// Guard the destination *before* consulting either existing navigation helper. The
// only point where its native to_front() can yield a hand code is when already
// adjacent AND pointing at that exact target. No helper is called at that point.
const char* face(Carry& c,const Goal& g,Point target,const Signals& s){
    while(live(c)){
        if(same(ahead(c),target)) return nullptr;
        const bool from_scene=g.kind==GoalKind::InHand;
        if(from_scene){
            const auto sc=c.scene();
            if(c.view().holding||!sc.object_seen[g.token-1]||!same(sc.object[g.token-1],target))
                return "UNKNOWN_OBJECT";
        } else if(c.view().holding!=g.token||c.item_at(target)!=0) return "UNKNOWN_SITE";
        const auto next=from_scene?c.pursue(g.token):c.place(target);
        if(!next)return "NO_KNOWN_ROUTE";
        need(motion(*next),"non-locomotion command at a strictly non-facing cut");
        gnle12::paid_action(c,*next,s.native);
    }
    return "CLOCK_EXPIRED";
}

// Proof that *both* codes are independently payable at the current settled clock.
// Check using own current sight, source and held object only; never try a code as
// a permission probe. No code-specific availability bit is given to a chooser.
bool two_payable(const Carry& c,const Goal& g,Point target){
    if(!live(c)||!same(ahead(c),target))return false;
    const auto& v=c.view();const auto f=v.cells[17];
    if(f.wall!=0||f.station!=0||v.surface[17]<0||v.surface[17]>2)return false;
    const auto origin=c.held_origin();const auto known=c.item_at(target);
    if(!known||*known!=f.object)return false;
    if(g.kind==GoalKind::InHand)
        return !v.holding&&!origin&&f.object==g.token;
    return v.holding==g.token&&origin&&!same(*origin,target)&&f.object==0;
}

bool unchanged_effect(const gnle8::PublicObs& a,const gnle8::PublicObs& b,Point pa,Point pb){
    if(!same(pa,pb)||a.dir!=b.dir||a.initial_dir!=b.initial_dir||a.holding!=b.holding||
        a.reference!=b.reference||a.surface!=b.surface)return false;
    for(unsigned i=0;i<a.cells.size();++i){
        const auto u=a.cells[i],v=b.cells[i];
        if(u.wall!=v.wall||u.station!=v.station||u.object!=v.object)return false;
    }
    return true; // actual clock and paid cost were checked separately by paid_action
}
const Guess& select(const Choices& c,Arm arm){
    switch(arm){
        case Arm::B0:return c.b0; case Arm::B1:return c.b1; case Arm::B2:return c.b2;
        case Arm::B2a:return c.b2a; case Arm::B34:return c.b34; case Arm::B5:return c.b5;
    }
    throw std::logic_error("unknown preregistered comparison");
}

const char* satisfy(Carry& c,const Learner& model,Learner* learning,Arm arm,
                    const Demand& d,const Signals& s,Result& out){
    if(auto why=face(c,d.goal,d.front,s))return why;
    if(!two_payable(c,d.goal,d.front))return "NOT_A_TWO_PAYABLE_CUT";
    const bool in_hand=d.goal.kind==GoalKind::InHand;
    if(in_hand)out.entry=true; // PRE-outcome denominator, even with one tick left
    const auto cue=capture(c.view(),c.scene().body);
    auto opts=model.choose(cue,d.goal,d.cold);
    if(arm==Arm::B5)opts.b5=known_engine_upper(cue,d.goal,d.cold); // extra prior on THIS arm only
    const int first=select(opts,arm).code;
    need(code_ok(first)&&(!learning||first==d.cold),"bad hand choice or non-cold training");
    if(s.on_demand)s.on_demand(c,d,opts); // before any hand submission
    for(int n=1;n<=2;++n){
        if(!live(c))return "CLOCK_EXPIRED";
        if(!two_payable(c,d.goal,d.front))return "NOT_A_TWO_PAYABLE_CUT";
        const int code=n==1?first:7-first;
        const auto pre=c.view();const auto here=c.scene().body;
        const auto before=capture(pre,here);
        need(!meets(before,d.goal),"already-satisfied demand must never submit a hand probe");
        if(s.on_hand_before)s.on_hand_before(c,d,n,code);
        const auto r=gnle12::paid_action(c,static_cast<Action>(code),s.native);
        const auto there=c.scene().body;const auto after=capture(r.next,there);
        need(same(here,there)&&same(ahead(c),d.front),"hand primitive changed pose");
        const bool met=meets(after,d.goal),no_effect=unchanged_effect(pre,r.next,here,there);
        if(met){
            const auto origin=c.held_origin();
            if(in_hand) need(r.next.holding==d.goal.token&&r.next.cells[17].object==0&&
                origin&&same(*origin,d.front)&&c.item_at(d.front)==0,"unconfirmed hand objective");
            else need(!r.next.holding&&r.next.cells[17].object==d.goal.token&&!origin&&
                c.item_at(d.front)==d.goal.token,"unconfirmed front objective");
        }
        if(learning)learning->observe(before,code,after,r.cost,d.goal);
        ++out.attempts;if(no_effect)++out.no_effects;
        if(s.on_hand_after)s.on_hand_after(c,d,n,code,r.cost,met,no_effect);
        if(met){
            if(in_hand){out.picked=true;out.first_pick=n==1;}
            else {out.placed=true;out.first_place=n==1;}
            return nullptr; // never issue an alternative after a real success
        }
    }
    return "OBJECTIVE_UNMET";
}

Result relocate(Carry& c,const Learner& model,Learner* learning,const Task& task,
                int ordinal,Arm arm,const Signals& s,Result r){
    const int k=ordinal-1,id=ordinal==1?task.first:3-task.first;
    if(!live(c))return finish(r,"CLOCK_EXPIRED");
    const auto sc=c.scene();
    if(c.view().holding||!sc.object_seen[id-1])return finish(r,"UNKNOWN_OBJECT");
    const Point source=sc.object[id-1];
    const Demand grasp{ordinal,{GoalKind::InHand,id},source,task.cold[2*k]};
    if(auto why=satisfy(c,model,learning,arm,grasp,s,r))return finish(r,why);
    const auto pool=c.drop_sites();std::optional<Point> dest;
    if(!pool.empty())dest=pool[task.site[k]%pool.size()];
    if(s.native.on_sites)s.native.on_sites(ordinal,id,task.site[k],pool,dest);
    if(!dest)return finish(r,live(c)?"NO_LEGAL_DESTINATION":"CLOCK_EXPIRED");
    need(!same(*dest,source),"selected original source as destination");
    const Demand place{ordinal,{GoalKind::AtFront,id},*dest,task.cold[2*k+1]};
    if(auto why=satisfy(c,model,learning,arm,place,s,r))return finish(r,why);
    need(r.picked&&r.placed&&!c.pending()&&!c.view().holding&&
        c.item_at(source)==0&&c.item_at(*dest)==id,"relocation not confirmed by own observations");
    return finish(r,ordinal==1?"FIRST_COMPLETE":"SECOND_COMPLETE");
}
} // anonymous

Result prefix(Carry& c,Learner& l,const Task& t,const Signals& s){
    check_task(t);need(live(c)&&c.step()==0&&c.cost()==0&&!c.view().holding&&
        !l.frozen()&&l.count()==0,"training must start at a real blank birth");
    Result r;
    for(;;){
        const auto sc=c.scene();if(sc.object_seen[0]&&sc.object_seen[1])break;
        if(!live(c))return finish(r,"CLOCK_EXPIRED");
        const auto a=c.scout();if(!a)return finish(r,"UNKNOWN_OBJECTS");
        need(motion(*a),"scout not locomotion");gnle12::paid_action(c,*a,s.native);
    }
    if(!live(c))return finish(r,"CLOCK_EXPIRED");
    r.issued=true;if(s.native.on_goal)s.native.on_goal(c);
    r=relocate(c,l,&l,t,1,Arm::B0,s,r);
    if(r.placed)l.freeze();
    return r;
}
bool reach_verification_entry(Carry& c,const Task& t,const Signals& s){
    check_task(t);need(!c.pending()&&!c.view().holding&&c.step()>0,
        "entry requires settled first-relocation cut");
    if(!live(c))return false;
    const auto sc=c.scene();const int id=3-t.first;
    if(!sc.object_seen[id-1])return false;
    const Point target=sc.object[id-1];const Goal goal{GoalKind::InHand,id};
    if(face(c,goal,target,s))return false;
    return two_payable(c,goal,target); // no history/choice/outcome/second destination consultation
}
Result verify(Carry& c,const Learner& l,const Task& t,Arm arm,const Signals& s){
    check_task(t);need(!c.pending()&&!c.view().holding&&l.frozen()&&c.step()>0,
        "verification requires settled first-relocation cut and frozen learning");
    return relocate(c,l,nullptr,t,2,arm,s,{});
}
} // namespace gnle15
