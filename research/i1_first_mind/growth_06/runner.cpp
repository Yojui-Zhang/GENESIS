// GNLE04 v8.0 experiment assessor. Frozen inherited native geometry, movement,
// projection and Navigator. Assessor never hands a world, evaluator state,
// treatment, ledger flags, or A record to an independently acting B owner.
#include "belief.hpp"
#include "revision_world.hpp"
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
constexpr int HORIZON=128, MAX_EP=752, MAX_ACTIONS=96256;
constexpr size_t RAW_LIMIT=124u*1024*1024;
struct Failure:std::runtime_error{using std::runtime_error::runtime_error;};
void need(bool b,const char* why){if(!b)throw Failure(why);}
size_t bytes=0,peak_own=0,peak_model=0;
int episodes=0,applies=0,matched=0,frozen_steps=0,updates=0;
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

// Exactly 24+64+80 frozen former seeds. Only new legal maps are opened.
void old_file(const char* path,int gen,std::set<U>& all) {
    std::ifstream f(path);need(f.good(),"old seed manifest");std::string line;int n=0;
    while(std::getline(f,line)){
        auto v=fields(line,gen==1?2:4);
        bool shape=gen==1?v[0]<3:gen==2?(v[0]<4&&v[1]>=1&&v[1]<=2&&v[2]<2):
            (v[0]>=1&&v[0]<=3&&v[1]<4&&v[2]<3);
        need(shape&&all.insert(v.back()).second,"old seed metadata or duplicate");++n;
    }need(f.eof()&&n==(gen==1?24:gen==2?64:80),"old seed count");
}
struct Case {int id=0,stage=0,life=0,ord=0,geo=0;Task task=Task::Carry;U seed=0;TerrainLayout l;std::string layout;};
struct Assignment {int target=-1,onset=-1,tiebyte=-1,onbyte=-1;};
using Assign=std::array<Assignment,4>;
Assign events(const char*path){
    std::ifstream f(path);need(f.good(),"event manifest");Assign a;int n=0;std::string line;
    while(std::getline(f,line)){
        auto v=fields(line,5);
        need(n<4&&v[0]==U(n)&&v[1]<3&&v[2]>=2&&v[2]<=4&&v[3]<=255&&v[4]<=255,"event rows");
        auto law=gnle3::law(n);int m=*std::min_element(law[0].begin(),law[0].end());
        std::vector<int> minimizers;for(int s=0;s<3;++s)if(law[0][s]==m)minimizers.push_back(s);
        need(!minimizers.empty()&&minimizers.size()<=2&&m<6,"ambiguous declared minimum law");
        int sel=minimizers.size()==1?minimizers[0]:minimizers[v[3]&1u];
        need(sel==int(v[1])&&int(v[2])==2+int(v[4]%3),"event choices do not match custody bytes");
        a[n]={sel,int(v[2]),int(v[3]),int(v[4])};
        std::ostringstream j;j<<"[\"law\","<<n<<','<<law_json(law)<<','<<sel<<','<<v[2]<<','<<v[3]<<','<<v[4]<<']';out(j.str());++n;
    }need(f.eof()&&n==4,"event manifest count");return a;
}
std::vector<Case> load_cases(const char*newpath,const char*old1,const char*old2,const char*old3){
    std::set<U> seeds;old_file(old1,1,seeds);old_file(old2,2,seeds);old_file(old3,3,seeds);
    need(seeds.size()==168,"old seed union");std::set<std::string> maps;
    std::ifstream f(newpath);need(f.good(),"new seed manifest");std::vector<Case> cases;std::string line;
    while(std::getline(f,line)){
        auto v=fields(line,4);Case k;k.id=int(cases.size());
        need(k.id<80&&v[0]>=1&&v[0]<=3&&v[1]<4&&v[2]<3&&seeds.insert(v[3]).second,"new seed overlap/metadata");
        k.stage=k.id<32?1:k.id<64?2:3;int per=k.stage==3?4:8;
        int i=k.id-(k.stage-1)*32;k.life=i/per;k.ord=i%per+1;
        k.task=k.stage==1?Task::Carry:
            k.ord<=(k.stage==2?2:1)?Task::Reach:k.ord<=(k.stage==2?4:2)?Task::Pick:Task::Carry;
        need(int(v[0])==k.stage&&int(v[1])==k.life&&int(v[2])==int(k.task),"stage/life/task stratification or order");
        k.seed=v[3];k.l=gnle3::generate(k.task,k.seed);k.geo=gnle::oracle(k.l.base);k.layout=layout_json(k.l);
        need(gnle3::legal(k.l)&&k.geo>=1&&k.geo<=128&&maps.insert(k.layout).second,"illegal or repeated generated new map");
        std::ostringstream j;j<<"[\"layout\","<<k.id<<','<<k.stage<<','<<k.life<<','<<k.ord<<','<<k.seed<<','<<k.geo<<','<<k.layout<<']';out(j.str());cases.push_back(std::move(k));
    }need(f.eof()&&cases.size()==80&&seeds.size()==248,"new input count");return cases;
}
using FP=std::array<U,4>;using Val=std::array<double,4>;
struct Party {
    int first=0;std::vector<Belief> m;
    static Party all(){Party v;v.m.reserve(4);for(int i=0;i<4;++i)v.m.emplace_back(i);return v;}
    Party clone_one(int arm)const{need(first==0&&m.size()==4&&arm>=0&&arm<4,"illegal clone source");Party p;p.first=arm;p.m.push_back(m[arm]);return p;}
    FP fp()const{FP v{};for(size_t i=0;i<m.size();++i)v[first+i]=m[i].fingerprint();return v;}
};
std::string cval(const CellBelief&c){
    std::ostringstream j;j<<std::setprecision(17)<<'['<<c.current_value<<','<<c.candidate_value<<','<<c.candidate_support<<','<<c.confirmed_observations<<','<<c.revision_count<<']';return j.str();}
