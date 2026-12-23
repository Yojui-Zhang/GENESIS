#pragma once
// V02 bounded two-commitment service planner, exact continuous joint support.
// Only the licensed stationary local scale and the individual's own timed
// impulses enter. No database, world identity, hidden mass, or case table.
#include "continuous_individual.hpp"
#include <array>
#include <vector>
#include <tuple>
#include <limits>
namespace commitment {
using individual::U;using individual::i16;using individual::put16;using individual::Proposal;
using BState=std::array<U,96>;
inline constexpr int PH=41,DONE=42,REASON=43,LEGS=44,NS=45,QUOTA=46,SPENT=48,D=50,J=52,DWELL=54,BRAKE=56,REST=58,GOAL=60,SAMP=72,DONE_T=90,G=94;
inline int get(const BState&s,int k){return i16(s.data()+k);}
inline void set(BState&s,int k,int x){put16(s.data()+k,x);}
inline individual::BState warm(const BState&s){individual::BState a{};std::copy_n(s.begin(),40,a.begin());return a;}
inline void setWarm(BState&s,const individual::BState&a){std::copy(a.begin(),a.end(),s.begin());}
inline BState initial(){BState s{};setWarm(s,individual::initial());s[40]=2;return s;}
struct Goal{int mm,deadline,value;};
inline Goal goal(const BState&s,int i){int k=GOAL+6*i;return {get(s,k),get(s,k+2),get(s,k+4)};}
inline auto order(const Goal&g){return std::make_tuple(g.deadline,g.mm,g.value);}
inline int reward(const BState&s,int mask){int v=0;for(int i=0;i<2;i++)if(mask&(1<<i))v+=goal(s,i).value;return v;}
inline bool legalGoal(const Goal&g){return g.mm>=600&&g.mm<=1200&&g.deadline>0&&g.deadline<=300&&g.value>0&&g.value<=1000;}
inline bool valid(const BState&s){
    auto a=warm(s);if(!individual::valid(a)||a[1]>7||individual::get(a,individual::GOAL)!=-1||
        individual::get(a,individual::FRESH)!=-1||individual::get(a,individual::FINAL)!=-1||s[40]!=2||s[PH]>4||s[DONE]>3||s[REASON]>3||s[LEGS]>2||s[NS]>3)return false;
    if((a[1]==7)!=(get(s,REST)>0&&get(s,REST)<=300))return false;
    if(!s[PH]){for(int k=41;k<96;k++)if(k!=REST&&k!=REST+1&&s[k])return false;return true;}
    if(a[1]!=7||!legalGoal(goal(s,0))||!legalGoal(goal(s,1))||order(goal(s,1))<order(goal(s,0)))return false;
    int q=get(s,QUOTA),spent=get(s,SPENT),net=get(s,D),p=get(s,J),d=get(s,DWELL),t=get(s,BRAKE);
    if((q!=400&&q!=800)||spent<0||spent>q||std::abs(net)>150||get(s,G)<0||get(s,G)>reward(s,3))return false;
    if(s[PH]==2){if(std::abs(p)!=200||d<1||d>75||t<1||t>300||!s[LEGS]||spent!=400*s[LEGS]-200||q-spent<200)return false;}
    else if(p||d||spent!=400*s[LEGS]||(s[PH]==3?(t<1||t>=300):t!=0))return false;
    if(s[PH]==4){if(!s[REASON])return false;}else if(s[REASON])return false;
    for(int i=0;i<3;i++){int k=SAMP+6*i,di=get(s,k),mm=get(s,k+2),tm=get(s,k+4);
        if(i<s[NS]){if(std::abs(di)>150||mm<0||mm>2000||tm<1||tm>300||(i&&tm<=get(s,k-2)))return false;}
        else if(di||mm||tm)return false;
    }
    for(int i=0;i<2;i++){int t0=get(s,DONE_T+2*i);if(bool(t0)!=bool(s[DONE]&(1<<i))||t0<0||t0>goal(s,i).deadline)return false;}
    return true;
}
inline int pending(const BState&s){auto a=warm(s);return !s[PH]?individual::get(a,individual::PENDING):get(s,J);}
inline int deadline(const BState&s){auto a=warm(s);return !s[PH]?individual::get(a,individual::DEADLINE):get(s,BRAKE);}
inline bool clockAllowed(const BState&s,int k){
    if(pending(s)&&k>deadline(s))return false;
    return s[PH]!=3||k<=get(s,BRAKE)+1;
}
// Constraints a*r+b*beta<=c. Vertices are exact rational points.
using Z=__int128_t;
struct Half{int64_t a,b,c;};
struct Vertex{Z r,b,d;}; // common positive denominator
struct Rat{Z n,d;};
inline bool lt(Rat a,Rat b){return a.n*b.d<b.n*a.d;}
inline std::vector<Vertex> vertices(const std::vector<Half>&h){
    std::vector<Vertex> v;
    for(size_t i=0;i<h.size();++i)for(size_t j=i+1;j<h.size();++j){
        const auto&a=h[i];const auto&b=h[j];Z d=Z(a.a)*b.b-Z(a.b)*b.a;if(!d)continue;
        Z r=Z(a.c)*b.b-Z(a.b)*b.c,x=Z(a.a)*b.c-Z(a.c)*b.a;
        if(d<0){d=-d;r=-r;x=-x;}bool ok=true;
        for(auto c:h)if(Z(c.a)*r+Z(c.b)*x>Z(c.c)*d){ok=false;break;}
        if(ok)v.push_back({r,x,d});
    }
    return v;
}
inline void cell(std::vector<Half>&h,int a,int b,int c,int width){h.push_back({a,b,c+width});h.push_back({-a,-b,-c+width});}
inline std::vector<Half> support(const BState&s){
    auto a=warm(s);std::vector<Half> h{{0,1,1},{0,-4,-1}};
    cell(h,2,0,2*individual::get(a,individual::Q0),1);
    cell(h,2,0,2*individual::get(a,individual::RETURN),1);
    if(a[2])cell(h,2,500,2*individual::get(a,individual::PEAK),1);
    for(int i=0;i<s[NS];++i){int k=SAMP+6*i;cell(h,6,20*get(s,k),6*get(s,k+2),3);}
    return h;
}
inline std::pair<Rat,Rat> extent(const std::vector<Vertex>&s,int D0){
    auto r=[&](const Vertex&v){return Rat{3*v.r+10*D0*v.b,3*v.d};};
    Rat lo=r(s.front()),hi=lo;for(const auto&v:s){auto x=r(v);if(lt(x,lo))lo=x;if(lt(hi,x))hi=x;}return {lo,hi};
}
// Closed half-millimetre cells: at an exact half boundary keep both neighbours.
inline int lowerBucket(Rat x){return int((2*x.n+x.d-1)/(2*x.d));} // ceil(lo-.5), positive mm
inline int upperBucket(Rat x){return int((2*x.n+x.d)/(2*x.d));} // floor(hi+.5)
inline int mark(const BState&s,int mask,int mm,int now){
    for(int i=0;i<2;i++){auto g=goal(s,i);if(now<=g.deadline&&std::abs(mm-g.mm)<=3)mask|=1<<i;}return mask;
}
inline bool needsFresh(const BState&s,int now){
    return s[PH]==1&&!s[NS]&&mark(s,s[DONE],individual::get(warm(s),individual::RETURN),now)!=s[DONE];
}
struct Option{int dir=0,d=0,mask=0,end=0,lo=0,hi=0;};
inline std::vector<Option> options(const BState&s,const std::vector<Vertex>&v,int net,int now,int done,int legs){
    std::vector<Option> ret{{0,0,done,now,0,0}};
    if(!legs||v.empty())return ret;
    for(int sign:{-1,1})for(int d=1;d<=75;d++){
        int end=now+d+1;if(end>300)continue;auto ex=extent(v,net+sign*d);
        int mask=done;
        for(int i=0;i<2;i++)if(!(done&(1<<i))){auto g=goal(s,i);if(end<=g.deadline&&lt(Rat{2*g.mm-7,2},ex.first)&&lt(ex.second,Rat{2*g.mm+7,2}))mask|=1<<i;}
        if(mask!=done)ret.push_back({sign,d,mask,end,lowerBucket(ex.first),upperBucket(ex.second)});
    }
    return ret;
}
struct Plan{int value=0,cost=0,end=0,first=0,dir=0,dwell=0;};
inline bool better(const Plan&a,const Plan&b){return std::make_tuple(-a.value,a.cost,a.end,a.first,a.dwell,a.dir)<std::make_tuple(-b.value,b.cost,b.end,b.first,b.dwell,b.dir);}
inline Plan tail(const BState&s,const std::vector<Option>&ops,int required,int now){
    Plan best{reward(s,ops.front().mask),0,now,now,0,0};bool found=best.value>=required;
    for(auto a:ops){int v=reward(s,a.mask);if(v<required)continue;Plan p{v,a.dir?400:0,a.end,a.end,a.dir,a.d};
        // After first committed guarantee G, minimize expense/time to attain it.
        if(!found||std::make_tuple(p.cost,p.end,p.dwell,p.dir)<std::make_tuple(best.cost,best.end,best.dwell,best.dir)){best=p;found=true;}}
    if(!found)best.value=-1;
    return best;
}
inline Plan choose(const BState&s,int now){
    auto h=support(s);auto v=vertices(h);int done=s[DONE],net=get(s,D);int legs=std::min(2-int(s[LEGS]),(get(s,QUOTA)-get(s,SPENT))/400);
    Plan best{reward(s,done),0,now,now,0,0};if(v.empty()||!legs)return best;
    auto ops=options(s,v,net,now,done,legs);
    if(s[LEGS]){int req=get(s,G);auto p=tail(s,ops,req,now);return p.value<0?best:p;}
    for(auto a:ops)if(a.dir){
        int nd=net+a.dir*a.d;std::vector<std::vector<Option>> branches;
        int guaranteed=reward(s,3);bool feasible=true;
        for(int q=a.lo;q<=a.hi;++q){
            auto h2=h;cell(h2,6,20*nd,6*q,3);auto v2=vertices(h2);if(v2.empty())continue;
            int mask=mark(s,done,q,a.end);auto tailopts=options(s,v2,nd,a.end,mask,legs-1);int mx=reward(s,mask);
            for(auto b:tailopts)mx=std::max(mx,reward(s,b.mask));
            guaranteed=std::min(guaranteed,mx);branches.push_back(std::move(tailopts));
        }
        if(branches.empty())continue;
        Plan cand{guaranteed,400,a.end,a.end,a.dir,a.d};
        for(auto& b:branches){auto p=tail(s,b,guaranteed,a.end);if(p.value<0){feasible=false;break;}cand.cost=std::max(cand.cost,400+p.cost);cand.end=std::max(cand.end,p.end);}
        if(feasible&&better(cand,best))best=cand;
    }
    return best;
}
inline bool teach(BState&s,const U*data,int now){
    if(!valid(s)||s[PH]||warm(s)[1]!=7||get(s,REST)!=now)return false;
    Goal a{i16(data),i16(data+2),i16(data+4)},b{i16(data+6),i16(data+8),i16(data+10)};
    int q=i16(data+12);
    if(!legalGoal(a)||!legalGoal(b)||order(b)<order(a)||a.deadline<now||b.deadline<now||(q!=400&&q!=800))return false;
    for(int i=0;i<12;++i)s[GOAL+i]=data[i];
    set(s,QUOTA,q);s[PH]=1;return valid(s)&&!vertices(support(s)).empty();
}
inline bool revoke(BState&s){
    if(!valid(s)||s[PH]!=1||s[LEGS]||!warm(s)[2])return false;
    auto a=warm(s);individual::set(a,individual::PEAK,-1);a[2]=0;individual::put(a.data()+24,.25);individual::put(a.data()+32,1.);
    setWarm(s,a);return valid(s);
}
inline bool sense(BState&s,int mm,int now){
    if(!valid(s)||mm<0||mm>2000||now<1||now>300)return false;
    if(!s[PH]){auto a=warm(s);if(!individual::sense(a,mm,now))return false;setWarm(s,a);if(a[1]==7)set(s,REST,now);return valid(s);}
    if(s[NS]>=3||!((s[PH]==1&&!s[NS]&&!s[LEGS])||(s[PH]==3&&now==get(s,BRAKE)+1)))return false;
    auto k=SAMP+6*s[NS];set(s,k,get(s,D));set(s,k+2,mm);set(s,k+4,now);++s[NS];s[PH]=1;set(s,BRAKE,0);
    int mask=mark(s,s[DONE],mm,now);
    for(int i=0;i<2;i++)if((mask&~s[DONE])&(1<<i))set(s,DONE_T+2*i,now);
    s[DONE]=U(mask);return valid(s)&&!vertices(support(s)).empty();
}
inline bool propose(BState&s,int now,Proposal&p){
    if(!valid(s)||now<1||now>300)return false;
    if(!s[PH]){auto a=warm(s);if(!individual::propose(a,now,p))return false;setWarm(s,a);return valid(s);}
    p={};if(s[PH]==2){
        if(now!=get(s,BRAKE))return false;
        int j=get(s,J),dur=get(s,DWELL);p={1,-j,0};set(s,D,get(s,D)+(j>0?dur:-dur));set(s,J,0);set(s,DWELL,0);
        set(s,SPENT,get(s,SPENT)+200);s[PH]=3;return valid(s);}
    if(s[PH]!=1||(!s[NS]&&now!=get(s,REST))||needsFresh(s,now))return false;
    auto plan=choose(s,now);if(!s[LEGS])set(s,G,plan.value);
    if(plan.dir){p={1,plan.dir*200,plan.dwell};++s[LEGS];s[PH]=2;set(s,J,p.j);set(s,DWELL,p.dwell);set(s,BRAKE,now+p.dwell);set(s,SPENT,get(s,SPENT)+200);}
    else{s[PH]=4;s[REASON]=s[DONE]==3?1:(get(s,QUOTA)-get(s,SPENT)<400?2:3);}
    return valid(s);
}
}
