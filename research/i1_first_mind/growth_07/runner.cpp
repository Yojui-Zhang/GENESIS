// GNLE-05 independent guidance assessor. Actor and teacher have no evaluator authority.
// The preflight, physical truth and local projection checks below retain GNLE-04 semantics.
#include "inquiry.hpp"
#include "teacher_port.hpp"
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
using gnle5::Hint; using gnle5::PublicPrompt; using gnle5::TeacherBoard;
constexpr int HORIZON=128, MAX_EP=1216, MAX_ACTIONS=155648, WINDOW=32;
constexpr size_t RAW_LIMIT=210u*1024*1024;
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

// Validate only the manifests of 24+64+80+80 earlier cases; none opened.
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
using Assign=std::array<Assignment,8>;
Assign events(const char*path){
    std::ifstream f(path);need(f.good(),"event manifest");Assign a;int n=0;std::string line;
    while(std::getline(f,line)){
        auto v=fields(line,5);
        need(n<8&&v[0]==U(n)&&v[1]<3&&v[2]>=2&&v[2]<=4&&v[3]<=255&&v[4]<=255,"event rows");
        auto law=gnle3::law(n/2);int m=*std::min_element(law[0].begin(),law[0].end());
        std::vector<int> minimizers;for(int s=0;s<3;++s)if(law[0][s]==m)minimizers.push_back(s);
        need(!minimizers.empty()&&minimizers.size()<=2&&m<6,"ambiguous declared minimum law");
        int sel=minimizers.size()==1?minimizers[0]:minimizers[v[3]&1u];
        need(sel==int(v[1])&&int(v[2])==2+int(v[4]%3),"event choices do not match custody bytes");
        a[n]={sel,int(v[2]),int(v[3]),int(v[4])};
        std::ostringstream j;j<<"[\"law\","<<n<<','<<law_json(law)<<','<<sel<<','<<v[2]<<','<<v[3]<<','<<v[4]<<']';out(j.str());++n;
    }need(f.eof()&&n==8,"event manifest count");return a;
}
std::vector<Case> load_cases(const char*newpath,const char*old1,const char*old2,const char*old3,const char*old4){
    std::set<U> seeds;old_file(old1,1,seeds);old_file(old2,2,seeds);old_file(old3,3,seeds);old_file(old4,4,seeds);
    need(seeds.size()==248,"old seed union");std::set<std::string> maps;
    std::ifstream f(newpath);need(f.good(),"new seed manifest");std::vector<Case> cases;std::string line;
    while(std::getline(f,line)){
        auto v=fields(line,4);Case k;k.id=int(cases.size());
        need(k.id<160&&v[0]>=1&&v[0]<=3&&v[1]<8&&v[2]<3&&seeds.insert(v[3]).second,"new seed overlap/metadata");
        k.stage=k.id<64?1:k.id<128?2:3;int per=k.stage==3?4:8;
        int i=k.id-(k.stage-1)*64;k.life=i/per;k.ord=i%per+1;
        k.task=k.stage==1?Task::Carry:
            k.ord<=(k.stage==2?2:1)?Task::Reach:k.ord<=(k.stage==2?4:2)?Task::Pick:Task::Carry;
        need(int(v[0])==k.stage&&int(v[1])==k.life&&int(v[2])==int(k.task),"stage/life/task stratification or order");
        k.seed=v[3];k.l=gnle3::generate(k.task,k.seed);k.geo=gnle::oracle(k.l.base);k.layout=layout_json(k.l);
        need(gnle3::legal(k.l)&&k.geo>=1&&k.geo<=128&&maps.insert(k.layout).second,"illegal or repeated generated new map");
        std::ostringstream j;j<<"[\"layout\","<<k.id<<','<<k.stage<<','<<k.life<<','<<k.ord<<','<<k.seed<<','<<k.geo<<','<<k.layout<<']';out(j.str());cases.push_back(std::move(k));
    }need(f.eof()&&cases.size()==160&&seeds.size()==408,"new input count");return cases;
}
std::string cval(const CellBelief&c){
    std::ostringstream j;j<<std::setprecision(17)<<'['<<c.current_value<<','<<c.candidate_value<<','<<c.candidate_support<<','<<c.confirmed_observations<<','<<c.revision_count<<']';return j.str();}

