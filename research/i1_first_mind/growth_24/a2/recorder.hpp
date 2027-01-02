#pragma once
// GNLE22 A2: observation-only sidecar for the existing synchronous Session.
#include "../../growth_23/paid_body.hpp"
#include "geometry.hpp"
#include <array>
#include <cstdint>
#include <ostream>
#include <sstream>
#include <stdexcept>
#include <string>

namespace gnle22a2 {
namespace record_detail {
using B=gnle21::PaidBody;
using A=gnle::Action;
using namespace gnle19::policy_detail;
inline void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
inline int truth(bool b){return b?1:0;}
inline const char* code(gnle18::Code c){
    switch(c){
    case gnle18::Code::Paid:return "PAID";
    case gnle18::Code::Resource:return "RESOURCE";
    case gnle18::Code::Illegal:return "ILLEGAL";
    case gnle18::Code::Stale:return "STALE";
    case gnle18::Code::Blocked:return "BLOCKED";
    }
    throw std::runtime_error("unknown actual receipt code");
}
inline bool samecell(gnle::Cell a,gnle::Cell b){
    return a.wall==b.wall&&a.station==b.station&&a.object==b.object;
}
inline bool sameown(gnle15::OwnObs a,gnle15::OwnObs b){
    return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;
}
struct Snapshot {
    gnle8::PublicObs view;
    gnle8::Point pose;
    int step=0,r=0,s=0,d=0;
    bool terminal=false;
    std::array<int,K> known{},visible{}; // 0 unknown; 1 wall; 2..4 observed floor.
};
inline Snapshot snap(const B& p){
    const auto& b=p.body();const auto&e=p.evidence();
    e.match(b);
    Snapshot o{};
    o.view=b.view();o.pose=b.scene().body;
    o.step=b.step();o.r=b.reserve();o.d=b.cost();o.s=192-o.r-o.d; // public conservation, not a stock query
    o.terminal=b.done();
    auto& v=o.view;
    need(o.step>=0&&o.step<=128&&v.remaining==128-o.step&&o.r>=0&&o.s>=0&&o.s<=64&&o.d>=0,"invalid public counters");
    need(v.dir>=0&&v.dir<4&&v.holding>=0&&v.holding<=2&&index(o.pose.x,o.pose.y)>=0,
         "invalid own pose/heading/hand");
    for(int i=0;i<K;++i){o.known[i]=e.cell(i);need(o.known[i]>=0&&o.known[i]<=4,"invalid known terrain");}
    int h=v.dir,rt=(h+1)%4;
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        int j=(f+2)*5+r+2;
        const auto c=v.cells[j];const int t=v.surface[j];
        need(c.wall>=-1&&c.wall<=1&&c.object>=0&&c.object<=2&&c.station>=0&&c.station<=2,
             "invalid public cell");
        if(c.wall!=0)need(!c.object&&!c.station&&t==-1,"bad censored/wall cell");
        else need(t>=0&&t<=2,"invalid public floor surface");
        if(c.wall<0)continue; // Native -1 means censored (including outside), NOT terrain.
        int i=index(o.pose.x+f*dx[h]+r*dx[rt],o.pose.y+f*dy[h]+r*dy[rt]);
        need(i>=0&&!o.visible[i],"invalid/duplicate visible world coordinate");
        o.visible[i]=c.wall==1?1:2+t;
        need(o.known[i]==o.visible[i],"own map omits current actual sight");
    }
    need(o.view.cells[12].wall==0,"body not on observed floor");
    return o;
}
inline void point(std::ostream& o,int i){o<<'['<<i%N-R<<','<<i/N-R<<']';}
inline void points(std::ostream& o,const std::array<int,K>& a){
    o<<'[';bool comma=false;
    for(int i=0;i<K;++i)if(a[i]){if(comma)o<<',';point(o,i);comma=true;}
    o<<']';
}
inline void snapshot(std::ostream& o,const Snapshot& a){
    int wall=0,floor=0;
    for(int c:a.known){wall+=c==1;floor+=c>=2;}
    o<<"{\"step\":"<<a.step<<",\"x\":"<<a.pose.x<<",\"y\":"<<a.pose.y
     <<",\"dir\":"<<a.view.dir<<",\"initial_dir\":"<<a.view.initial_dir
     <<",\"hand\":"<<a.view.holding<<",\"remaining\":"<<a.view.remaining<<",\"terminal\":"<<truth(a.terminal)
     <<",\"r\":"<<a.r<<",\"s\":"<<a.s<<",\"d\":"<<a.d
     <<",\"view\":[";
    for(int j=0;j<25;++j){
        if(j)o<<',';
        const auto c=a.view.cells[j];
        o<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<a.view.surface[j]<<']';
    }
    o<<"],\"visible\":";points(o,a.visible);
    // Birth-relative world y-major 25x25 map, origin (-12,-12), one ASCII
    // digit per cell with the Evidence coding above. Exact known-before set
    // is all indices whose digit is nonzero, rather than a guessed footprint.
    o<<",\"known\":\"";for(int c:a.known)o<<char('0'+c);
    o<<"\",\"known_n\":"<<wall+floor<<",\"walls_n\":"<<wall<<",\"floors_n\":"<<floor;
    o<<'}';
}
inline void bound(std::ostream& o,const gnle22::GainBound& b){
    o<<truth(b.valid)<<','<<b.lower<<','<<b.upper<<','<<b.known_blocked<<','
     <<b.unknown_blockers<<','<<b.unknown_domain<<','<<b.considered;
}
inline void geometry(std::ostream& o,const gnle22::Geometry& g){
    o<<"{\"adjacent_legal\":"<<g.adjacent_legal<<",\"frontier_count\":"<<g.frontier_count
     <<",\"possible_frontier_unknown\":"<<g.possible_frontier_unknown<<",\"possible_adjacent_unknown\":"<<g.possible_adjacent_unknown
     <<",\"ambiguous_count\":"<<g.ambiguous_count<<",\"potential_difference\":"<<truth(g.potential_difference)
     <<",\"strict_dominance\":"<<truth(g.strict_dominance)<<",\"unresolved\":"<<truth(g.unresolved)
     <<",\"forward\":[";bound(o,g.forward);o<<"],\"candidates\":[";
    bool comma=false;
    for(const auto& c:g.candidates){
        if(comma)o<<',';comma=true;
        o<<'['<<c.at.x<<','<<c.at.y<<','<<c.hops<<','<<c.turns<<','<<c.steps<<','
         <<c.cost_lo<<','<<c.cost_hi<<','<<truth(c.possible)<<','<<truth(c.affordable)<<','<<truth(c.frontier)<<',';
        bound(o,c.gain);o<<']';
    }
    o<<"]}";
}
inline bool samepose(const Snapshot& a,const Snapshot& b){return a.pose.x==b.pose.x&&a.pose.y==b.pose.y;}
inline bool sameview(const Snapshot& a,const Snapshot& b){
    if(a.view.dir!=b.view.dir||a.view.initial_dir!=b.view.initial_dir||
       a.view.holding!=b.view.holding||a.view.remaining!=b.view.remaining||
       a.view.reference!=b.view.reference||a.view.surface!=b.view.surface)return false;
    for(int j=0;j<25;++j)if(!samecell(a.view.cells[j],b.view.cells[j]))return false;
    return true;
}
inline std::array<int,K> novelty(const Snapshot& a,const Snapshot& b){
    std::array<int,K> result{};
    for(int i=0;i<K;++i){
        const int observed=b.visible[i],old=a.known[i];
        need(!old||!observed||old==observed,"own old terrain changed");
        need(b.known[i]==(old?old:observed),"changed map is not union of actual sight with prior known map");
        if(!old&&observed)result[i]=observed;
    }
    return result;
}
inline void newpoints(std::ostream& o,const std::array<int,K>& a){
    bool comma=false;int n=0;
    o<<'[';
    for(int i=0;i<K;++i)if(a[i]){
        if(comma)o<<',';comma=true;++n;
        o<<'['<<i%N-R<<','<<i/N-R<<','<<a[i]<<']';
    }
    o<<"],\"new_n\":"<<n;
}
} // namespace record_detail

