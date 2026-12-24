// BV01: fixed, isolated cross-goal expiration cost on the existing native LRU.
#include "bounded_votes.hpp"
#include <array>
#include <cassert>
#include <iostream>

using Memory=genesis::research::BoundedVotes<4,4,true>;
static_assert(sizeof(Memory)==8);
constexpr std::array<int,5> weight{4,1,1,1,3};
constexpr std::array<int,4> old_truth{1,-1,1,-1};
constexpr int cost=1;

static bool equal_view(const Memory& a,const Memory& b) {
    for(unsigned k=0;k<256;++k)
        if(a.contains(k)!=b.contains(k)||a.predict(k)!=b.predict(k)) return false;
    return true;
}
static Memory history(const std::array<unsigned,4>& order) {
    Memory m;
    for(auto k:order) m.observe(k,old_truth[k-1]>0);
    return m;
}
static int coverage_value(const Memory& m) {
    int v=0;
    for(unsigned k=1;k<=5;++k) if(m.predict(k)) v+=weight[k-1];
    return v;
}
struct Preview { std::array<int,2> delta{}, lost{}; bool buy{}; };
// No root ID, true target label or grade is visible to this pure decision.
static Preview assess(const Memory& live) {
    Preview p;
    const int before=coverage_value(live);
    for(unsigned b=0;b<2;++b) {
        auto temp=live; // Hypothetical new observation, never stored as live evidence.
        temp.observe(5,b!=0);
        int lost=0;
        for(unsigned k=1;k<=4;++k)
            if(live.contains(k)&&!temp.contains(k)) { assert(!lost); lost=int(k); }
        assert(lost!=0 && temp.contains(5));
        p.delta[b]=coverage_value(temp)-before-cost;
        p.lost[b]=lost;
    }
    p.buy=p.delta[0]>0 && p.delta[1]>0;
    return p;
}
struct Score {int right{},wrong{},unknown{},net{},spent{};};
static Score evaluate(const Memory& live,bool buy,int truth5,int received5) {
    auto m=live;
    if(buy) m.observe(5,received5>0);
    Score s;
    s.spent=buy?cost:0;
    s.net=-s.spent;
    for(unsigned k=1;k<=5;++k) {
        const int p=m.predict(k), y=k==5?truth5:old_truth[k-1];
        if(!p) ++s.unknown;
        else if(p==y) {++s.right;s.net+=weight[k-1];}
        else {++s.wrong;s.net-=weight[k-1];}
    }
    assert(s.right+s.wrong+s.unknown==5);
    return s;
}
static void emit(const Score& s) {
    std::cout<<s.right<<'/'<<s.wrong<<'/'<<s.unknown<<" net="<<s.net<<" fee="<<s.spent;
}
static void accumulate(Score& a,const Score& b) {
    a.right+=b.right;a.wrong+=b.wrong;a.unknown+=b.unknown;a.net+=b.net;a.spent+=b.spent;
}
int main() {
    std::cout<<"sizeof memory="<<sizeof(Memory)<<" temporary preview copy="<<sizeof(Memory)<<'\n';
    constexpr std::array<std::array<unsigned,4>,2> orders{{{1,2,3,4},{2,1,3,4}}};
    std::array<Memory,2> roots{history(orders[0]),history(orders[1])};
    assert(equal_view(roots[0],roots[1]));
    for(unsigned k=0;k<256;++k) {
        const bool expected=k>=1&&k<=4;
        assert(roots[0].contains(k)==expected);
        assert(roots[0].predict(k)==(expected?old_truth[k-1]:0));
    }
    std::cout<<"equal_public_view_all_256=1 observed_keys=1:+,2:-,3:+,4:-; others_unknown\n";
    std::array<Preview,2> previews;
    for(unsigned r=0;r<roots.size();++r) {
        const Memory untouched=roots[r];
        assert(coverage_value(untouched)==7);
        previews[r]=assess(roots[r]);
        const auto& p=previews[r];
        assert(equal_view(untouched,roots[r]));
        assert(p.delta[0]==(r?1:-2) && p.delta[1]==p.delta[0] && p.buy==(r!=0));
        assert(p.lost[0]==int(r+1) && p.lost[1]==p.lost[0]);
        // Verify untouched hidden order through the actual observable eviction under both
        // possible future calls, compared to a snapshot taken before any preview.
        for(unsigned b=0;b<2;++b) {
            auto control=untouched, next=roots[r];
            control.observe(5,b!=0);next.observe(5,b!=0);
            assert(equal_view(control,next) && !next.contains(p.lost[b]));
        }
        std::cout<<"history "<<char('A'+r)<<" order";
        for(auto k:orders[r]) std::cout<<' '<<k;
        std::cout<<" loses="<<p.lost[0]<<"/"<<p.lost[1]
                 <<" delta="<<p.delta[0]<<"/"<<p.delta[1]<<" preview_buy="<<p.buy<<'\n';
    }
    // Decisions are sealed before this scoring loop reads either possible truth5.
    std::array<Score,3> totals{}; // target-only buy, never buy, full preview
    for(unsigned r=0;r<roots.size();++r) for(int y:{-1,1}) {
        const auto always=evaluate(roots[r],true,y,y);
        const auto never=evaluate(roots[r],false,y,y);
        const auto proposed=evaluate(roots[r],previews[r].buy,y,y);
        assert(always.net==(r?8:5) && never.net==7 && proposed.net==(r?8:7));
        std::cout<<"inside root="<<char('A'+r)<<" truth5="<<y<<" buy ";emit(always);
        std::cout<<" skip ";emit(never);std::cout<<" preview ";emit(proposed);std::cout<<'\n';
        accumulate(totals[0],always);accumulate(totals[1],never);accumulate(totals[2],proposed);
    }
    assert(totals[0].net==26 && totals[1].net==28 && totals[2].net==30);
    assert(totals[0].spent==4 && totals[1].spent==0 && totals[2].spent==2);
    for(const auto& s:totals) assert(s.right==16 && s.wrong==0 && s.unknown==4);
    std::cout<<"inside totals buy ";emit(totals[0]);
    std::cout<<" skip ";emit(totals[1]);std::cout<<" preview ";emit(totals[2]);std::cout<<'\n';
    assert(previews[1].buy);
    const auto failed=evaluate(roots[1],previews[1].buy,-1,1); // One incorrect observation, unannounced.
    assert(failed.net==2 && failed.right==3 && failed.wrong==1 && failed.unknown==1 && failed.spent==1);
    std::cout<<"outside root=B truth5=-1 received5=+1 preview ";emit(failed);
    std::cout<<" vs skip_net=7\n";
}
