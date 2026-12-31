#include "activity.hpp"
#include <algorithm>
#include <bitset>
#include <cstdlib>
#include <limits>
#include <stdexcept>

namespace gnle14 {
namespace {
using A=gnle::Action;
constexpr int N=gnle11::CarryOwn::N, K=gnle11::CarryOwn::K, R=N/2;
constexpr std::size_t H=62; // existing measured GCA1 v1 map offset
void need(bool yes,const char* why){if(!yes)throw std::logic_error(why);}
bool id_ok(int id){return id==1 || id==2;}
bool same(Point a,Point b){return a.x==b.x && a.y==b.y;}
bool excluded(Point p,const Targets& e){return (e[0] && same(p,*e[0])) || (e[1] && same(p,*e[1]));}
void sinks(const Hooks& h){need(h.on_before && h.on_commit && h.on_paid,"actual paid receipt sinks required");}
void tell(const Hooks& h,int id,std::optional<Point> p,const char* why){if(h.on_decision)h.on_decision(id,p,why);}
bool live(const Carry& c){return !c.done() && c.view().remaining>0;}
bool neighbor(const std::bitset<K>& r,int i){
    return (i>=N&&r[i-N])||(i+N<K&&r[i+N])||(i%N>0&&r[i-1])||(i%N+1<N&&r[i+1]);
}
// Observation only: no authority export, seed, target text, old coordinates or original staging hint.
// The GCA1 codec owns the pre-existing bounded wire allocation; this visitor adds one 625-bit reach mask.
template<class F> void visit_empty(const Carry& c,const Targets& exclude,F&& accept){
    if(c.pending() || c.view().holding) return;
    const auto own=c.actor_bytes();
    need(own.size()==H+4*K && own[0]=='G' && own[1]=='C' && own[2]=='A' && own[3]=='1' &&
         own[4]==1 && own[5]==0 && own[6]==0 && own[7]==0,"unrecognized existing own map");
    const auto b=c.scene().body;
    need(b.x>=-R && b.x<=R && b.y>=-R && b.y<=R,"own body outside bounded map");
    const int e=(b.y+R)*N+b.x+R;
    auto floor=[&](int i){return own[H+4*i]==1;}; // packed wall = wall + 1; zero is unknown
    need(floor(e),"no observed floor under body");
    std::bitset<K> reach; reach.set(e);
    bool changed;
    do {changed=false;
        for(int i=0;i<K;i++)if(!reach[i] && floor(i) && neighbor(reach,i)){reach.set(i);changed=true;}
    }while(changed);
    for(int i=0;i<K;i++){
        const auto q=H+4*i;const Point p{i%N-R,i/N-R};
        if(floor(i) && !own[q+1] && !own[q+2] && neighbor(reach,i) && !excluded(p,exclude)) accept(p);
    }
}
Move stop(Move m,const char* why){m.status=why;return m;}
// fixed: no target changing. neutral: a single pre-drawn selector applied AFTER the actual Pick; if
// ordinary's other first source is already free it alone is structurally excluded, never by cost/outcome.
Move transfer(Carry& c,int id,std::optional<Point> fixed,const Targets& exclude,
              int seq,std::uint64_t draw,const Hooks& h){
    sinks(h);Move m;
    if(!id_ok(id))return stop(m,"UNKNOWN");
    if(c.pending() || c.view().holding || !live(c))return stop(m,"INCOMPLETE");
    const auto s=c.scene();if(!s.object_seen[id-1])return stop(m,"UNKNOWN");
    const Point observed=s.object[id-1];
    if(fixed){
        const auto occ=c.item_at(*fixed);if(!occ)return stop(m,"UNKNOWN");
        if(*occ || same(*fixed,observed) || !known_empty_site(c,*fixed))return stop(m,"BLOCKED");
    }
    tell(h,id,fixed,"PICK_INTENT");
    while(live(c) && !c.view().holding){
        const auto action=c.pursue(id);if(!action)return stop(m,"BLOCKED");
        const auto r=gnle12::paid_action(c,*action,h);
        if(*action==A::Pick){
            if(!r.picked)return stop(m,"INCOMPLETE");
            const auto from=c.held_origin();
            need(r.picked_id==id && c.view().holding==id && from && same(*from,observed) &&
                 c.item_at(*from)==0,"Pick does not match removed observed object");
            m.from=*from;
        }
    }
    if(!live(c))return stop(m,"INCOMPLETE"); // even a Pick at the last clock is not a changed transfer
    need(m.from && c.view().holding==id,"no matching real Pick");
    std::optional<Point> target=fixed;
    if(!target){
        auto pool=c.drop_sites(); // old native known reachable ordinary pool in ascending (y,x)
        pool.erase(std::remove_if(pool.begin(),pool.end(),[&](Point p){return excluded(p,exclude);}),pool.end());
        if(!pool.empty())target=pool[draw%pool.size()];
        if(h.on_sites)h.on_sites(seq,id,draw,pool,target);
        if(!target)return stop(m,"BLOCKED");
    }
    if(same(*target,*m.from))return stop(m,"BLOCKED");
    tell(h,id,target,"DROP_INTENT");
    while(live(c)){
        const auto occ=c.item_at(*target);if(!occ)return stop(m,"UNKNOWN");if(*occ)return stop(m,"BLOCKED");
        const auto action=c.place(*target);if(!action)return stop(m,"BLOCKED");
        const auto r=gnle12::paid_action(c,*action,h);
        if(*action==A::Drop){
            if(!r.dropped)return stop(m,"INCOMPLETE");
            need(r.dropped_id==id && !c.view().holding && !c.held_origin() &&
                 c.item_at(*m.from)==0 && c.item_at(*target)==id,"no actual changed Drop at nominated site");
            m.to=*target;m.moved=true;return stop(m,"MOVED");
        }
    }
    return stop(m,"INCOMPLETE");
}
Prefix left(Prefix p,const char* why){p.status=why;return p;}
Result ended(Result r,const char* why){r.status=why;return r;}
} // namespace

bool known_empty_site(const Carry& c,Point target){
    bool found=false;visit_empty(c,Targets{},[&](Point p){if(same(p,target))found=true;});return found;
}
std::vector<Point> known_sites(const Carry& c,const Targets& exclude){
    std::vector<Point> out;visit_empty(c,exclude,[&](Point p){out.push_back(p);});return out;
}
std::optional<Point> buffer_site(const Carry& c,const Targets& exclude,Point source){
    std::optional<Point> answer;int best=std::numeric_limits<int>::max();
    visit_empty(c,exclude,[&](Point p){const int d=std::abs(p.x-source.x)+std::abs(p.y-source.y);
        if(d<best){best=d;answer=p;} // encounter order y/x is the frozen tie break
    });return answer;
}
Move perform_move(Carry& c,int id,Point target,const Hooks& h){
    return transfer(c,id,target,Targets{},0,0,h);
}

Prefix establish(Carry& c,Task task,int first,std::array<std::uint64_t,2> selectors,const Hooks& h){
    need(id_ok(first) && (task==Task::Swap || task==Task::OneWay || task==Task::Ordinary) &&
         !c.pending() && live(c) && c.step()==0 && c.cost()==0 && !c.view().holding && h.on_goal,
         "controlled exchange requires a real blank living birth and a grant sink");
    sinks(h);Prefix p;
    for(;;){
        if(!live(c))return left(p,"INCOMPLETE");
        const auto s=c.scene();if(s.object_seen[0] && s.object_seen[1])break;
        const auto a=c.scout();if(!a)return left(p,"UNKNOWN");
        gnle12::paid_action(c,*a,h);
    }
    const auto observed=c.scene();const int second=3-first;
    h.on_goal(c); // exactly one external work grant; source positions come from the ensuing actual Picks
    const auto one=transfer(c,first,{},Targets{},1,selectors[0],h);
    if(!one.moved)return left(p,one.status);
    ++p.moves;
    need(one.from && one.to && same(*one.from,observed.object[first-1]),"first actual source contradicts observations");
    // 2nd token is still at its own actual original. For ordinary this is the only
    // extra structural exclusion: don't occupy the first now-empty original.
    const Targets structural{{one.from,std::nullopt}};
    const auto two=task==Task::Ordinary ?
        transfer(c,second,{},structural,2,selectors[1],h) :
        perform_move(c,second,*one.from,h);
    if(!two.moved)return left(p,two.status);
    ++p.moves;
    need(two.from && two.to && same(*two.from,observed.object[second-1]) &&
         !same(*one.from,*two.from) && !same(*one.to,*two.from),"second actual origin does not match the controlled task");
    if(task==Task::Swap){
        const auto three=perform_move(c,first,*two.from,h);
        if(!three.moved)return left(p,three.status);
        ++p.moves;
        need(three.from && same(*three.from,*one.to) && c.item_at(*two.from)==first &&
             c.item_at(*one.from)==second && c.item_at(*one.to)==0,"real swap not established");
    }else if(task==Task::OneWay){
        need(c.item_at(*one.to)==first && c.item_at(*one.from)==second &&
             c.item_at(*two.from)==0,"one-way occupation not observed");
    }else{
        need(c.item_at(*one.to)==first && c.item_at(*two.to)==second &&
             c.item_at(*one.from)==0 && c.item_at(*two.from)==0,"ordinary origins not both free");
    }
    need(!c.pending() && !c.view().holding && !c.held_origin() && p.moves==(task==Task::Swap?3:2),
         "not a settled physical exchange cut");
    if(!live(c))return left(p,"PREFIX_EXPIRED");
    p.ready=true;return left(p,"PREFIX_READY");
}

Result baseline(Carry& c,gnle12::Memory& mem,int arm,const Hooks& h){
    sinks(h);Result r;need(arm>=0 && arm<=2 && mem.owner()==c.owner() && mem.world()==c.world() &&
        mem.step()==c.step() && mem.cost()==c.cost(),"mismatched same-world baseline cut");
    if(mem.finished()){r.restored=true;return ended(r,"ALREADY_COMPLETE");}
    if(!mem.granted())return ended(r,"NO_ACTIVE_GOAL");
    if(mem.pending_move() || c.pending() || c.view().holding)return ended(r,"INCOMPLETE");
    // B0/B1/B2 start only at the same saved source cut (2 or 3 moved events); no new work grant.
    const int n=mem.event_count();if(n<2 || n>3)return ended(r,"UNSUPPORTED_CUT");
    const auto orig=mem.project(2);
    if(!orig.pending || !orig.certifies_original || !orig.destination[0] || !orig.destination[1])
        return ended(r,"UNKNOWN");
    if(arm==2){
        // Privileged historical comparator only. n is frozen before first paid reverse transfer;
        // newly appended receipts cannot retroactively change the selected order or targets.
        for(int k=n-1;k>=0;--k){
            const auto e=mem.event(k); // COPY the original; it is not an instruction to a candidate
            if(!id_ok(e.id) || !e.result || c.item_at(e.to)!=std::optional<int>(e.id))
                return ended(r,"STALE");
            if(mem.event_count()>=gnle12::Memory::MaxEvents)return ended(r,"EVENT_LIMIT");
            tell(h,e.id,e.from,"B2_REVERSE_OWN_EVENT");
            const auto mv=perform_move(c,e.id,e.from,h);if(!mv.moved)return ended(r,mv.status);
            ++r.moves;if(!same(*orig.destination[e.id-1],e.from))++r.staged;
        }
        r.restored=mem.finish_if_observed(c,orig);
        return ended(r,r.restored?"ENDPOINTS_REACHED":"INCOMPLETE");
    }
    if(arm==1 && c.item_at(*orig.destination[0])==2 && c.item_at(*orig.destination[1])==1){
        const auto s=c.scene();if(!s.object_seen[0])return ended(r,"UNKNOWN");
        const auto temp=buffer_site(c,orig.destination,s.object[0]); // fixed ID1, current map, not the old prefix buffer
        if(!temp)return ended(r,"BLOCKED");
        tell(h,1,temp,"B1_FIXED_SWAP_BUFFER");const auto mv=perform_move(c,1,*temp,h);
        if(!mv.moved)return ended(r,mv.status);
        ++r.moves;++r.staged;
    }
    const auto q=gnle12::perform_restore(c,orig.destination,orig.pending,h);
    r.moves+=q.moves;r.replans+=q.replans;r.restored=mem.finish_if_observed(c,orig);
    need(q.endpoints==r.restored,"direct original endpoints not supported by actual receipts");
    return ended(r,q.status);
}
static_assert(2*3<=gnle12::Memory::MaxEvents,"physical source plus reverse needs at most six completed moves");
static_assert(sizeof(std::bitset<K>)<=96,"new streaming map scratch exceeded allowance");
} // namespace gnle14
