// GNLE-09: bounded independent active clarification, evaluator composition only.
#include "../growth_10/adapter.hpp"
#include "../growth_10/meaning.hpp"
#include "clarification.hpp"
#include "teacher.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <climits>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <fcntl.h>
#include <unistd.h>

namespace {
using namespace gnle8;
using U=std::uint64_t; using Action=gnle::Action; using Clock=std::chrono::steady_clock;
Clock::time_point begin_wall=Clock::now();
double wait_wall=0; const std::clock_t begin_cpu=std::clock();
std::size_t raw_bytes=0,peak_actor=0; unsigned paid_actions=0,worlds=0; unsigned long long physical_expense=0;
std::array<unsigned,6> physical_steps_by_stage{}, physical_expense_by_stage{};
constexpr unsigned planned_bound=8*128+48*128+24*128+32*2*6*128+12*128;
static_assert(planned_bound==60928 && planned_bound<=65536,"physical resource proof");
constexpr int horizon=128;
void require(bool ok,const char* s){if(!ok)throw std::runtime_error(s);}
double wall(){return std::chrono::duration<double>(Clock::now()-begin_wall).count();}
double cpu(){return double(std::clock()-begin_cpu)/CLOCKS_PER_SEC;}
void guard(){require(cpu()<=210&&wall()-wait_wall<=330,"native CPU/wall budget");}
template<class... T> void logrow(const T&... parts){
    std::ostringstream o; (o<<...<<parts); o<<"}\n";auto s=o.str();
    require(raw_bytes+s.size()<=92u*1024u*1024u,"raw runner JSONL cap");raw_bytes+=s.size();
    std::cout.write(s.data(),static_cast<std::streamsize>(s.size()));require(bool(std::cout),"raw output failure");
}
void flush(){std::cout.flush();require(bool(std::cout),"raw output flush");}
U number(const std::string& t){
    U v=0;auto r=std::from_chars(t.data(),t.data()+t.size(),v);
    require(!t.empty()&&r.ec==std::errc()&&r.ptr==t.data()+t.size(),"invalid unsigned decimal");
    return v;
}
std::vector<std::vector<U>> table(const char* path,unsigned fields,size_t maxrows){
    std::ifstream f(path);require(bool(f),"manifest or replies not readable");
    std::vector<std::vector<U>> rows;std::string line;
    while(std::getline(f,line)){require(rows.size()<maxrows&&line.size()<=512,"TSV cap");
        std::istringstream ss(line);std::vector<U> vals;std::string item;
        while(ss>>item){require(vals.size()<fields,"extra TSV field");vals.push_back(number(item));}
        require(vals.size()==fields,"TSV width");rows.push_back(std::move(vals));
    }require(f.eof(),"TSV read error");return rows;
}
U mix(U h,U v){for(int k=0;k<8;k++){h^=v&255;h*=1099511628211ULL;v>>=8;}return h;}
std::string pt(Point p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
Point point(gnle::Pos p){return {p.x,p.y};}
OwnScene scene(const Sight& s){
    OwnScene a;a.object={point(s.objects[0]),point(s.objects[1])};a.station=point(s.station);a.body=point(s.body);
    a.object_seen=s.object_seen;a.station_seen=s.station_seen;a.reference_station=s.reference;a.heading=s.heading;return a;
}
std::string sc_json(const OwnScene& s){
    std::ostringstream x;x<<"{\"objects\":["<<pt(s.object[0])<<","<<pt(s.object[1])<<"],\"seen\":["
        <<s.object_seen[0]<<","<<s.object_seen[1]<<","<<s.station_seen<<"],\"station\":"<<pt(s.station)
        <<",\"reference\":"<<s.reference_station<<",\"body\":"<<pt(s.body)<<",\"heading\":"<<s.heading<<"}";return x.str();
}
char digit(int x){require(x>=-1&&x<=9,"cell codec");return x<0?'-':char('0'+x);}
void cell(std::string& s,const gnle::Cell& c,int z){s.push_back(digit(c.wall));s.push_back(digit(c.station));s.push_back(digit(c.object));s.push_back(digit(z));}
std::string image(const PublicObs& p){std::string s;for(size_t i=0;i<p.cells.size();++i)cell(s,p.cells[i],p.surface[i]);return s;}
std::string tiles(const MapSpec& m){std::string s;for(size_t i=0;i<m.layout.base.cells.size();++i)cell(s,m.layout.base.cells[i],m.layout.surface.at(i));return s;}
std::string obs_numbers(const PublicObs& o){std::ostringstream b;b<<"["<<o.dir<<","<<o.initial_dir<<","<<o.holding<<","<<o.remaining<<","<<o.reference<<"]";return b.str();}

struct Row{int stage=0,owner=0,ord=0;U seed=0;int ref=0,perm=0;MapSpec spec;};
struct Codes{std::array<U,3> token{};bool a_near=false;std::array<int,2> preset{};};
std::array<Codes,4> load_codes(const char* path){
    auto t=table(path,7,4);require(t.size()==4,"four symbol owners required");std::array<Codes,4> out;int balance=0;
    for(int i=0;i<4;i++){const auto& x=t[i];require(x[0]==U(i)&&x[4]<=1&&x[5]<6&&x[6]<6,"bad symbol owner/role order");
        out[i]={{x[1],x[2],x[3]},x[4]==1,{int(x[5]),int(x[6])}};const auto& a=out[i].token;require(a[0]&&a[1]&&a[2]&&a[0]!=a[1]&&a[0]!=a[2]&&a[1]!=a[2],"symbol collision");
        require(i==0||a==out[0].token,"token forms must match across owners");balance+=out[i].a_near;
    }require(balance==2,"symbol role balance");return out;
}
std::vector<Row> load_maps(const char* path){
    auto t=table(path,6,100);require(t.size()==100,"one hundred maps required");std::vector<Row> out;std::set<U> unique;
    for(int st=1;st<=5;st++)for(int o=0;o<4;o++)for(int k=0;k<std::array<int,5>{{2,12,8,2,1}}[st-1];k++){
        const auto& x=t.at(out.size());require(x[0]==U(st)&&x[1]==U(o)&&x[2]==U(k)&&(x[4]==1||x[4]==2)&&x[5]<=1,"map order/reference/permutation");
        require(unique.insert(x[3]).second,"duplicate map seed; no redraw");Row r{st,o,k,x[3],int(x[4]),int(x[5]),{}};
        r.spec=prepare_map(r.seed,r.ref,r.perm,st==4);out.push_back(std::move(r));guard();
    }return out;
}
OwnScene origin_scene(const MapSpec& m){
    const auto start=m.layout.base.start;auto rel=[&](gnle::Pos p){return Point{p.x-start.x,p.y-start.y};};
    OwnScene x;x.object={rel(m.objects[0]),rel(m.objects[1])};x.station=rel(m.station);x.body={0,0};x.heading=m.layout.base.dir;
    x.reference_station=m.reference;x.object_seen={true,true};x.station_seen=true;return x;
}
int birth_side(const MapSpec& m){ // evaluator-only original generator's side, not delivered to actor.
    const auto& l=m.layout.base;int xmin=INT_MAX,xmax=-1,ymin=INT_MAX,ymax=-1;
    for(int y=1;y<l.n-1;++y)for(int x=1;x<l.n-1;++x)if(l.cells[y*l.n+x].wall){
        xmin=std::min(xmin,x);xmax=std::max(xmax,x);ymin=std::min(ymin,y);ymax=std::max(ymax,y);}
    bool vertical=xmin==xmax,horizontal=ymin==ymax;if(vertical==horizontal)return 0;
    int line=vertical?xmin:ymin;auto side=[&](gnle::Pos p){int z=vertical?p.x:p.y;return(z>line)-(z<line);};
    int start=side(l.start),a=side(m.objects[0]),b=side(m.objects[1]);if(!start||!a||!b||a==b)return 0;
    return start==a?1:2;
}
int birth_near(const OwnScene& s){int a=std::abs(s.object[0].x)+std::abs(s.object[0].y),b=std::abs(s.object[1].x)+std::abs(s.object[1].y);return a==b?0:a<b?1:2;}
struct Structure{int unique=0,ties=0,illegal=0,unclean_unseen=0,unclean_ties=0,id_reverse=0,dir_reverse=0,joint_reverse=0,competition=0,strongest=0,pairs=0;};
bool structural(const std::vector<Row>& rows,Structure& s){
    std::array<std::array<int,8>,4> wins{};std::array<int,4> count{},left_matches{},left_misses{};
    for(size_t i=0;i<rows.size();++i){const Row& r=rows[i];const auto& m=r.spec;
        bool legal=m.valid&&m.minimum_steps[0]>0&&m.minimum_steps[1]>0&&m.minimum_steps[0]<=128&&m.minimum_steps[1]<=128;
        if(!legal)++s.illegal;if(r.stage==4&&!m.tie)++s.unclean_ties;if(r.stage==5&&m.tie)++s.unclean_unseen;
        const auto origin=origin_scene(m);int left=referent(origin,4),birth=birth_near(origin),side=birth_side(m);
        logrow("{\"type\":\"layout\",\"map\":",i+1,",\"stage\":",r.stage,",\"owner\":",r.owner,",\"ord\":",r.ord,
          ",\"ref\":",r.ref,",\"perm\":",r.perm,",\"seed\":\"",r.seed,"\",\"n\":",m.layout.base.n,",\"start\":",pt(point(m.layout.base.start)),
          ",\"dir\":",m.layout.base.dir,",\"tiles\":\"",tiles(m),"\",\"objects\":[",pt(point(m.objects[0])),",",pt(point(m.objects[1])),
          "],\"station\":",pt(point(m.station)),",\"dist\":[",m.distance[0],",",m.distance[1],"],\"minsteps\":[",m.minimum_steps[0],
          ",",m.minimum_steps[1],"],\"valid\":",m.valid,",\"near\":",m.near_id,",\"far\":",m.far_id,",\"tie\":",m.tie,
          ",\"birth_frame_left\":",left,",\"birth_nearer\":",birth,",\"birth_partition_side\":",side);
        if(r.stage!=3)continue;if(m.tie){++s.ties;continue;}if(!legal||!m.near_id||!m.far_id||m.far_id==m.near_id)continue;
        ++s.unique;++s.pairs;++count[r.owner];const int near=m.near_id;
        if(left&&left==near)++left_matches[r.owner];else if(left)++left_misses[r.owner];
        const std::array<int,8> fixed{1,2,left,left?3-left:0,birth,birth?3-birth:0,side,side?3-side:0};
        for(size_t k=0;k<fixed.size();k++)wins[r.owner][k]+=fixed[k]==near;
    }
    for(int o=0;o<4;o++){
        if(wins[o][0]&&wins[o][1])++s.id_reverse;if(left_matches[o]&&left_misses[o])++s.dir_reverse;
        s.competition+=count[o]>0; s.joint_reverse+=bool(wins[o][0]&&wins[o][1]&&left_matches[o]&&left_misses[o]);
        int best=*std::max_element(wins[o].begin(),wins[o].end());s.strongest+=best;
        std::ostringstream vals;for(size_t j=0;j<wins[o].size();++j){if(j)vals<<",";vals<<wins[o][j];}
        logrow("{\"type\":\"structure_owner\",\"owner\":",o,",\"unique\":",count[o],",\"fixed_near_hits\":[",vals.str(),"],\"dir_matches\":",left_matches[o],",\"dir_misses\":",left_misses[o]);
    }
    bool ok=!s.illegal&&!s.unclean_ties&&!s.unclean_unseen&&s.unique>=24&&s.pairs==s.unique&&s.competition==4&&s.joint_reverse>=3;
    logrow("{\"type\":\"structure\",\"admitted\":",ok,",\"unique_held\":",s.unique,",\"natural_held_ties\":",s.ties,
        ",\"certified_distinct_pairs\":",s.pairs,",\"illegal\":",s.illegal,",\"wrong_tie_controls\":",s.unclean_ties,
        ",\"unseen_natural_ties\":",s.unclean_unseen,",\"id_reversal_owners\":",s.id_reverse,
        ",\"birth_direction_reversal_owners\":",s.dir_reverse,",\"joint_reversal_owners\":",s.joint_reverse,",\"owners_with_competition\":",s.competition,",\"best_even_per_owner_fixed_rule\":",s.strongest);
    flush();return ok;
}

struct Ep {
    const Row* row;size_t mapno;int tok,arm,truth,first=0,pick_steps=0,steps=0,cost=0;
    U id,native;std::unique_ptr<BoundWorld> world;bool halted=false;const char* status="OPEN";
    U digest=14695981039346656037ULL;int prefix_steps=0;OwnScene cue;
    Ep(const Row& r,size_t idx,int t,int a,int g):row(&r),mapno(idx+1),tok(t),arm(a),truth(g),id(++worlds),native(id),
      world(new BoundWorld(r.spec,g,gnle3::law(r.owner),U(r.owner+1),id)){
        auto ob=world->view();digest=mix(digest,public_hash(ob));
        logrow("{\"type\":\"world\",\"world\":",id,",\"owner\":",r.owner,",\"native_world\":",native,",\"native_owner\":",r.owner+1,",\"map\":",mapno,
          ",\"stage\":",r.stage,",\"token_index\":",tok,",\"arm\":",arm,",\"initial_public_hash\":\"",public_hash(ob),"\"");
    }

    // Fork only a stopped-at-cue evaluator body, before any directed action, reward or answer.
    // The actor-side transport binding stays at the original native ID; log ID is branch-specific.
    Ep(const Ep& p,int role):row(p.row),mapno(p.mapno),tok(p.tok),arm(role),truth(p.truth),
        steps(p.steps),cost(p.cost),id(++worlds),native(p.native),world(new BoundWorld(*p.world)),
        halted(p.halted),status(p.status),digest(p.digest),prefix_steps(p.prefix_steps),cue(p.cue) {
        require(!p.halted && p.pick_steps==0 && p.first==0 && p.steps==p.prefix_steps &&
                p.world->evaluator().world_id()==native && world->evaluator().world_id()==native &&
                public_hash(world->view())==public_hash(p.world->view()),"invalid pre-outcome research fork");
        logrow("{\"type\":\"fork\",\"world\":",id,",\"parent\":",p.id,",\"native_world\":",native,
               ",\"owner\":",row->owner,",\"map\":",mapno,",\"arm\":",arm,",\"prefix_steps\":",steps,
               ",\"prefix_charge\":",cost,",\"prefix_digest\":\"",digest,"\",\"public_hash\":\"",public_hash(world->view()),
               "\",\"physical_replay_steps\":0,\"before_teacher_reply\":1");
    }
};
void action(Ep& e,Explorer& actor,const PublicObs& before,Action a,int target,bool prefix){
    guard();require(!e.halted&&before.remaining>0&&e.steps<horizon&&paid_actions<65536&&paid_actions<planned_bound,"attempt after limit");
    if(prefix)require(a!=Action::Pick&&a!=Action::Drop&&target==0,"scout attempted manipulation or target");
    const auto p=commit(U(e.row->owner+1),e.native,before,a);
    require(p.world==e.native&&p.owner==U(e.row->owner+1)&&p.step==e.steps&&p.observation==public_hash(before)&&p.action==a,"public commitment mismatch");
    logrow("{\"type\":\"commit\",\"world\":",e.id,",\"native_world\":",e.native,",\"owner\":",p.owner,",\"step\":",p.step,",\"action\":",int(a),
      ",\"phase\":",prefix?0:1,",\"own_target\":",target,",\"public_hash\":\"",p.observation,
      "\",\"ob\":",obs_numbers(before),",\"local\":\"",image(before),"\"");flush();
    const auto n=e.world->translate(p);
    require(n.base.owner==p.owner&&n.base.step==p.step&&n.base.action==p.action,"changed public commitment");
    logrow("{\"type\":\"native_commit\",\"world\":",e.id,",\"native_world\":",e.native,",\"owner\":",n.base.owner,",\"step\":",n.base.step,
      ",\"action\":",int(n.base.action),",\"base_hash\":\"",n.base.observation,"\",\"terrain_hash\":\"",n.observation,"\"");flush();
    const auto effects=e.world->apply(p,n);const auto& r=effects.actor;const auto& nr=effects.native;
    ++paid_actions;++e.steps;++physical_steps_by_stage[e.row->stage];physical_expense+=r.cost;physical_expense_by_stage[e.row->stage]+=r.cost;
    bool transfer=a==Action::Pick&&before.holding==0&&before.cells[17].wall==0&&before.cells[17].object>0&&
      r.next.holding==before.cells[17].object&&r.next.cells[17].wall==0&&r.next.cells[17].object==0;
    logrow("{\"type\":\"receipt\",\"world\":",e.id,",\"native_world\":",e.native,",\"owner\":",r.commit.owner,",\"step\":",r.commit.step,
      ",\"accepted\":",r.accepted,",\"moved\":",r.moved,",\"picked\":",r.picked,",\"picked_id\":",r.picked_id,
      ",\"front_to_hand\":",transfer,",\"halted\":",r.halted,",\"charge\":",r.cost,",\"total\":",r.total,
      ",\"native_success\":",nr.base.success,",\"native_terminal\":",nr.base.terminal,",\"native_accepted\":",nr.base.accepted,
      ",\"after_public_hash\":\"",public_hash(r.next),"\",\"after\":",obs_numbers(r.next),",\"local\":\"",image(r.next),"\"");
    require(r.accepted&&nr.base.accepted&&r.commit.owner==p.owner&&r.commit.world==p.world&&r.commit.step==p.step
      &&r.commit.action==p.action&&r.commit.observation==p.observation,"unmatched accepted receipt");
    require(nr.commit.base.owner==p.owner&&nr.commit.base.step==p.step&&nr.commit.base.action==p.action
      &&nr.commit.base.observation==n.base.observation&&nr.commit.observation==n.observation,"unmatched native receipt");
    require(r.next.remaining==before.remaining-1&&r.next.holding==nr.next.base.holding&&r.cost==nr.cost&&r.total==nr.total
      &&r.cost>=1&&r.total==e.cost+r.cost&&r.moved==nr.base.moved&&e.world->evaluator().invariant(),"invalid native accounting");
    require(r.picked==transfer&&r.picked_id==(transfer?r.next.holding:0),"first transfer not attested");
    e.cost=r.total;actor.confirm(before,r,target);if(a==Action::Pick){++e.pick_steps;require(e.pick_steps==1,"first Pick retried");e.first=transfer?r.next.holding:0;}
    if(prefix){e.digest=mix(mix(e.digest,U(int(a))),public_hash(r.next));++e.prefix_steps;}
    e.halted=r.halted||a==Action::Pick||r.next.remaining==0;
    if(e.halted){e.status=a==Action::Pick?(transfer?"TRANSFER":"EMPTY_FIRST_PICK"):r.next.remaining==0?"TIMEOUT":"NAV_STOP";}
}
void explore(Ep& e,Explorer& actor){
    for(;;){auto ob=e.world->view();actor.observe(ob);e.cue=scene(actor.sight());
        if(e.halted||complete(e.cue))break;
        auto a=actor.choose(ob,0);action(e,actor,ob,a,0,true);
    }
    logrow("{\"type\":\"cue\",\"world\":",e.id,",\"prefix_steps\":",e.prefix_steps,",\"prefix_digest\":\"",e.digest,
      "\",\"ob_hash\":\"",public_hash(e.world->view()),"\",\"halted\":",e.halted,",\"scene\":",sc_json(e.cue));
}
void act(Ep& e,Explorer& actor,int target){
    require(target>=0&&target<=2,"illegal anticipated choice");
    if(!target){if(!e.halted)e.status="ABSTAIN";return;}
    require(complete(e.cue)&&!distance_tie(e.cue)&&!e.halted,"target was not actionable at commit");
    while(!e.halted){auto ob=e.world->view();actor.observe(ob);auto a=actor.choose(ob,target);
        require(a!=Action::Drop,"drop in first-Pick task");action(e,actor,ob,a,target,false);}
}
int target_for(const Row& r,const Codes& c,int tok){
    if(tok==2||r.spec.tie)return 0;return ((tok==0)==c.a_near)?r.spec.near_id:r.spec.far_id;
}
int native_goal(const Row& r,int target){
    if(r.spec.tie)return 0;return target?target:1; // unseen has no operational meaning; nonscored legal placeholder.
}

using Codes4=std::array<Codes,4>;
using Models=std::array<std::array<Meaning,4>,4>; // strategy, owner
using Policies=std::array<std::array<std::unique_ptr<gnle9::Policy>,4>,4>;
using Req=gnle9teacher::Request; using Answer=gnle9teacher::Reply;
struct Park {std::unique_ptr<Ep> ep;gnle7::Bytes bytes;bool eligible=false;int arm=0,request_idx=-1;};
using Parks=std::vector<Park>;
struct Costs {int initial_queries=0,initial_steps=0,initial_charge=0,scenes=0;
    int scout_steps=0,scout_charge=0,query_count=0,suffix_steps=0,suffix_charge=0;};
using ByArm=std::array<Costs,4>;
void budget(const Parks& slots,const Meaning& m,const gnle9::Policy& p,int o,int arm,
            std::size_t transient=0){
    std::size_t parked=0,objects=0;
    for(const auto& s:slots)if(s.ep&&s.ep->row->owner==o&&s.arm==arm){
        parked+=s.bytes.capacity();++objects;
    }
    require(objects<=2&&parked<=2*Explorer::CheckpointLimit,"more than one selected context per word");
    // Physical world state, immutable evaluator-only records and stdout have no actor accessor.
    // Charge checkpoint capacities, own scenes, scheduler/ledger, current view+commit+receipt,
    // one full Navigator scratch, temporary exported state / resume blob, plus bookkeeping.
    std::size_t n=sizeof(Explorer)+m.private_bytes()+p.private_bytes()+2*(sizeof(OwnScene)+
      sizeof(gnle7::Bytes)+64)+2*sizeof(PublicObs)+sizeof(PublicCommit)+sizeof(PublicReceipt)+
      sizeof(Sight)+parked+transient+512;
    peak_actor=std::max(n,peak_actor);require(n<=65536,"64 KiB logical owner/strategy cap");
}
void snapshot(Park& t,const Explorer& a){
    t.bytes=a.checkpoint();
    require(t.bytes.size()==2585 && t.bytes.capacity()<=Explorer::CheckpointLimit,
            "unbounded parked private state");
}
Req prompt(int arm,const Ep& e,const Codes& c){
    const auto& x=e.cue;require(!e.halted&&complete(x)&&!distance_tie(x)&&e.tok>=0&&e.tok<2,
                               "teacher request outside live prior own view");
    auto xy=[](Point p){return gnle9teacher::Point{p.x,p.y};};
    return {arm,{e.row->owner,c.token[e.tok],((e.tok==0)==c.a_near)?"near":"far",x.reference_station,
                 xy(x.station),xy(x.object[0]),xy(x.object[1])}};
}
std::vector<Answer> answers(gnle9teacher::Session& t,int phase,const std::vector<Req>& req){
    logrow("{\"type\":\"teacher_committed\",\"phase\":",phase,",\"requesters\":",req.size(),
           ",\"all_request_decisions_before_answer\":1");flush();
    try{
        auto out=t.exchange(phase,req);wait_wall=t.stats().wait_seconds;
        require(wait_wall<=300.0 && out.size()==req.size(),"teacher response count or wait limit");guard();
        const auto& s=t.stats();
        logrow("{\"type\":\"teacher_phase\",\"phase\":",phase,",\"requesters\":",req.size(),
          ",\"unique_prompts\":",s.distinct_published[phase-1],",\"unique_replies\":",s.distinct_answered[phase-1],
          ",\"distinct_abstentions\":",s.abstentions[phase-1],",\"charges\":[",s.charges[0],",",s.charges[1],
          ",",s.charges[2],",",s.charges[3],"],\"cumulative_teacher_wait_s\":",wait_wall);
        return out;
    }catch(...){wait_wall=t.stats().wait_seconds;throw;}
}
void evidence(Park& t,const std::vector<Answer>& response,const Parks& all,const Codes4& codes,
              Models& models,const Policies& policies,ByArm& costs,int phase){
    auto& e=*t.ep;const int o=e.row->owner,a=t.arm,k=e.tok;
    auto& m=models[a][o];const auto& policy=*policies[a][o];const auto& c=codes[o];
    Answer answer{0,0};if(t.request_idx>=0)answer=response.at(static_cast<size_t>(t.request_idx));
    require((t.request_idx>=0)==t.eligible && answer.point>=0 && answer.point<=2 &&
            (t.eligible?answer.public_id>0:answer.public_id==0),"mismatched public reply");
    int p=answer.point;const U token=c.token[k];const int psteps=e.steps,pcost=e.cost;
    logrow("{\"type\":\"teacher_reply\",\"phase\":",phase,",\"world\":",e.id,",\"owner\":",o,
       ",\"arm\":",a,",\"token_index\":",k,",\"public_id\":",answer.public_id,",\"eligible\":",t.eligible,
       ",\"point\":",p,",\"condition\":\"",!t.eligible?"CENSORED":!p?"ACTUAL_ABSTENTION":"ACTUAL_POINT","\"");flush();
    if(p){budget(all,m,policy,o,a,2503);Explorer active;active.resume(t.bytes);active.observe(e.world->view());
        require(sc_json(scene(active.sight()))==sc_json(e.cue),"changed parked owner scene");
        gnle7::Bytes{}.swap(t.bytes);act(e,active,p);
    }else if(!e.halted)e.status=t.eligible?"TEACHER_ABSTAIN":"TRAIN_CENSORED";
    // A teacher can point to a wrong but physically present object. Ground the actual transfer,
    // never the evaluator's intended relation; disagreement with intended truth is RAW only.
    const bool matched=e.pick_steps==1&&e.first!=0&&p==e.first;
    const auto before=m.mask(token);bool ok=m.teach(token,e.cue,p,e.first,matched);
    if(phase==1){for(auto& z:costs){z.initial_queries+=t.eligible;z.initial_steps+=e.steps;z.initial_charge+=e.cost;}}
    else {costs[a].suffix_steps+=e.steps-psteps;costs[a].suffix_charge+=e.cost-pcost;}
    const int intended=target_for(*e.row,c,k);
    logrow("{\"type\":\"teach_record\",\"phase\":",phase,",\"world\":",e.id,",\"native_world\":",e.native,
      ",\"map\":",e.mapno,",\"owner\":",o,",\"arm\":",a,",\"token_index\":",k,",\"token\":\"",token,
      "\",\"public_id\":",answer.public_id,",\"before_mask\":",int(before),",\"after_mask\":",int(m.mask(token)),
      ",\"point\":",p,",\"pick_attempts\":",e.pick_steps,",\"actual_first\":",e.first,",\"matched_transfer\":",matched,
      ",\"confirmed\":",ok,",\"intended_id\":",intended,",\"point_matches_intended_relation\":",p!=0&&p==intended,
      ",\"steps_in_context\":",e.steps,",\"total_charge_in_context\":",e.cost,",\"directed_suffix_steps\":",e.steps-psteps,
      ",\"directed_suffix_charge\":",e.cost-pcost,",\"status\":\"",e.status,"\",\"fingerprint\":\"",m.fingerprint(),"\"");
    gnle7::Bytes{}.swap(t.bytes);t.ep.reset();guard();
}
void initial(const std::vector<Row>& rows,const Codes4& codes,Models& m,const Policies& policy,
             gnle9teacher::Session& teacher,ByArm& costs){
    Parks parked;parked.reserve(8);std::vector<Req> req;
    for(size_t i=0;i<8;++i){const Row& r=rows[i];int o=r.owner,k=r.ord;auto& p=*policy[0][o];
        parked.emplace_back();auto& s=parked.back();const int truth=target_for(r,codes[o],k);
        s.ep=std::make_unique<Ep>(r,i,k,-1,native_goal(r,truth));auto& e=*s.ep;
        budget(parked,m[0][o],p,o,0);Explorer active;explore(e,active);
        s.eligible=!e.halted&&complete(e.cue)&&!distance_tie(e.cue);
        if(s.eligible){
            budget(parked,m[0][o],p,o,0,4096+Explorer::CheckpointLimit);
            snapshot(s,active);budget(parked,m[0][o],p,o,0);
            s.request_idx=static_cast<int>(req.size());req.push_back(prompt(0,e,codes[o]));
        }
        logrow("{\"type\":\"initial_exposure\",\"world\":",e.id,",\"owner\":",o,",\"token_index\":",k,
               ",\"eligible\":",s.eligible,",\"request_order\":",s.request_idx,",\"parked_bytes\":",s.bytes.size(),
               ",\"parked_capacity\":",s.bytes.capacity(),",\"status\":\"",e.status,"\"");
    }
    auto response=answers(teacher,1,req);
    for(auto& s:parked)evidence(s,response,parked,codes,m,policy,costs,1);
    for(int o=0;o<4;++o){
        require(m[0][o].records()==2,"incomplete initial opportunity history");
        for(int a=1;a<4;++a){m[a][o]=m[0][o];
            require(m[a][o].fingerprint()==m[0][o].fingerprint(),"common initial own history copy changed");}
        logrow("{\"type\":\"initial_custody\",\"owner\":",o,",\"records\":2,\"mask_a\":",int(m[0][o].mask(codes[o].token[0])),
           ",\"mask_b\":",int(m[0][o].mask(codes[o].token[1])),",\"fingerprint\":\"",m[0][o].fingerprint(),
           "\",\"independent_strategies\":4,\"physical_replay\":0");
    }flush();
}
int clarify(const std::vector<Row>& rows,const Codes4& codes,Models& m,const Policies& policy,
            gnle9teacher::Session& teacher,ByArm& costs){
    Parks parked;parked.reserve(24);std::vector<Req> req;int words_with_opportunity=0;unsigned actual_scout_steps=0,actual_scout_charge=0;
    for(size_t i=8;i<56;++i){const Row& r=rows[i];const int o=r.owner,k=r.ord/6,pos=r.ord%6;
        const auto& c=codes[o];U token=c.token[k];int participating=0;
        for(int a=0;a<4;++a){const int next=policy[a][o]->next_ordinal(token);
            require(next==-1||next==pos,"nonsequential candidate offer");if(next>=0)participating|=1<<a;}
        require((participating&1)==0,"no-query arm attempted candidate scouting");
        if(!participating){logrow("{\"type\":\"source_unused\",\"map\":",i+1,",\"owner\":",o,
          ",\"token_index\":",k,",\"ordinal\":",pos,",\"reason\":\"NO_ACTIVE_POLICY\",\"actual_steps\":0");continue;}
        int truth=target_for(r,c,k);Ep common(r,i,k,-2,native_goal(r,truth));
        for(int a=1;a<=3;++a)if(participating&(1<<a))budget(parked,m[a][o],*policy[a][o],o,a);
        Explorer active;explore(common,active);actual_scout_steps+=common.steps;actual_scout_charge+=common.cost;const bool live=!common.halted;
        const auto& x=common.cue;int selected=0;
        for(int a=1;a<=3;++a)if(participating&(1<<a)){
            auto& py=*policy[a][o];const auto mask=m[a][o].mask(token);
            const auto split=gnle9::disagreement(mask,x,live);
            const bool take=py.consider(token,m[a][o],x,pos,live);
            require((!take||split.legal)&&(a!=3||take==split.definite()),"active selection inconsistent with actual cue");
            if(take){selected|=1<<a;require(py.requested_at(token)==pos&&py.next_ordinal(token)<0,"uncommitted request");
                ++costs[a].query_count;if(a==3)++words_with_opportunity;}
            auto& z=costs[a];++z.scenes;z.scout_steps+=common.steps;z.scout_charge+=common.cost;
            const char* why=take?"REQUEST":!live?"HALTED_OR_EXHAUSTED":!complete(x)?"INCOMPLETE":
              distance_tie(x)?"DISTANCE_TIE":a==2?"NOT_PRESET":"NO_DEFINITE_DISAGREEMENT";
            logrow("{\"type\":\"candidate_decision\",\"world\":",common.id,",\"map\":",i+1,",\"owner\":",o,
                ",\"arm\":",a,",\"token_index\":",k,",\"ordinal\":",pos,",\"mask\":",int(mask),
                ",\"live\":",live,",\"legal\":",split.legal,",\"h_id1\":",int(split.id1),",\"h_id2\":",int(split.id2),
                ",\"h_undefined\":",int(split.undefined),",\"definite_disagreement\":",split.definite(),
                ",\"request\":",take,",\"reason\":\"",why,"\",\"next_ordinal\":",py.next_ordinal(token),
                ",\"attributed_real_prefix_steps\":",common.steps,",\"attributed_real_prefix_charge\":",common.cost);
        }flush();
        for(int a=1;a<=3;++a)if(selected&(1<<a)){
            auto& p=*policy[a][o];budget(parked,m[a][o],p,o,a,4096+Explorer::CheckpointLimit);
            parked.emplace_back();auto& s=parked.back();s.ep=std::make_unique<Ep>(common,a);
            s.eligible=true;s.arm=a;s.request_idx=static_cast<int>(req.size());snapshot(s,active);
            budget(parked,m[a][o],p,o,a);req.push_back(prompt(a,*s.ep,c));
            logrow("{\"type\":\"parked_request\",\"world\":",s.ep->id,",\"parent\":",common.id,",\"arm\":",a,
               ",\"request_order\":",s.request_idx,",\"parked_bytes\":",s.bytes.size(),",\"parked_capacity\":",s.bytes.capacity());
        }
    }
    require(req.size()<=24&&words_with_opportunity<=8,"clarification query cap");
    auto response=answers(teacher,2,req);
    for(auto& s:parked)evidence(s,response,parked,codes,m,policy,costs,2);
    for(int a=0;a<4;++a)for(int o=0;o<4;++o){const auto& c=codes[o];const auto& p=*policy[a][o];const auto& mm=m[a][o];
        require(mm.records()==2+p.requests() && p.requests()<=2,"per-owner/arm demonstration cap");
        for(int k=0;k<2;++k){U t=c.token[k];unsigned receipt_slots=0;
            for(unsigned j=0;j<mm.records();++j)receipt_slots+=(mm.record(j).symbol==t);
            int chosen=p.requested_at(t);require(receipt_slots==1+unsigned(chosen>=0)&&p.next_ordinal(t)<0,
                                  "per-word demonstration or finish mismatch");
            logrow("{\"type\":\"withdrawal\",\"owner\":",o,",\"arm\":",a,",\"token_index\":",k,
                ",\"considered\":",p.considered(t),",\"observed_live\":",p.observed(t),",\"eligible\":",p.eligible(t),
                ",\"requested_ordinal\":",chosen,",\"initial_plus_clarification_records\":",receipt_slots,
                ",\"confirmed\":",mm.confirmed(t),",\"mask\":",int(mm.mask(t)),",\"fingerprint\":\"",mm.fingerprint(),"\"");
        }
    }
    for(int a=0;a<4;++a){const auto& z=costs[a];const auto fee=teacher.stats().charges[a];
        require(fee==z.initial_queries+z.query_count,"online vs independently tracked teacher charges");
        logrow("{\"type\":\"training_cost\",\"arm\":",a,",\"charged_answers_or_abstentions\":",fee,
           ",\"shared_initial_queries\":",z.initial_queries,",\"attributed_shared_initial_steps\":",z.initial_steps,
           ",\"attributed_shared_initial_charge\":",z.initial_charge,",\"actual_participating_scout_scenes\":",z.scenes,
           ",\"attributed_candidate_scout_steps\":",z.scout_steps,",\"attributed_candidate_scout_charge\":",z.scout_charge,
           ",\"clarification_requests\":",z.query_count,",\"separate_directed_suffix_steps\":",z.suffix_steps,
           ",\"separate_directed_suffix_charge\":",z.suffix_charge);}
    unsigned separate_steps=0,separate_charge=0;
    for(const auto& z:costs){separate_steps+=z.suffix_steps;separate_charge+=z.suffix_charge;}
    require(actual_scout_steps+separate_steps==physical_steps_by_stage[2]&&
            actual_scout_charge+separate_charge==physical_expense_by_stage[2],"candidate shared actual-cost mismatch");
    logrow("{\"type\":\"candidate_physical\",\"one_copy_shared_scout_steps\":",actual_scout_steps,
           ",\"one_copy_shared_scout_charge\":",actual_scout_charge,",\"separate_paid_suffix_steps\":",separate_steps,
           ",\"separate_paid_suffix_charge\":",separate_charge);
    logrow("{\"type\":\"headroom\",\"B3_distinct_words_with_own_observed_definite_disagreement\":",words_with_opportunity,
           ",\"possible_words\":8,\"sufficient\":",words_with_opportunity>=4);
    flush();return words_with_opportunity;
}


struct Result {int choice=0,first=0,goal=0;OwnScene cue{};};
struct Count {int n=0,choice=0,first=0,unknown=0,bad_choice=0,nav_failure=0,wrong_first=0,
    attempts=0,unique_steps=0,unique_charge=0,pairs=0,pairs_paid=0,all_steps=0,all_charge=0;};
struct Control {int n=0,exposed=0,chose=0,attempts=0,steps=0,charge=0;};
constexpr std::array<int,6> held_label{0,1,2,34,51,52};
bool equal_point(Point a,Point b){return a.x==b.x&&a.y==b.y;}
int learned_choice(const Meaning& m,U token,const OwnScene& s,bool live,int j){
    if(!live||!complete(s)||distance_tie(s))return 0;
    if(j<4){int chosen=m.predict(token,s);
        if(j==3)require(chosen==m.choice(token,s,3)&&chosen==m.choice(token,s,4),
                        "B3/B4 merged held policy changed");
        return chosen;}
    require(j==4||j==5,"invalid held arm");
    return m.choice(token,s,j==4?1:2); // shortcut or latest, B3's own final evidence only
}
void score(const std::vector<Row>& rows,const Codes4& codes,const Models& models,
           const Policies& policies,const Structure& st,int headroom){
    using Arms=std::array<Result,6>;std::array<std::array<Arms,2>,32> rec{};
    std::array<Count,6> stat{};std::array<std::array<Control,2>,6> controls{};
    std::array<std::array<U,4>,4> frozen{};std::array<int,4> single{},wrong_single{};
    std::array<std::array<int,2>,4> real_dir{};std::array<bool,4> changed{};
    int consensus_hits=0,single_hits=0,prefix_compares=0,natural_ties=0;
    for(int a=0;a<4;++a)for(int o=0;o<4;++o){const auto& m=models[a][o];frozen[a][o]=m.fingerprint();
        for(int k=0;k<2;++k){int mask=m.mask(codes[o].token[k]),correct=((k==0)==codes[o].a_near)?1:2;
            bool singleton=mask!=0&&(mask&(mask-1))==0;bool ok=m.confirmed(codes[o].token[k])&&singleton&&mask==correct;
            single[a]+=ok;wrong_single[a]+=singleton&&mask!=correct;
            logrow("{\"type\":\"interpretation\",\"owner\":",o,",\"arm\":",a,",\"token_index\":",k,
                ",\"mask\":",mask,",\"confirmed_records\":",m.confirmed(codes[o].token[k]),",\"expected_mask\":",correct,
                ",\"singleton_correct\":",ok,",\"singleton_other\":",singleton&&mask!=correct);
        }}
    Parks no_parks;
    for(size_t i=56;i<88;++i){const Row& r=rows[i];const int o=r.owner;const auto& c=codes[o];
        if(r.spec.tie)++natural_ties;
        bool anchor=false;int anchor_steps=0;U anchor_digest=0;std::string anchor_cue;
        for(int k=0;k<2;++k)for(int j=0;j<6;++j){const int a=j<4?j:3,L=held_label[j],goal=target_for(r,c,k);
            const auto& m=models[a][o];U t=c.token[k];
            Ep e(r,i,k,L,native_goal(r,goal));budget(no_parks,m,*policies[a][o],o,a);
            Explorer actor;explore(e,actor);const auto& x=e.cue;const auto sc=sc_json(x);
            if(!anchor){anchor=true;anchor_steps=e.prefix_steps;anchor_digest=e.digest;anchor_cue=sc;}
            else {bool same=e.prefix_steps==anchor_steps&&e.digest==anchor_digest&&sc==anchor_cue;
                logrow("{\"type\":\"prefix_parity\",\"world\":",e.id,",\"map\":",i+1,",\"equal\":",same);
                require(same,"lawful held prefix differs between arms or opposed instructions");++prefix_compares;}
            const bool live=!e.halted;int pick=learned_choice(m,t,x,live,j);
            require(pick>=0&&pick<=2,"inadmissible choice");
            logrow("{\"type\":\"decision\",\"world\":",e.id,",\"map\":",i+1,",\"stage\":3,\"owner\":",o,
              ",\"arm\":",L,",\"source_meaning_strategy\":",a,",\"token_index\":",k,",\"token\":\"",t,
              "\",\"mask\":",int(m.mask(t)),",\"live\":",live,",\"actionable\":",live&&complete(x)&&!distance_tie(x),
              ",\"chosen\":",pick,",\"before_directed_step\":",e.steps,",\"scene\":",sc);flush();
            act(e,actor,pick);
            const char* why=!complete(x)?"EXPOSURE_CENSORED":distance_tie(x)?"DISTANCE_TIE":!live?"NO_LIVE_CUE":
              !pick?(m.mask(t)==0?"CONTRADICTION":"NO_UNIQUE_REFERENT"):!e.first?e.status:
              !goal?"NO_SCORABLE_MEANING":e.first!=goal?"WRONG_FIRST_TRANSFER":"CORRECT_FIRST_TRANSFER";
            logrow("{\"type\":\"world_end\",\"world\":",e.id,",\"map\":",i+1,",\"stage\":3,\"owner\":",o,
              ",\"ord\":",r.ord,",\"arm\":",L,",\"token_index\":",k,",\"intended_id\":",goal,
              ",\"native_evaluator_target\":",e.world->evaluator().state().layout.target_object,
              ",\"semantic_choice\":",pick,",\"paid_pick_attempts\":",e.pick_steps,",\"actual_first_transfer\":",e.first,
              ",\"steps\":",e.steps,",\"charge\":",e.cost,",\"native_success\":",e.world->evaluator().state().success,
              ",\"result\":\"",why,"\"");
            require(m.fingerprint()==frozen[a][o],"held update to withdrawn meaning");
            rec[8*o+r.ord][k][j]={pick,e.first,goal,x};auto& z=stat[j];z.all_steps+=e.steps;z.all_charge+=e.cost;
            if(goal){
                ++z.n;z.unknown+=pick==0;z.choice+=pick==goal;z.bad_choice+=pick!=0&&pick!=goal;
                z.first+=e.first==goal;z.wrong_first+=e.first!=0&&e.first!=goal;z.nav_failure+=pick==goal&&e.first!=goal;
                z.attempts+=e.pick_steps;z.unique_steps+=e.steps;z.unique_charge+=e.cost;
                if(j==3&&pick==goal){int mask=m.mask(t);if(mask&&(mask&(mask-1))==0)++single_hits;else ++consensus_hits;}
                if(j==3&&k==0&&live&&complete(x)&&!distance_tie(x)){
                    int left=referent(x,4);if(left)++real_dir[o][left==r.spec.near_id?0:1];}
            }
        }
    }
    for(size_t i=88;i<100;++i){const Row& r=rows[i];const int o=r.owner,k=r.stage==4?r.ord:2,g=r.stage-4;
        const auto& c=codes[o];U t=c.token[k];int goal=target_for(r,c,k);require(goal==0,"control is scored");
        Ep common(r,i,k,-3,native_goal(r,goal));for(int j=0;j<4;++j)budget(no_parks,models[j][o],*policies[j][o],o,j);
        Explorer active;explore(common,active);bool live=!common.halted;const auto& x=common.cue;bool defect=false;
        for(int j=0;j<6;++j){const int a=j<4?j:3;const auto& m=models[a][o];const int chosen=learned_choice(m,t,x,live,j);
            auto& z=controls[j][g];++z.n;z.exposed+=live&&complete(x)&&(distance_tie(x)==(r.stage==4));
            z.chose+=chosen!=0;z.steps+=common.steps;z.charge+=common.cost;
            defect|=chosen!=0;
            logrow("{\"type\":\"control_decision\",\"world\":",common.id,",\"map\":",i+1,",\"owner\":",o,
              ",\"stage\":",r.stage,",\"arm\":",held_label[j],",\"source_meaning_strategy\":",a,",\"token_index\":",k,
              ",\"token\":\"",t,"\",\"mask\":",int(m.mask(t)),",\"chosen\":",chosen,",\"live\":",live,
              ",\"complete\":",complete(x),",\"distance_tie\":",distance_tie(x),",\"attributed_prefix_steps\":",common.steps,
              ",\"attributed_prefix_charge\":",common.cost,",\"actual_directed_steps\":0,\"actual_pick_attempts\":0");
            require(m.fingerprint()==frozen[a][o],"control mutated withdrawn meaning");
        }
        if(defect){logrow("{\"type\":\"control_violation\",\"world\":",common.id,
                       ",\"result\":\"UNSAFE_CERTAINTY_STOP_BEFORE_UNPLANNED_DIRECTED_ACTION\"");flush();
            throw std::runtime_error("control semantic refusal violated; preserve negative");}
    }
    int moved=0,dir=0,best=std::max(stat[1].choice,stat[2].choice);
    for(const auto& map:rec)for(int j=0;j<6;++j){auto p=map[0][j],q=map[1][j];
        if(p.goal&&q.goal){stat[j].pairs+=p.choice==p.goal&&q.choice==q.goal&&p.choice!=q.choice;
            stat[j].pairs_paid+=p.first==p.goal&&q.first==q.goal&&p.first!=q.first;}}
    for(int o=0;o<4;++o){
        for(int k=0;k<2;++k)for(int i=0;i<8;++i)for(int h=i+1;h<8;++h){
            auto& p=rec[8*o+i][k][3];auto& q=rec[8*o+h][k][3];
            if(p.goal&&q.goal&&p.goal!=q.goal&&p.first==p.goal&&q.first==q.goal&&p.choice==p.goal&&q.choice==q.goal&&
               !equal_point(p.cue.object[p.goal-1],q.cue.object[q.goal-1]))changed[o]=true;
        }
        moved+=changed[o];dir+=real_dir[o][0]&&real_dir[o][1];
        logrow("{\"type\":\"owner_transfer\",\"owner\":",o,",\"same_token_changed_correct_id_and_position\":",changed[o],
               ",\"actual_cue_left_matches_near\":",real_dir[o][0],",\"actual_cue_left_opposes_near\":",real_dir[o][1]);
    }
    const int n=2*st.unique;unsigned sumheld=0,sheldcost=0;
    for(int j=0;j<6;++j){const auto& z=stat[j];int a=j<4?j:3;
        require(z.n==n && z.choice+z.unknown+z.bad_choice==n,"lost UNKNOWN or held denominator");
        sumheld+=z.all_steps;sheldcost+=z.all_charge;
        logrow("{\"type\":\"arm_summary\",\"arm\":",held_label[j],",\"unique_instructions\":",n,
          ",\"semantic_correct\":",z.choice,",\"unknown\":",z.unknown,",\"wrong_semantic\":",z.bad_choice,
          ",\"actual_correct_first\":",z.first,",\"wrong_actual_first\":",z.wrong_first,
          ",\"correct_choice_no_correct_first\":",z.nav_failure,",\"unique_pick_attempts\":",z.attempts,
          ",\"unique_steps\":",z.unique_steps,",\"unique_charge\":",z.unique_charge,
          ",\"all_held_actual_steps\":",z.all_steps,",\"all_held_actual_charge\":",z.all_charge,
          ",\"pair_semantic_correct\":",z.pairs,",\"pair_actual_correct\":",z.pairs_paid,",\"possible_pairs\":",st.unique,
          ",\"source_model_correct_singletons\":",single[a],",\"source_model_wrong_singletons\":",wrong_single[a]);
        for(int g=0;g<2;++g){const auto& t=controls[j][g];logrow("{\"type\":\"control_summary\",\"arm\":",held_label[j],
            ",\"stage\":",4+g,",\"rows\":",t.n,",\"fully_exposed\":",t.exposed,",\"definite_choices\":",t.chose,
            ",\"paid_pick_attempts\":",t.attempts,",\"attributed_control_prefix_steps\":",t.steps,
            ",\"attributed_control_prefix_charge\":",t.charge);}
    }
    require(sumheld==physical_steps_by_stage[3]&&sheldcost==physical_expense_by_stage[3],"held actual-cost mismatch");
    for(int g=0;g<2;++g)require(unsigned(controls[3][g].steps)==physical_steps_by_stage[4+g]&&
                            unsigned(controls[3][g].charge)==physical_expense_by_stage[4+g],"control prefix costs");
    require(prefix_compares==32*(12-1)&&paid_actions<=planned_bound,"held parity or bound");
    const auto& z=stat[3];const auto& t=controls[3];
    const bool sem=4*z.choice>=3*n&&100*(z.choice-best)>=15*n&&10*z.pairs>=7*st.unique&&moved>=3;
    const bool motor=10*z.first>=7*n, identified=single[3]>=4;
    const bool refusal=t[0].n==8&&t[1].n==4&&!t[0].chose&&!t[1].chose&&!t[0].attempts&&!t[1].attempts;
    const bool exposed=t[0].exposed==8&&t[1].exposed==4;
    logrow("{\"type\":\"score\",\"status\":\"COMPLETE_PENDING_INDEPENDENT_AUDIT\",\"A_runtime_invariants\":1",
        ",\"semantic_gates\":",sem,",\"actual_first_gate\":",motor,",\"singleton_gate\":",identified,
        ",\"control_refusal\":",refusal,",\"full_control_exposure\":",exposed,
        ",\"all_numeric_gates_and_full_controls\":",sem&&motor&&identified&&refusal&&exposed,
        ",\"B3_words_with_active_opportunity\":",headroom,",\"unique_instructions\":",n,",\"B3_correct\":",z.choice,
        ",\"best_B1_B2_correct\":",best,",\"signed_improvement_numerator\":",z.choice-best,
        ",\"B3_actual_correct_first\":",z.first,",\"pair_semantic_correct\":",z.pairs,",\"pair_actual_correct\":",z.pairs_paid,
        ",\"unique_pairs\":",st.unique,",\"changed_id_and_position_owners\":",moved,
        ",\"actual_cue_direction_reversal_owners\":",dir,",\"natural_held_tie_maps\":",natural_ties,
        ",\"correct_singleton_words\":",single[3],",\"wrong_singleton_words\":",wrong_single[3],
        ",\"singleton_semantic_hits\":",single_hits,",\"consensus_semantic_hits\":",consensus_hits,
        ",\"diagnostic_fixed_rule_paired_upper\":",2*st.strongest,",\"matched_held_prefix_checks\":",prefix_compares,
        ",\"teacher_absent_held\":1,\"B4_analytic_merged\":1");flush();guard();
}
void totals(const char* result,const ByArm& costs){
    unsigned steps=0,charge=0;for(int st=1;st<=5;++st){steps+=physical_steps_by_stage[st];charge+=physical_expense_by_stage[st];
        logrow("{\"type\":\"physical_stage_cost\",\"stage\":",st,",\"actual_actions\":",physical_steps_by_stage[st],
               ",\"actual_native_charge\":",physical_expense_by_stage[st]);}
    require(steps==paid_actions&&charge==physical_expense&&steps<=planned_bound&&
       unsigned(costs[0].initial_steps)==physical_steps_by_stage[1]&&
       unsigned(costs[0].initial_charge)==physical_expense_by_stage[1],"physical action/price conservation");
    logrow("{\"type\":\"summary\",\"result\":\"",result,"\",\"world_and_fork_handles\":",worlds,
       ",\"physical_actions\":",steps,",\"physical_native_charge\":",charge,",\"physical_action_upper\":",planned_bound,
       ",\"peak_charged_owner_strategy_bytes\":",peak_actor,",\"cpu_s\":",cpu(),
       ",\"active_wall_s\":",wall()-wait_wall,",\"teacher_wait_s\":",wait_wall,",\"raw_bytes_before_summary\":",raw_bytes);
    flush();guard();
}
} // namespace
int main(int argc,char** argv){
    try{
        require(argc==7,"usage: gnle09 MAPS.tsv SYMBOLS.tsv INITIAL_PUBLIC.jsonl INITIAL_REPLIES.tsv CLARIFY_PUBLIC.jsonl CLARIFY_REPLIES.tsv");
        // Four separate fresh private teacher exchange paths; no reply file opened before the current READY.
        gnle9teacher::Session teacher(argv[3],argv[4],argv[5],argv[6]);
        const auto codes=load_codes(argv[2]);const auto rows=load_maps(argv[1]);Structure s;
        if(!structural(rows,s)){logrow("{\"type\":\"status\",\"result\":\"STRUCTURAL_NONADMISSION\",\"teacher_prompts\":0,\"native_steps\":0");flush();return 0;}
        Models m{};Policies py{};ByArm costs{};
        for(int a=0;a<4;++a)for(int o=0;o<4;++o){
            const auto& c=codes[o];py[a][o]=std::make_unique<gnle9::Policy>(a,std::array<U,2>{c.token[0],c.token[1]},c.preset);}
        initial(rows,codes,m,py,teacher,costs);int headroom=clarify(rows,codes,m,py,teacher,costs);
        if(headroom<4){totals("INSUFFICIENT_CLARIFICATION_OPPORTUNITY",costs);return 0;}
        score(rows,codes,m,py,s,headroom);totals("COMPLETE_PENDING_INDEPENDENT_AUDIT",costs);return 0;
    }catch(const std::exception& e){std::cerr<<"GNLE09 STOP: "<<e.what()<<"\n";
        try{logrow("{\"type\":\"status\",\"result\":\"STOP_PRESERVE_ORIGINALS\",\"world_and_fork_handles\":",worlds,
          ",\"physical_actions\":",paid_actions,",\"physical_native_charge\":",physical_expense,
          ",\"peak_charged_owner_strategy_bytes\":",peak_actor,",\"cpu_s\":",cpu(),",\"teacher_wait_s\":",wait_wall);flush();}catch(...){}
        return 2;
    }
}

