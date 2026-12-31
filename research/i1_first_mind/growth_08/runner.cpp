// GNLE-06 assessor: actor receives only projections, true own receipts and own prior statistics.
#include "../growth_07/inquiry.hpp"
#include "opportunity.hpp"
#include "experience.hpp"
#include <map>
#include <limits>
#include "../growth_06/revision_world.hpp"
#include <cerrno>
#include <sys/stat.h>
#include <chrono>
#include <ctime>
#include <memory>
#include <tuple>
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace {
using gnle::Action; using gnle::Task; using gnle::Pos; using gnle::Cell;
using gnle::State; using gnle::Commit;
using gnle3::TerrainLayout; using gnle3::TerrainWorld; using gnle3::TerrainObs;
using gnle3::TerrainCommit; using gnle3::TerrainReceipt; using gnle3::CostModel;
using gnle3::Law; using gnle3::Navigator;
using U=std::uint64_t;

using gnle4::Belief;using gnle4::CellBelief;using gnle4::EventMemory;using gnle4::Scenario;
using gnle4::RevisionWorld;
using gnle6::Opportunity; using gnle6::Experience; using gnle6::Outcome;
constexpr int HORIZON=128, MAX_ACTIONS=550000, WINDOW=32;
constexpr size_t RAW_LIMIT=230u*1024*1024;
struct Failure:std::runtime_error{using std::runtime_error::runtime_error;};
void need(bool b,const char* why){if(!b)throw Failure(why);}
size_t bytes=0,peak_own=0,peak_model=0;
int episodes=0,branches=0,applies=0,matched=0,updates=0;
void out(const std::string& line){
    need(bytes<=RAW_LIMIT&&line.size()+1<=RAW_LIMIT-bytes,"raw stream cap");
    std::cout<<line<<'\n'<<std::flush;need(bool(std::cout),"raw write");bytes+=line.size()+1;
}
template<class A> std::string nums(const A&a){
    std::ostringstream j;j<<std::setprecision(17)<<'[';bool f=true;
    for(auto z:a){if(!f){j<<',';}f=false;j<<z;}j<<']';return j.str();
}
void cell(std::ostream&j,Cell c){j<<'['<<c.wall<<','<<c.station<<','<<c.object<<']';}
bool eq(Cell a,Cell b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object;}
bool eq(Pos a,Pos b){return a.x==b.x&&a.y==b.y;}
bool eq(const Commit&a,const Commit&b){return a.owner==b.owner&&a.step==b.step&&a.observation==b.observation&&a.action==b.action;}
bool eq(const TerrainCommit&a,const TerrainCommit&b){return a.observation==b.observation&&eq(a.base,b.base);}
bool eq(const gnle::Obs&a,const gnle::Obs&b){
    if(a.dir!=b.dir||a.initial_dir!=b.initial_dir||a.holding!=b.holding||a.remaining!=b.remaining||
       a.task!=b.task||a.target_object!=b.target_object||a.target_station!=b.target_station)return false;
    for(size_t i=0;i<a.cells.size();++i){if(!eq(a.cells[i],b.cells[i]))return false;}return true;
}
bool eq(const TerrainObs&a,const TerrainObs&b){return a.surface==b.surface&&eq(a.base,b.base);}
std::string law_json(const Law&l){return "["+nums(l[0])+","+nums(l[1])+"]";}
std::string layout_json(const TerrainLayout&l){
    const auto&g=l.base;std::ostringstream j;j<<"{\"n\":"<<g.n<<",\"start\":["<<g.start.x<<','<<g.start.y<<','<<g.dir
        <<"],\"task\":["<<int(g.task)<<','<<g.target_object<<','<<g.target_station<<"],\"cells\":[";
    for(size_t i=0;i<g.cells.size();++i){if(i)j<<',';cell(j,g.cells[i]);}
    j<<"],\"surface\":"<<nums(l.surface)<<'}';return j.str();
}
std::string pose(const State&s){
    return nums(std::array<int,7>{{s.pos.x,s.pos.y,s.dir,s.holding,s.steps,int(s.success),int(s.terminal)}});
}
std::string native_commit(const Commit&c){
    std::ostringstream j;j<<'['<<c.owner<<','<<c.step<<','<<c.observation<<','<<int(c.action)<<']';return j.str();
}
std::string commit(const TerrainCommit&c){
    std::ostringstream j;j<<'['<<c.base.owner<<','<<c.base.step<<','<<c.base.observation<<','<<int(c.base.action)<<','<<c.observation<<']';return j.str();
}
std::string delta(const State&p,const State&q){
    need(p.layout.cells.size()==q.layout.cells.size(),"delta dimensions");
    std::ostringstream j;j<<'[';bool f=true;
    for(size_t i=0;i<p.layout.cells.size();++i)if(!eq(p.layout.cells[i],q.layout.cells[i])){
        if(!f){j<<',';}f=false;j<<'['<<i<<',';cell(j,p.layout.cells[i]);j<<',';cell(j,q.layout.cells[i]);j<<']';}
    j<<']';return j.str();
}
U decimal(const std::string&s){
    U v=0;auto z=std::from_chars(s.data(),s.data()+s.size(),v);
    need(!s.empty()&&z.ec==std::errc{}&&z.ptr==s.data()+s.size(),"non-decimal manifest field");return v;
}
std::vector<U> fields(const std::string&line,size_t count){
    std::istringstream s(line);std::vector<U> v;std::string t;
    while(s>>t){v.push_back(decimal(t));need(v.size()<=count,"manifest width");}
    need(v.size()==count,"manifest width");return v;
}
constexpr Pos axes[4]={{0,-1},{1,0},{0,1},{-1,0}};
bool inside(const gnle::Layout&l,Pos p){return p.x>=0&&p.y>=0&&p.x<l.n&&p.y<l.n;}
int idx(const gnle::Layout&l,Pos p){return p.y*l.n+p.x;}
bool floor_at(const gnle::Layout&l,Pos p){return inside(l,p)&&l.cells[idx(l,p)].wall==0;}
bool line_visible(const gnle::Layout&l,Pos p,Pos q){
    if(!inside(l,q))return false;
    const int dx=std::abs(q.x-p.x),dy=std::abs(q.y-p.y),sx=(q.x>p.x)-(q.x<p.x),sy=(q.y>p.y)-(q.y<p.y);
    int ix=0,iy=0;while(ix<dx||iy<dy){
        const int v=(2*ix+1)*dy-(2*iy+1)*dx;
        if(v==0){if(!floor_at(l,{p.x+sx,p.y})||!floor_at(l,{p.x,p.y+sy}))return false;p.x+=sx;p.y+=sy;++ix;++iy;}
        else if(v<0){p.x+=sx;++ix;}else{p.y+=sy;++iy;}
        if((ix<dx||iy<dy)&&!floor_at(l,p))return false;
    }return true;
}
bool projected(const TerrainObs&o,const State&s,const TerrainLayout&src){
    const auto&b=o.base;const auto&l=s.layout;
    if(s.dir<0||s.dir>3||l.n!=src.base.n||l.cells.size()!=src.surface.size()||b.dir!=s.dir||b.initial_dir!=l.dir||
       b.holding!=s.holding||b.remaining!=HORIZON-s.steps||b.task!=l.task||b.target_object!=l.target_object||b.target_station!=l.target_station)return false;
    const auto f=axes[s.dir],r=axes[(s.dir+1)%4];
    for(int u=-2;u<=2;++u)for(int v=-2;v<=2;++v){
        const Pos p{s.pos.x+u*f.x+v*r.x,s.pos.y+u*f.y+v*r.y};int j=(u+2)*5+v+2;
        bool vis=line_visible(l,s.pos,p);Cell expect=vis?l.cells[idx(l,p)]:Cell{-1,0,0};
        int terrain=vis&&expect.wall==0?src.surface[idx(l,p)]:-1;
        if(!eq(b.cells[j],expect)||o.surface[j]!=terrain)return false;
    }return true;
}
struct Physical{bool ok=false,moved=false;int cost=0,surface=-1,hand=0;};
Physical physical(const State&p,const State&q,Action a,const TerrainLayout&src,const Law&law){
    Physical e{};const auto&g=p.layout;const auto&d=q.layout;if(p.terminal||p.success||p.dir<0||p.dir>3||g.n!=d.n||d.cells.size()!=g.cells.size()||
       g.cells.size()!=src.surface.size()||g.task!=d.task||g.target_object!=d.target_object||g.target_station!=d.target_station)return e;
    const Pos t{p.pos.x+axes[p.dir].x,p.pos.y+axes[p.dir].y};const bool open=floor_at(g,t);
    const int ix=open?idx(g,t):-1;Pos pos=p.pos;int head=p.dir,holding=p.holding,obj=open?g.cells[ix].object:0;bool win=false;
    e.cost=1;e.hand=int(holding!=0);
    switch(a){
        case Action::Forward: if(open){pos=t;e.moved=true;e.surface=src.surface[ix];
            if(e.surface<0||e.surface>=3){return e;}e.cost=law[e.hand][e.surface];
            win=g.task==Task::Reach&&g.cells[ix].station==g.target_station;}break;
        case Action::Left: head=(head+3)%4;break;
        case Action::Right: head=(head+1)%4;break;
        case Action::Pick: if(open&&!holding&&obj){holding=obj;obj=0;win=g.task==Task::Pick&&holding==g.target_object;}break;
        case Action::Drop: if(open&&holding&&!obj){obj=holding;holding=0;win=g.task==Task::Carry&&obj==g.target_object&&g.cells[ix].station==g.target_station;}break;
        case Action::Stop: break;
        default:return e;
    }
    if(!eq(q.pos,pos)||q.dir!=head||q.holding!=holding||q.steps!=p.steps+1||q.success!=win||
       q.terminal!=(win||a==Action::Stop||q.steps==HORIZON)||d.dir!=g.dir||!eq(d.start,g.start))return e;
    // Independent per-cell accounting. Only the actually manipulated facing token
    // may change; its inverse change in the owner's hand is checked just above.
    for(size_t i=0;i<g.cells.size();++i){
        Cell cx=g.cells[i];if(int(i)==ix)cx.object=obj;if(!eq(cx,d.cells[i]))return e;
    }
    e.ok=true;return e;
}

using Clock=std::chrono::steady_clock;
const auto begin=Clock::now();
void check_time(){need(std::chrono::duration<double>(Clock::now()-begin).count()<390&&double(std::clock())/CLOCKS_PER_SEC<265,"native time cap");}
template<class...T>void logrow(const char*tag,const T&... v){std::ostringstream q;q<<std::setprecision(17)<<"[\""<<tag<<"\"";((q<<','<<v),...);q<<']';out(q.str());}
std::string cval(const CellBelief&c){return nums(std::array<double,5>{c.current_value,double(c.candidate_value),double(c.candidate_support),double(c.confirmed_observations),double(c.revision_count)});}
std::array<bool,6> known(const Belief&b){std::array<bool,6> a{};for(int i=0;i<6;i++)a[i]=b.known(i%3,i/3);return a;}
int group(int u){return u<48?u/12:(u-48)/6;}
int mapidx(int stage,int u,int k){return stage==1?8*u+k:stage==2?384+8*u+k:stage==3?768+8*(u-48)+k:960+8*(u-48)+k;}
Task taskof(int st,int ord){return st==1||st==3?Task::Carry:ord<2?Task::Reach:ord<4?Task::Pick:Task::Carry;}
struct Case{int id=-1,st=0,u=0,ord=0;Task task=Task::Carry;U seed=0;bool made=false;TerrainLayout l;};
struct Event{int s=-1,onset=-1;};
using Cases=std::array<Case,1152>;using Events=std::array<Event,72>;
std::set<std::string> layouts;
std::pair<Cases,Events> inputs(char**av){
    std::set<U> seeds;const int oldn[5]={24,64,80,80,160};
    for(int h=0;h<5;++h){std::ifstream f(av[3+h]);need(f.good(),"old manifests");std::string line;int n=0;
        while(std::getline(f,line)){auto v=fields(line,h==0?2:4);need(seeds.insert(v.back()).second,"duplicate previous seed");++n;}
        need(f.eof()&&n==oldn[h],"old manifest count");}
    need(seeds.size()==408,"old seed union");
    Cases maps{};std::ifstream f(av[1]);need(f.good(),"new manifest");std::string line;int n=0;
    while(std::getline(f,line)){auto v=fields(line,5);need(n<1152,"new manifest overflow");
        int st=n<384?1:n<768?2:n<960?3:4,base=st==1?0:st==2?384:st==3?768:960;
        int u=(st<=2?0:48)+(n-base)/8,ord=(n-base)%8;Task t=taskof(st,ord);
        need(v[0]==U(st)&&v[1]==U(u)&&v[2]==U(ord)&&v[3]==U(t)&&seeds.insert(v[4]).second,"new manifest shape/collision");
        auto&k=maps[n];k.id=n;k.st=st;k.u=u;k.ord=ord;k.task=t;k.seed=v[4];need(n==mapidx(st,u,ord),"index");++n;}
    need(f.eof()&&n==1152&&seeds.size()==1560,"new manifest count");
    Events a{};std::ifstream e(av[2]);need(e.good(),"event input");n=0;
    while(std::getline(e,line)){auto v=fields(line,5);need(n<72&&v[0]==U(n)&&v[1]<3&&v[2]>=2&&v[2]<=4&&v[3]<=255&&v[4]<=255,"event format");
        auto law=gnle3::law(group(n));const int low=*std::min_element(law[0].begin(),law[0].end());
        std::vector<int> sel;for(int j=0;j<3;++j)if(law[0][j]==low)sel.push_back(j);
        need(sel.size()>=1&&sel.size()<=2&&U(sel[sel.size()>1?(v[3]&1):0])==v[1]&&2+v[4]%3==v[2],"event derivation");
        a[n]={int(v[1]),int(v[2])};++n;}
    need(e.eof()&&n==72,"event count");return {std::move(maps),a};
}
const Case& use(Cases&maps,int stage,int u,int k){
    auto&c=maps.at(mapidx(stage,u,k));need(c.st==stage&&c.u==u&&c.ord==k,"case provenance");
    if(!c.made){c.l=gnle3::generate(c.task,c.seed);auto j=layout_json(c.l);int geo=gnle::oracle(c.l.base);
        need(gnle3::legal(c.l)&&geo>0&&geo<=128&&layouts.insert(j).second,"invalid/nonunique generated layout");
        c.made=true;logrow("layout",c.id,stage,u,k,c.seed,geo,j);}
    return c;
}
struct Perf{int maps=0,wins=0,steps=0,cost=0,stops=0,timeout=0;};
void add(Perf&a,const Perf&b){a.maps+=b.maps;a.wins+=b.wins;a.steps+=b.steps;a.cost+=b.cost;a.stops+=b.stops;a.timeout+=b.timeout;}
std::string perf(const Perf&p){return nums(std::array<int,6>{p.maps,p.wins,p.steps,p.cost,p.stops,p.timeout});}
struct Trace{
    bool seen=false,eligible=false,feasible=false,decided=false,check=false;
    int first=-1,second=-1,hand=-1,surface=-1,map=-1,initialstep=0,follow=0,paid=0,expense=0,wrong=0;
    int verdict=-1,reason=0; // 0 Fast,1 Slow,2 censored. reason: 1 receipt,2 four steps,3 terminal,4 hand,5 intervention,6 exposure ended,7 no eligible event
    Opportunity x{};bool local=false;std::array<double,7> prob{}; // fixed;B0,B1,B2,B3,B4,B4S
};
struct Path{Belief b{3};EventMemory mem{};Trace t{};Perf p{};int n=0;};
struct Ep{
    const Case*c;int id,uid,native,cost=0,basecost=0,steps=0;bool stop=false;
    Navigator nav{};RevisionWorld w;
    Ep(const Case&k,const Event&e,int sc,bool active,EventMemory&em):
        c(&k),id(++episodes),uid(id),native(50000+id),w(k.l,gnle3::law(group(k.u)),e.s,Scenario(sc),active,em,U(native)){}
};
using Models=std::array<Experience,4>;
struct Predictors{const Experience* real=nullptr;const Experience* shuffle=nullptr;};
std::string features(const Opportunity&x){return nums(std::array<int,5>{x.forward,x.same_next,x.reachable,x.holding,x.operation});}
std::string six(const Belief&b){std::string s="[";for(int i=0;i<6;i++){if(i)s+=',';s+=cval(b.cell(i%3,i/3));}return s+"]";}
void checkbirth(const Ep&m,const Path&p,int sc,int arm,bool active){
    const auto q=m.w.state();need(!q.terminal&&!q.success&&!q.steps&&!q.holding&&m.w.owner()==U(m.native)&&m.w.total_cost()==0&&m.w.invariant()&&eq(q.pos,m.c->l.base.start)&&q.dir==m.c->l.base.dir&&projected(m.w.observe(),q,m.c->l),"birth");
    logrow("open",m.uid,m.native,m.c->id,sc,arm,active,p.n,p.mem.transient_used,p.b.fingerprint(),pose(q));
}
void close(Ep&m,Path&p){const auto q=m.w.state();bool tout=q.steps==128&&!q.success&&!m.stop;
    need(q.terminal&&q.steps==m.steps&&m.steps>0&&m.cost==m.w.total_cost()&&int(tout)+int(q.success)+int(m.stop)==1,"end");
    add(p.p,{1,int(q.success),m.steps,m.cost,int(m.stop),int(tout)});
    logrow("end",m.uid,m.native,m.c->id,q.success,m.stop,tout,m.steps,m.cost,m.basecost,p.n,p.mem.transient_used,p.b.fingerprint());
}
Action normal(Ep&m,const Path&p,bool acquire){auto ob=m.w.observe();
    if(acquire){const auto seen=known(p.b);const CostModel unit(0);return m.nav.decide(ob,unit,&seen);}
    return m.nav.decide(ob,p.b.planner_view());
}
struct Step{bool moved=false,terminal=false,known_before=false,mismatch=false;int s=-1,h=0,paid=0,hand_after=0;double pred=0;Action action=Action::Stop;};
void verdict(Trace&t,int v,int reason){need(t.verdict<0,"duplicate four-step result");t.verdict=v;t.reason=reason;}
Step step(Ep&m,Path&p,const Event&e,int sc,bool active,Action ordinary,Action chosen,bool inquiry,EventMemory&worldmem){
    check_time();need(applies<MAX_ACTIONS&&bytes+2400<RAW_LIMIT,"before-action budget");auto o=m.w.observe();const auto pre=m.w.state();
    need(!pre.terminal&&pre.steps==m.steps&&m.steps<128&&worldmem.transient_used==p.mem.transient_used&&projected(o,pre,m.c->l),"pre/isolated memory");
    Step x;x.action=chosen;x.s=o.surface[17];x.h=!!o.base.holding;bool can=chosen==Action::Forward&&x.s>=0;
    need(!inquiry||(p.t.decided&&p.t.check&&p.t.paid<4&&p.t.hand==x.h&&int(chosen)>=0&&int(chosen)<=2),"unlawful inquiry");
    x.known_before=can&&p.b.known(x.s,x.h);x.pred=can?p.b.predict(x.s,x.h):0;U fp=p.b.fingerprint();
    TerrainCommit c{{U(m.native),m.steps,gnle::obs_hash(o.base),chosen},gnle3::obs_hash(o)};
    // Separate physical commit before real native step; compact fields index the later receipt.
    logrow("c",m.uid,m.native,m.steps,c.base.observation,c.observation,int(ordinary),int(chosen),inquiry,x.s,x.h,x.known_before,x.pred,fp,m.cost);
    bool was=worldmem.transient_used;++applies;auto r=m.w.apply(c);const auto&n=r.native;auto post=m.w.state();x.moved=n.base.moved;x.terminal=n.base.terminal;x.paid=r.cost;x.hand_after=!!n.next.base.holding;
    auto ph=physical(pre,post,chosen,m.c->l,gnle3::law(group(m.c->u)));const bool at=active&&ph.moved&&ph.hand==0&&ph.surface==e.s;
    bool high=at&&(sc==1||(sc==2&&!was));x.mismatch=x.moved&&x.known_before&&x.pred!=r.cost;
    need(ph.ok&&n.base.accepted&&eq(c,n.commit)&&eq(c.base,n.base.commit)&&x.moved==can&&x.moved==ph.moved&&(!can||(x.s==ph.surface&&x.h==ph.hand))&&post.success==n.base.success&&post.terminal==x.terminal&&eq(n.base.next,n.next.base)&&eq(n.next,m.w.observe())&&projected(n.next,post,m.c->l)&&m.w.owner()==U(m.native)&&m.w.invariant()&&high==r.anomaly&&r.cost==(high?6:ph.cost)&&n.cost==(sc==1&&high?6:ph.cost)&&n.total==m.basecost+n.cost&&r.total==m.cost+r.cost&&r.total==m.w.total_cost()&&worldmem.transient_used==(was||(sc==2&&high)),"physical receipt or ledger");
    ++matched;++m.steps;++p.n;m.cost=r.total;m.basecost=n.total;m.stop=chosen==Action::Stop;p.mem.transient_used=worldmem.transient_used;m.nav.confirm(o,n.next,x.moved);
    const auto op=x.moved?p.b.cell(x.s,x.h):CellBelief{};if(x.moved){p.b.update(x.s,x.h,r.cost);++updates;}
    const auto ne=x.moved?p.b.cell(x.s,x.h):CellBelief{};if(x.moved&&ne.revision_count>op.revision_count&&ne.current_value!=(sc==1&&at?6:gnle3::law(group(m.c->u))[x.h][x.s]))++p.t.wrong;
    logrow("r",m.uid,m.native,c.base.step,n.commit.base.observation,n.commit.observation,int(n.commit.base.action),n.base.accepted,x.moved,n.base.success,x.terminal,n.cost,n.total,r.cost,r.total,r.anomaly,gnle::obs_hash(n.base.next),gnle3::obs_hash(n.next),pose(post),delta(pre,post),p.b.fingerprint(),x.moved?cval(ne):"null");
    auto&t=p.t;if(inquiry){++t.paid;t.expense+=r.cost;}
    if(t.seen&&p.n>t.first){
        const bool same=x.moved&&x.s==t.surface&&x.h==t.hand;
        if(same&&t.second<0)t.second=p.n; // actual 32-step metric follows entire adaptation life
        if(t.verdict<0){++t.follow;
            if(inquiry)verdict(t,2,5);
            else if(same)verdict(t,0,1);
            else if(x.hand_after!=t.hand)verdict(t,2,4);
            else if(t.follow==4)verdict(t,1,2);
            else if(x.terminal)verdict(t,2,3);
        }
    }
    return x;
}
// On event receipt but before any further real action, take the ordinary decision exactly once.
// It may ingest the just-received lawful observation; it is reused for the following paid commitment.
struct Pending{bool have=false;Action next=Action::Stop;};
void start_event(Ep&m,Path&p,const Step&z,Predictors model,Pending&pd){
    auto&t=p.t;need(!t.seen&&z.mismatch,"event provenance");t.seen=true;t.first=p.n;t.surface=z.s;t.hand=z.h;t.map=m.c->id;t.initialstep=m.steps;
    auto o=m.w.observe();auto cb=p.b.cell(z.s,z.h);
    t.eligible=!z.terminal&&o.base.remaining>0&&int(!!o.base.holding)==z.h&&cb.candidate_value==z.paid&&cb.candidate_support==1;
    if(t.eligible){pd={true,normal(m,p,false)};t.x=gnle6::opportunity(o,pd.next,z.s,z.h);
        t.local=gnle6::local_fast(o,pd.next,z.s,z.h);t.feasible=gnle5::feasible(o,z.s,z.h,true,cb);
        need(t.x.same_next==(pd.next==Action::Forward&&o.base.cells[17].wall==0&&o.surface[17]==z.s&&int(!!o.base.holding)==z.h),"next-step feature");
        t.prob={.5,1.,0.,double(t.x.same_next),double(t.local),model.real?model.real->predict(t.x):.5,model.shuffle?model.shuffle->predict(t.x):.5};
        for(double x:t.prob)need(x>=0&&x<=1&&std::isfinite(x),"invalid opportunity prediction");
    }else verdict(t,2,z.terminal?3:7);
    logrow("event",m.uid,m.c->id,m.steps,t.first,z.s,z.h,z.pred,z.paid,t.eligible,t.feasible,pd.have?int(pd.next):-1,features(t.x),t.local,nums(t.prob),p.b.fingerprint(),model.real?model.real->fingerprint():0,model.shuffle?model.shuffle->fingerprint():0);
}
void memory_bound(const Ep&m,const Path&p){
    // B4 and its shuffled negative control never co-reside in the same acting individual.
    const size_t learning=sizeof(Experience)+sizeof(Opportunity)+sizeof(gnle6::Outcome)+8*sizeof(int);
    const size_t extra=p.b.private_bytes()+sizeof(CostModel)+gnle5::InquiryWorkspaceBound+sizeof(gnle5::InquiryPlan)+gnle6::OpportunityWorkspaceBound+learning;
    const size_t full=m.nav.private_bytes()+extra+2*sizeof(TerrainObs)+sizeof(TerrainCommit)+sizeof(TerrainReceipt)+2048;
    peak_own=std::max(peak_own,full);peak_model=std::max(peak_model,learning);need(full<=65536&&learning<=2048,"bounded native cognition memory");
}
void decide(Ep&m,Path&p,int arm,Pending pd,gnle5::InquiryPlan&plan){
    auto&t=p.t;need(t.seen&&!t.decided,"one policy decision");
    bool ask=t.eligible&&(arm==1||(arm==2&&!t.x.same_next)||(arm==3&&!t.local)||(arm==4&&t.prob[5]<.5)||(arm==5&&t.prob[6]<.5));
    t.decided=true;t.check=ask;
    if(ask){plan=gnle5::propose(m.w.observe(),t.surface,t.hand,true,p.b.cell(t.surface,t.hand),gnle5::Hint::Recheck);}
    need((plan.length>0)==(ask&&t.feasible)&&plan.length>=0&&plan.length<=4,"original probe gate");
    std::array<int,4> seq{{-1,-1,-1,-1}};for(int i=0;i<plan.length;++i)seq[i]=int(plan.actions[i]);
    logrow("decide",m.uid,arm,t.first,t.eligible,t.feasible,ask,plan.length,nums(seq),pd.have?int(pd.next):-1,features(t.x),t.local,nums(t.prob),p.b.fingerprint());
}
void rest(Ep&m,Path&p,const Event&ev,int sc,bool active,bool acquire,EventMemory&slot,Pending pending={},gnle5::InquiryPlan plan={}){
    int used=0;
    while(!m.w.state().terminal){
        const Action a=pending.have?pending.next:normal(m,p,acquire);pending.have=false;
        const bool checking=used<plan.length;const Action act=checking?plan.actions[used++]:a;
        auto x=step(m,p,ev,sc,active,a,act,checking,slot);
        if(checking){need(act!=Action::Forward||x.moved,"unpaid probe");if(used==plan.length)need(x.moved&&x.s==p.t.surface&&x.h==p.t.hand,"probe destination");}
    }
    if(p.t.seen&&p.t.verdict<0){verdict(p.t,2,3);}
    need(used==plan.length||m.w.state().terminal,"probe interrupted");close(m,p);
}
void plain(Cases&maps,int st,int u,int k,Path&p,const Event&ev,int sc,int arm,bool active,bool acquire){
    Ep m(use(maps,st,u,k),ev,sc,active,p.mem);memory_bound(m,p);checkbirth(m,p,sc,arm,active);rest(m,p,ev,sc,active,acquire,p.mem);
}
Path initial(Cases&maps,int st,int u,const Event&ev){
    Path p;for(int i=0;i<8;++i)plain(maps,st,u,i,p,ev,0,-2,false,true);
    int cover=0;auto law=gnle3::law(group(u));for(int h=0;h<2;++h)for(int s=0;s<3;++s)if(p.b.known(s,h)){
        auto c=p.b.cell(s,h);need(c.current_value==law[h][s]&&c.revision_count==0&&c.confirmed_observations>0,"initial cost provenance");++cover;}
    need(!p.mem.transient_used&&!p.t.seen&&p.p.maps==8,"initial closure");
    logrow("initial",u,group(u),cover,p.n,perf(p.p),six(p.b),p.b.fingerprint());need(cover==6,"original planner requires complete own initial coverage");p.n=0;p.p=Perf{};return p;
}
void finish_record(Path&p){
    if(p.t.verdict<0)verdict(p.t,2,p.t.seen?6:7);
    need(p.p.maps==8&&p.n==p.p.steps,"context activity closure");
}
std::string evline(const Trace&t){return nums(std::array<int,15>{int(t.seen),int(t.eligible),int(t.feasible),t.first,t.second,t.map,t.initialstep,t.verdict,t.reason,t.follow,t.surface,t.hand,t.paid,t.expense,t.wrong});}
Trace training(Cases&maps,int u,const Event&ev){
    auto p=initial(maps,1,u,ev);const int sc=u%2==0?1:2;
    for(int k=0;k<8;++k){
        const bool active=k+1>=ev.onset;Ep m(use(maps,2,u,k),ev,sc,active,p.mem);memory_bound(m,p);checkbirth(m,p,sc,0,active);
        Pending pd;
        while(!p.t.seen&&!m.w.state().terminal){const Action a=normal(m,p,false);auto x=step(m,p,ev,sc,active,a,a,false,p.mem);
            if(x.mismatch){start_event(m,p,x,{},pd);gnle5::InquiryPlan zero;decide(m,p,0,pd,zero);need(!zero.length,"natural training intervention");break;}}
        rest(m,p,ev,sc,active,false,p.mem,pd);
    }
    finish_record(p);need(!p.t.paid&&!p.t.expense,"training not natural");
    logrow("training",u,group(u),sc,ev.s,ev.onset,evline(p.t),features(p.t.x),p.t.local,perf(p.p),p.b.fingerprint());
    return p.t;
}
int bin(const Opportunity&x){return int(Experience::bin(x));}
bool admission(const std::array<Trace,48>&rows){
    int n[4][3]{},f=0,s=0,nf=0,ns=0,missing=0,mix=0;
    std::array<int,4> counted{};std::map<std::string,int> exact;
    for(int u=0;u<48;++u){const auto&t=rows[u];if(!t.eligible){++missing;continue;}
        ++n[group(u)][t.verdict];if(t.verdict==2)continue;
        ++counted.at(size_t(bin(t.x)));++exact[features(t.x)];
        if(t.verdict==0){++f;nf+=!t.x.same_next;}else{++s;ns+=!t.x.same_next;}}
    for(int g=0;g<4;++g){if(n[g][0]&&n[g][1])++mix;logrow("train_law",g,n[g][0],n[g][1],n[g][2]);}
    int repeat=0,fullrepeat=0;for(int c:counted)repeat+=c>=2;
    for(const auto&v:exact){fullrepeat+=v.second>=2;}
    // Effective feature combinations (= predeclared B4 representation) AND full raw feature tuples reported.
    // Admission uses the full tuple only. Effective B4 bin counts are descriptive.
    const bool pass=f+s>=36&&f>=8&&s>=8&&mix>=3&&nf>=4&&ns>=4&&fullrepeat>=3;
    logrow("stageA",pass,48,f+s,f,s,48-f-s-missing,missing,mix,nf,ns,repeat,fullrepeat,nums(counted));return pass;
}
void fit(const std::array<Trace,48>&rows,Models&real,Models&shuf){for(int g=0;g<4;++g){
    std::vector<int> ids;for(int i=12*g;i<12*g+12;++i)if(rows[i].eligible&&rows[i].verdict<2)ids.push_back(i);
    size_t k=0;int changed=0;std::array<int,3> a{},b{};
    for(int i=12*g;i<12*g+12;++i){const auto&t=rows[i];if(!t.eligible)continue;int j=i;
        if(t.verdict<2){j=ids.at((k+1)%ids.size());++k;}int y=t.verdict,sy=rows[j].verdict;
        need(group(j)==g&&((y==2)==(sy==2)),"own-owner permutation");real[g].observe(t.x,Outcome(y));shuf[g].observe(t.x,Outcome(sy));++a[y];++b[sy];changed+=y!=sy;
        logrow("fit",g,i,bin(t.x),y,j,sy,real[g].fingerprint(),shuf[g].fingerprint());}
    need(a==b&&k==ids.size(),"shuffle marginals");logrow("frozen",g,nums(a),changed,real[g].fingerprint(),shuf[g].fingerprint());
}}
struct Held{Trace t{};Perf p{};int finalwrong=0;U bf=0;};using Results=std::array<std::array<std::array<Held,6>,3>,24>;
void finish(Cases&maps,int u,int sc,int arm,const Event&ev,Path&p,int next,Results&res){
    for(int i=next;i<8;++i)plain(maps,4,u,i,p,ev,sc,arm,i+1>=ev.onset,false);
    finish_record(p);const auto law=gnle3::law(group(u));int wrong=0;
    for(int h=0;h<2;++h)for(int z=0;z<3;++z){auto c=p.b.cell(z,h);if(c.revision_count&&c.current_value!=(sc==1&&!h&&z==ev.s?6:law[h][z]))++wrong;}
    auto&r=res[u-48][sc][arm];r={p.t,p.p,wrong,p.b.fingerprint()};
    logrow("held",u,group(u),sc,arm,ev.s,ev.onset,evline(p.t),features(p.t.x),p.t.local,nums(p.t.prob),perf(p.p),wrong,r.bf);
}
void adapt(Cases&maps,int u,const Event&ev,Path p,int sc,Predictors models,Results&res){
    const int start=ev.onset-1;
    for(int k=start;k<8;++k){
        Ep m(use(maps,4,u,k),ev,sc,true,p.mem);memory_bound(m,p);checkbirth(m,p,sc,-1,true);
        while(!m.w.state().terminal){const Action a=normal(m,p,false);const auto x=step(m,p,ev,sc,true,a,a,false,p.mem);
            if(!x.mismatch)continue;
            need(sc!=0,"stable mismatch");Pending pd;start_event(m,p,x,models,pd);
            const bool bit=p.mem.transient_used;need(bit==(sc==2),"fork must occur after transient consumption");
            for(int arm=0;arm<6;++arm){
                // RevisionWorld's evaluator-only EventMemory& refers to the prefix p.mem.
                // After first real anomaly the bit is fixed: D cannot change it, T already consumed it.
                // It is const-by-invariant for all children of this *one* in-flight episode.
                // All future episodes construct their reference against the branch's own q.mem.
                Path q=p;Ep child=m;child.uid=10000000+(++branches);
                need(child.w.owner()==m.w.owner()&&child.steps==m.steps&&q.b.fingerprint()==p.b.fingerprint()&&q.mem.transient_used==bit,"fork lineage");
                logrow("fork",child.uid,m.uid,m.native,m.steps,m.cost,u,sc,arm,p.n,p.b.fingerprint(),bit);
                gnle5::InquiryPlan plan{};decide(child,q,arm,pd,plan);rest(child,q,ev,sc,true,false,p.mem,pd,plan);
                need(p.mem.transient_used==bit&&q.mem.transient_used==bit&&m.w.invariant(),"shared post-anomaly event bit changed");
                finish(maps,u,sc,arm,ev,q,k+1,res);
                need(p.mem.transient_used==bit,"postbranch contamination");}
            return;
        }
        close(m,p);
    }
    // Stable or never-exposed: every strategy would take exactly these same actions by definition.
    need(!p.t.seen,"unexpected branch fall-through");
    for(int arm=0;arm<6;++arm){Path q=p;finish(maps,u,sc,arm,ev,q,8,res);}
    logrow("shared_complete",u,sc,6,perf(p.p),p.b.fingerprint());
}
void heldunit(Cases&maps,int u,const Event&ev,const Models&real,const Models&shuf,Results&res){
    Path p=initial(maps,3,u,ev);const int g=group(u);
    const auto d=real[g].fingerprint(),s=shuf[g].fingerprint();
    for(int i=0;i<ev.onset-1;++i)plain(maps,4,u,i,p,ev,0,-1,false,false);
    logrow("common",u,ev.onset-1,p.n,perf(p.p),p.b.fingerprint(),p.mem.transient_used,d,s);
    for(int sc=0;sc<3;++sc)adapt(maps,u,ev,p,sc,{&real[g],&shuf[g]},res);
    const auto&D=res[u-48][1][0].t;const auto&T=res[u-48][2][0].t;
    need(D.seen==T.seen&&D.eligible==T.eligible&&D.first==T.first&&D.verdict==T.verdict,"natural D/T paired label");
    if(D.eligible)need(features(D.x)==features(T.x)&&D.prob==T.prob&&D.local==T.local,"natural D/T same lawful first view");
    for(int sc=0;sc<3;++sc)for(int arm=1;arm<6;++arm){const auto&a=res[u-48][sc][0].t;const auto&b=res[u-48][sc][arm].t;
        need(a.first==b.first&&a.eligible==b.eligible&&a.feasible==b.feasible&&a.prob==b.prob&&features(a.x)==features(b.x),"policy received different predecision evidence");}
    need(d==real[g].fingerprint()&&s==shuf[g].fingerprint(),"held training");
    logrow("heldfreeze",u,g,d,s,real[g].fingerprint(),shuf[g].fingerprint());
}
struct Sum{Perf all{},sc[3]{};int wait=0,unres=0,unexposed=0,inquiry=0,expenseD=0,steps_inquiry=0,wrong[3]{},finalwrong[3]{};};
int wait32(const Trace&t){return t.first>=0&&t.second>t.first?std::min(WINDOW,t.second-t.first):WINDOW;}
bool robust(const Sum&c,const Sum&r){return c.wrong[0]<=r.wrong[0]&&c.wrong[2]<=r.wrong[2]&&c.finalwrong[0]<=r.finalwrong[0]&&c.finalwrong[2]<=r.finalwrong[2];}
bool success(const Sum&c,const Sum&r){for(int s=0;s<3;++s)if(c.sc[s].wins<r.sc[s].wins)return false;return c.all.wins>=r.all.wins;}
bool dominates(const Sum&x,const Sum&b){return x.wait<=b.wait&&x.unres<=b.unres&&x.inquiry<=b.inquiry&&x.all.cost<=b.all.cost&&success(x,b);}
void score(const Results&r,const Models&real,const Models&shuf){
    std::array<Sum,6> sum{};std::array<std::array<double,2>,7> err{};int labels[3]{},inelig=0,empty=0,sempty=0;
    for(int u=48;u<72;++u){const auto&d=r[u-48][1][0].t;
        if(!d.eligible){++inelig;}else if(d.verdict==2){++labels[2];}else{
            int y=d.verdict==0?1:0;++labels[d.verdict];auto i=Experience::bin(d.x);const int g=group(u);
            auto missing=[&](const Experience&m){return m.count(i,Outcome::Fast)+m.count(i,Outcome::Slow)==0;};empty+=missing(real[g]);sempty+=missing(shuf[g]);
            for(int j=0;j<7;++j){double v=d.prob[j]-y;err[j][d.verdict]+=v*v;}
        }
        for(int s=0;s<3;++s)for(int a=0;a<6;++a){const auto&f=r[u-48][s][a];auto&z=sum[a];const auto&t=f.t;
            need(f.p.maps==8,"held denominator");add(z.all,f.p);add(z.sc[s],f.p);z.inquiry+=t.expense;z.steps_inquiry+=t.paid;
            z.wrong[s]+=t.wrong;z.finalwrong[s]+=f.finalwrong;if(s==1){z.expenseD+=t.expense;z.wait+=wait32(t);
                z.unres+=t.first<0||t.second<=t.first||t.second-t.first>WINDOW;z.unexposed+=!t.seen;
                logrow("wait",u,a,t.first,t.second,t.second>t.first&&t.first>=0?t.second-t.first:-1,wait32(t),t.expense,t.eligible,t.feasible);}}
    }
    std::array<double,7>brier{};bool support=labels[0]+labels[1]>=18&&labels[0]>=4&&labels[1]>=4;
    for(int j=0;j<7;++j){brier[j]=(labels[0]&&labels[1])?.5*(err[j][0]/labels[0]+err[j][1]/labels[1]):-1;
        logrow("brier",j,err[j][0],labels[0],err[j][1],labels[1],brier[j]);}
    bool B=support&&brier[0]>0&&brier[6]>0&&brier[5]<=.8*brier[0]&&brier[5]<=.85*brier[6];
    logrow("B",B,support,labels[0],labels[1],labels[2],inelig,empty,sempty,nums(brier));
    for(int a=0;a<6;++a){const auto&z=sum[a];
        logrow("arm",a,perf(z.all),perf(z.sc[0]),perf(z.sc[1]),perf(z.sc[2]),z.wait,z.unres,z.unexposed,z.inquiry,z.expenseD,z.steps_inquiry,nums(z.wrong),nums(z.finalwrong));}
    const auto&base=sum[0];const auto&always=sum[1];const auto&x=sum[4];
    bool ci=always.inquiry>0&&100LL*x.inquiry<=80LL*always.inquiry;
    bool cu=x.unres<=always.unres,cw=always.wait>0&&100LL*x.wait<=110LL*always.wait;
    bool cb=base.wait>0&&100LL*x.wait<=70LL*base.wait,cc=base.all.cost>0&&100LL*x.all.cost<=102LL*base.all.cost;
    bool cs=true;for(const auto&z:sum)cs=cs&&success(x,z);
    bool cf=robust(x,base)&&robust(x,always);
    bool d2=dominates(sum[2],x),d3=dominates(sum[3],x);
    bool C=ci&&cu&&cw&&cb&&cc&&cs&&cf;
    logrow("C",C,ci,cu,cw,cb,cs,cf,cc,d2,d3);
    logrow("result",B,C,B&&C&&!d2&&!d3,episodes,branches,applies,matched,updates,peak_model,peak_own,bytes);
}
int campaign(int ac,char**av){
    need(ac==8,"usage: gnle06 NEW1152 EVENTS72 OLD01 OLD02 OLD03 OLD04 OLD05");
    auto [maps,ev]=inputs(av);logrow("input",1152,408,48,24,4,MAX_ACTIONS,HORIZON,WINDOW);
    std::array<Trace,48> rows{};for(int u=0;u<48;++u){const auto&e=ev[u];logrow("law",u,group(u),law_json(gnle3::law(group(u))),e.s,e.onset);rows[u]=training(maps,u,e);}
    need(episodes==48*16&&applies==matched&&layouts.size()==768,"admission activity closure");check_time();
    if(!admission(rows)){logrow("INSUFFICIENT_INQUIRY_POLICY_LEARNING_HEADROOM",episodes,branches,applies,matched,updates,peak_model,peak_own,bytes,0,0);
        std::cout.flush();need(bool(std::cout),"raw close");return 0;}
    Models real{},shuf{};fit(rows,real,shuf);Results result{};
    for(int u=48;u<72;++u){const auto&e=ev[u];logrow("law",u,group(u),law_json(gnle3::law(group(u))),e.s,e.onset);heldunit(maps,u,e,real,shuf,result);}
    need(applies==matched&&layouts.size()==1152,"held activity closure");check_time();score(result,real,shuf);
    std::cout.flush();need(bool(std::cout),"raw close");return 0;
}
} // namespace
int main(int argc,char**argv){
    try{return campaign(argc,argv);}catch(const std::exception&e){
        std::cerr<<"GNLE06 STOP: "<<e.what()<<" bytes="<<bytes<<" worlds="<<episodes<<" actions="<<applies<<" matched="<<matched<<'\n';
        try{logrow("stop",std::quoted(std::string(e.what())),episodes,branches,applies,matched);std::cout.flush();}catch(...){}return 2;}
}
