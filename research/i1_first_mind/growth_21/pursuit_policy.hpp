#pragma once
#include "source_contact19.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <utility>
#include <optional>
#include <stdexcept>

// GNLE19: policy receives only owner's observations and true paid receipts.
// No task/probe IDs, trusted price/precheck, remote stock, hidden geometry,
// movement simulation, new physical op, random choice, or periodic polling.
namespace gnle19 {
using Body19=gnle18::Body;
namespace policy_detail {
inline void ck(bool yes,const char* why){if(!yes)throw std::invalid_argument(why);}
constexpr int N=25,K=N*N,R=N/2,H=128,HOME=K/2;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
inline int index(int x,int y){return x < -R || x>R || y < -R || y>R ? -1:(y+R)*N+x+R;}
inline int neighbor(int i,int d){return index(i%N-R+dx[d],i/N-R+dy[d]);}
inline int turns(int a,int b){int n=(b-a+4)%4;return n==3?1:n;}
}
struct Estimate {
    int lower=-1,upper=-1,steps_lo=-1,steps_hi=-1;
    int q_lo=-1,q_hi=-1,stock_lo=-1,stock_hi=-1;
    int work=0;                 // actual directed neighbour tests made in map search
    int scans=0,known_hops=-1,possible_hops=-1; // scanned distance-array slots and distance certificate
    bool route=false,source=false,exact_path=false;
};
struct Choice {bool seek,draw_here;const char* reason;};

class Evidence {
public:
    static constexpr unsigned Packed=(policy_detail::K+1)/2;
    static constexpr unsigned WireSize=4+1+8+8+2+1+3+Packed+8;
    // Incremental decision history, not the common native Carry map/pose or
    // wire identity, time, checksum. Unknown stock (255) also means no known
    // source. B1/B2 use only the existence of prior actual contact.
    static constexpr unsigned policy_history_bytes(int arm){return arm==0?0:arm<=2?1:Packed+3+1;}
    static Evidence birth(const Body19& b){
        using policy_detail::ck;
        ck(b.owner() && b.world() && b.step()==0 && b.cost()==0 && !b.view().holding &&
           b.view().remaining==128 && b.at_source(),"not a settled source birth");
        Evidence e;e.owner_=b.owner();e.world_=b.world();e.ingest(b);
        ck(e.source(),"birth did not yield actual local source observation");return e;
    }
    bool source()const{return stock_!=255;}
    int stock()const{return source()?int(stock_):-1;}
    // 0 unknown; 1 a seen wall; 2,3,4 a seen floor of local surface class 0,1,2.
    int cell(int i)const{
        policy_detail::ck(i>=0&&i<policy_detail::K,"bad private map index");
        return (map_[std::size_t(i)/2]>>((i&1)*4))&15;
    }
    int low_fee(int c)const{return c>=2&&c<=4&&fee_[c-2]?fee_[c-2]:1;}
    int high_fee(int c)const{return c>=2&&c<=4&&fee_[c-2]?fee_[c-2]:6;}
    void match(const Body19& b)const{
        policy_detail::ck(owner_==b.owner() && world_==b.world() && owner_ && world_ &&
                          int(step_)==b.step() && int(cost_)==b.cost(),"foreign/stale local evidence");
    }
    void observe(const Body19& b,gnle::Action a,const gnle18::Result& r){
        using policy_detail::ck;
        ck(owner_==b.owner()&&world_==b.world(),"foreign receipt");
        if(!r.accepted){match(b);ck(!r.cost&&!r.q&&!r.moved,"rejection changed physical state");return;}
        ck(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6&&r.total==b.cost()&&
           b.step()==int(step_)+1&&b.cost()==int(cost_)+r.cost&&b.cost()<=192,"discontinuous paid receipt");
        if(r.moved&&a==gnle::Action::Forward&&!b.view().holding){
            int t=b.view().surface[12];ck(t>=0&&t<3,"paid entry missing own observed surface");
            ck(!fee_[t]||fee_[t]==r.cost,"inconsistent own unladen receipts");fee_[t]=std::uint8_t(r.cost);
        }
        step_=std::uint8_t(b.step());cost_=std::uint8_t(b.cost());ingest(b);
    }
    gnle7::Bytes save(const Body19& b)const{
        match(b);gnle7::Writer w;w.bytes.reserve(WireSize);w.u32(Magic);w.u8(1);
        w.u64(owner_);w.u64(world_);w.u8(step_);w.u8(cost_);w.u8(stock_);
        for(auto x:fee_)w.u8(x);
        for(auto x:map_)w.u8(x);
        w.u64(gnle7::checksum(w.bytes));policy_detail::ck(w.bytes.size()==WireSize,"evidence wire");return std::move(w.bytes);
    }
    static Evidence restore(const gnle7::Bytes& p,const Body19& b){
        using policy_detail::ck; ck(p.size()==WireSize,"evidence size");
        gnle7::Reader r(p);ck(r.u32()==Magic&&r.u8()==1,"evidence schema");
        Evidence e;e.owner_=r.u64();e.world_=r.u64();e.step_=r.u8();e.cost_=r.u8();e.stock_=r.u8();
        for(auto& x:e.fee_){x=r.u8();ck(x<=6,"invalid observed tariff");}
        for(auto& x:e.map_)x=r.u8();
        const auto sum=r.u64();r.end();ck(sum==gnle7::checksum(gnle7::Bytes(p.begin(),p.end()-8)),"evidence checksum");
        e.match(b);ck(e.stock_<=64&&e.step_<=128&&e.cost_<=192&&e.cost_>=e.step_&&
               !(e.map_.back()&0xf0)&&e.cell(policy_detail::HOME)>=2,"invalid private source/fields");
        for(int i=0;i<policy_detail::K;++i)ck(e.cell(i)<=4,"invalid observed terrain");
        // Only compare information presently visible, without changing any
        // history or accepting new observation/paid work during restore.
        e.visible(b,[&](int i,int c){ck(e.cell(i)==c,"saved local sight mismatch");});
        if(b.at_source()){auto s=contact::source_stock(b);ck(s&&*s==e.stock(),"saved local contact mismatch");}
        return e;
    }
private:
    static constexpr std::uint32_t Magic=0x31454350u;
    std::uint64_t owner_=0,world_=0;
    std::array<std::uint8_t,Packed> map_{};
    std::array<std::uint8_t,3> fee_{};
    std::uint8_t step_=0,cost_=0,stock_=255;
    template<class F> void visible(const Body19& b,F f)const{
        using namespace policy_detail;
        const auto p=b.scene().body;const auto& v=b.view();const int h=v.dir,rt=(h+1)%4;
        ck(h>=0&&h<4,"illegal own heading");
        for(int u=-2;u<=2;++u)for(int vj=-2;vj<=2;++vj){
            int j=(u+2)*5+vj+2,w=v.cells[j].wall;
            if(w<0)continue;
            int i=index(p.x+u*dx[h]+vj*dx[rt],p.y+u*dy[h]+vj*dy[rt]);
            ck(i>=0&&(w==1||(w==0&&v.surface[j]>=0&&v.surface[j]<3)),"invalid observed floor");
            f(i,w==1?1:2+v.surface[j]);
        }
    }
    void ingest(const Body19& b){
        using policy_detail::ck;
        visible(b,[&](int i,int c){
            ck(!cell(i)||cell(i)==c,"locally observed terrain changed");
            auto& v=map_[std::size_t(i)/2];auto shift=(i&1)*4;
            v=std::uint8_t((v&~(15<<shift))|(c<<shift));
        });
        if(b.at_source()){
            const auto now=contact::source_stock(b);
            ck(now&&*now>=0&&*now<=64,"bad actual source contact");
            stock_=std::uint8_t(*now);
        }
    }
};
namespace policy_detail {
using Dist=std::array<std::uint8_t,K>;
// Fixed scratch and no evaluator route. Unknown-as-possible is used ONLY as a
// superset for a certificate; it never yields an executable action.
inline void distances(const Evidence& e,int start,bool possible,Dist& dist,int& work,int& scans){
    dist.fill(255);dist[HOME]=0;
    for(int depth=0;depth<H && dist[start]==255;++depth){
        bool more=false;
        scans+=K;
        for(int i=0;i<K;++i)if(dist[i]==depth)for(int d=0;d<4;++d){
            int j=neighbor(i,d);++work;
            if(j<0||dist[j]!=255)continue;
            int c=e.cell(j);if(c<2&&!(possible&&c==0))continue;
            dist[j]=std::uint8_t(depth+1);more=true;
        }
        if(!more)break;
    }
}
inline int first(const Dist& dist,int i,int& work){
    for(int d=0;d<4;++d){int j=neighbor(i,d);++work;
        if(j>=0&&int(dist[j])+1==int(dist[i]))return d;
    }
    throw std::logic_error("known-map shortest path lacks suffix");
}
}
// Returns conditional on paying the path. L/U include all turns and entries;
// DRAW fee1 handled separately. Remaining horizon is bounded separately.
inline Estimate estimate(const Body19& b,const Evidence& e){
    using namespace policy_detail;e.match(b);Estimate z;z.source=e.source();
    if(!z.source)return z; // no target coordinate supplied until a real source observation
    z.stock_lo=z.stock_hi=e.stock(); // closed one-actor stock changes only on own local DRAW
    const auto p=b.scene().body;int start=index(p.x,p.y),h=b.view().dir;
    ck(start>=0&&e.cell(start)>=2,"unknown own position");
    if(b.view().holding)return z; // only zero-load evidence is admissible
    if(start==HOME){z.route=z.exact_path=true;z.lower=z.upper=z.steps_lo=z.steps_hi=z.known_hops=z.possible_hops=0;}
    else{
        Dist dist;distances(e,start,false,dist,z.work,z.scans);int n=dist[start];if(n==255)return z;
        z.known_hops=n;
        ck(n>0&&n<=H,"known route length");z.route=true;
        std::array<std::uint8_t,H> path{};int a=start,head=h,l=0,u=0,tm=0;
        for(int k=0;k<n;++k){
            int d=first(dist,a,z.work);path[k]=std::uint8_t(d);
            a=neighbor(a,d);int t=turns(head,d);head=d;tm+=1+t;
            l+=t+e.low_fee(e.cell(a));u+=t+e.high_fee(e.cell(a));
        }
        ck(a==HOME,"known path endpoint");
        distances(e,start,true,dist,z.work,z.scans);z.possible_hops=dist[start];
        z.exact_path=(int(dist[start])==n);a=start;
        for(int k=0;z.exact_path&&k<n;++k){int d=first(dist,a,z.work);
            z.exact_path=(d==int(path[k]));a=neighbor(a,d);}
        if(z.exact_path){
            // Same shortest lexicographic path in known floors and all possible
            // floors => same path/suffix in EVERY intermediate knowledge graph.
            z.lower=l;z.upper=u;z.steps_lo=z.steps_hi=tm;
        }else{
            // Real native first direction is fixed by current known graph.
            // Every accepted forward shortens remaining known distance by >=1
            // (new floor can only shorten it further). In-place turns simply
            // permute the same 5x5 world cells/LOS, so <=2 turns per forward.
            int d=path[0],v=neighbor(start,d),t=turns(h,d);
            int possible_left=std::abs(v%N-R)+std::abs(v/N-R); // admissible even if dist[v] beyond searched fringe
            if(dist[v]!=255)possible_left=int(dist[v]);
            int lo_all=6,hi_all=1;
            for(int c=2;c<=4;++c){lo_all=std::min(lo_all,e.low_fee(c));hi_all=std::max(hi_all,e.high_fee(c));}
            z.lower=t+e.low_fee(e.cell(v))+possible_left*lo_all;
            z.upper=t+e.high_fee(e.cell(v))+(n-1)*(2+hi_all);
            z.steps_lo=t+1+possible_left;z.steps_hi=t+1+3*(n-1);
        }
    }
    const int r=b.reserve();
    z.q_lo=std::min({32,z.stock_lo,129-r+z.lower});
    z.q_hi=std::min({32,z.stock_hi,129-r+z.upper});
    ck(z.lower>=0&&z.lower<=z.upper&&z.steps_lo<=z.steps_hi&&z.q_lo<=z.q_hi,"uncertified bounds");
    return z;
}
namespace policy_detail {
struct Cut {int r,remaining;bool completed,live,empty,source,at,native_route;};
inline Choice decide(const Cut& c,const Estimate& z,int arm){
    ck(arm>=0&&arm<=4&&c.r>=0&&c.r<=128&&c.remaining>=0&&c.remaining<=128,"bad decision cut");
    if(!c.completed)return {false,false,"UNRESOLVED_EXTERNAL_TASK"};
    if(arm==0)return {false,false,"QUIESCENT_B0"};
    if(!(arm==1?c.r<128:c.r<=64))return {false,false,"QUIESCENT_SUFFICIENT_RESERVE"};
    if(!c.live||!c.remaining)return {false,false,"LIFE_EXHAUSTED"};
    if(!c.empty)return {false,false,"UNRESOLVED_HAND_OCCUPIED"};
    if(!c.source)return {false,false,"UNRESOLVED_NO_KNOWN_SOURCE"};
    if(c.at)return {false,false,"ALREADY_AT_SOURCE"}; // not an offsite window, no new DRAW
    if(c.r<1)return {false,false,"STRANDED"};
    if(!c.native_route)return {false,false,"UNRESOLVED_NO_KNOWN_ROUTE"};
    if(arm<=2)return {true,false,arm==1?"SEEK_DEFICIT":"SEEK_FIXED64"};
    if(!z.source||!z.route||z.q_lo<0)return {false,false,"UNRESOLVED_NO_COST_OR_STOCK_BOUNDS"};
    // B4 uses one direct inequality. For integers both predicates are exactly
    // R>=U+1 && time>=T+1 && qL>U+1, with identical negative categories.
    const bool cert=arm==3 ? c.r>=z.upper+1 && c.remaining>=z.steps_hi+1 && z.q_lo>z.upper+1
                           : z.upper<=std::min(c.r-1,z.q_lo-2) && z.steps_hi<c.remaining;
    if(cert)return {true,false,"SEEK_CERTIFIED_POSITIVE_NET"};
    if(c.remaining<z.steps_lo+1)return {false,false,"LIFE_BUDGET_INSUFFICIENT"};
    if(c.r<z.lower+1)return {false,false,"STRANDED_COST_LOWER_BOUND"};
    if(z.stock_hi<2)return {false,false,"SOURCE_DEPLETED"};
    if(z.q_hi<=z.lower+1)return {false,false,"QUIESCENT_NONPOSITIVE_NET"};
    return {false,false,"UNRESOLVED_RETURN_OR_NET_BOUNDS"};
}
}
inline Choice choose(const Body19& b,const Evidence& e,const Estimate& z,int arm,bool completed){
    e.match(b);bool has=e.source();const bool at=has&&b.at_source();
    // A remembered source is prerequisite even to asking *own* native map for
    // a navigation direction. No physical action, price, affordability check
    // or prospective observation is requested. One caller-owned window seal.
    bool consider=completed&&arm>0&&(arm==1?b.reserve()<128:b.reserve()<=64)&&
                  has&&!at&&!b.done()&&b.view().remaining>0&&!b.view().holding&&b.reserve()>0;
    bool nav=consider&&b.toward_source().has_value();
    return policy_detail::decide({b.reserve(),b.view().remaining,completed,!b.done(),!b.view().holding,has,at,nav},z,arm);
}
// Negative control: source-absent cut has no location argument, no body or
// authority available to the selector. An otherwise returned route cannot
// supply a target in lieu of the owner's own contact memory.
inline bool unknown_source_control(){
    policy_detail::Cut c{48,90,true,true,true,false,false,true};
    Estimate z;z.route=z.source=true;z.lower=2;z.upper=3;z.q_lo=z.q_hi=32;z.steps_lo=2;z.steps_hi=3;
    for(int a=1;a<=4;++a){auto d=policy_detail::decide(c,z,a);
        if(d.seek||d.draw_here||std::strcmp(d.reason,"UNRESOLVED_NO_KNOWN_SOURCE"))return false;}
    return true;
}
static_assert(sizeof(Evidence)+sizeof(Estimate)+sizeof(policy_detail::Dist)+policy_detail::H+128<2048,
              "packed owned history + estimator scratch exceeds budget");
} // namespace gnle19