std::string affected(const Party&p,int s,int h){
    std::ostringstream j;j<<'[';for(size_t i=0;i<p.m.size();++i){if(i)j<<',';j<<cval(p.m[i].cell(s,h));}j<<']';return j.str();}
void snap(const char*when,int life,int scenario,int track,const Party&p){
    std::ostringstream j;j<<"[\"snap\",\""<<when<<"\","<<life<<','<<scenario<<','<<track<<','<<p.first<<','<<nums(p.fp())<<",[";
    for(int h=0;h<2;++h)for(int s=0;s<3;++s){if(3*h+s)j<<',';j<<affected(p,s,h);}j<<"]]";out(j.str());
}
std::array<bool,6> seen(const Party&p){
    std::array<bool,6> t{};for(int j=0;j<6;++j)t[j]=p.m.at(0).known(j%3,j/3);return t;}
struct Trial {Party p;EventMemory event;int actions=0,anomalies=0;};
struct Norm {U pre=0,post=0,pre0=0,post0=0;FP fp{},after{};Val pred{};int mask=0,a=-1,h=0,s=-1,cost=0,orig=0;bool moved=false,win=false,term=false,anomaly=false,eligible=false;};
struct Res {int id=0,route=0,cost=0,step=0,entries=0,bad=0;bool win=false,stop=false,timeout=false;std::vector<Norm> walk;};
struct Total {int attempts=0,wins=0,cost=0,steps=0,bad=0,entries=0,stops=0,timeouts=0;
    void add(const Res&r){++attempts;wins+=r.win;cost+=r.cost;steps+=r.step;bad+=r.bad;entries+=r.entries;stops+=r.stop;timeouts+=r.timeout;}};
struct Err {int n=0;Val err{};void add(const Val&v,int z){++n;for(int i=0;i<4;++i)err[i]+=std::abs(v[i]-double(z));}};
struct Track {
    int spent=0, abnorm=0, train_changes=0, later_old=0;
    int first_action=-1,candidate_action=-1,revision_action=-1,recovery_action=-1;
    int condition_count=0, first_cond=-1, candidate_cond=-1, revision_cond=-1,recovery_cond=-1;
    Err errors[2][6],before_second,target_after_first_t;
};
Track data[4][3];Total perf[4][3][4];
struct PairTotals{int n=0,ref=0,other=0;};PairTotals paired[4][3][4][4]; // life/scenario/arm/ref
constexpr size_t BOUND=2*sizeof(TerrainObs)+sizeof(TerrainCommit)+sizeof(TerrainReceipt)+sizeof(CostModel)+sizeof(std::array<bool,6>)+sizeof(Action)+6*sizeof(int)+2*sizeof(U)+2048;
void check_memory(const Party&p,const Navigator&nav){
    size_t joint=0;for(const auto&m:p.m){size_t b=m.private_bytes();joint+=b;peak_model=std::max(peak_model,b);need(b<=2048,"2 KiB added-model budget");}
    size_t charged=joint+sizeof(std::vector<Belief>)+nav.private_bytes()+BOUND;
    peak_own=std::max(peak_own,charged);need(charged<=65536,"64 KiB private owner budget");
}