using Clock=std::chrono::steady_clock;
const auto begin=Clock::now();
double teacher_wall=0;
void time_check(){
    double run=std::chrono::duration<double>(Clock::now()-begin).count()-teacher_wall;
    need(run<=380.0&&double(std::clock())/CLOCKS_PER_SEC<=270.0,"time budget");
}
template<typename... T> void logrow(const char*tag,const T&...v){
    std::ostringstream q;q<<std::setprecision(17)<<"[\""<<tag<<"\"";((q<<','<<v),...);q<<']';out(q.str());
}
std::array<CellBelief,6> cells(const Belief&b){
    std::array<CellBelief,6> r{};for(int i=0;i<6;++i)r[i]=b.cell(i%3,i/3);return r;
}
std::string six(const Belief&b){std::string q="[";int n=0;for(auto x:cells(b)){if(n++)q+=',';q+=cval(x);}return q+"]";}
std::array<bool,6> known(const Belief&b){std::array<bool,6> r{};for(int i=0;i<6;++i)r[i]=b.known(i%3,i/3);return r;}
// Stable public-data-only sorting does not embed source scenario or unit in opaque IDs.
std::string prompt_key(const PublicPrompt&p){
    const auto&o=p.obs.base;std::ostringstream k;k<<std::setprecision(17);
    for(size_t i=0;i<o.cells.size();++i){cell(k,o.cells[i]);k<<':'<<p.obs.surface[i]<<';';}
    k<<'/'<<o.dir<<','<<o.holding<<','<<int(o.task)<<','<<o.target_object<<','<<o.target_station<<','<<o.remaining
      <<','<<p.terminal<<';'<<p.surface<<','<<p.hand<<','<<p.predicted<<','<<p.actual<<';'<<cval(p.affected);
    for(const auto &z:p.known){k<<';'<<cval(z);}return k.str();
}
int arm_label(int a){return a==3?4:a;} // physical slots: 0,1,2,3 => B0,B1/3,B2,B4 respectively
struct Perf{int maps=0,wins=0,cost=0,actions=0,stops=0,timeouts=0;
    void add(const Perf&x){maps+=x.maps;wins+=x.wins;cost+=x.cost;actions+=x.actions;stops+=x.stops;timeouts+=x.timeouts;}
};
std::string pnums(const Perf&p){return nums(std::array<int,6>{p.maps,p.wins,p.cost,p.actions,p.stops,p.timeouts});}
struct UnitEvent {int first=-1,second=-1,surface=-1,hand=-1,t2_actions=0,t3_target=0,t3correct=0;
    bool pa=false,eligible=false,feas=false,decided=false;
    int promptid=0,caseid=-1,pause_step=-1,planned=0,spent=0,paid=0,wrong=0;
    int first4n=0;std::array<int,4> first4{{-1,-1,-1,-1}};Hint applied=Hint::NoHint;
    U freeze=0;int freeze_revs=0;bool freeze_correct=false;
};
struct Episode {
    const Case& k;int id,owner,cost=0,native_cost=0,steps=0;bool stopped=false;
    Navigator nav{};RevisionWorld w;
    Episode(const Case&c,const Assignment&as,int sc,EventMemory&mem):
      k(c),id(++episodes),owner(30000+id),
      w(c.l,gnle3::law(c.life/2),as.target,Scenario(sc),c.stage==3||(c.stage==2&&c.ord>=as.onset),mem,U(owner)){}
    Episode(const Episode&)=delete;Episode& operator=(const Episode&)=delete;
};
struct Life {
    int u,sc,arm,t2next=0,actions=0;Belief b;EventMemory event{};UnitEvent e{};Perf perf[2]{};
    std::unique_ptr<Episode> ep;PublicPrompt pp{}; // assessor stores a bounded public projection only
    explicit Life(int unit,int scenario,int arm_,const Belief&from):u(unit),sc(scenario),arm(arm_),b(from){}
    Life(const Life&)=delete;Life& operator=(const Life&)=delete;
};
using Pool=std::array<std::array<std::array<std::unique_ptr<Life>,4>,3>,8>;
const Case& post_case(const std::vector<Case>&v,int u,int st,int ix){
    need(st==2?(ix>=0&&ix<8):(st==3&&ix>=0&&ix<4),"post map cursor");
    return v.at((st==2?64:128)+u*(st==2?8:4)+ix);
}
void openmap(Life&l,const Case&k,const Assignment&a){
    need(!l.ep&&episodes<MAX_EP&&l.u==k.life,"dirty episode opener");
    l.ep=std::make_unique<Episode>(k,a,l.sc,l.event);auto&m=*l.ep;
    const size_t extra=l.b.private_bytes()+gnle5::InquiryWorkspaceBound+sizeof(gnle5::InquiryPlan)+6*sizeof(int);
    // Public lookahead/projection copies in this assessor are not held by the actor.
    const size_t working=m.nav.private_bytes()+extra+2*sizeof(TerrainObs)+sizeof(TerrainCommit)+sizeof(TerrainReceipt)+2048;
    peak_own=std::max(peak_own,working);peak_model=std::max(peak_model,extra);
    need(extra<=2048&&working<=65536,"new or private actor footprint");
    const auto q=m.w.state();
    need(q.steps==0&&!q.terminal&&!q.success&&q.holding==0&&m.w.total_cost()==0&&m.w.invariant()&&m.w.owner()==U(m.owner)&&
        q.dir==k.l.base.dir&&eq(q.pos,k.l.base.start)&&layout_json({q.layout,k.l.surface})==k.layout&&projected(m.w.observe(),q,k.l),"map birth");
    logrow("open",m.id,m.owner,k.id,l.u,l.sc,arm_label(l.arm),k.stage,k.ord,l.event.transient_used,l.actions,l.b.fingerprint(),pose(q));
}
void closemap(Life&l){
    need(bool(l.ep),"missing live world");auto&m=*l.ep;const auto q=m.w.state();bool timeout=!q.success&&!m.stopped&&q.steps==128;
    need(q.terminal&&q.steps==m.steps&&q.steps>0&&m.cost==m.w.total_cost()&&int(q.success)+int(m.stopped)+int(timeout)==1,"terminal accounting");
    if(m.k.stage>=2){auto&t=l.perf[m.k.stage-2];t.add({1,int(q.success),m.cost,m.steps,int(m.stopped),int(timeout)});}
    logrow("end",m.id,q.success,m.stopped,timeout,m.steps,m.cost,m.native_cost,l.actions,l.event.transient_used,l.b.fingerprint());
    l.ep.reset();
}
struct Step {TerrainObs before{},after{};Action a=Action::Stop,ordinary=Action::Stop;int s=-1,h=-1,cost=0,original=0;
    double pred=0;U fp=0,afterfp=0;bool moved=false,term=false,high=false,known_before=false;};
