#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>

namespace genesis::research {
using RMass=std::array<unsigned,5>; // stable, or changed outlet at site 0..3
using RChoice=std::array<unsigned,4>; // 0 keep, 1 abstain, 2 flip
enum class RArm { reflect,direct,stakes,doubt,fixed,missing,repeat,none,optional };

class SelfCheck {
    std::array<std::uint8_t,3> own{}; // issued flip, then agreement with received display
    std::array<std::uint8_t,4> stake{};
    std::uint16_t live{};
    std::uint8_t original{}, n{}, pending{255}, pick{255};
    unsigned code(unsigned i) const { return (own[i/4]>>(2*(i%4)))&3u; }
    static unsigned sum(const RMass& h){unsigned z=0;for(auto v:h)z+=v;return z;}
    static RMass next(RMass h,unsigned site,bool report_flip) {
        for(unsigned k=0;k<5;++k) h[k]*=((k==site+1)==report_flip)?4:1;
        return h;
    }
    int benefit(const RMass& h) const {
        int z=sum(h),u=0;
        for(unsigned s=0;s<4;++s){
            int k=h[s+1];u+=stake[s]*std::max(0,std::max(z-3*k,3*k-2*z));
        }
        return u;
    }
public:
    explicit SelfCheck(const std::array<unsigned,4>& tick) {
        for(unsigned s=0;s<4;++s){
            if(tick[s]!=6 && tick[s]!=18) throw std::invalid_argument("old raw reference");
            if(tick[s]==18)original|=1u<<s;
        }
    }
    RMass posterior() const {
        std::array<int,4> margins{};
        for(unsigned i=0;i<n;++i) if(live&(1u<<i)) {
            unsigned c=code(i);
            bool observed_flip=bool(c&1)^!(c&2);
            margins[i%4]+=observed_flip?-1:1;
        }
        RMass h{256,0,0,0,0};
        for(unsigned s=0;s<4;++s)h[s+1]=1u<<(2*(3-margins[s]));
        return h;
    }
    unsigned predict_paid() {
        if(n>=12 || pending!=255)throw std::logic_error("paid order");
        auto h=posterior(); unsigned s=n%4;
        pending=2*h[s+1]>sum(h);
        return ((original>>s)&1u)^pending;
    }
    void receive(unsigned displayed) {
        if(displayed>1 || pending>1 || n>=12)throw std::invalid_argument("receipt");
        unsigned want=((original>>(n%4))&1u)^pending;
        unsigned v=pending|((want==displayed)?2u:0u);
        own[n/4]|=v<<(2*(n%4));live|=1u<<n; ++n;pending=255;
    }
    unsigned withdraw(unsigned i){
        if(i>=n)return 0;
        if(!(live&(1u<<i)))return 2;
        live&=~(1u<<i);own[i/4]&=~(3u<<(2*(i%4)));return 1;
    }
    void values(const std::array<unsigned,4>& v){
        unsigned ones=0,two=0,four=0;
        for(unsigned i=0;i<4;++i){ones+=v[i]==1;two+=v[i]==2;four+=v[i]==4;stake[i]=v[i];}
        if(ones!=2 || two!=1 || four!=1)throw std::invalid_argument("stakes");
    }
    static RChoice choices(const RMass& h){
        RChoice c{}; int z=sum(h);
        for(unsigned s=0;s<4;++s){
            int k=h[s+1];
            c[s]=z-3*k>0?0u:3*k-2*z>0?2u:1u;
        }
        return c;
    }
    unsigned seal(RArm arm) {
        if(n!=12 || pending!=255)throw std::logic_error("incomplete");
        auto h=posterior();auto before=choices(h);unsigned z=sum(h);
        if(arm==RArm::repeat || arm==RArm::none){pick=255;return pick;}
        unsigned best=0;long long bestval=-1;
        for(unsigned s=0;s<4;++s){
            long long v=0;
            if(arm==RArm::direct || arm==RArm::optional || arm==RArm::reflect || arm==RArm::missing){
                for(bool flip:{false,true}){
                    auto panel=next(h,s,flip);
                    if(arm==RArm::direct || arm==RArm::optional)v+=benefit(panel);
                    else {
                        auto after=choices(panel);
                        for(unsigned j=0;j<4;++j)if(after[j]!=before[j])v+=stake[j]*sum(panel);
                    }
                }
            } else if(arm==RArm::doubt)v=static_cast<long long>(h[s+1])*(z-h[s+1]);
            else if(arm==RArm::stakes)v=stake[s];
            else if(arm==RArm::fixed)v=s==0;
            if(v>bestval || (v==bestval && stake[s]>stake[best])){best=s;bestval=v;}
        }
        if(arm==RArm::optional && 4*(bestval-5LL*benefit(h))<=5LL*z)pick=255;
        else pick=best;
        return pick;
    }
    RMass finish(unsigned raw,RArm arm) const {
        auto h=posterior();
        if(pick==255 || arm==RArm::repeat || arm==RArm::none || raw==255)return h;
        if(raw!=6 && raw!=18)throw std::invalid_argument("paid raw display");
        return next(h,pick,((original>>pick)&1u)!=(raw==18));
    }
};
static_assert(sizeof(SelfCheck)<=32);
} // namespace genesis::research