Res episode(const Case&k,Assignment ev,int sc,int track,Trial&t) {
    // track=-1 T1/common; 0 A/common; 1..4 independent B(arm=track-1).
    const bool t1=k.stage==1, common=track<=0, writable=k.stage<=2;
    need((t1?(track==-1&&sc==0):(sc>=0&&sc<3&&track>=0&&track<=4))&&
         (common?(t.p.first==0&&t.p.m.size()==4):(t.p.first==track-1&&t.p.m.size()==1))&&episodes<MAX_EP,"episode scope");
    const Law truth=gnle3::law(k.life);const bool active=k.stage==3||(k.stage==2&&k.ord>=ev.onset);
    Res b;b.id=++episodes;b.route=10000+b.id;b.walk.reserve(128);
    RevisionWorld w(k.l,truth,ev.target,Scenario(sc),active,t.event,U(b.route));
    Navigator nav;const CostModel unit(0);check_memory(t.p,nav);const FP starting=t.p.fp();
    const auto start=w.state();need(w.owner()==U(b.route)&&w.total_cost()==0&&w.invariant()&&
       !start.terminal&&!start.success&&start.steps==0&&start.holding==0&&eq(start.pos,k.l.base.start)&&
       start.dir==k.l.base.dir&&layout_json({start.layout,k.l.surface})==k.layout&&projected(w.observe(),start,k.l),"episode initial world/observation");
    {std::ostringstream j;j<<"[\"open\","<<b.id<<','<<b.route<<','<<k.id<<','<<sc<<','<<track<<','<<active<<','
        <<t.event.transient_used<<','<<t.actions<<','<<pose(start)<<','<<nums(starting)<<']';out(j.str());}
    int raw_native_sum=0;
    while(!w.state().terminal){
        const size_t at=bytes;const size_t step_bound=common?1600:1050;
        need(at<=RAW_LIMIT&&step_bound+1024<=RAW_LIMIT-at,"stop before irreversible entry: raw reserve");
        const auto o=w.observe();const auto p=w.state();
        need(b.step<128&&applies<MAX_ACTIONS&&p.steps==b.step&&projected(o,p,k.l),"action/visibility precondition");
        std::array<bool,6> cv{};if(t1)cv=seen(t.p);
        // PLAN: no world/scenario/ledger/clock belongs to the policy. Only an
        // arm's OWN planner view (or invariant geometry) and local obs.
        Action a=common?nav.decide(o,unit,t1?&cv:nullptr):nav.decide(o,t.p.m[0].planner_view());
        Norm n;n.pre0=gnle::obs_hash(o.base);n.pre=gnle3::obs_hash(o);n.fp=t.p.fp();
        n.s=o.surface[17];n.h=int(o.base.holding!=0);n.a=int(a);const bool prospect=a==Action::Forward&&n.s>=0;
        need(n.a>=0&&n.a<=5&&(!prospect||n.s<3),"invalid action/front");
        if(prospect)for(size_t i=0;i<t.p.m.size();++i){
            int arm=t.p.first+int(i);auto&m=t.p.m[i];n.pred[arm]=m.predict(n.s,n.h);n.mask|=int(m.known(n.s,n.h))<<arm;
            need(std::isfinite(n.pred[arm])&&n.pred[arm]>=1.&&n.pred[arm]<=6.,"invalid predicted charge");}
        const TerrainCommit c{{U(b.route),p.steps,n.pre0,a},n.pre};
        {std::ostringstream j;j<<"[\"c\","<<b.id<<','<<commit(c)<<','<<n.s<<','<<o.base.holding<<',';
            cell(j,o.base.cells[17]);j<<','<<b.cost<<','<<n.mask<<','<<(prospect?nums(n.pred):"null")<<','<<nums(n.fp)<<']';out(j.str());}
        const bool prev=t.event.transient_used; // assessor only, BEFORE intervention
        ++applies;const auto r=w.apply(c);const auto&nr=r.native;const auto q=w.state();const auto observed=w.observe();auto ph=physical(p,q,a,k.l,truth);
        n.post0=gnle::obs_hash(nr.base.next);n.post=gnle3::obs_hash(nr.next);n.cost=r.cost;n.orig=ph.cost;
        n.moved=nr.base.moved;n.win=nr.base.success;n.term=nr.base.terminal;
        n.eligible=active&&ph.moved&&ph.hand==0&&ph.surface==ev.target;
        bool expect_anom=n.eligible&&(sc==1||(sc==2&&!prev));
        n.anomaly=r.anomaly;const int exp_cost=expect_anom?6:ph.cost;
        bool ok=ph.ok&&nr.base.accepted&&eq(c,nr.commit)&&eq(c.base,nr.base.commit)&&n.moved==ph.moved&&
            n.win==q.success&&n.term==q.terminal&&eq(nr.base.next,nr.next.base)&&eq(nr.next,observed)&&projected(nr.next,q,k.l)&&
            w.invariant()&&w.owner()==U(b.route)&&prospect==ph.moved&&(!ph.moved||(n.s==ph.surface&&n.h==ph.hand))&&
            nr.cost==((sc==1&&expect_anom)?6:ph.cost)&&nr.total==raw_native_sum+nr.cost&&r.cost==exp_cost&&
            r.total==b.cost+r.cost&&w.total_cost()==r.total&&r.anomaly==expect_anom&&
            t.event.transient_used==(prev||(sc==2&&expect_anom));
        {std::ostringstream j;j<<"[\"r\","<<b.id<<','<<commit(nr.commit)<<','<<native_commit(nr.base.commit)<<','<<nr.base.accepted<<','
            <<n.moved<<','<<n.win<<','<<n.term<<','<<nr.cost<<','<<nr.total<<','<<r.cost<<','<<r.total<<','<<n.anomaly<<','
            <<n.post0<<','<<n.post<<','<<gnle3::obs_hash(observed)<<','<<pose(q)<<','<<delta(p,q)<<','<<ok<<']';out(j.str());}
        need(ok,"physical, observation, receipt, event or expense contract");++matched;
        ++b.step;++t.actions;b.cost=r.total;raw_native_sum=nr.total;b.stop|=a==Action::Stop;
        b.bad+=a==Action::Forward&&!n.moved;b.bad+=((a==Action::Pick||a==Action::Drop)&&p.holding==q.holding);
        t.anomalies+=n.anomaly;
        nav.confirm(o,nr.next,n.moved); // receives no evaluator-only expense annotation.
        if(n.moved){
            ++b.entries;const int idx=3*n.h+n.s;std::string prior=affected(t.p,n.s,n.h);
            if(writable){
                for(auto&m:t.p.m){m.update(n.s,n.h,r.cost);++updates;}
            }
            n.after=t.p.fp();
            {std::ostringstream j;j<<"[\"u\","<<b.id<<','<<p.steps<<','<<n.s<<','<<n.h<<','<<r.cost<<','
                <<writable<<','<<prior<<','<<affected(t.p,n.s,n.h)<<','<<nums(n.after)<<']';out(j.str());}
            if(!t1&&track==0){
                auto&d=data[k.life][sc];d.errors[k.stage-2][idx].add(n.pred,n.cost);
                if(n.eligible){
                    ++d.condition_count;
                    // Before-second error INCLUDES the second decisive entry, not just after confirmation.
                    if(d.condition_count<=2)d.before_second.add(n.pred,n.cost);
                    if(d.first_action>=0&&sc==2&&n.cost==n.orig)d.target_after_first_t.add(n.pred,n.cost);
                    if(n.anomaly){++d.abnorm;d.train_changes+=(k.stage==2);}
                    const auto now=t.p.m[3].cell(n.s,n.h);
                    if(n.anomaly&&d.first_action<0){d.first_action=t.actions;d.first_cond=d.condition_count;}
                    if(d.first_action>=0&&now.candidate_support>0&&now.candidate_value==6&&d.candidate_action<0){
                        d.candidate_action=t.actions;d.candidate_cond=d.condition_count;}
                    if(d.first_action>=0&&now.revision_count>0&&now.current_value==6&&d.revision_action<0){
                        d.revision_action=t.actions;d.revision_cond=d.condition_count;}
                    if(d.first_action>=0&&sc==2&&!n.anomaly&&n.cost==n.orig){
                        ++d.later_old;if(d.recovery_action<0){d.recovery_action=t.actions;d.recovery_cond=d.condition_count;}}
                }
            }
        }else n.after=t.p.fp();
        if(!writable){++frozen_steps;need(n.after==n.fp&&n.after==starting,"frozen T3 learned write");}
        need(bytes-at<=step_bound,"single-step raw bound exceeded; original retained");
        b.walk.push_back(n);
    }
    const auto q=w.state();b.win=q.success;b.timeout=!b.win&&!b.stop&&b.step==128;
    need(q.steps==b.step&&w.total_cost()==b.cost&&b.step>=1&&int(b.win)+int(b.stop)+int(b.timeout)==1,"terminal outcome classification");
    if(!t1&&track==0)data[k.life][sc].spent=t.actions;
    std::ostringstream j;j<<"[\"end\","<<b.id<<','<<b.route<<','<<k.id<<','<<sc<<','<<track<<','<<b.win<<','<<b.stop<<','
       <<b.timeout<<','<<b.step<<','<<b.cost<<','<<b.entries<<','<<b.bad<<','<<t.event.transient_used<<','<<t.actions<<','<<t.anomalies<<','<<nums(t.p.fp())<<']';out(j.str());
    return b;
}


