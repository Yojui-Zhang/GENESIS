#include "activity.hpp"
#include <algorithm>
#include <bitset>
#include <stdexcept>
#include <vector>

namespace gnle13 {
namespace {
using Act=gnle::Action;
constexpr int N=gnle11::CarryOwn::N, K=gnle11::CarryOwn::K, R=N/2;
void need(bool ok,const char* message) { if(!ok) throw std::logic_error(message); }
bool token(int id) { return id==1 || id==2; }
bool same(Point a,Point b) { return a.x==b.x && a.y==b.y; }
void say(const Hooks& h,int id,std::optional<Point> p,const char* what) {
    if(h.on_decision) h.on_decision(id,p,what);
}
void recording(const Hooks& h) {
    need(h.on_before && h.on_commit && h.on_paid,"missing actual paid receipt sinks");
}

// One physical Pick then one changed Drop. Null result means a witnessed transfer.
// Mandatory selection is the original after-Pick native selector. Optional work uses
// exactly its already fixed common-cut target, even if new cells are later observed.
const char* relocate(Carry& c,int seq,int id,std::uint64_t draw,const Option* fixed,const Hooks& h) {
    need(token(id) && !c.pending() && !c.view().holding,"unsettled transfer start");
    if(fixed && !fixed->target) return "NO_LAWFUL_OPTION";
    const auto sc=c.scene();
    if(!sc.object_seen[id-1]) return "UNKNOWN";
    const Point from=sc.object[id-1];
    say(h,id,{},fixed?"OPTIONAL_PICK":"MANDATORY_PICK");
    while(!c.done() && !c.view().holding) {
        const auto a=c.pursue(id); if(!a) return "BLOCKED";
        const auto r=gnle12::paid_action(c,*a,h);
        if(*a==Act::Pick) {
            if(!r.picked) return "INCOMPLETE";
            need(r.picked_id==id && c.view().holding==id && c.held_origin() &&
                 same(*c.held_origin(),from) && c.item_at(from)==0,"Pick did not remove the nominated own token");
        }
    }
    if(c.done()) return "INCOMPLETE"; // including a successful Pick in the final legal slot
    need(c.view().holding==id && c.held_origin(),"missing paid Pick");
    const auto pool=c.drop_sites();
    std::optional<Point> to;
    if(fixed) {
        to=fixed->target;
        if(std::none_of(pool.begin(),pool.end(),[&](Point p){return same(p,*to);})) return "BLOCKED";
    } else {
        if(!pool.empty()) to=pool[draw%pool.size()];
        if(h.on_sites) h.on_sites(seq,id,draw,pool,to);
        if(!to) return "BLOCKED";
    }
    need(to && !same(from,*to),"same-cell relocation");
    say(h,id,to,fixed?"OPTIONAL_DROP":"MANDATORY_DROP");
    while(!c.done()) {
        const auto occupied=c.item_at(*to);
        if(!occupied) return "UNKNOWN";
        if(*occupied) return "BLOCKED";
        const auto a=c.place(*to); if(!a) return "BLOCKED";
        const auto r=gnle12::paid_action(c,*a,h);
        if(*a==Act::Drop) {
            if(!r.dropped) return "INCOMPLETE";
            need(r.dropped_id==id && !c.view().holding && !c.held_origin() &&
                 c.item_at(from)==0 && c.item_at(*to)==id,"changed Drop not confirmed by own observations");
            return nullptr;
        }
    }
    return "INCOMPLETE";
}
bool adjacent(const std::bitset<K>& reach,int i) {
    return (i>=N && reach[i-N]) || (i+N<K && reach[i+N]) ||
           (i%N>0 && reach[i-1]) || (i%N+1<N && reach[i+1]);
}
} // namespace

gnle12::Progress prefix(Carry& c,int first,const std::array<std::uint64_t,2>& draws,const Hooks& h) {
    need(token(first) && !c.pending() && !c.done() && c.step()==0 && c.cost()==0 &&
         !c.view().holding && h.on_goal,"prefix requires blank native birth and a single external grant sink");
    recording(h); gnle12::Progress p;
    for(;;) {
        if(c.done()) {p.status="INCOMPLETE"; return p;}
        const auto seen=c.scene().object_seen;
        if(seen[0] && seen[1]) break;
        const auto a=c.scout(); if(!a) {p.status="UNKNOWN"; return p;}
        gnle12::paid_action(c,*a,h);
    }
    h.on_goal(c); // one external obligation, issued without destinations, expiry manipulation or later reissue
    for(int k=0;k<2;++k) {
        const int id=k==0?first:3-first;
        if(const auto* why=relocate(c,k+1,id,draws[k],nullptr,h)) {p.status=why; return p;}
        ++p.moves;
    }
    need(!c.pending() && !c.view().holding,"two changed transfers did not settle");
    p.status=c.done() || !c.view().remaining?"PREFIX_EXPIRED":"CHOICE_READY";
    return p;
}

Option freeze_optional(const Carry& c,int id,std::uint64_t selector,const Hooks* rec) {
    need(token(id) && !c.pending() && !c.done() && !c.view().holding && c.view().remaining>0,
         "option needs a live settled choice cut");
    const auto sc=c.scene();
    need(sc.object_seen[0] && sc.object_seen[1],"choice cut lacks observed mandatory objects");
    Option plan; plan.id=id; plan.selector=selector; plan.cut_step=c.step(); plan.source=sc.object[id-1];
    // Use only the map suffix of the actor's OWN existing GCA1 v1 checkpoint.
    // Its 62 header bytes include identity/charge fields; neither those fields nor terrain
    // are used to select the destination. No world export, seed, memory-origin or path-length ranking.
    const auto own=c.actor_bytes(); constexpr std::size_t H=62;
    need(own.size()==H+4*K && own[0]=='G' && own[1]=='C' && own[2]=='A' && own[3]=='1' &&
         own[4]==1 && own[5]==0 && own[6]==0 && own[7]==0,"unknown actor map wire format");
    auto open=[&](int i){return own[H+4*i]==1;};            // packed wall = wall + 1; only known floor
    need(sc.body.x>=-R && sc.body.x<=R && sc.body.y>=-R && sc.body.y<=R,"own body outside map");
    const int body=(sc.body.y+R)*N+sc.body.x+R; need(open(body),"body not on observed floor");
    std::bitset<K> reach; reach.set(body);
    bool changed;
    do { changed=false;
        for(int i=0;i<K;++i) if(!reach[i] && open(i) && adjacent(reach,i)) {reach.set(i); changed=true;}
    } while(changed);
    auto legal=[&](int i){const auto q=H+4*i;
        return open(i) && !own[q+1] && !own[q+2] && adjacent(reach,i);
    }; // excludes stations, occupied cells (including optional source), unknowns, and no reachable facing stance
    for(int i=0;i<K;++i) if(legal(i)) ++plan.sites;
    std::vector<Point> logpool; const bool log=rec && bool(rec->on_sites);
    if(log) logpool.reserve(plan.sites); // optional recorder output only; not an input to choices
    if(plan.sites) {
        const auto wanted=selector%plan.sites; std::size_t rank=0;
        for(int i=0;i<K;++i) if(legal(i)) {
            const Point p{i%N-R,i/N-R};
            if(rank++==wanted) plan.target=p;
            if(log) logpool.push_back(p);
        }
        need(plan.target && !same(*plan.target,*plan.source),"common-cut selector lost its target");
    }
    if(log) rec->on_sites(3,id,selector,logpool,plan.target);
    return plan;
}

Suffix suffix(Carry& c,gnle12::Memory& m,const Option& opt,bool go,const Hooks& h) {
    need(token(opt.id) && opt.cut_step==c.step() && opt.source && bool(opt.target)==(opt.sites>0) &&
         !c.pending() && !c.done() && !c.view().holding && !m.pending_move() && c.view().remaining>0 &&
         m.owner()==c.owner() && m.world()==c.world() && m.step()==c.step() && m.cost()==c.cost() &&
         m.granted() && !m.finished() && m.event_count()==2 && m.event(0).id!=m.event(1).id,
         "suffix not at the original, live, two-transfer choice cut");
    recording(h);
    const auto sc=c.scene();need(sc.object_seen[opt.id-1] && same(*opt.source,sc.object[opt.id-1]),
                                "option source differs from the cut");
    const auto origins=m.project(2); // retained first actual Pick sites, taken BEFORE any branch suffix work
    need(origins.pending && origins.certifies_original && origins.destination[0] && origins.destination[1],
         "cut lacks the shared B2 original-source obligation");
    Suffix s;
    if(go) {
        if(const auto* why=relocate(c,3,opt.id,opt.selector,&opt,h)) s.optional_status=why;
        else {s.optional_status="MOVED"; s.optional_done=true;}
    }
    // Even a failed optional choice reaches the same original restore routine from its REAL current state;
    // incomplete hand/timeout/cycle remain failures. No recovery teleport, extra allowance or redo.
    say(h,0,{},"BEGIN_ORIGINAL_RESTORE");
    s.restore=gnle12::perform_restore(c,origins.destination,origins.pending,h);
    s.restored=m.finish_if_observed(c,origins);
    need(s.restored==s.restore.endpoints,"restoration certification does not match observed endpoints");
    return s;
}
} // namespace gnle13
