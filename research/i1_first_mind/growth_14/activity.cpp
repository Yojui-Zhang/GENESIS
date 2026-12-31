#include "activity.hpp"
#include <stdexcept>

namespace gnle12 {
namespace {
using Action=gnle::Action;
bool is_id(int id) {return id==1||id==2;}
bool same(Point a,Point b) {return a.x==b.x && a.y==b.y;}
void require(bool ok,const char* why) {if(!ok) throw std::logic_error(why);}
Point front(const Carry& c) {
    static constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
    const auto s=c.scene();require(s.heading>=0 && s.heading<4,"invalid own heading");
    return {s.body.x+dx[s.heading],s.body.y+dy[s.heading]};
}
void tell(const Hooks& hooks,int id,std::optional<Point> target,const char* s) {
    if(hooks.on_decision) hooks.on_decision(id,target,s);
}
Progress leave(Progress p,const char* s) {p.status=s;return p;}

// Execute each navigation primitive *in* the existing native world. A truthful
// "got it" is only available after the pre-view hand/front and paid next-view
// agree. Carry independently rejects any inconsistent physical receipt.
const char* pick(Carry& c,int id,const Hooks& h) {
    require(is_id(id) && !c.pending() && !c.view().holding,"unsettled/mismatched Pick request");
    while(!c.done() && c.view().remaining>0) {
        auto sc=c.scene();
        if(!sc.object_seen[id-1]) return "UNKNOWN";
        auto a=c.pursue(id);if(!a) return "BLOCKED";
        const auto pre=c.view();const auto source=front(c);
        auto r=paid_action(c,*a,h);
        if(*a==Action::Pick) {
            if(!r.picked) return "INCOMPLETE";
            require(pre.holding==0 && pre.cells[17].object==id &&
                    r.picked_id==id && c.view().holding==id &&
                    c.view().cells[17].object==0 && c.held_origin() &&
                    same(*c.held_origin(),source) && c.item_at(source)==0,
                    "real Pick evidence not bound to nominated own object");
            return nullptr;
        }
    }
    return "INCOMPLETE";
}

const char* drop(Carry& c,int id,Point destination,const Hooks& h) {
    require(!c.pending() && is_id(id) && c.view().holding==id && c.held_origin(),
            "unsettled/mismatched Drop request");
    const auto source=*c.held_origin();
    if(same(source,destination)) return "BLOCKED"; // no paid round trip to same cell
    while(!c.done() && c.view().remaining>0) {
        auto occ=c.item_at(destination);if(!occ) return "UNKNOWN";if(*occ) return "BLOCKED";
        auto a=c.place(destination);if(!a) return "BLOCKED";
        const auto pre=c.view();const auto acted_front=front(c);
        auto r=paid_action(c,*a,h);
        if(*a==Action::Drop) {
            if(!r.dropped) return "INCOMPLETE";
            require(pre.holding==id && pre.cells[17].wall==0 && !pre.cells[17].station &&
                    !pre.cells[17].object && same(acted_front,destination) &&
                    r.dropped_id==id && !c.view().holding && c.view().cells[17].object==id &&
                    !c.held_origin() && c.item_at(destination)==id && c.item_at(source)==0,
                    "reported relocation lacks real post-Drop public confirmation");
            return nullptr;
        }
    }
    return "INCOMPLETE";
}
} // namespace

gnle11::Paid paid_action(Carry& c,gnle::Action a,const Hooks& h) {
    require(!c.pending()&&!c.done()&&c.view().remaining>0,"action at illegal Carry cut");
    const auto before_step=c.step(),before_cost=c.cost();
    const auto acted_front=front(c);
    if(h.on_before) h.on_before(c,a);
    const auto commit=c.begin(a);if(h.on_commit) h.on_commit(c,commit);
    auto r=c.finish();
    require(c.step()==before_step+1 && c.cost()==before_cost+r.cost && r.cost>0 &&
        r.total==c.cost() && r.commit.step==before_step && r.commit.action==a &&
        r.commit.owner==c.owner() && r.commit.world==c.world(),"unpaid or detached action");
    if(h.on_paid) h.on_paid(c,r,acted_front);
    return r;
}

Progress perform_prefix(Carry& c,int first,int third,const std::array<std::uint64_t,3>& draws,
                        const Hooks& h) {
    Progress out;
    require(is_id(first)&&is_id(third)&&!c.pending()&&!c.done()&&c.step()==0&&c.cost()==0&&
            !c.view().holding,"prefix needs actual blank birth");
    // Only two own object sightings are needed for this task, not a reference station.
    for(;;) {
        const auto sc=c.scene();
        if(sc.object_seen[0]&&sc.object_seen[1]) break;
        if(c.done()||!c.view().remaining) return leave(out,"INCOMPLETE");
        const auto a=c.scout();if(!a) return leave(out,"UNKNOWN");
        paid_action(c,*a,h);
    }
    if(c.done()||!c.view().remaining) return leave(out,"INCOMPLETE");
    if(h.on_goal) h.on_goal(c); // only such call, no coordinates or truth supplied
    const std::array<int,3> order{{first,3-first,third}};
    for(int k=0;k<3;++k) {
        const int id=order[k];
        tell(h,id,std::nullopt,"TEMPORARY_PICK");
        if(const char* why=pick(c,id,h)) return leave(out,why);
        // Frozen selector consumed against the entire lawful, y-major pool.
        // No old-site lookup or outcome-dependent suppression/reselection.
        const auto pool=c.drop_sites();std::optional<Point> dest;
        if(!pool.empty()) dest=pool[draws[k]%pool.size()];
        if(h.on_sites) h.on_sites(k+1,id,draws[k],pool,dest);
        if(!dest) return leave(out,c.done()?"INCOMPLETE":"BLOCKED");
        tell(h,id,*dest,"TEMPORARY_DROP");
        if(const char* why=drop(c,id,*dest,h)) return leave(out,why);
        ++out.moves;
    }
    require(!c.pending()&&!c.view().holding&&out.moves==3,"prefix cut not settled");
    return leave(out,"PREFIX_READY"); // path/remaining-budget eligibility is NOT an actor input
}

Progress perform_restore(Carry& c,const Targets& nominations,bool active,const Hooks& h) {
    Progress out;
    if(!active) return leave(out,"NO_ACTIVE_GOAL");
    if(c.pending()||c.view().holding) return leave(out,"INCOMPLETE");
    // No actor-side evaluator, old task text, allocation selectors or old commands.
    // The arm's own historical readout is freshly supplied after settled resume.
    for(int i=0;i<2;++i) if(!nominations[i]) {
        tell(h,i+1,std::nullopt,"UNKNOWN_SOURCE");return leave(out,"UNKNOWN");
    }
    if(same(*nominations[0],*nominations[1])) {
        tell(h,0,std::nullopt,"CONFLICTING_NOMINATIONS");return leave(out,"UNKNOWN");
    }
    for(;;) {
        int selected=0,waiting=0;bool all=true;
        for(int i=0;i<2;++i) {
            const auto seen=c.item_at(*nominations[i]);
            if(!seen) {tell(h,i+1,nominations[i],"UNKNOWN_DESTINATION");return leave(out,"UNKNOWN");}
            if(*seen==i+1) continue;
            all=false;
            if(*seen) {if(!selected) ++waiting;continue;}
            if(!selected) selected=i+1; // deterministic ID; no shortest-truth scheduling
        }
        if(all) {
            out.endpoints=true;return leave(out,"ENDPOINTS_REACHED"); // not "true initial" certification
        }
        if(c.done()||!c.view().remaining) return leave(out,"INCOMPLETE");
        if(!selected) {tell(h,0,std::nullopt,"OCCUPIED_CYCLE");return leave(out,"BLOCKED");}
        if(waiting) ++out.replans;
        const auto dest=*nominations[selected-1];
        tell(h,selected,dest,"RESUME_BY_OWN_HISTORY");
        if(const char* why=pick(c,selected,h)) return leave(out,why);
        if(const char* why=drop(c,selected,dest,h)) return leave(out,why);
        ++out.moves;
        require(out.moves<=2,"repeated restore transfer to a nominated endpoint");
    }
}
} // namespace gnle12