// A and B are kept apart. Only the assessor compares normalized local records;
// owner/route IDs, hidden labels and native pre-settlement costs are not evidence.
struct Prefix {bool split=false,shared_first_high=false;int aligned=0,case_split=-1,step_split=-1,hi_case=-1,hi_step=-1;};
Prefix prefixes[4][5][3]; // pairs in lexicographic S/D/T order
bool shape_same(const Norm&a,const Norm&b){
    return a.pre==b.pre&&a.post==b.post&&a.pre0==b.pre0&&a.post0==b.post0&&
        a.a==b.a&&a.h==b.h&&a.s==b.s&&a.moved==b.moved&&a.win==b.win&&a.term==b.term&&a.orig==b.orig;
}
void compare(const Case&k,int track,const std::array<Res,3>&r){
    int ij=0;for(int i=0;i<3;++i)for(int j=i+1;j<3;++j,++ij){
        auto&g=prefixes[k.life][track][ij];const auto&x=r[i].walk;const auto&y=r[j].walk;
        bool ok=true;int upto=0;
        if(track==0){
            ok=x.size()==y.size();for(size_t t=0;t<std::min(x.size(),y.size());++t)ok=ok&&shape_same(x[t],y[t]);
        }
        for(size_t t=0;!g.split&&t<std::min(x.size(),y.size());++t){
            const Norm&a=x[t];const Norm&b=y[t];++upto;++g.aligned;
            ok=ok&&shape_same(a,b)&&a.fp==b.fp&&a.pred==b.pred&&a.mask==b.mask;
            if(a.cost==b.cost){ok=ok&&(a.after==b.after);
                if(i==1&&j==2&&(a.anomaly||b.anomaly)){
                    ok=ok&&a.anomaly&&b.anomaly&&a.eligible&&b.eligible&&a.cost==6&&!g.shared_first_high;
                    if(!g.shared_first_high){g.shared_first_high=true;g.hi_case=k.id;g.hi_step=int(t);}
                }
            }else{
                if(i==1&&j==2)ok=ok&&g.shared_first_high&&a.anomaly&&!b.anomaly&&a.eligible&&b.eligible&&a.cost==6&&b.cost==b.orig;
                else ok=ok&&(i==0&&!a.anomaly&&b.anomaly&&a.eligible&&b.eligible&&a.cost==a.orig&&b.cost==6);
                g.split=true;g.case_split=k.id;g.step_split=int(t);
            }
        }
        if(!g.split)ok=ok&&x.size()==y.size();
        std::ostringstream z;z<<"[\"pair_prefix\","<<k.id<<','<<track<<','<<i<<','<<j<<','<<upto<<','<<g.aligned<<','
            <<g.split<<','<<g.case_split<<','<<g.step_split<<','<<g.shared_first_high<<','<<g.hi_case<<','<<g.hi_step<<','<<ok<<']';out(z.str());
        need(ok,"normalized common history/precommit or common geometry differs before its lawful cause");
    }
}
Err plus(const Err&a,const Err&b){Err q;q.n=a.n+b.n;for(int i=0;i<4;++i)q.err[i]=a.err[i]+b.err[i];return q;}
std::string mae(const Err&e){if(!e.n)return "null";auto z=e.err;for(double&n:z)n/=e.n;return nums(z);}
void errors(const char*label,int life,int sc,int stage,int cell,const Err&e){
    std::ostringstream j;j<<"[\"err\",\""<<label<<"\","<<life<<','<<sc<<','<<stage<<','<<cell<<','<<e.n<<','<<nums(e.err)<<','<<mae(e)<<']';out(j.str());
}
using Matrix=std::array<std::array<std::array<Trial,5>,3>,4>;
bool knowledge(const Matrix&tr,const Assign&ev){
    Err pooled[3][2],changed[3][2],recover;
    int dexposed=0,trecovered=0,stablebad=0,driftbad=0,transbad=0,otherbad=0,earlywrong=0;
    for(int life=0;life<4;++life){
        const auto&assignment=ev[life];const int target=assignment.target;auto law=gnle3::law(life);
        for(int sc=0;sc<3;++sc){const auto&d=data[life][sc];const auto&b3=tr[life][sc][0].p.m.at(3);
            int overwrites=0;for(int h=0;h<2;++h)for(int s=0;s<3;++s){
                auto e=b3.cell(s,h);if(s==target&&!h)continue;
                overwrites+=e.revision_count;otherbad+=(!b3.known(s,h)||e.current_value!=law[h][s]||e.revision_count!=0);
            }
            const auto c=b3.cell(target,0);bool dex=sc==1&&d.train_changes>=2;
            bool tex=sc==2&&d.abnorm==1&&d.later_old>=1;
            dexposed+=dex;trecovered+=tex;
            if(sc==0)stablebad+=c.revision_count!=0||c.current_value!=law[0][target]||d.abnorm!=0;
            if(dex)driftbad+=(c.revision_count!=1||c.current_value!=6||d.candidate_cond!=1||d.revision_cond!=2||
                d.first_action<0||d.candidate_action!=d.first_action||d.revision_action<=d.first_action);
            if(sc==2)transbad+=c.current_value!=law[0][target]||c.revision_count!=0||d.abnorm>1;
            if(sc==1&&!dex)earlywrong+=c.revision_count!=0;
            errors("through_second",life,sc,0,target,d.before_second);
            errors("recover_target",life,sc,0,target,d.target_after_first_t);
            if(sc==2)recover=plus(recover,d.target_after_first_t);
            for(int st=0;st<2;++st){
                Err all;for(int i=0;i<6;++i){errors("A_cell",life,sc,st+2,i,d.errors[st][i]);all=plus(all,d.errors[st][i]);}
                changed[sc][st]=plus(changed[sc][st],d.errors[st][target]);
                pooled[sc][st]=plus(pooled[sc][st],all);errors("A_life",life,sc,st+2,-1,all);
            }
            auto distance=[](int x,int y){return x<0||y<0?-1:y-x;};
            std::ostringstream j;j<<"[\"exposure\","<<life<<','<<sc<<','<<target<<','<<d.spent<<','<<d.condition_count<<','
                <<d.abnorm<<','<<d.train_changes<<','<<d.later_old<<','<<d.first_action<<','<<d.candidate_action<<','<<d.revision_action<<','<<d.recovery_action<<','
                <<d.first_cond<<','<<d.candidate_cond<<','<<d.revision_cond<<','<<d.recovery_cond<<','
                <<distance(d.first_action,d.candidate_action)<<','<<distance(d.first_action,d.revision_action)<<','<<distance(d.first_action,d.recovery_action)<<','
                <<distance(d.first_cond,d.candidate_cond)<<','<<distance(d.first_cond,d.revision_cond)<<','<<distance(d.first_cond,d.recovery_cond)<<','
                <<dex<<','<<tex<<','<<overwrites<<','<<cval(c)<<']';out(j.str());
        }
    }
    for(int sc=0;sc<3;++sc){for(int st=0;st<2;++st){
        errors("A_pooled", -1,sc,st+2,-1,pooled[sc][st]);errors("A_target",-1,sc,st+2,-1,changed[sc][st]);}
        errors("A_all",-1,sc,0,-1,plus(pooled[sc][0],pooled[sc][1]));}
    errors("recover_pooled",-1,2,0,-1,recover);
    const Err&d=pooled[1][1];bool maeok=d.n>0&&d.err[0]>0.&&d.err[3]*2.<=d.err[0];
    bool tok=recover.n>0&&recover.err[3]<=recover.err[1];bool exposure=dexposed>=3&&trecovered>=3;
    bool good=exposure&&stablebad==0&&driftbad==0&&transbad==0&&otherbad==0&&earlywrong==0&&maeok&&tok;
    std::ostringstream j;j<<"[\"knowledge\","<<dexposed<<','<<trecovered<<','<<stablebad<<','<<driftbad<<','<<transbad<<','
        <<otherbad<<','<<earlywrong<<','<<d.n<<','<<std::setprecision(17)<<d.err[0]<<','<<d.err[3]<<','<<maeok<<','<<tok<<','<<good<<']';out(j.str());return good;
}
Total plus(const Total&a,const Total&b){
    return {a.attempts+b.attempts,a.wins+b.wins,a.cost+b.cost,a.steps+b.steps,a.bad+b.bad,a.entries+b.entries,a.stops+b.stops,a.timeouts+b.timeouts};}
