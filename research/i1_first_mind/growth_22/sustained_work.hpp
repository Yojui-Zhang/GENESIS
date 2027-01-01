#pragma once
#include "../growth_21/pursuit_policy.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace gnle20 {
namespace work_detail {
using B=gnle18::Body;using R=gnle18::Result;using A=gnle::Action;using E=gnle19::Evidence;using P=gnle8::Point;
using gnle19::policy_detail::ck;
using gnle19::policy_detail::N;using gnle19::policy_detail::K;using gnle19::policy_detail::HOME;
using gnle19::policy_detail::dx;using gnle19::policy_detail::dy;
using gnle19::policy_detail::index;using gnle19::policy_detail::neighbor;
inline int ix(P p){return index(p.x,p.y);}
inline P xy(int i){ck(i>=0&&i<K,"bad own floor");return {i%N-N/2,i/N-N/2};}
inline bool same(P p,P q){return p.x==q.x&&p.y==q.y;}
inline A align(int from,int to,A on_axis){return from==to?on_axis:((to-from+4)%4==3?A::Left:A::Right);}
inline bool object_at(const B&b,int i){
    auto s=b.scene();for(int k=0;k<2;++k)if(s.object_seen[k]&&ix(s.object[k])==i)return true;
    return false;
}
}
// Only two stationary markers are absent from Evidence's floor/surface map.
// Record both from ACTUAL own returned 5x5 view, using existing birth-relative
// pose. The live object map remains native actor-local Body::scene().
class WorkEvidence {
    using B=work_detail::B;using R=work_detail::R;using A=work_detail::A;
    static constexpr int Absent=65535;
    static constexpr std::uint32_t Magic=0x31455747u; // GWE1
    std::uint64_t owner_=0,world_=0;
    std::array<std::uint16_t,2> stations_{{Absent,Absent}};
    std::uint8_t step_=0,cost_=0;
    template<class F> static void visible(const B&b,F f){
        using namespace work_detail;
        const auto p=b.scene().body;const auto& v=b.view();int h=v.dir,r=(h+1)%4;
        ck(h>=0&&h<4,"bad own direction");
        for(int u=-2;u<=2;++u)for(int w=-2;w<=2;++w){
            const auto c=v.cells[(u+2)*5+w+2];if(c.wall!=0)continue;
            int i=index(p.x+u*dx[h]+w*dx[r],p.y+u*dy[h]+w*dy[r]);
            ck(i>=0&&c.station>=0&&c.station<=2,"invalid observed station");
            f(i,c.station);
        }
    }
    void ingest(const B&b){
        visible(b,[&](int i,int s){
            if(s){auto& prev=stations_[s-1];work_detail::ck(prev==Absent||prev==i,"own observed station moved");
                prev=std::uint16_t(i);}
            work_detail::ck(station_id(i)==s,"conflicting own station sight");
        });
    }
public:
    static constexpr std::size_t WireSize=35;
    static WorkEvidence birth(const B&b){
        work_detail::ck(b.owner()&&b.world()&&!b.step()&&!b.cost(),"not blank work evidence");
        WorkEvidence w;w.owner_=b.owner();w.world_=b.world();w.ingest(b);return w;
    }
    int station_id(int i)const{
        work_detail::ck(i>=0&&i<work_detail::K,"invalid station query");
        for(int k=0;k<2;++k)if(stations_[k]==i)return k+1;
        return 0;
    }
    void match(const B&b)const{
        work_detail::ck(owner_&&owner_==b.owner()&&world_&&world_==b.world()&&
                        step_==b.step()&&cost_==b.cost(),"stale/foreign work floor evidence");
    }
    void observe(const B&b,A,const R&r){
        work_detail::ck(owner_==b.owner()&&world_==b.world(),"foreign work sight");
        if(!r.accepted){match(b);work_detail::ck(!r.cost&&!r.q,"rejected observation charged");return;}
        work_detail::ck(b.step()==int(step_)+1&&b.cost()==int(cost_)+r.cost&&r.cost>=1&&r.cost<=6&&
                        b.cost()<=192&&r.total==b.cost(),"discontinuous work sight");
        step_=std::uint8_t(b.step());cost_=std::uint8_t(b.cost());ingest(b);
    }
    gnle7::Bytes save(const B&b)const{
        match(b);gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.u8(step_);w.u8(cost_);
        for(auto i:stations_) {w.u8(std::uint8_t(i));w.u8(std::uint8_t(i>>8));}
        w.u64(gnle7::checksum(w.bytes));work_detail::ck(w.bytes.size()==WireSize,"station wire");return std::move(w.bytes);
    }
    static WorkEvidence restore(const gnle7::Bytes&p,const B&b){
        using work_detail::ck;ck(p.size()==WireSize,"station wire length");gnle7::Reader r(p);
        ck(r.u32()==Magic&&r.u8()==1,"station schema");WorkEvidence w;w.owner_=r.u64();w.world_=r.u64();w.step_=r.u8();w.cost_=r.u8();
        for(auto& i:w.stations_){unsigned lo=r.u8(),hi=r.u8();i=std::uint16_t(lo|(hi<<8));ck(i==Absent||i<work_detail::K,"invalid known station");}
        ck(w.stations_[0]==Absent||w.stations_[0]!=w.stations_[1],"duplicate station");
        auto sum=r.u64();r.end();ck(sum==gnle7::checksum(gnle7::Bytes(p.begin(),p.end()-8)),"station checksum");
        w.match(b);visible(b,[&](int i,int s){ck(w.station_id(i)==s,"station restore contradicts current own view");});return w;
    }
};
struct Job{int target;gnle8::Point destination;};
namespace work_detail {
inline bool legal_site(const B&b,const E&e,const WorkEvidence&w,int i){
    return i>=0&&i!=HOME&&e.cell(i)>=2&&!w.station_id(i)&&!object_at(b,i);
}
}
// EVALUATOR-only selector at frozen common W0. Neither ranks nor other job
// enter Work. Sample rank from canonical y-major/x-minor actual own floor set,
// without replacement; never compute distance, affordability, or success here.
inline std::optional<std::array<Job,2>> select_jobs(const work_detail::B&b,const gnle19::Evidence&e,
        const WorkEvidence&w,std::uint64_t order_rank,std::uint64_t dest1_rank,std::uint64_t dest2_rank){
    using namespace work_detail;e.match(b);w.match(b);
    auto s=b.scene();if(b.view().holding||!s.object_seen[0]||!s.object_seen[1])return {};
    const int o1=ix(s.object[0]),o2=ix(s.object[1]);
    auto legal=[&](int i){return i!=o1&&i!=o2&&i!=HOME&&e.cell(i)>=2&&!w.station_id(i);};
    unsigned n=0;for(int i=0;i<K;++i)if(legal(i))++n;
    if(n<2)return {};
    auto take=[&](std::uint64_t rank,int excluded,unsigned size){
        rank%=size;for(int i=0;i<K;++i)if(i!=excluded&&legal(i)){if(rank==0)return i;--rank;}
        throw std::logic_error("sealed site rank inconsistent");
    };
    int a=take(dest1_rank,-1,n),c=take(dest2_rank,a,n-1);
    int target=1+int(order_rank%2);return std::array<Job,2>{{{target,xy(a)},{3-target,xy(c)}}};
}
namespace work_detail {
// Return only own known-floor navigation, closest stance to the specified
// destination, ties y-major/x-minor (same Carry::approach rule); actual entry
// fees and hand transactions are left to the unchanged paid Body.
inline std::optional<A> toward_drop(const B&b,const E&e,int dest){
    using Dist=std::array<std::uint8_t,K>;
    auto dist_from=[&](int start,Dist& dist){
        dist.fill(255);dist[start]=0;
        for(int depth=0;depth<128;++depth){
            bool more=false;
            for(int i=0;i<K;++i)if(int(dist[i])==depth)for(int d=0;d<4;++d){
                int j=neighbor(i,d);if(j>=0&&dist[j]==255&&e.cell(j)>=2){dist[j]=std::uint8_t(depth+1);more=true;}
            }
            if(!more)break;
        }
    };
    int here=ix(b.scene().body);ck(here>=0&&e.cell(here)>=2,"not on known floor");
    Dist dist;dist_from(here,dist);int best=-1,face=-1;
    for(int f=0;f<4;++f){
        int i=neighbor(dest,(f+2)%4);
        if(i>=0&&dist[i]!=255&&(best<0||dist[i]<dist[best]||(dist[i]==dist[best]&&i<best))){best=i;face=f;}
    }
    if(best<0)return {};
    if(here==best){
        // A Drop proposal is based on ACTUAL front view, not merely history.
        if(b.view().dir==face){const auto v=b.view().cells[17];if(v.wall!=0||v.station||v.object)return {};}
        return align(b.view().dir,face,A::Drop);
    }
    dist_from(best,dist);
    for(int d=0;d<4;++d){
        int j=neighbor(here,d);if(j>=0&&int(dist[j])+1==int(dist[here]))return align(b.view().dir,d,A::Forward);
    }
    throw std::logic_error("known route missing shortest suffix");
}
}
class Work {
    using B=work_detail::B;using R=work_detail::R;using A=work_detail::A;using E=work_detail::E;using P=work_detail::P;
    static constexpr std::uint8_t NoCmd=255;
    enum class Why:std::uint8_t{ACTIVE,COMPLETE,RESOURCE,LIFE_EXHAUSTED,WRONG_HAND,UNOBSERVED,ILLEGAL_DEST,UNKNOWN_ROUTE,BLOCKED,ILLEGAL,NO_EFFECT};
    static constexpr std::uint32_t Magic=0x314b5747u; // GWK1
    std::uint64_t owner_=0,world_=0,view_=0;
    std::uint16_t dest_=65535,origin_=65535;
    std::uint8_t step_=0,cost_=0,target_=0,pending_=NoCmd;
    bool picked_=false;
    Why state_=Why::ACTIVE;
    static void ck(bool x,const char*m){work_detail::ck(x,m);}
    void sync(const B&b){step_=std::uint8_t(b.step());cost_=std::uint8_t(b.cost());view_=gnle8::public_hash(b.view());}
    void match(const B&b)const{ck(owner_&&world_&&owner_==b.owner()&&world_==b.world()&&step_==b.step()&&
        cost_==b.cost()&&view_==gnle8::public_hash(b.view()),"stale or foreign work continuation");}
    std::optional<A> stop(Why why){state_=why;return {};}
    void validate(const B&b)const{
        using namespace work_detail;match(b);
        ck(target_>=1&&target_<=2&&dest_<K&&dest_!=HOME&&
           (origin_==65535||origin_<K)&&pending_==NoCmd&&step_<=128&&cost_<=192,"noncanonical work cut");
        if(picked_)ck(origin_<K&&origin_!=dest_,"own Pick missing distinct origin");
        if(state_==Why::ACTIVE)ck((picked_?b.view().holding==target_:!b.view().holding),"active work hand mismatch");
        if(state_==Why::COMPLETE){
            auto s=b.scene();ck(picked_&&!b.view().holding&&s.object_seen[target_-1]&&ix(s.object[target_-1])==dest_,
                               "claimed delivery without actual post-drop own sight");
        }
    }
public:
    static constexpr std::size_t WireSize=46;
    static Work begin(const B&b,int target,P destination,const E&e,const WorkEvidence&w){
        using namespace work_detail;e.match(b);w.match(b);ck(target==1||target==2,"work goal identity");
        int dest=ix(destination);ck(dest>=0&&dest!=HOME,"noncanonical external work destination");
        Work m;m.owner_=b.owner();m.world_=b.world();m.target_=std::uint8_t(target);m.dest_=std::uint16_t(dest);m.sync(b);
        auto s=b.scene();
        if(b.view().holding)m.state_=Why::WRONG_HAND; // never discard another unfinished item's state
        else if(!s.object_seen[target-1])m.state_=Why::UNOBSERVED;
        else if(!legal_site(b,e,w,dest))m.state_=Why::ILLEGAL_DEST;
        else if(b.done()||!b.view().remaining)m.state_=Why::LIFE_EXHAUSTED;
        else{int o=ix(s.object[target-1]);ck(o>=0&&o!=dest,"original item not distinct");m.origin_=std::uint16_t(o);}
        return m;
    }
    std::optional<A> next(const B&b,const E&e,const WorkEvidence&w){
        using namespace work_detail;match(b);e.match(b);w.match(b);ck(pending_==NoCmd,"unsettled paid work");
        if(done())return {};
        if(b.done()||!b.view().remaining)return stop(Why::LIFE_EXHAUSTED);
        if((!picked_&&b.view().holding)||(picked_&&b.view().holding!=target_))return stop(Why::WRONG_HAND);
        if(!legal_site(b,e,w,dest_))return stop(Why::ILLEGAL_DEST);
        std::optional<A> a;
        if(!picked_){
            auto s=b.scene();if(!s.object_seen[target_-1]||ix(s.object[target_-1])!=origin_)return stop(Why::UNOBSERVED);
            a=b.pursue(target_);
            // Pick only the actual requested item at current front.
            if(a&&*a==A::Pick&&b.view().cells[17].object!=target_)return stop(Why::NO_EFFECT);
        }else a=toward_drop(b,e,dest_);
        if(!a)return stop(Why::UNKNOWN_ROUTE);
        ck(*a==A::Left||*a==A::Right||*a==A::Forward||(!picked_&&*a==A::Pick)||(picked_&&*a==A::Drop),
           "not an authorized work motor");
        pending_=std::uint8_t(*a);return a;
    }
    void receipt(const B&b,A a,const R&r,const E&e,const WorkEvidence&w){
        using namespace work_detail;e.match(b);w.match(b);
        ck(owner_==b.owner()&&world_==b.world()&&!done()&&pending_==std::uint8_t(a),"unrequested paid work receipt");
        pending_=NoCmd;
        if(!r.accepted){
            match(b);ck(!r.cost&&!r.q&&!r.moved&&!r.picked&&!r.dropped,"refusal changed physical work");
            state_=r.code==gnle18::Code::Resource?Why::RESOURCE:r.code==gnle18::Code::Blocked?Why::BLOCKED:Why::ILLEGAL;
            return;
        }
        ck(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6&&!r.q&&b.step()==int(step_)+1&&
           b.cost()==int(cost_)+r.cost&&r.total==b.cost(),"work lacks continuous real receipt");
        sync(b);
        if(a==A::Pick){
            ck(!picked_&&!r.dropped&&(!r.picked||(r.picked_id==target_&&b.view().holding==target_)),"wrong actual work Pick");
            if(!r.picked){state_=Why::NO_EFFECT;return;}
            picked_=true;
        }else if(a==A::Drop){
            auto s=b.scene();ck(picked_&&!r.picked&&(!r.dropped||(r.dropped_id==target_&&!b.view().holding&&
               s.object_seen[target_-1]&&ix(s.object[target_-1])==dest_)),"wrong actual work Drop");
            state_=r.dropped?Why::COMPLETE:Why::NO_EFFECT;return;
        }else ck(!r.picked&&!r.dropped&&(picked_?b.view().holding==target_:!b.view().holding),"unexpected hand operation");
        if(b.done()||!b.view().remaining)state_=Why::LIFE_EXHAUSTED;
    }
    bool done()const{return state_!=Why::ACTIVE;}
    bool success()const{return state_==Why::COMPLETE;}
    int target()const{return target_;}
    P destination()const{return work_detail::xy(dest_);}
    bool picked()const{return picked_;}
    const char* reason()const{
        switch(state_){
        case Why::ACTIVE:return "ACTIVE";case Why::COMPLETE:return "COMPLETE";case Why::RESOURCE:return "RESOURCE";
        case Why::LIFE_EXHAUSTED:return "LIFE_EXHAUSTED";case Why::WRONG_HAND:return "WRONG_HAND";
        case Why::UNOBSERVED:return "UNOBSERVED";case Why::ILLEGAL_DEST:return "ILLEGAL_DEST";
        case Why::UNKNOWN_ROUTE:return "UNKNOWN_ROUTE";case Why::BLOCKED:return "BLOCKED";
        case Why::ILLEGAL:return "ILLEGAL";case Why::NO_EFFECT:return "NO_EFFECT";}
        throw std::logic_error("unknown work reason");
    }
    gnle7::Bytes save(const B&b)const{
        validate(b);gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.u64(view_);
        for(auto i:{dest_,origin_}){w.u8(std::uint8_t(i));w.u8(std::uint8_t(i>>8));}
        w.u8(step_);w.u8(cost_);w.u8(target_);w.boolean(picked_);w.u8(std::uint8_t(state_));
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()==WireSize,"active work wire size");return std::move(w.bytes);
    }
    static Work restore(const gnle7::Bytes&p,const B&b){
        ck(p.size()==WireSize,"work wire length");gnle7::Reader r(p);ck(r.u32()==Magic&&r.u8()==1,"work schema");
        Work m;m.owner_=r.u64();m.world_=r.u64();m.view_=r.u64();
        for(auto i:{&m.dest_,&m.origin_}){unsigned lo=r.u8(),hi=r.u8();*i=std::uint16_t(lo|(hi<<8));}
        m.step_=r.u8();m.cost_=r.u8();m.target_=r.u8();m.picked_=r.boolean();auto reason=r.u8();
        ck(reason<=std::uint8_t(Why::NO_EFFECT),"bad work outcome");m.state_=Why(reason);
        auto sum=r.u64();r.end();ck(sum==gnle7::checksum(gnle7::Bytes(p.begin(),p.end()-8)),"work checksum");m.validate(b);return m;
    }
};
static_assert(sizeof(Work)+sizeof(WorkEvidence)+Work::WireSize+WorkEvidence::WireSize<=256,
              "incremental work controller state budget");
} // namespace gnle20