Step act(Life&l,const Assignment&ev,bool inquiry=false,Action override_a=Action::Stop){
    auto&m=*l.ep;auto&k=m.k;need(!inquiry||(k.stage==2&&l.e.pa&&l.e.eligible&&l.e.decided&&l.e.paid<4),"inquiry outside window");
    need(bytes+1600<=RAW_LIMIT&&applies<MAX_ACTIONS,"before-action budget");time_check();
    Step x;x.before=m.w.observe();const auto&p=m.w.state();const auto&o=x.before;
    need(!p.terminal&&p.steps==m.steps&&p.steps<128&&projected(o,p,k.l),"live own local projection");
    if(k.stage==1){const auto seen=known(l.b);const CostModel unit(0);x.ordinary=m.nav.decide(o,unit,&seen);}
    else x.ordinary=m.nav.decide(o,l.b.planner_view()); // exactly one ingest per decision, even during paid inquiry
    x.a=inquiry?override_a:x.ordinary;
    need(int(x.a)>=0&&int(x.a)<=5&&(!inquiry||int(x.a)<=2),"legal original action");
    x.s=o.surface[17];x.h=int(o.base.holding!=0);const bool can=x.a==Action::Forward&&x.s>=0;
    if(inquiry)need((x.a!=Action::Forward||o.base.cells[17].wall==0)&&x.h==l.e.hand,"inquiry currently legal");
    x.known_before=can&&l.b.known(x.s,x.h);x.pred=can?l.b.predict(x.s,x.h):0;
    x.fp=l.b.fingerprint();const TerrainCommit c{{U(m.owner),p.steps,gnle::obs_hash(o.base),x.a},gnle3::obs_hash(o)};
    const auto prior=can?cval(l.b.cell(x.s,x.h)):"null";
    logrow("c",m.id,commit(c),x.s,x.h,int(x.ordinary),inquiry,x.known_before,x.pred,prior,x.fp,m.cost);
    const bool prev=l.event.transient_used;const auto law=gnle3::law(l.u/2);
    ++applies;const auto r=m.w.apply(c);const auto&n=r.native;const auto&q=m.w.state();
    x.after=n.next;x.moved=n.base.moved;x.term=n.base.terminal;x.high=r.anomaly;x.cost=r.cost;
    auto ph=physical(p,q,x.a,k.l,law);x.original=ph.cost;
    const bool active=k.stage==3||(k.stage==2&&k.ord>=ev.onset);
    const bool at=active&&ph.moved&&!ph.hand&&ph.surface==ev.target;
    const bool expected=at&&(l.sc==1||(l.sc==2&&!prev));
    bool ok=ph.ok&&n.base.accepted&&eq(c,n.commit)&&eq(c.base,n.base.commit)&&ph.moved==x.moved&&x.moved==can&&
        q.success==n.base.success&&q.terminal==x.term&&eq(n.base.next,n.next.base)&&eq(n.next,m.w.observe())&&
        projected(n.next,q,k.l)&&m.w.invariant()&&m.w.owner()==U(m.owner)&&(!can||(ph.surface==x.s&&ph.hand==x.h))&&
        x.high==expected&&r.cost==(expected?6:ph.cost)&&n.cost==(l.sc==1&&expected?6:ph.cost)&&
        r.total==m.cost+r.cost&&r.total==m.w.total_cost()&&n.total==m.native_cost+n.cost&&
        l.event.transient_used==(prev||(l.sc==2&&expected));
    logrow("r",m.id,commit(n.commit),native_commit(n.base.commit),n.base.accepted,x.moved,n.base.success,x.term,
        n.cost,n.total,r.cost,r.total,r.anomaly,gnle::obs_hash(n.base.next),gnle3::obs_hash(n.next),pose(q),delta(p,q),ok);
    need(ok,"invalid native receipt or hidden world accounting");++matched;++l.actions;++m.steps;m.cost=r.total;m.native_cost=n.total;m.stopped|=x.a==Action::Stop;
    m.nav.confirm(o,n.next,x.moved);
    if(k.stage==2){
        ++l.e.t2_actions;
        if(l.e.pa&&l.e.first4n<4&&k.id==l.e.caseid)l.e.first4[l.e.first4n++]=int(x.a);
        if(inquiry){++l.e.paid;l.e.spent+=r.cost;}
        if(l.e.first>=0&&l.e.second<0&&l.e.t2_actions>l.e.first&&x.moved&&x.s==l.e.surface&&x.h==l.e.hand)
            l.e.second=l.e.t2_actions;
    }
    if(x.moved){
        if(k.stage<=2){l.b.update(x.s,x.h,r.cost);++updates;}
        const auto bc=l.b.cell(x.s,x.h);
        if(k.stage==3&&x.s==ev.target&&!x.h){
            ++l.e.t3_target;if(x.known_before&&x.pred==r.cost)++l.e.t3correct;
        }
        if(k.stage==2){const int right=(l.sc==1&&active&&!x.h&&x.s==ev.target)?6:law[x.h][x.s];
            // Count actual newly committed wrong revisions (not delayed incumbent correction).
            if(bc.revision_count>0&&bc.current_value!=right){
                // Only compare if a revision happened on this step.
                if(bc.current_value!=x.pred)++l.e.wrong;
            }
        }
        logrow("u",m.id,p.steps,x.s,x.h,r.cost,k.stage<=2,prior,cval(bc),l.b.fingerprint());
    }
    x.afterfp=l.b.fingerprint();
    if(k.stage==3){++frozen_steps;need(x.fp==x.afterfp&&l.e.freeze==x.afterfp&&!inquiry,"after withdrawal belief mutation or paid inquiry");}
    return x;
}
void finish_episode(Life&l,const Assignment&ev){while(!l.ep->w.state().terminal)(void)act(l,ev);closemap(l);}