bool function_scores(){
    bool all=true;
    for(int sc=0;sc<3;++sc){Total pooled[4];for(int life=0;life<4;++life)for(int a=0;a<4;++a){
        const Total&t=perf[life][sc][a];need(t.attempts==12,"performance denominator");pooled[a]=plus(pooled[a],t);
        std::ostringstream j;j<<"[\"B_life\","<<life<<','<<sc<<','<<a<<','<<t.attempts<<','<<t.wins<<','<<t.cost<<','<<t.steps<<','<<t.bad<<','<<t.entries<<','<<t.stops<<','<<t.timeouts<<']';out(j.str());
    }
    for(int a=0;a<4;++a){auto&t=pooled[a];need(t.attempts==48,"pooled task denominator");
        std::ostringstream j;j<<"[\"B_pooled\","<<sc<<','<<a<<','<<t.attempts<<','<<t.wins<<','<<t.cost<<','<<t.steps<<','<<t.bad<<','<<t.entries<<','<<t.stops<<','<<t.timeouts<<']';out(j.str());}
    for(int ref=0;ref<3;++ref){int n=0,b=0,o=0,dir_all=0,dir_pair=0;
        for(int life=0;life<4;++life){auto&p=paired[life][sc][3][ref];n+=p.n;b+=p.ref;o+=p.other;
            dir_all+=perf[life][sc][3].cost<perf[life][sc][ref].cost;dir_pair+=p.n&&p.other<p.ref;
            std::ostringstream j;j<<"[\"B_pair_life\","<<life<<','<<sc<<','<<ref<<','<<p.n<<','<<p.ref<<','<<p.other<<']';out(j.str());}
        bool fair=n>=36&&pooled[3].wins>=pooled[ref].wins;
        bool cost_all=sc==1?100*pooled[3].cost<=95*pooled[ref].cost:100*pooled[3].cost<=102*pooled[ref].cost;
        bool cost_pair=n>0&&(sc==1?100*o<=95*b:100*o<=102*b);
        bool perlife=sc!=1||dir_all>=3;
        bool pass=fair&&cost_all&&cost_pair&&perlife;
        std::ostringstream j;j<<"[\"B_cmp\","<<sc<<','<<ref<<','<<pooled[ref].cost<<','<<pooled[3].cost<<','<<pooled[ref].wins<<','
           <<pooled[3].wins<<','<<n<<','<<b<<','<<o<<','<<dir_all<<','<<dir_pair<<','<<fair<<','<<cost_all<<','<<cost_pair<<','<<perlife<<','<<pass<<']';out(j.str());
        if(ref==0)all&=pass;
    }}
    return all;
}


