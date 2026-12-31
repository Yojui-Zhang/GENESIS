// GNLE-03 frozen evaluation boundary. No seed drawing, teacher, native environment
// modification, synthetic transition, learning on held rows, or second campaign.
#include "terrain.hpp"
#include "learner.hpp"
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
constexpr int ARMS=6, INITIAL=6, PRED=7, HORIZON=128, MAX_EP=240, MAX_ACTIONS=65536;
constexpr size_t RAW_LIMIT=124u*1024*1024;
struct Failure:std::runtime_error{using std::runtime_error::runtime_error;};
void need(bool b,const char* why){if(!b)throw Failure(why);}
size_t bytes=0,peak_own=0,peak_model=0;
int episodes=0,applies=0,matched=0,training_n=0,freeze_checks=0;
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
std::string obs_json(const TerrainObs&o){
    const auto&b=o.base;std::ostringstream j;j<<"{\"meta\":["<<b.dir<<','<<b.initial_dir<<','<<b.holding<<','<<b.remaining
        <<','<<int(b.task)<<','<<b.target_object<<','<<b.target_station<<"],\"cells\":[";
    for(size_t i=0;i<b.cells.size();++i){if(i)j<<',';cell(j,b.cells[i]);}
    j<<"],\"surface\":"<<nums(o.surface)<<'}';return j.str();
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
void old(const char*path,int gen,std::set<U>&seen){
    std::ifstream f(path);need(f.good(),"legacy seed file");std::string line;int n=0;
    while(std::getline(f,line)){
        auto v=fields(line,gen==1?2:4);
        need(gen==1?v[0]<=2:(v[0]<=3&&(v[1]==1||v[1]==2)&&v[2]<=1),"legacy seed metadata");
        need(seen.insert(v.back()).second,"duplicate legacy seed");++n;
    }need(f.eof()&&n==(gen==1?24:64),"legacy seed count");
}
struct Case{int id,stage,life;Task task;U seed;TerrainLayout l;int geo;std::string layout;};
std::vector<Case> load(const char*newpath,const char*old1,const char*old2){
    std::set<U> seen;old(old1,1,seen);old(old2,2,seen);need(seen.size()==88,"legacy seed union");
    std::ifstream f(newpath);need(f.good(),"new seed file");std::string line;std::vector<Case> c;
    int bins[4][4][3]={};int last=-1;std::set<std::string> maps;
    while(std::getline(f,line)){
        auto v=fields(line,4);need(v[0]>=1&&v[0]<=3&&v[1]<4&&v[2]<3&&seen.insert(v[3]).second,"new seed fields/overlap");
        Case k{};k.id=int(c.size());k.stage=int(v[0]);k.life=int(v[1]);k.task=Task(v[2]);k.seed=v[3];
        int key=k.stage*4+k.life;need(key>=last&&k.id<80,"seed order/total");last=key;
        k.l=gnle3::generate(k.task,k.seed);k.layout=layout_json(k.l);
        k.geo=gnle::oracle(k.l.base);need(gnle3::legal(k.l)&&k.geo>=1&&k.geo<=HORIZON,"invalid or unqualified generated layout");
        need(maps.insert(k.layout).second,"repeated task/initial state/surface layout");
        ++bins[k.stage][k.life][int(k.task)];c.push_back(std::move(k));
    }
    const int expected[3][3]={{0,0,8},{2,2,4},{1,1,2}};
    need(f.eof()&&c.size()==80,"80 new seeds required");
    for(int st=1;st<=3;++st)for(int l=0;l<4;++l)for(int t=0;t<3;++t)need(bins[st][l][t]==expected[st-1][t],"seed stratification");
    return c;
}
enum class Admission{Unknown,Insufficient,Admit};
Admission stage_a(const std::vector<Case>&cases){
    int count=0,unknown=0,hit=0,tie=0,alt=0,changed_laws=0;
    std::array<int,4> by{},reversed{},tied_law{};
    for(int life=0;life<4;++life){
        const auto law=gnle3::law(life);
        for(auto&row:law)for(int v:row)need(v>=1&&v<=6,"law domain");
        for(int s=0;s<3;++s)for(int t=s+1;t<3;++t){
            int e=law[0][s]-law[0][t],h=law[1][s]-law[1][t];
            reversed[life]+=e*h<0;tied_law[life]+=e==0||h==0;
        }changed_laws+=reversed[life]>0;
        std::ostringstream q;q<<"{\"ev\":\"law_structure\",\"life\":"<<life<<",\"eval_only_law\":"<<law_json(law)
            <<",\"strict_reversed_pairs\":"<<reversed[life]<<",\"equal_pairs_in_either_hand\":"<<tied_law[life]<<'}';out(q.str());
    }
    for(const auto&k:cases){
        std::ostringstream d;d<<"{\"ev\":\"layout_source\",\"case\":"<<k.id<<",\"stage\":"<<k.stage<<",\"life\":"<<k.life
            <<",\"seed\":"<<k.seed<<",\"geometry_distance\":"<<k.geo<<",\"eval_only_layout\":"<<k.layout<<'}';out(d.str());
    }
    for(const auto&k:cases)if(k.stage==2){
        const auto r=gnle3::structural(k.l,gnle3::law(k.life));++count;
        bool cert=r.min_steps==k.geo&&r.min_steps>=1&&r.min_steps<=HORIZON&&r.min_cost>=r.min_steps&&
            r.min_cost<=r.min_cost_at_min_steps&&r.min_cost_at_min_steps<=6*r.min_steps;
        bool a=cert&&r.min_cost_at_min_steps>r.min_cost,b=cert&&100*r.min_cost_at_min_steps>=110*r.min_cost;
        hit+=b;by[k.life]+=b;alt+=a;tie+=cert&&r.min_cost_at_min_steps==r.min_cost;unknown+=!cert;
        std::ostringstream q;q<<"{\"ev\":\"structural\",\"case\":"<<k.id<<",\"life\":"<<k.life<<",\"task\":"<<int(k.task)<<",\"source_case\":"<<k.id
             <<",\"min_steps\":"<<r.min_steps<<",\"min_cost_at_min_steps\":"<<r.min_cost_at_min_steps<<",\"global_min_cost\":"<<r.min_cost
             <<",\"certified\":"<<cert<<",\"strict_alternative\":"<<a<<",\"ten_pct_headroom\":"<<b<<'}';out(q.str());
    }
    int lives=int(std::count_if(by.begin(),by.end(),[](int n){return n>0;}));
    bool ok=count==32&&unknown==0&&hit>=8&&lives>=3&&changed_laws>=3&&alt>0&&tie>0;
    need(episodes==0&&applies==0,"activity before structural gate");
    std::ostringstream q;q<<"{\"ev\":\"structure_gate\",\"held_n\":"<<count<<",\"uncertified\":"<<unknown<<",\"ten_pct_counts\":"<<nums(by)
         <<",\"ten_pct_total\":"<<hit<<",\"lifetimes_ten_pct\":"<<lives<<",\"laws_with_reversal\":"<<changed_laws
         <<",\"strict_alternatives\":"<<alt<<",\"natural_equal_controls\":"<<tie<<",\"actual_applies\":0,\"admit\":"<<ok<<'}';out(q.str());
    return unknown?Admission::Unknown:ok?Admission::Admit:Admission::Insufficient;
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
using FP=std::array<U,ARMS>;
struct Train{int id,step,s,h,cost;U route;};
struct Bank{
    std::array<CostModel,ARMS> m{{CostModel(0),CostModel(1),CostModel(2),CostModel(3),CostModel(4),CostModel(5)}};
    std::array<bool,6> seen{};std::vector<Train> train; // offline evaluator-only history index, not candidate memory
    FP fp() const{FP r{};for(int a=0;a<ARMS;++a)r[a]=m[a].fingerprint();return r;}
};
using Values=std::array<double,PRED>;
struct Vote{Values v{};std::array<int,PRED> known{};};
Vote predict(const Bank& b,int s,int h){
    need(s>=0&&s<3&&h>=0&&h<2,"prediction context");Vote z{};
    for(int a=0;a<ARMS;++a){z.v[a]=b.m[a].predict(s,h);z.known[a]=b.m[a].known(s,h);
        need(std::isfinite(z.v[a])&&z.v[a]>=1.&&z.v[a]<=6.,"out-of-range prediction");}
    z.v[INITIAL]=3.5;z.known[INITIAL]=0;return z;
}
void snapshot(const char*when,int life,const Bank&b){
    std::ostringstream j;j<<"{\"ev\":\"model_snapshot\",\"at\":\""<<when<<"\",\"life\":"<<life<<",\"fprints\":"<<nums(b.fp())
        <<",\"factual_records\":"<<b.train.size()<<",\"coverage\":"<<nums(b.seen)<<",\"cells\":[";
    for(int h=0;h<2;++h)for(int s=0;s<3;++s){
        if(h||s){j<<',';}std::array<int,ARMS> counts{};for(int i=0;i<ARMS;++i)counts[i]=b.m[i].samples(s,h);
        auto q=predict(b,s,h);j<<"{\"hand\":"<<h<<",\"surface\":"<<s<<",\"pred\":"<<nums(q.v)<<",\"known\":"<<nums(q.known)<<",\"samples\":"<<nums(counts)<<'}';
    }j<<"]}";out(j.str());
}
constexpr size_t boundary_B=2*sizeof(TerrainObs)+sizeof(TerrainCommit)+sizeof(TerrainReceipt)+sizeof(std::array<bool,6>)+
       sizeof(Action)+sizeof(int)*6+sizeof(U)*2+2048;
void mem(const CostModel&m,const Navigator&nav){
    const size_t kb=m.private_bytes(),pb=kb+nav.private_bytes()+boundary_B;
    peak_own=std::max(peak_own,pb);peak_model=std::max(peak_model,kb);need(pb<=65536&&kb<=8192,"private state budget");
}
struct Errors{int n=0;Values sum{};
    void add(const Vote&p,int cost){++n;for(int i=0;i<PRED;++i)sum[i]+=std::abs(double(cost)-p.v[i]);}
    void merge(const Errors&b){n+=b.n;for(int i=0;i<PRED;++i)sum[i]+=b.sum[i];}
};
Errors by_condition[4][4][6],by_case[80][6];
struct Result{bool done=false,win=false,stop=false,timeout=false;int steps=0,cost=0,failed=0,entries=0;
    std::vector<int> acts;}; // evaluator-only action record for exact tie inspection, never an actor prior
Result held[80][ARMS];
Result episode(const Case&k,Bank&bank,int arm){
    const int st=k.stage;need(arm>=0&&arm<ARMS&&episodes<MAX_EP&&((st==2)||arm==0),"unexpected arm");
    const U route=U(10000+ ++episodes);TerrainWorld w(k.l,gnle3::law(k.life),route);
    Navigator nav;auto&policy=bank.m[arm];const auto baseline=bank.fp();Result v;
    bool train=st==1,diagnostic=arm==0;int expense=0;const Law truth=gnle3::law(k.life);
    const auto start=w.state();
    const TerrainLayout opened{start.layout,k.l.surface};
    need(w.owner()==route&&w.total_cost()==0&&w.invariant()&&!start.terminal&&!start.success&&start.steps==0&&start.holding==0&&
         eq(start.pos,k.l.base.start)&&start.dir==k.l.base.dir&&layout_json(opened)==k.layout&&projected(w.observe(),start,k.l),"invalid initial world");
    // Each tested policy owns ONLY its own model, local navigation state and observation boundary.
    // In common T1, the three factual comparators consume the exact same successful entries.
    if(train){for(int i=0;i<ARMS;++i)mem(bank.m[i],nav);}else mem(policy,nav);
    {std::ostringstream j;j<<"{\"ev\":\"open\",\"case\":"<<k.id<<",\"stage\":"<<st<<",\"life\":"<<k.life<<",\"task\":"<<int(k.task)
      <<",\"arm\":"<<arm<<",\"owner\":"<<route<<",\"seed\":"<<k.seed<<",\"eval_only_layout\":"<<k.layout<<",\"eval_only_law\":"<<law_json(truth)
      <<",\"eval_pose\":"<<pose(w.state())<<",\"model_fps\":"<<nums(baseline)<<'}';out(j.str());}
    while(!w.state().terminal){
        const TerrainObs before=w.observe();const State p=w.state();
        need(v.steps<HORIZON&&applies<MAX_ACTIONS&&applies<MAX_EP*HORIZON&&p.steps==v.steps&&projected(before,p,k.l),"illegal prestate/private view");
        const Action a=nav.decide(before,policy,train?&bank.seen:nullptr);
        const TerrainCommit c{{route,p.steps,gnle::obs_hash(before.base),a},gnle3::obs_hash(before)};
        const int h=int(before.base.holding!=0),s=before.surface[17];const bool prospective=a==Action::Forward&&s>=0;
        need(int(a)>=0&&int(a)<=int(Action::Stop)&&(!prospective||s<3),"illegal action/context");
        Vote vote{};if(prospective)vote=predict(bank,s,h);
        // No receipt, expense, expected expense or evaluator law is given to decide().
        {std::ostringstream j;j<<"{\"ev\":\"commit\",\"owner\":"<<route<<",\"case\":"<<k.id<<",\"arm\":"<<arm<<",\"c\":"<<commit(c)
            <<",\"public_before\":"<<obs_json(before)<<",\"eval_pose\":"<<pose(p)<<",\"prior_total\":"<<expense
            <<",\"surface_ahead\":"<<s<<",\"prior_hand\":"<<h<<",\"entry_pred\":"<<(prospective?nums(vote.v):"null")
            <<",\"pred_known\":"<<(prospective?nums(vote.known):"null")<<'}';out(j.str());}
        ++applies;const TerrainReceipt r=w.apply(c);const State q=w.state();const TerrainObs observed=w.observe();
        const auto ph=physical(p,q,a,k.l,truth);
        const bool ok=r.base.accepted&&eq(c,r.commit)&&eq(c.base,r.base.commit)&&r.base.moved==ph.moved&&r.base.success==q.success&&r.base.terminal==q.terminal&&
            eq(r.base.next,r.next.base)&&eq(observed,r.next)&&projected(r.next,q,k.l)&&ph.ok&&w.invariant()&&w.owner()==route&&
            (!ph.moved||(prospective&&ph.surface==s&&ph.hand==h))&&prospective==ph.moved&&ph.cost==r.cost&&r.total==expense+r.cost&&w.total_cost()==r.total;
        {std::ostringstream j;j<<"{\"ev\":\"receipt\",\"owner\":"<<route<<",\"case\":"<<k.id<<",\"arm\":"<<arm<<",\"c\":"<<commit(r.commit)
            <<",\"base_receipt_commit\":"<<native_commit(r.base.commit)<<",\"accepted\":"<<r.base.accepted<<",\"moved\":"<<r.base.moved
            <<",\"success\":"<<r.base.success<<",\"terminal\":"<<r.base.terminal<<",\"actual_cost\":"<<r.cost<<",\"total\":"<<r.total
            <<",\"public_after\":"<<obs_json(r.next)<<",\"native_next_hash\":"<<gnle::obs_hash(r.base.next)
            <<",\"receipt_next_hash\":"<<gnle3::obs_hash(r.next)<<",\"observed_next_hash\":"<<gnle3::obs_hash(observed)<<",\"eval_pose\":"<<pose(q)<<",\"eval_cell_delta\":"<<delta(p,q)
            <<",\"eval_expected_cost\":"<<ph.cost<<",\"eval_enter_surface\":"<<ph.surface<<",\"contract_ok\":"<<ok<<'}';out(j.str());}
        need(ok,"receipt attribution/visibility/conservation/state failure");++matched;++v.steps;expense+=r.cost;
        v.acts.push_back(int(a));v.stop|=a==Action::Stop;v.failed+=((a==Action::Forward&&!r.base.moved)||
            ((a==Action::Pick||a==Action::Drop)&&p.holding==q.holding));
        nav.confirm(before,r.next,r.base.moved);
        if(r.base.moved){++v.entries;
            if(diagnostic){
                by_condition[st][k.life][h*3+s].add(vote,r.cost);by_case[k.id][h*3+s].add(vote,r.cost);
            }
            if(train){
                auto pre=bank.fp();bank.train.push_back({k.id,p.steps,s,h,r.cost,route});
                for(int i=2;i<=4;++i)bank.m[i].update(s,h,r.cost);
                bank.seen[h*3+s]=true;++training_n;
                {std::ostringstream j;j<<"{\"ev\":\"train_receipt\",\"life\":"<<k.life<<",\"index\":"<<bank.train.size()-1
                    <<",\"case\":"<<k.id<<",\"owner\":"<<route<<",\"step\":"<<p.steps<<",\"surface\":"<<s<<",\"hand\":"<<h
                    <<",\"cost\":"<<r.cost<<",\"before_fps\":"<<nums(pre)<<",\"after_fps\":"<<nums(bank.fp())<<'}';out(j.str());}
            }
        }
        if(train){for(int i=0;i<ARMS;++i)mem(bank.m[i],nav);}else mem(policy,nav);
    }
    const auto final=w.state();v.done=true;v.win=final.success;v.cost=expense;v.timeout=!v.win&&!v.stop&&v.steps==HORIZON;
    need(final.steps==v.steps&&w.total_cost()==v.cost&&v.steps>0&&int(v.win)+int(v.stop)+int(v.timeout)==1,"termination reason");
    need(train||bank.fp()==baseline,"held update");
    std::ostringstream j;j<<"{\"ev\":\"close\",\"case\":"<<k.id<<",\"life\":"<<k.life<<",\"owner\":"<<route<<",\"arm\":"<<arm
        <<",\"success\":"<<v.win<<",\"stop\":"<<v.stop<<",\"timeout\":"<<v.timeout<<",\"steps\":"<<v.steps<<",\"cost\":"<<v.cost
        <<",\"entries\":"<<v.entries<<",\"failed_ops\":"<<v.failed<<",\"final_pose\":"<<pose(final)<<",\"model_fps\":"<<nums(bank.fp())<<'}';out(j.str());
    return v;
}
int shuffle(int life,Bank&b){
    const FP before=b.fp();const auto&v=b.train;need(!v.empty(),"no training events for shuffle");
    std::array<int,7> orig{},perm{};int changed=0;
    for(size_t i=0;i<v.size();++i){
        size_t d=(i+1)%v.size();auto&r=v[i];auto&donor=v[d];
        ++orig[r.cost];++perm[donor.cost];changed+=r.cost!=donor.cost;
        b.m[5].update(r.s,r.h,donor.cost);
        std::ostringstream j;j<<"{\"ev\":\"offline_shuffle\",\"life\":"<<life<<",\"index\":"<<i<<",\"case\":"<<r.id<<",\"owner\":"<<r.route
            <<",\"step\":"<<r.step<<",\"surface\":"<<r.s<<",\"hand\":"<<r.h<<",\"factual_cost\":"<<r.cost<<",\"donor_index\":"<<d
            <<",\"donor_case\":"<<donor.id<<",\"donor_owner\":"<<donor.route<<",\"donor_step\":"<<donor.step<<",\"offline_cost\":"<<donor.cost<<'}';out(j.str());
    }
    need(orig==perm,"shuffle marginal");auto after=b.fp();for(int a=0;a<ARMS-1;++a)need(after[a]==before[a],"shuffle altered factual model");
    std::ostringstream j;j<<"{\"ev\":\"shuffle_closed\",\"life\":"<<life<<",\"n\":"<<v.size()<<",\"changed\":"<<changed
        <<",\"factual_hist_0to6\":"<<nums(orig)<<",\"offline_hist_0to6\":"<<nums(perm)<<'}';out(j.str());
    return changed;
}
Errors summarize(const Errors* cells){
    Errors e;for(int j=0;j<6;++j)e.merge(cells[j]);return e;
}
std::string mae(const Errors&e){
    if(!e.n){return "null";}Values v=e.sum;for(double&x:v)x/=e.n;return nums(v);
}
std::string reduction(const Errors&e,int a,int base){
    if(e.n==0||e.sum[base]<=0)return "null";
    std::ostringstream j;j<<std::setprecision(17)<<(1.-e.sum[a]/e.sum[base]);return j.str();
}
struct Diag{Errors all;int present=0;};
Diag diagnostic_summary(int st,const std::vector<Case>&cases){
    Diag d;Values macro{};
    for(const auto&k:cases)if(k.stage==st){
        const auto e=summarize(by_case[k.id]);std::array<int,6> counts{};
        std::ostringstream j;j<<"{\"ev\":\"case_diagnostic\",\"stage\":"<<st<<",\"life\":"<<k.life<<",\"case\":"<<k.id<<",\"geometry_path_only\":1,\"n\":"<<e.n
            <<",\"absolute_error_sum\":"<<nums(e.sum)<<",\"mae\":"<<mae(e)<<",\"cells_absolute_error_sum\":[";
        for(int i=0;i<6;++i){if(i)j<<',';const auto&v=by_case[k.id][i];counts[i]=v.n;j<<nums(v.sum);}j<<"],\"cell_n\":"<<nums(counts)<<'}';out(j.str());
    }
    for(int l=0;l<4;++l)for(int i=0;i<6;++i){const auto&e=by_condition[st][l][i];d.all.merge(e);
        if(e.n){++d.present;for(int a=0;a<PRED;++a)macro[a]+=e.sum[a]/e.n;}
        std::ostringstream j;j<<"{\"ev\":\"life_cell_diagnostic\",\"stage\":"<<st<<",\"life\":"<<l<<",\"hand\":"<<i/3<<",\"surface\":"<<i%3
            <<",\"n\":"<<e.n<<",\"absolute_error_sum\":"<<nums(e.sum)<<",\"mae\":"<<mae(e)<<'}';out(j.str());}
    if(d.present)for(auto&x:macro)x/=d.present;
    std::ostringstream j;j<<"{\"ev\":\"pooled_diagnostic\",\"stage\":"<<st<<",\"n\":"<<d.all.n<<",\"actual_life_cells\":"<<d.present
        <<",\"micro_mae\":"<<mae(d.all)<<",\"macro_mae_only_observed_cells\":"<<(d.present?nums(macro):"null")
        <<",\"macro_mae_full24\":"<<(d.present==24?nums(macro):"null")<<",\"B3_fraction_reduction_vs_initial\":"<<reduction(d.all,3,INITIAL)
        <<",\"B3_fraction_reduction_vs_B2\":"<<reduction(d.all,3,2)<<",\"B3_fraction_reduction_vs_shuffle\":"<<reduction(d.all,3,5)<<'}';out(j.str());
    return d;
}
struct Pair{int both=0;std::array<int,4> n{},a{},ref{};int total_a=0,total_ref=0;};
Pair pair_scores(const std::vector<Case>&cases,int arm,int ref){
    Pair p;
    for(const auto&k:cases)if(k.stage==2){
        const Result&a=held[k.id][arm],&b=held[k.id][ref];
        need(a.done&&b.done,"missing functional pair");
        if(!(a.win&&b.win)){continue;}++p.both;++p.n[k.life];p.a[k.life]+=a.cost;p.ref[k.life]+=b.cost;
        p.total_a+=a.cost;p.total_ref+=b.cost;
    }
    std::ostringstream j;j<<std::setprecision(17)<<"{\"ev\":\"paired_functional\",\"arm\":"<<arm<<",\"ref\":"<<ref<<",\"joint_success\":"<<p.both
        <<",\"n_per_life\":"<<nums(p.n)<<",\"cost_per_life\":"<<nums(p.a)<<",\"ref_cost_per_life\":"<<nums(p.ref)
        <<",\"joint_cost\":"<<p.total_a<<",\"joint_ref_cost\":"<<p.total_ref<<",\"cost_fraction_saved\":";
    if(p.total_ref>0)j<<double(p.total_ref-p.total_a)/p.total_ref;else j<<"null";j<<'}';out(j.str());return p;
}
void stop_summary(const char*reason,bool a,bool coverage){
    std::ostringstream j;j<<"{\"ev\":\"stop\",\"verdict\":\""<<reason<<"\",\"structure_admitted\":"<<a<<",\"training_coverage\":"<<coverage
        <<",\"episodes\":"<<episodes<<",\"actual_actions\":"<<applies<<",\"matched\":"<<matched<<",\"private_peak_B\":"<<peak_own
        <<",\"learner_peak_B\":"<<peak_model<<",\"B_scored\":0,\"C_scored\":0,\"raw_bytes_before_row\":"<<bytes<<'}';out(j.str());
}
int run(int argc,char**argv){
    need(argc==4,"usage: gnle03 NEW_SEEDS GNLE01_OLD24 GNLE02_OLD64");
    auto cases=load(argv[1],argv[2],argv[3]);
    out("{\"ev\":\"preflight\",\"new_unique_seeds\":80,\"old_excluded\":88,\"distinct_new_layouts\":80,\"stages_n\":[32,32,16],\"held_arms\":6,\"per_ep_cap\":128,\"episode_cap\":240,\"campaign_max_applies\":30720,\"absolute_cap\":65536,\"actual_applies\":0}");
    const auto admitted=stage_a(cases);
    if(admitted!=Admission::Admit){
        stop_summary(admitted==Admission::Unknown?"UNKNOWN_UNCERTIFIED_STRUCTURE":"INSUFFICIENT_STRUCTURAL_HEADROOM",false,false);
        return 0;
    }
    std::array<Bank,4> banks;std::array<FP,4> locked{};std::array<int,4> changed{};
    for(int l=0;l<4;++l){banks[l].m[1].set_known(gnle3::law(l));snapshot("initial",l,banks[l]);}
    for(const auto&k:cases)if(k.stage==1){
        std::array<FP,4> pre;for(int l=0;l<4;++l)pre[l]=banks[l].fp();
        episode(k,banks[k.life],0);
        for(int l=0;l<4;++l){auto fp=banks[l].fp();for(int a=0;a<ARMS;++a)
            if(l!=k.life||a<2||a==5)need(pre[l][a]==fp[a],"non-owner/undeclared training write");}
    }
    bool coverage=true;int training_check=0;
    for(int l=0;l<4;++l){
        const auto&b=banks[l];std::array<int,6> totals{};
        for(auto&r:b.train)++totals[3*r.h+r.s];
        for(int i=0;i<6;++i){
            const int h=i/3,s=i%3;need((totals[i]>0)==b.seen[i],"incorrect actual training coverage");coverage&=b.seen[i];
            for(int a=0;a<ARMS;++a)need(b.m[a].samples(s,h)==((a>=2&&a<=4)?totals[i]:0),"training sample attribution");
            training_check+=totals[i];
        }
        snapshot("after_factual_T1",l,b);
        std::ostringstream j;j<<"{\"ev\":\"training_coverage\",\"life\":"<<l<<",\"n_0to5\":"<<nums(totals)<<'}';out(j.str());
    }
    auto t1=diagnostic_summary(1,cases);
    need(episodes==32&&matched==applies&&t1.all.n==training_check&&training_n==training_check,"T1 ledger");
    if(!coverage){stop_summary("INSUFFICIENT_ACTUAL_T1_COVERAGE",true,false);return 0;}
    for(int l=0;l<4;++l){changed[l]=shuffle(l,banks[l]);snapshot("frozen_T2_T3",l,banks[l]);locked[l]=banks[l].fp();}
    for(const auto&k:cases)if(k.stage>=2){
        int n=k.stage==2?ARMS:1;
        for(int a=0;a<n;++a){
            Result r=episode(k,banks[k.life],a);if(k.stage==2)held[k.id][a]=std::move(r);
            for(int l=0;l<4;++l){need(banks[l].fp()==locked[l],"held-bank freeze");++freeze_checks;}
        }
    }
    for(int l=0;l<4;++l)snapshot("retention_end",l,banks[l]);
    const auto d=diagnostic_summary(2,cases);diagnostic_summary(3,cases);
    std::array<int,ARMS> wins{},costs{},steps{},timeouts{},stops{},fails{};int tied_routes=0,tied_outcomes=0;
    for(const auto&k:cases)if(k.stage==2){
        std::array<int,ARMS> w{},c{},stp{},expire{},abandon{},failed{};
        for(int a=0;a<ARMS;++a){
            const auto&r=held[k.id][a];need(r.done&&r.steps==int(r.acts.size()),"missing episode/actual path");
            w[a]=r.win;c[a]=r.cost;stp[a]=r.steps;expire[a]=r.timeout;abandon[a]=r.stop;failed[a]=r.failed;
            wins[a]+=w[a];costs[a]+=c[a];steps[a]+=stp[a];timeouts[a]+=expire[a];stops[a]+=abandon[a];fails[a]+=failed[a];
        }
        const auto&r=held[k.id][3];const auto&simple=held[k.id][4];bool same_route=r.acts==simple.acts;
        bool same_outcome=r.win==simple.win&&r.cost==simple.cost&&r.steps==simple.steps&&r.stop==simple.stop&&r.timeout==simple.timeout;
        tied_routes+=same_route;tied_outcomes+=same_outcome;
        std::ostringstream j;j<<"{\"ev\":\"case_functional\",\"case\":"<<k.id<<",\"life\":"<<k.life<<",\"task\":"<<int(k.task)<<",\"success\":"<<nums(w)
            <<",\"cost_all\":"<<nums(c)<<",\"steps_all\":"<<nums(stp)<<",\"timeout\":"<<nums(expire)<<",\"stop\":"<<nums(abandon)
            <<",\"failed_ops\":"<<nums(failed)<<",\"first_equals_B3_actions\":"<<same_route<<",\"first_equals_B3_outcome\":"<<same_outcome<<'}';out(j.str());
    }
    for(int a=0;a<ARMS;++a)need(wins[a]+timeouts[a]+stops[a]==32,"full functional all attempts ledger");
    auto p0=pair_scores(cases,3,0),p2=pair_scores(cases,3,2);pair_scores(cases,1,0);pair_scores(cases,4,3);pair_scores(cases,3,5);
    int ok0=0,ok2=0,both=0;for(int l=0;l<4;++l){bool v0=p0.n[l]>0&&p0.a[l]<p0.ref[l],v2=p2.n[l]>0&&p2.a[l]<p2.ref[l];ok0+=v0;ok2+=v2;both+=v0&&v2;}
    bool A=episodes==MAX_EP&&matched==applies&&applies<=MAX_EP*HORIZON&&applies<=MAX_ACTIONS&&freeze_checks==(32*6+16)*4;
    need(A,"incomplete engineering ledger");
    auto reduce=[&](int ref,int pct){return d.all.n>0&&d.all.sum[ref]>0&&100*d.all.sum[3]<=(100-pct)*d.all.sum[ref];};
    bool B=d.present==24&&reduce(INITIAL,40)&&reduce(2,20)&&reduce(5,30);
    bool C=wins[3]>=wins[0]&&p0.both>=24&&p2.both>=24&&p0.total_ref>0&&p2.total_ref>0&&
        100*p0.total_a<=90*p0.total_ref&&100*p2.total_a<=95*p2.total_ref&&both>=3;
    bool table_tie=true;
    for(int l=0;l<4;++l)for(int h=0;h<2;++h)for(int s=0;s<3;++s)
        table_tie&=banks[l].m[3].known(s,h)==banks[l].m[4].known(s,h)&&banks[l].m[3].predict(s,h)==banks[l].m[4].predict(s,h);
    bool simple_tie=table_tie&&tied_routes==32&&tied_outcomes==32;
    std::ostringstream j;j<<"{\"ev\":\"total\",\"structure\":1,\"engineering_receipts\":"<<A<<",\"full_T1_coverage\":"<<coverage<<",\"prediction_B\":"<<B
      <<",\"functional_C\":"<<C<<",\"episodes\":"<<episodes<<",\"actual_applies\":"<<applies<<",\"matched_receipts\":"<<matched
      <<",\"actual_T1_entries\":"<<training_n<<",\"changed_shuffle_per_life\":"<<nums(changed)<<",\"all_attempt_success\":"<<nums(wins)
      <<",\"all_attempt_cost\":"<<nums(costs)<<",\"all_attempt_steps\":"<<nums(steps)<<",\"all_attempt_timeout\":"<<nums(timeouts)
      <<",\"all_attempt_stop\":"<<nums(stops)<<",\"all_failed_ops\":"<<nums(fails)<<",\"improving_lives_vs_B0\":"<<ok0<<",\"improving_lives_vs_B2\":"<<ok2
      <<",\"improving_lives_vs_both\":"<<both<<",\"first_equals_B3_all_24_cells\":"<<table_tie<<",\"first_equals_B3_routes\":"<<tied_routes
      <<",\"first_equals_B3_outcomes\":"<<tied_outcomes<<",\"prefer_simple_if_tied\":"<<simple_tie<<",\"freeze_checks\":"<<freeze_checks
      <<",\"private_peak_B\":"<<peak_own<<",\"learner_peak_B\":"<<peak_model<<",\"raw_bytes_before_row\":"<<bytes<<'}';out(j.str());return 0;
}
} // namespace
int main(int argc,char**argv){
    try{return run(argc,argv);}catch(const std::exception&e){std::cerr<<"GNLE03_ENGINEERING_STOP: "<<e.what()
        <<" episodes="<<episodes<<" applies="<<applies<<" matched="<<matched<<" raw_stream_bytes="<<bytes<<'\n';return 2;}
}