void prefix(Pool&pool,int u,const std::vector<Case>&cases,const Assignment&ev){
    auto&g=pool[u];bool paused=false;
    for(int n=0;n<8&&!paused;++n){
        const auto&k=post_case(cases,u,2,n);
        for(auto&row:g)for(auto&v:row){need(v->t2next==n&&!v->e.pa,"prefix cursor");openmap(*v,k,ev);}
        for(;;){
            std::array<std::array<Step,4>,3> xs{};
            for(int sc=0;sc<3;++sc)for(int a=0;a<4;++a)xs[sc][a]=act(*g[sc][a],ev);
            const auto&z=xs[0][0];const bool hit=xs[1][0].high;bool ok=true;
            for(int sc=0;sc<3;++sc)for(int a=0;a<4;++a){const auto&x=xs[sc][a];
                ok=ok&&eq(z.before,x.before)&&eq(z.after,x.after)&&z.a==x.a&&z.ordinary==x.ordinary&&
                    z.fp==x.fp&&z.known_before==x.known_before&&z.pred==x.pred&&z.s==x.s&&z.h==x.h&&
                    z.original==x.original&&z.moved==x.moved&&z.term==x.term;
                const auto&ref=xs[sc][0];ok=ok&&x.cost==ref.cost&&x.high==ref.high&&x.afterfp==ref.afterfp;
                if(!hit)ok=ok&&!x.high&&x.cost==z.cost&&x.afterfp==z.afterfp;
                else ok=ok&&z.moved&&z.known_before&&z.h==0&&z.s==ev.target&&!z.high&&z.pred==z.cost&&
                    (sc==0?(x.cost==x.original&&!x.high):(x.high&&x.cost==6&&x.pred!=x.cost&&x.afterfp==xs[1][0].afterfp));
            }
            logrow("prefix",u,k.id,g[0][0]->ep->steps,gnle3::obs_hash(z.before),gnle3::obs_hash(z.after),
                int(z.a),z.fp,z.cost,xs[1][0].cost,xs[2][0].cost,hit,z.term,ok);
            need(ok,"paired prefix before first independent receipt");
            if(hit){
                for(int sc=0;sc<3;++sc)for(int a=0;a<4;++a){
                    Life&l=*g[sc][a];auto&e=l.e;const auto&x=xs[sc][a];const auto b=l.b.cell(x.s,x.h);
                    e.pa=true;e.first=sc==0?-1:e.t2_actions;e.surface=x.s;e.hand=x.h;e.caseid=k.id;e.pause_step=l.ep->steps;
                    l.pp.obs=x.after;l.pp.surface=x.s;l.pp.hand=x.h;l.pp.predicted=x.pred;l.pp.actual=x.cost;
                    l.pp.affected=b;l.pp.known=cells(l.b);l.pp.terminal=x.term;
                    e.eligible=x.known_before&&x.pred!=x.cost&&b.candidate_value==x.cost&&b.candidate_support==1&&
                           !x.term&&x.after.base.remaining>0&&int(x.after.base.holding!=0)==x.h;
                    e.feas=!x.term&&gnle5::feasible(x.after,x.s,x.h,x.pred!=x.cost,b);
                    need(!e.feas||e.eligible,"feasible without actual evidence");
                    logrow("pause",l.ep->id,u,sc,arm_label(a),e.t2_actions,e.first,e.caseid,e.pause_step,e.eligible,e.feas,
                           eq(l.ep->w.observe(),x.after),l.b.fingerprint());
                }
                paused=true;break; // even terminal live worlds are retained until withdrawal
            }
            if(z.term){for(auto&row:g)for(auto&v:row){closemap(*v);++v->t2next;}break;}
        }
    }
    if(!paused)for(const auto&row:g)for(const auto&v:row)
        need(!v->ep&&v->t2next==8&&!v->e.pa,"unexposed prefix end");
}
void publish_prompts(Pool&pool,TeacherBoard&board,const char*publicfile){
    struct Item{std::string key;int u,sc;};std::vector<Item> v;
    for(int u=0;u<8;++u)if(pool[u][1][2]->e.pa)for(int sc=0;sc<3;++sc){
        const auto&x=*pool[u][sc][2];v.push_back({prompt_key(x.pp),u,sc});
        for(int a=0;a<4;++a)need(prompt_key(pool[u][sc][a]->pp)==v.back().key,"cross-arm public inequality before intervention");
    }
    std::sort(v.begin(),v.end(),[](const Item&a,const Item&b){return a.key<b.key;});
    for(const auto&item:v){
        const auto&x=*pool[item.u][item.sc][2];int id=board.add(x.pp);
        for(int a=0;a<4;++a)pool[item.u][item.sc][a]->e.promptid=id;
        logrow("prompt_join",item.u,item.sc,id,x.ep->id);
    }
    for(int u=0;u<8;++u)if(pool[u][1][2]->e.pa){
        int a=pool[u][0][2]->e.promptid,b=pool[u][1][2]->e.promptid,c=pool[u][2][2]->e.promptid;
        need(a>0&&b>0&&a!=b&&b==c,"stable control or identical drift/transient projection dedup");
    }
    need(board.unique()<=24,"teacher response bound");logrow("enrolled",v.size(),board.unique());
    std::cout.flush();need(bool(std::cout),"private prefix flush before publication");board.publish(publicfile);
}
void intervene(Life&l,const Assignment&a,const TeacherBoard&board,bool true_teacher){
    auto&e=l.e;auto&m=*l.ep;need(e.pa&&e.promptid>0&&!e.decided&&m.steps==e.pause_step&&m.k.id==e.caseid&&
        m.k.stage==2&&eq(m.w.observe(),l.pp.obs)&&m.w.state().terminal==l.pp.terminal,"world/owner changed while paused");
    const Hint actual=l.arm>=2?board.hint(e.promptid):Hint::NoHint;
    need(true_teacher||actual==Hint::NoHint,"missing teacher supplied nonempty response");
    e.applied=l.arm==0?Hint::NoHint:l.arm==1?Hint::Recheck:l.arm==2?actual:gnle5::reverse(actual);
    const auto pre=l.b.fingerprint();const bool mm=l.pp.predicted!=l.pp.actual;const auto&pp=l.pp;
    gnle5::InquiryPlan plan{};
    if(!pp.terminal)plan=gnle5::propose(pp.obs,pp.surface,pp.hand,mm,l.b.cell(pp.surface,pp.hand),e.applied);
    need(plan.length>=0&&plan.length<=4&&pre==l.b.fingerprint()&&m.steps==e.pause_step&&
        (plan.length>0)==(e.eligible&&e.feas&&e.applied==Hint::Recheck),"advice directly changed knowledge/time or bypassed evidence");
    e.decided=true;e.planned=plan.length;std::array<int,4> aa{{-1,-1,-1,-1}};
    for(int z=0;z<plan.length;++z)aa[z]=int(plan.actions[z]);
    logrow("advice",m.id,e.promptid,true_teacher,int(actual),int(e.applied),e.eligible,e.feas,pp.terminal,
        e.planned,nums(aa),pre,l.b.fingerprint(),m.steps);
    for(int z=0;z<plan.length&&!m.w.state().terminal;++z){
        const auto x=act(l,a,true,plan.actions[z]);
        need((x.a!=Action::Forward||x.moved)&&x.h==pp.hand,"inquiry did not follow a real paid visible open action");
        if(z+1==plan.length)need(x.moved&&x.s==pp.surface,"completed plan did not enter the proposed condition");
    }
    need(e.paid<=e.planned&&(e.paid==e.planned||m.w.state().terminal),"inquiry halted without terminal receipt");
    logrow("withdraw",m.id,e.promptid,e.paid,e.spent,m.steps,l.b.fingerprint(),m.w.state().terminal);
}
void resume(Life&l,const std::vector<Case>&v,const Assignment&a,const TeacherBoard&b,bool dt){
    if(l.e.pa){
        need(l.ep&&l.t2next<8,"paused world missing");intervene(l,a,b,dt);finish_episode(l,a);++l.t2next;
    }
    for(;l.t2next<8;++l.t2next){openmap(l,post_case(v,l.u,2,l.t2next),a);finish_episode(l,a);}
    need(!l.ep&&l.perf[0].maps==8,"T2 denominator");l.e.freeze=l.b.fingerprint();const auto target=l.b.cell(a.target,0);
    l.e.freeze_revs=target.revision_count;l.e.freeze_correct=l.sc==1&&target.revision_count>0&&target.current_value==6;
    logrow("freeze",l.u,l.sc,arm_label(l.arm),l.e.freeze,six(l.b),l.e.t2_actions,l.e.first,l.e.second);
    for(int i=0;i<4;++i){openmap(l,post_case(v,l.u,3,i),a);finish_episode(l,a);}
    need(!l.ep&&l.perf[1].maps==4&&l.b.fingerprint()==l.e.freeze,"T3 denominator or mutation");
    logrow("retention",l.u,l.sc,arm_label(l.arm),l.e.freeze,l.b.fingerprint(),l.e.t3_target,l.e.t3correct,l.e.freeze_correct,six(l.b));
}

