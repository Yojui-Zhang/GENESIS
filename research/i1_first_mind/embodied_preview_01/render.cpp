#include "render.hpp"
#include <array>
#include <cstddef>
#include <locale>
#include <sstream>
#include <stdexcept>

namespace epv {
namespace {
using Actor = gnle7::Individual;
constexpr int side = 25, mid = 12;
constexpr int dx[] = {0,1,0,-1}, dy[] = {-1,0,1,0};
const char* heading(int d) { return std::array<const char*,4>{"N","E","S","W"}.at(d); }
const char* action(int a) {
    return std::array<const char*,6>{"forward","left","right","pick","drop","stop"}.at(a);
}
void require(bool ok) { if (!ok) throw std::runtime_error("unsupported preview individual state"); }
std::ostringstream stream() {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    return s;
}
struct Cell { int wall = -1, station = 0, object = 0, surface = -1; };
struct PrivateView {
    std::array<Cell, side*side> cells{};
    int x = mid, y = mid, last_action = -1, last_step = -1, cost = 0, pre_hand = 0, front = -1;
    bool moved = false;
};
// Read exactly GI7 v1 from the actor, not a joint checkpoint or world. Export
// checks the settled actor; the only nested payload used for tiles is the navigator.
PrivateView private_view(const Actor& a) {
    const auto bytes = a.export_state();
    gnle7::Reader r(bytes);
    require(r.u8()=='G' && r.u8()=='I' && r.u8()=='7' && r.u8()==1);
    require(r.u64()==a.owner() && r.u64()==a.world_id() &&
            r.u64()==a.lifetime_steps() && r.u64()==a.lifetime_entries() &&
            r.i32()==a.step() && r.i32()==a.world_cost() &&
            r.boolean()==a.success() && r.boolean()==a.terminal());
    const bool last = r.boolean();
    require(last==(a.step()>0) && bytes.size()==(last ? 2746u : 2697u));
    r.blob(107); // Current observation is already exposed directly by the actor.
    PrivateView v;
    if (last) {
        require(r.u64()==a.owner()); v.last_step=r.i32();
        r.u64(); v.last_action=r.u8(); r.u64(); // pre-observation equality fields, not displayed
        v.cost=r.u8(); v.pre_hand=r.u8(); v.front=int(r.u8())-1; v.moved=r.boolean();
        r.u64(); r.u64(); // post-observation equality fields
        require(v.last_step==a.step()-1 && v.last_action<=5 && v.cost>=1 && v.cost<=6 &&
                v.pre_hand<=2 && v.front>=-1 && v.front<=2);
    }
    require(r.u32()==32);
    const auto model=r.blob(32);
    require(model[0]==1 && model[1]==4 && r.u32()==2503 && bytes.size()-r.pos==2503);
    require(r.u8()==1); v.x=r.u8(); v.y=r.u8();
    const auto pos=a.relative_pos();
    require(v.x<side && v.y<side && v.x-mid==pos.x && v.y-mid==pos.y);
    std::size_t known=0;
    for (auto& c : v.cells) {
        c.wall=int(r.u8())-1; c.station=r.u8(); c.object=r.u8(); c.surface=int(r.u8())-1;
        require(c.wall>=-1 && c.wall<=1 && c.station<=2 && c.object<=2 &&
                (c.wall==0 ? c.surface>=0 && c.surface<=2
                           : c.surface==-1 && c.station==0 && c.object==0));
        if(c.wall>=0) ++known;
    }
    r.end(); require(known==a.known_cells()); return v;
}
std::string hand(int h) { return h==0 ? "empty" : std::to_string(h); }
int learned(const Actor& a) {
    int n=0; for(int h=0;h<2;++h) for(int s=0;s<3;++s) n+=a.known(s,h); return n;
}
} // namespace

std::string status(const Actor& a, bool paused) {
    const auto v=private_view(a); const auto& b=a.observation().base;
    auto o=stream();
    o<<"STATUS owner="<<a.owner()<<" world_id="<<a.world_id()<<" step="<<a.step()
     <<" remaining="<<b.remaining<<" holding="<<hand(b.holding)<<" task=carry target_object="<<b.target_object
     <<" target_station="<<b.target_station<<" heading="<<heading(b.dir)<<" rel_x="<<v.x-mid<<" rel_y="<<v.y-mid
     <<" paused="<<int(paused)<<" terminal="<<int(a.terminal())<<" success="<<int(a.success())
     <<" world_cost="<<a.world_cost()<<" lifetime_steps="<<a.lifetime_steps()<<" lifetime_entries="<<a.lifetime_entries()
     <<" known_cells="<<a.known_cells()<<" learned_conditions="<<learned(a)<<"/6";
    if(v.last_action<0) o<<"\nLAST action=none";
    else o<<"\nLAST action="<<action(v.last_action)<<" from_step="<<v.last_step
          <<" accepted=1 cost="<<v.cost<<" moved="<<int(v.moved)<<" pre_hand="<<hand(v.pre_hand)
          <<" post_hand="<<hand(b.holding)<<" front_surface="<<(v.front<0?"?":std::to_string(v.front));
    return o.str();
}

std::string look(const Actor& a) {
    const auto& ob=a.observation(); auto o=stream();
    o<<"LOOK dimensions=5x5 heading="<<heading(ob.base.dir)<<" frame=body forward=top right=right"
     <<" cell=terrain:station:object center=@ unknown=? wall=#";
    for(int f=2;f>=-2;--f) {
        o<<"\nf="<<f;
        for(int r=-2;r<=2;++r) {
            const auto k=(f+2)*5+r+2; const auto& c=ob.base.cells[k];
            o<<' '; if(f==0 && r==0) o<<'@';
            if(c.wall<0) o<<'?'; else if(c.wall==1) o<<'#';
            else o<<ob.surface[k]<<':'<<c.station<<':'<<c.object;
        }
    }
    return o.str();
}

std::string map(const Actor& a) {
    const auto v=private_view(a); const auto& ob=a.observation().base;
    std::array<bool,side*side> visible{};
    const int d=ob.dir, right=(d+1)%4;
    for(int f=-2;f<=2;++f) for(int r=-2;r<=2;++r) {
        if(ob.cells[(f+2)*5+r+2].wall<0) continue;
        const int x=v.x+f*dx[d]+r*dx[right], y=v.y+f*dy[d]+r*dy[right];
        if(x>=0 && x<side && y>=0 && y<side) visible[y*side+x]=true;
    }
    auto o=stream();
    o<<"MAP dimensions=25x25 frame=relative north=up east=right first_x=-12 last_x=12"
     <<" rel_x="<<v.x-mid<<" rel_y="<<v.y-mid<<" known_cells="<<a.known_cells()
     <<"\ncolumns=remembered_terrain|remembered_features|visibility"
     <<" terrain=?/#/0-2 features=?/#/./S/O/B visibility=?/M/V/@";
    for(int y=0;y<side;++y) {
        std::string terrain,features,coverage;
        for(int x=0;x<side;++x) {
            const int k=y*side+x; const auto& c=v.cells[k];
            terrain+=c.wall<0?'?':c.wall==1?'#':char('0'+c.surface);
            features+=c.wall<0?'?':c.wall==1?'#':c.station?(c.object?'B':'S'):(c.object?'O':'.');
            coverage+=x==v.x&&y==v.y?'@':visible[k]?'V':c.wall>=0?'M':'?';
        }
        o<<"\ny="<<y-mid<<" |"<<terrain<<'|'<<features<<'|'<<coverage<<'|';
    }
    for(int k=0;k<side*side;++k) {
        const auto& c=v.cells[k];
        if(c.station||c.object)
            o<<"\nLANDMARK rel_x="<<k%side-mid<<" rel_y="<<k/side-mid
             <<" station="<<c.station<<" object="<<c.object<<" surface="<<c.surface;
    }
    return o.str();
}

std::string memory(const Actor& a) {
    auto o=stream();
    o<<"MEMORY owner="<<a.owner()<<" lifetime_steps="<<a.lifetime_steps()
     <<" lifetime_entries="<<a.lifetime_entries()<<" known_cells="<<a.known_cells()
     <<" learned_conditions="<<learned(a)<<"/6";
    for(int h=0;h<2;++h) for(int s=0;s<3;++s) {
        o<<"\nCOST surface="<<s<<" hand="<<(h?"loaded":"empty")<<" samples="<<a.samples(s,h)<<" value=";
        if(a.known(s,h)) o<<a.predict(s,h); else o<<'?';
    }
    return o.str();
}
} // namespace epv