class Recorder {
    std::ostream& out_;
    bool initialized_=false;
    std::uint64_t owner_=0,world_=0;
    unsigned seq_=0;
    std::size_t bytes_=0;
    record_detail::Snapshot previous_{};
    void emit(const std::ostringstream& row){
        const auto s=row.str();
        // Bounded per-life sidecar. A row is complete and flushed before the
        // synchronous receipt callback returns; no future transaction used.
        record_detail::need(s.size()+1<=32768&&bytes_+s.size()+1<=4u*1024*1024,
                            "GNLE22 passive observation output limit");
        out_<<s<<'\n'<<std::flush;
        record_detail::need(bool(out_),"GNLE22 observation output failure");
        bytes_+=s.size()+1;
    }
public:
    explicit Recorder(std::ostream& out):out_(out){}
    void init(const gnle21::PaidBody& p){
        using namespace record_detail;
        need(!initialized_,"duplicate/foreign recorder init");
        const auto& b=p.body();
        auto now=snap(p);
        need(!now.step&&!now.d&&now.r==128&&now.s==64&&
             now.pose.x==0&&now.pose.y==0&&!now.view.holding&&!now.terminal&&
             now.known==now.visible,"nonblank observation init");
        owner_=b.owner();world_=b.world();need(owner_&&world_,"missing owner/world identity");
        const auto g=gnle22::analyze_geometry(b,p.evidence());
        std::ostringstream row;
        row<<"{\"type\":\"init\",\"seq\":0,\"owner\":"<<owner_<<",\"world\":"<<world_
           <<",\"post\":";snapshot(row,now);
        row<<",\"geometry\":";geometry(row,g);row<<'}';
        emit(row);previous_=now;initialized_=true;
    }
    void receipt(const gnle21::Paid& p,const gnle21::PaidBody& body,const char* context){
        using namespace record_detail;
        const auto& b=body.body();const auto&r=p.result;
        need(initialized_&&seq_<129&&owner_==b.owner()&&world_==b.world()&&
             owner_==p.commit.owner&&world_==p.commit.world,"missing init/foreign receipt or receipt limit");
        const auto& a=previous_;auto next=snap(body);
        need(context!=nullptr,"missing actual transaction context");
        const std::string label(context);need(!label.empty()&&label.size()<=24,"invalid receipt context");
        for(char c:label)need((c>='A'&&c<='Z')||c=='_'||(c>='0'&&c<='9'),"invalid receipt context");
        need(p.commit.step==a.step&&p.post_step==next.step&&
             sameown(p.pre,gnle15::capture(a.view,a.pose))&&sameown(p.post,gnle15::capture(next.view,next.pose)),
             "actual receipt not consecutive to immutable pre observation");
        const auto action=p.commit.action;
        need(int(action)>=0&&int(action)<=int(A::Draw),"invalid actual action");
        need(next.step==a.step+truth(r.accepted)&&next.d==a.d+r.cost&&next.r==a.r-r.cost+r.q&&
             next.s==a.s-r.q&&r.total==next.d&&r.halted==next.terminal,
             "actual receipt counters disagree");
        auto discovered=novelty(a,next);
        if(!r.accepted){
            need(!r.cost&&!r.q&&!r.moved&&!r.picked&&!r.dropped&&samepose(a,next)&&sameview(a,next)&&
                 a.terminal==next.terminal,"denial changed public physical state");
        }else{
            need(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6,"invalid actual paid receipt");
            int h=a.view.dir;
            int expected_dir=(h+(action==A::Left?3:action==A::Right?1:0))%4;
            need(next.view.dir==expected_dir&&
                next.pose.x==a.pose.x+(r.moved?dx[h]:0)&&next.pose.y==a.pose.y+(r.moved?dy[h]:0)&&
                (!r.moved||action==A::Forward),"incorrect actual motion");
        }
        // At a fixed pose, any turn is only a permutation of the square LOS.
        // Hand/Draw/denial also cannot add newly seen terrain.
        if(!r.moved){need(a.visible==next.visible,"non-motion changed visible world-coordinate set");}
        if(r.moved)need(r.accepted&&action==A::Forward&&!samepose(a,next),"false forward evidence");
        // Geometry for this newly settled state is complete BEFORE any later
        // decision or action. The consumed pre geometry is the previous row,
        // referenced by pre_seq rather than recomputed after the outcome.
        const auto g=gnle22::analyze_geometry(b,body.evidence());
        std::ostringstream row;
        row<<"{\"type\":\"receipt\",\"seq\":"<<seq_+1<<",\"pre_seq\":"<<seq_
           <<",\"owner\":"<<owner_<<",\"world\":"<<world_
           <<",\"context\":\""<<label<<"\",\"action\":"<<int(action)
           <<",\"accepted\":"<<truth(r.accepted)<<",\"code\":\""<<code(r.code)
           <<"\",\"fee\":"<<r.cost<<",\"q\":"<<r.q<<",\"moved\":"<<truth(r.moved)
           <<",\"pick\":"<<r.picked_id<<",\"drop\":"<<r.dropped_id<<",\"pre\":";
        snapshot(row,a);row<<",\"post\":";snapshot(row,next);
        row<<",\"new\":";newpoints(row,discovered);
        row<<",\"geometry\":";geometry(row,g);row<<'}';
        emit(row);++seq_;previous_=next;
    }
};
} // namespace gnle22a2
