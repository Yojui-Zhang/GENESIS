// QC01: one noiseless known-family identifiability diagnostic.
#include "attribute_memory.hpp"
#include "local_recheck.hpp"
#include <array>
#include <cassert>
#include <cstdint>
#include <iostream>

using Gated = genesis::research::AttributeMemory<true>;
using Ungated = genesis::research::AttributeMemory<true,false>;
using Recheck = genesis::research::LocalRecheck;
using Mask = std::uint64_t;
constexpr Mask full = (Mask{1}<<56)-1;

constexpr auto masks() {
    std::array<unsigned,28> result{};
    unsigned k=0;
    for(unsigned i=0;i<7;++i) result[k++]=1u<<i;
    for(unsigned i=0;i<7;++i)
        for(unsigned j=i+1;j<7;++j) result[k++]=(1u<<i)|(1u<<j);
    return result;
}
constexpr auto terms=masks();
static int bit(unsigned x,unsigned i) {return int((x>>i)&1u);}
static int sign(int b) {return b?1:-1;}
static bool parity5(unsigned x) {
    bool odd=false;
    for(unsigned i=2;i<7;++i) odd^=bit(x,i)!=0;
    return odd;
}
static int value(unsigned term,unsigned x) {
    int f=1;
    for(unsigned i=0;i<7;++i) if(terms[term]&(1u<<i)) f*=sign(bit(x,i));
    return f;
}
static int hypoth(unsigned h,unsigned x) {return (h%2?-1:1)*value(h/2,x);}

struct Filter {
    Mask live=full;
    void observe(unsigned x,int y) {
        for(unsigned h=0;h<56;++h) if(hypoth(h,x)!=y) live &= ~(Mask{1}<<h);
    }
};
struct ExactVotes {
    std::array<std::int8_t,28> votes{};
    std::uint8_t n=0;
    void observe(unsigned x,int y) {
        assert(n<96 && (y==1 || y==-1) && x<128);
        for(unsigned k=0;k<28;++k) votes[k]+=y*value(k,x);
        ++n;
    }
    Mask compatible() const {
        if(!n) return full;
        Mask out=0;
        for(unsigned k=0;k<28;++k) {
            if(votes[k]==n) out|=Mask{1}<<(2*k);
            if(votes[k]==-int(n)) out|=Mask{1}<<(2*k+1);
        }
        return out;
    }
};
static_assert(sizeof(Filter)==8 && sizeof(ExactVotes)==29);
static_assert(sizeof(Gated)==29 && sizeof(Ungated)==29 && sizeof(Recheck)==32);
static int consensus(Mask live,unsigned x) {
    int answer=0;
    for(unsigned h=0;h<56;++h) if(live&(Mask{1}<<h)) {
        const int p=hypoth(h,x);
        if(answer && answer!=p) return 0;
        answer=p;
    }
    return answer;
}
struct Score {
    int right=0,wrong=0,unknown=0;
    void add(int p,int y) {
        if(p==0) ++unknown;
        else if(p==y) ++right;
        else ++wrong;
    }
};
static void check_score(const Score& s,int r,int w,int u) {
    assert(s.right==r && s.wrong==w && s.unknown==u);
}
static void print(const Score& s) {
    std::cout<<s.right<<'/'<<s.wrong<<'/'<<s.unknown;
}

int main() {
    Gated gated;
    Ungated ungated;
    Filter filter;
    ExactVotes votes;
    std::array<bool,128> seen{};
    std::cout<<"sizeof gated="<<sizeof(Gated)<<" ungated="<<sizeof(Ungated)
             <<" exact_votes="<<sizeof(ExactVotes)<<" filter="<<sizeof(Filter)
             <<" recheck="<<sizeof(Recheck)<<'\n';
    std::cout<<"training x:label";
    for(unsigned x=0;x<128;++x) if(bit(x,0)==bit(x,1) && !parity5(x)) {
        assert(!seen[x]); seen[x]=true;
        const int y=sign(bit(x,0));
        assert(y==sign(bit(x,1)) && y==sign(bit(x,0)^int(parity5(x))));
        gated.observe(x,y>0); ungated.observe(x,y>0);
        filter.observe(x,y); votes.observe(x,y);
        assert(filter.live==votes.compatible());
        std::cout<<' '<<x<<':'<<y;
    }
    std::cout<<'\n';
    assert(votes.n==32 && filter.live==((Mask{1}<<0)|(Mask{1}<<2)));
    std::cout<<"count="<<int(votes.n)<<" compatible=+bit0,+bit1\n";
    // Predictions are sealed once per different query, before evaluating either world.
    constexpr std::array<unsigned,2> query{4,1};
    std::array<std::array<int,4>,2> pred{};
    for(unsigned i=0;i<query.size();++i) {
        const unsigned x=query[i]; assert(!seen[x]);
        pred[i]={gated.predict(x),ungated.predict(x),consensus(filter.live,x),
                 consensus(votes.compatible(),x)};
    }
    assert((pred[0]==std::array<int,4>{0,-1,-1,-1}));
    assert((pred[1]==std::array<int,4>{0,1,0,0}));
    std::array<Score,4> total{};
    for(unsigned world=0;world<2;++world) {
        std::array<Score,4> by_world{};
        for(unsigned i=0;i<query.size();++i) {
            const int y=sign(bit(query[i],world));
            std::cout<<"inside H"<<world<<" x="<<query[i]<<" y="<<y<<" outputs";
            for(unsigned a=0;a<4;++a) {
                std::cout<<' '<<pred[i][a]; total[a].add(pred[i][a],y); by_world[a].add(pred[i][a],y);
            }
            std::cout<<'\n';
        }
        std::cout<<"world H"<<world<<" scores";
        for(const auto& s:by_world) { std::cout<<' '; print(s); }
        std::cout<<'\n';
    }
    check_score(total[0],0,0,4); check_score(total[1],3,1,0);
    check_score(total[2],2,0,2); check_score(total[3],2,0,2);
    std::cout<<"inside totals gated,ungated,filter,votes";
    for(const auto& s:total) { std::cout<<' '; print(s); }
    std::cout<<'\n';
    const int y2=sign(bit(4,0)^int(parity5(4))); // Outside declared family; same training tape.
    assert(y2==1 && pred[0][0]==0 && pred[0][1]==-y2 && pred[0][2]==-y2 && pred[0][3]==-y2);
    std::cout<<"outside H2 x=4 y="<<y2<<" outputs";
    for(int p:pred[0]) std::cout<<' '<<p;
    std::cout<<'\n';
    // Separately exercise the existing caller interface once, not an additional evaluation row.
    Recheck model(gated);
    assert(model.used()==0 && model.margin(0)==0 && model.predict(0,4)==0);
    model.verify(0,4,false);
    assert(model.used()==1 && model.margin(0)==0 && model.predict(0,4)==0);
    std::cout<<"local_recheck separate_diagnostic used=0->1 margin=0->0 prediction=0->0\n";
}