int campaign(int argc,char**argv) {
    need(argc==6,"usage: runner NEW80 EVENTS OLD01 OLD02 OLD03");
    const auto ev=events(argv[2]);const auto cases=load_cases(argv[1],argv[3],argv[4],argv[5]);
    out("[\"admission\",\"80_new_unique_vs_168_old_legal_maps_four_independent_event_assignments\",0]");
    std::array<Trial,4> train;
    for(int l=0;l<4;++l){train[l].p=Party::all();snap("birth",l,-1,-1,train[l].p);}
    for(auto&k:cases)if(k.stage==1)(void)episode(k,ev[k.life],0,-1,train[k.life]);
    need(episodes==32,"T1 denominator");int coverage=0;bool provenance=true;
    for(int l=0;l<4;++l){
        auto coverage_vec=seen(train[l].p);for(bool x:coverage_vec)coverage+=x;
        for(int z=0;z<6;++z)for(const auto&m:train[l].p.m){
            auto v=m.cell(z%3,z/3);provenance&=m.known(z%3,z/3)==coverage_vec[z];
            if(coverage_vec[z])provenance&=v.current_value==gnle3::law(l)[z/3][z%3]&&v.confirmed_observations>0&&v.revision_count==0;
        }
        need(!train[l].event.transient_used&&train[l].anomalies==0,"unexpected T1 event");snap("T1_final",l,-1,-1,train[l].p);
    }
    {std::ostringstream j;j<<"[\"T1_gate\","<<coverage<<','<<provenance<<','<<episodes<<','<<applies<<']';out(j.str());}
    need(provenance,"T1 factual-encoding mismatch");if(coverage!=24){
        out("[\"status\",\"INSUFFICIENT_T1_COVERAGE_NO_BRANCHES\"]");return 0;
    }
    Matrix tr;
    for(int l=0;l<4;++l)for(int sc=0;sc<3;++sc)for(int t=0;t<5;++t){
        auto&d=tr[l][sc][t];d.p=t==0?train[l].p:train[l].p.clone_one(t-1);
        const auto fp=d.p.fp(),parent=train[l].p.fp();
        for(size_t z=0;z<d.p.m.size();++z){int a=d.p.first+int(z);need(fp[a]==parent[a] && (&d.p.m[z]!=&train[l].p.m[a]),"T1 copy provenance");}
        need(!d.event.transient_used&&d.actions==0&&d.anomalies==0,"dirty treatment branch");
        snap("T1_clone",l,sc,t,d.p);
    }
    for(const auto&k:cases)if(k.stage>=2){
        std::array<std::array<Res,3>,5> paths;
        for(int t=0;t<5;++t){
            for(int sc=0;sc<3;++sc){
                auto&d=tr[k.life][sc][t];paths[t][sc]=episode(k,ev[k.life],sc,t,d);
                if(t>0)perf[k.life][sc][t-1].add(paths[t][sc]);
                if(k.ord==(k.stage==2?8:4))snap(k.stage==2?"T2_final":"T3_final",k.life,sc,t,d.p);
            }
            compare(k,t,paths[t]);
        }
        for(int sc=0;sc<3;++sc)for(int arm=0;arm<4;++arm)for(int ref=0;ref<4;++ref){
            const auto&a=paths[arm+1][sc];const auto&b=paths[ref+1][sc];
            if(a.win&&b.win){auto&pt=paired[k.life][sc][arm][ref];++pt.n;pt.ref+=b.cost;pt.other+=a.cost;}
        }
    }
    need(episodes==MAX_EP&&applies<=MAX_ACTIONS&&matched==applies&&frozen_steps>0,"batch closure");
    bool kg=knowledge(tr,ev),fun=function_scores();
    {std::ostringstream z;z<<"[\"summary\","<<episodes<<','<<applies<<','<<matched<<','<<updates<<','<<frozen_steps<<','<<peak_model<<','
        <<peak_own<<','<<bytes<<','<<kg<<','<<fun<<','<<(kg&&fun)<<']';out(z.str());}
    return 0; // decision-gate failures are retained outcomes, not an excuse to relaunch
}
} // namespace
int main(int argc,char**argv){
    try{return campaign(argc,argv);}
    catch(const std::exception&e){
        std::cerr<<"GNLE04 STOP: "<<e.what()<<"; complete JSON bytes="<<bytes<<" episodes="<<episodes<<" applies="<<applies<<" matched="<<matched<<'\n';
        // Escape a possible OS/library exception before placing it into JSON.
        std::ostringstream z;z<<"[\"stop\","<<std::quoted(std::string(e.what()))<<','<<episodes<<','<<applies<<','<<matched<<']';
        try{out(z.str());}catch(...){}
        return 2;
    }
}