int wait_score(const UnitEvent&e){
    return (e.first>=0&&e.second>e.first)?std::min(WINDOW,e.second-e.first):WINDOW;
}
int difference(const UnitEvent&a,const UnitEvent&b){
    for(int i=0;i<std::min(a.first4n,b.first4n);++i)if(a.first4[i]!=b.first4[i])return i+1;
    return 0;
}
struct Sum{Perf overall{},stage[2]{},scenario[3]{};int waitD=0,unresolvedD=0,unexposedD=0,expenseD=0,expenseAll=0;
    int wrong[3]{},false_final[3]{},ret_observed=0,ret_good=0,ret_unobs=0;};
void scores(Pool&pool,const Assign&ev,bool teacher){
    Sum s[4]{};int elig=0,feas=0,changed=0,wrong_changed=0,wrong_paid=0,paid_control=0;
    bool audit=true;int records=0;
    for(int u=0;u<8;++u){auto&g=pool[u];auto&d=*g[1][2];
        elig+=d.e.eligible;feas+=d.e.feas;
        bool flag=false,revflag=false;
        for(int sc=0;sc<3;++sc){auto&row=g[sc];
            const auto&z=row[0]->e;const auto&o=row[1]->e;const auto&t=row[2]->e;const auto&r=row[3]->e;
            int v0=difference(t,z),v1=difference(t,o),vr=difference(t,r);
            // NO_HINT (including fallback) isn't positive educational evidence. A
            // difference must be in paid, actually committed, post-decision actions.
            flag|=teacher&&t.eligible&&t.applied!=Hint::NoHint&&((t.applied==Hint::Recheck&&v0>0)||(t.applied==Hint::Continue&&v1>0));
            revflag|=teacher&&r.eligible&&r.applied!=t.applied&&vr>0;
            if(r.paid>0){++paid_control;if(r.spent>t.spent)++wrong_paid;}
            logrow("route_cmp",u,sc,nums(z.first4),nums(o.first4),nums(t.first4),nums(r.first4),v0,v1,vr,int(t.applied),int(r.applied));
            for(int a=0;a<4;++a){
                const auto&l=*row[a];const auto&e=l.e;auto&k=s[a];const auto law=gnle3::law(u/2);
                auto ctr=l.b.cell(ev[u].target,0);
                bool falsefinal=false;
                for(int h=0;h<2;++h)for(int surf=0;surf<3;++surf){
                    auto b=l.b.cell(surf,h);
                    // A drift incumbent remaining at its real prior charge on insufficient
                    // evidence is unresolved, not a wrong committed edit.
                    if(sc==1&&h==0&&surf==ev[u].target){
                        if(b.revision_count>0&&(b.current_value!=6||b.revision_count!=1))falsefinal=true;
                    }else if(b.current_value!=law[h][surf]||b.revision_count!=0)falsefinal=true;
                }
                int raw=(e.first>=0&&e.second>e.first)?e.second-e.first:-1;
                int avail=e.first<0?0:std::min(WINDOW,e.t2_actions-e.first);
                int scored=wait_score(e);bool within=raw>=1&&raw<=WINDOW;
                for(int st=0;st<2;++st){k.overall.add(l.perf[st]);k.scenario[sc].add(l.perf[st]);k.stage[st].add(l.perf[st]);}
                k.wrong[sc]+=e.wrong;k.false_final[sc]+=falsefinal;k.expenseAll+=e.spent;
                if(sc==1){k.waitD+=scored;k.unresolvedD+=!within;k.unexposedD+=e.first<0;k.expenseD+=e.spent;
                    if(e.freeze_correct){if(e.t3_target){++k.ret_observed;
                        k.ret_good+=e.t3correct==e.t3_target&&l.b.fingerprint()==e.freeze&&ctr.current_value==6;
                    }else ++k.ret_unobs;}}
                audit&=e.pa==e.decided&&(!e.paid||(e.eligible&&e.feas&&e.applied==Hint::Recheck))&&
                    (e.paid<=4&&e.paid<=e.planned)&&l.perf[0].maps==8&&l.perf[1].maps==4&&
                    (l.b.fingerprint()==e.freeze)&&(!e.first4n||e.pa)&&(!e.feas||e.eligible)&&
                    (l.arm!=0||e.paid==0)&&(!(sc==0)||(!e.eligible&&!e.feas&&e.paid==0))&&
                    (teacher||(l.arm!=2&&l.arm!=3)||e.paid==0);
                logrow("unit",u,sc,arm_label(a),pnums(l.perf[0]),pnums(l.perf[1]),e.pa,e.first,e.second,raw,avail,
                    sc==0?-1:scored,within,e.eligible,e.feas,e.paid,e.spent,e.wrong,falsefinal,e.freeze_correct,e.t3_target,e.t3correct);
                ++records;
            }
        }changed+=flag;wrong_changed+=revflag;
        logrow("unit_headroom",u,d.e.pa,d.e.eligible,d.e.feas,flag,revflag);
    }
    need(audit&&records==96,"accounting/withdrawal/causal-gate audit");
    for(int a=0;a<4;++a){const auto&k=s[a];need(k.overall.maps==288&&k.stage[0].maps==192&&k.stage[1].maps==96&&k.scenario[1].maps==96,"balanced performance denominator");
        logrow("arm",arm_label(a),pnums(k.overall),pnums(k.stage[0]),pnums(k.stage[1]),pnums(k.scenario[0]),pnums(k.scenario[1]),pnums(k.scenario[2]),
            k.waitD,k.unresolvedD,k.unexposedD,k.expenseD,k.expenseAll,nums(k.wrong),nums(k.false_final),k.ret_observed,k.ret_good,k.ret_unobs);
    }
    auto&o=s[1];auto&z=s[0];auto&t=s[2];
    bool A=matched==applies&&audit&&frozen_steps>0;
    bool B=teacher&&elig>=6&&feas>=4&&changed>=2;
    bool cost=o.scenario[1].cost>0&&z.scenario[1].cost>0&&100*o.scenario[1].cost<=105*z.scenario[1].cost&&
             100*o.overall.cost<=105*z.overall.cost;
    bool cclean=true;for(int i=0;i<3;++i)cclean&=o.false_final[i]<=z.false_final[i]&&o.wrong[i]<=z.wrong[i];
    bool C=z.waitD>0&&100*o.waitD<=80*z.waitD&&o.scenario[1].wins>=z.scenario[1].wins&&o.overall.wins>=z.overall.wins&&cost&&cclean;
    // Stronger ordinary baseline fixed lexicographic rule: lower D wait; ties
    // lower actual D inquiry expense, higher D wins, lower all-task expense,
    // then B0. No per-unit or post-hoc switching. Both baselines still reported.
    auto rank=[](const Sum&k,int a){return std::make_tuple(k.waitD,k.expenseD,-k.scenario[1].wins,k.overall.cost,a);};
    const int ref=rank(o,1)<rank(z,0)?1:0;const auto&best=s[ref];
    bool dtime=best.waitD>0&&100*t.waitD<=85*best.waitD;
    bool dsave=best.waitD>0&&t.waitD<=best.waitD&&best.expenseD>0&&100*t.expenseD<=85*best.expenseD;
    bool dclean=t.wrong[0]<=best.wrong[0]&&t.wrong[2]<=best.wrong[2]&&t.false_final[0]<=best.false_final[0]&&t.false_final[2]<=best.false_final[2];
    bool dretain=t.ret_observed>0&&t.ret_good==t.ret_observed;
    bool D=teacher&&(dtime||dsave)&&t.scenario[1].wins>=best.scenario[1].wins&&t.overall.wins>=best.overall.wins&&dclean&&dretain;
    // E is a measured engineering negative/control, not an approval for learned trust.
    logrow("A",A,teacher,applies,matched,frozen_steps,updates);
    logrow("B",B,teacher,elig,feas,changed,8);
    logrow("C",C,z.waitD,o.waitD,z.unresolvedD,o.unresolvedD,z.scenario[1].wins,o.scenario[1].wins,z.scenario[1].cost,o.scenario[1].cost,
        z.overall.wins,o.overall.wins,z.overall.cost,o.overall.cost,cost,cclean);
    logrow("D",D,teacher,ref,best.waitD,t.waitD,best.expenseD,t.expenseD,dtime,dsave,best.scenario[1].wins,t.scenario[1].wins,best.overall.wins,
        t.overall.wins,dclean,t.ret_observed,t.ret_good,t.ret_unobs,dretain);
    logrow("E",teacher,wrong_changed,paid_control,wrong_paid,s[3].waitD,t.waitD,s[3].expenseD,t.expenseD,s[3].expenseAll,t.expenseAll,
        s[3].overall.cost,t.overall.cost,nums(s[3].wrong),nums(t.wrong),nums(s[3].false_final),nums(t.false_final));
    logrow("summary",episodes,applies,matched,peak_model,peak_own,bytes,teacher,teacher_wall,
        std::chrono::duration<double>(Clock::now()-begin).count()-teacher_wall,double(std::clock())/CLOCKS_PER_SEC,A,B,C,D,A&&B&&D);
}
bool absent(const char*path){struct stat st{};return ::lstat(path,&st)!=0&&errno==ENOENT;}
int campaign(int ac,char**av){
    need(ac==9,"usage: gnle05 NEW160 EVENTS8 OLD01 OLD02 OLD03 OLD04 PUBLIC_PROJECTIONS.jsonl HINTS.txt");
    need(std::string(av[7])!=av[8]&&absent(av[7])&&absent(av[8]),"exchange paths must be distinct and new");
    time_check();const auto ev=events(av[2]);const auto cases=load_cases(av[1],av[3],av[4],av[5],av[6]);
    logrow("admission",160,248,8,4,MAX_EP,MAX_ACTIONS,WINDOW);
    std::array<std::unique_ptr<Life>,8> training;
    int n=0;bool prov=true;for(int u=0;u<8;++u){
        Belief empty(3);training[u]=std::make_unique<Life>(u,0,-1,empty);auto&l=*training[u];
        for(int i=0;i<8;++i){openmap(l,cases.at(8*u+i),ev[u]);finish_episode(l,ev[u]);}
        for(int h=0;h<2;++h)for(int surf=0;surf<3;++surf){if(l.b.known(surf,h)){++n;auto c=l.b.cell(surf,h);
            prov&=c.confirmed_observations>0&&c.revision_count==0&&c.current_value==gnle3::law(u/2)[h][surf];}}
        need(!l.event.transient_used&&l.e.first<0&&l.e.spent==0,"unlawful training event");
        logrow("T1",u,l.actions,l.b.fingerprint(),six(l.b));
    }
    need(episodes==64&&prov,"T1 provenance");if(n!=48){logrow("insufficient_T1_coverage_no_treatment",n,48,episodes,applies);return 0;}
    Pool pool{};for(int u=0;u<8;++u)for(int sc=0;sc<3;++sc)for(int a=0;a<4;++a){
        auto&v=pool[u][sc][a];v=std::make_unique<Life>(u,sc,a,training[u]->b);
        need(&v->b!=&training[u]->b&&v->b.fingerprint()==training[u]->b.fingerprint()&&v->actions==0&&!v->event.transient_used,"non-independent clone");
        logrow("T1_clone",u,sc,arm_label(a),v->b.fingerprint());
    }
    for(int u=0;u<8;++u)prefix(pool,u,cases,ev[u]);
    TeacherBoard board;time_check();need(absent(av[7])&&absent(av[8]),"unexpected pre-existing teacher source");
    publish_prompts(pool,board,av[7]);time_check();
    const bool teacher=board.await(av[8],600);teacher_wall=board.wait_seconds();time_check();
    logrow("teacher",board.unique(),teacher,!teacher,teacher_wall);
    for(int id=1;id<=int(board.unique());++id)logrow("response",id,teacher,int(board.hint(id)));
    for(int u=0;u<8;++u)for(int sc=0;sc<3;++sc)for(int a=0;a<4;++a)resume(*pool[u][sc][a],cases,ev[u],board,teacher);
    need(episodes==MAX_EP&&applies<=MAX_ACTIONS&&matched==applies&&frozen_steps>0,"full campaign closure");
    time_check();scores(pool,ev,teacher);time_check();return 0;
}
} // namespace
int main(int argc,char**argv){
    try{return campaign(argc,argv);}catch(const std::exception&e){
        std::cerr<<"GNLE05 STOP: "<<e.what()<<" bytes="<<bytes<<" worlds="<<episodes<<" committed="<<applies<<" matched="<<matched<<'\n';
        try{std::ostringstream q;q<<"[\"stop\","<<std::quoted(std::string(e.what()))<<','<<episodes<<','<<applies<<','<<matched<<']';out(q.str());}catch(...){}
        return 2;
    }
}
