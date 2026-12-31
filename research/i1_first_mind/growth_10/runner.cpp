// GNLE-08 Stage B, evaluator orchestration only. No actor receives a MapSpec,
// hidden goal, oracle route, layout seed, native checksum or other owner's trace.
#include "adapter.hpp"
#include "meaning.hpp"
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
std::size_t raw_bytes=0,peak_actor=0; unsigned paid_actions=0,worlds=0;
constexpr int horizon=128;
void require(bool ok,const char* s){if(!ok)throw std::runtime_error(s);}
double wall(){return std::chrono::duration<double>(Clock::now()-begin_wall).count();}
double cpu(){return double(std::clock()-begin_cpu)/CLOCKS_PER_SEC;}
void guard(){require(cpu()<=240&&wall()-wait_wall<=360,"native CPU/wall budget");}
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
void publish(const std::string& path,const std::string& data){
    require(data.size()<=16384,"teacher public file cap");
    std::string temp=path+".publishing";
    int fd=::open(temp.c_str(),O_WRONLY|O_CREAT|O_EXCL,0600);require(fd>=0,"public temp already exists/open failed");
    bool ok=true;size_t n=0;while(n<data.size()){ssize_t z=::write(fd,data.data()+n,data.size()-n);if(z<0&&errno==EINTR)continue;if(z<=0){ok=false;break;}n+=static_cast<size_t>(z);}
    if(::fsync(fd)!=0)ok=false;if(::close(fd)!=0)ok=false;
    require(ok,"public file write failure");require(::link(temp.c_str(),path.c_str())==0,"public publish no-clobber");
    require(::unlink(temp.c_str())==0,"public temp cleanup");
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
struct Codes{std::array<U,3> token{};bool a_near=false;};
std::array<Codes,4> load_codes(const char* path){
    auto t=table(path,5,4);require(t.size()==4,"four symbol owners required");std::array<Codes,4> out;int balance=0;
    for(int i=0;i<4;i++){const auto& x=t[i];require(x[0]==U(i)&&x[4]<=1,"bad symbol owner/role order");
        out[i]={{x[1],x[2],x[3]},x[4]==1};const auto& a=out[i].token;require(a[0]&&a[1]&&a[2]&&a[0]!=a[1]&&a[0]!=a[2]&&a[1]!=a[2],"symbol collision");
        require(i==0||a==out[0].token,"token forms must match across owners");balance+=out[i].a_near;
    }require(balance==2,"symbol role balance");return out;
}
std::vector<Row> load_maps(const char* path){
    auto t=table(path,6,60);require(t.size()==60,"sixty maps required");std::vector<Row> out;std::set<U> unique;
    for(int st=1;st<=4;st++)for(int o=0;o<4;o++)for(int k=0;k<std::array<int,4>{{4,8,2,1}}[st-1];k++){
        const auto& x=t.at(out.size());require(x[0]==U(st)&&x[1]==U(o)&&x[2]==U(k)&&(x[4]==1||x[4]==2)&&x[5]<=1,"map order/reference/permutation");
        require(unique.insert(x[3]).second,"duplicate map seed; no redraw");Row r{st,o,k,x[3],int(x[4]),int(x[5]),{}};
        r.spec=prepare_map(r.seed,r.ref,r.perm,st==3);out.push_back(std::move(r));guard();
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
struct Structure{int unique=0,ties=0,illegal=0,unclean_unseen=0,unclean_ties=0,id_reverse=0,dir_reverse=0,strongest=0,pairs=0;};
bool structural(const std::vector<Row>& rows,Structure& s){
    std::array<std::array<int,8>,4> wins{};std::array<int,4> count{},left_matches{},left_misses{};
    for(size_t i=0;i<rows.size();++i){const Row& r=rows[i];const auto& m=r.spec;
        bool legal=m.valid&&m.minimum_steps[0]>0&&m.minimum_steps[1]>0&&m.minimum_steps[0]<=128&&m.minimum_steps[1]<=128;
        if(!legal)++s.illegal;if(r.stage==3&&!m.tie)++s.unclean_ties;if(r.stage==4&&m.tie)++s.unclean_unseen;
        const auto origin=origin_scene(m);int left=referent(origin,4),birth=birth_near(origin),side=birth_side(m);
        logrow("{\"type\":\"layout\",\"map\":",i+1,",\"stage\":",r.stage,",\"owner\":",r.owner,",\"ord\":",r.ord,
          ",\"ref\":",r.ref,",\"perm\":",r.perm,",\"seed\":\"",r.seed,"\",\"n\":",m.layout.base.n,",\"start\":",pt(point(m.layout.base.start)),
          ",\"dir\":",m.layout.base.dir,",\"tiles\":\"",tiles(m),"\",\"objects\":[",pt(point(m.objects[0])),",",pt(point(m.objects[1])),
          "],\"station\":",pt(point(m.station)),",\"dist\":[",m.distance[0],",",m.distance[1],"],\"minsteps\":[",m.minimum_steps[0],
          ",",m.minimum_steps[1],"],\"valid\":",m.valid,",\"near\":",m.near_id,",\"far\":",m.far_id,",\"tie\":",m.tie,
          ",\"birth_frame_left\":",left,",\"birth_nearer\":",birth,",\"birth_partition_side\":",side);
        if(r.stage!=2)continue;if(m.tie){++s.ties;continue;}if(!legal||!m.near_id||!m.far_id||m.far_id==m.near_id)continue;
        ++s.unique;++s.pairs;++count[r.owner];const int near=m.near_id;
        if(left&&left==near)++left_matches[r.owner];else if(left)++left_misses[r.owner];
        const std::array<int,8> fixed{1,2,left,left?3-left:0,birth,birth?3-birth:0,side,side?3-side:0};
        for(size_t k=0;k<fixed.size();k++)wins[r.owner][k]+=fixed[k]==near;
    }
    for(int o=0;o<4;o++){
        if(wins[o][0]&&wins[o][1])++s.id_reverse;if(left_matches[o]&&left_misses[o])++s.dir_reverse;
        int best=*std::max_element(wins[o].begin(),wins[o].end());s.strongest+=best;
        std::ostringstream vals;for(size_t j=0;j<wins[o].size();++j){if(j)vals<<",";vals<<wins[o][j];}
        logrow("{\"type\":\"structure_owner\",\"owner\":",o,",\"unique\":",count[o],",\"fixed_near_hits\":[",vals.str(),"],\"dir_matches\":",left_matches[o],",\"dir_misses\":",left_misses[o]);
    }
    bool ok=!s.illegal&&!s.unclean_ties&&!s.unclean_unseen&&s.unique>=24&&s.pairs>=8&&s.id_reverse>=3&&s.dir_reverse>=3&&s.strongest<s.unique;
    logrow("{\"type\":\"structure\",\"admitted\":",ok,",\"unique_held\":",s.unique,",\"natural_held_ties\":",s.ties,
        ",\"certified_distinct_pairs\":",s.pairs,",\"illegal\":",s.illegal,",\"wrong_tie_controls\":",s.unclean_ties,
        ",\"unseen_natural_ties\":",s.unclean_unseen,",\"id_reversal_owners\":",s.id_reverse,
        ",\"birth_direction_reversal_owners\":",s.dir_reverse,",\"best_even_per_owner_fixed_rule\":",s.strongest);
    flush();return ok;
}

struct Ep {
    const Row* row;size_t mapno;int tok,arm,truth,first=0,pick_steps=0,steps=0,cost=0;
    U id;std::unique_ptr<BoundWorld> world;bool halted=false;const char* status="OPEN";
    U digest=14695981039346656037ULL;int prefix_steps=0;OwnScene cue;
    Ep(const Row& r,size_t idx,int t,int a,int g):row(&r),mapno(idx+1),tok(t),arm(a),truth(g),id(++worlds),
      world(new BoundWorld(r.spec,g,gnle3::law(r.owner),U(r.owner+1),id)){
        auto ob=world->view();digest=mix(digest,public_hash(ob));
        logrow("{\"type\":\"world\",\"world\":",id,",\"owner\":",r.owner,",\"native_owner\":",r.owner+1,",\"map\":",mapno,
          ",\"stage\":",r.stage,",\"token_index\":",tok,",\"arm\":",arm,",\"initial_public_hash\":\"",public_hash(ob),"\"");
    }
};
void action(Ep& e,Explorer& actor,const PublicObs& before,Action a,int target,bool prefix){
    guard();require(!e.halted&&before.remaining>0&&e.steps<horizon&&paid_actions<65536,"attempt after limit");
    if(prefix)require(a!=Action::Pick&&a!=Action::Drop&&target==0,"scout attempted manipulation or target");
    const auto p=commit(U(e.row->owner+1),e.id,before,a);
    require(p.world==e.id&&p.owner==U(e.row->owner+1)&&p.step==e.steps&&p.observation==public_hash(before)&&p.action==a,"public commitment mismatch");
    logrow("{\"type\":\"commit\",\"world\":",e.id,",\"owner\":",p.owner,",\"step\":",p.step,",\"action\":",int(a),
      ",\"phase\":",prefix?0:1,",\"own_target\":",target,",\"public_hash\":\"",p.observation,
      "\",\"ob\":",obs_numbers(before),",\"local\":\"",image(before),"\"");flush();
    const auto n=e.world->translate(p);
    require(n.base.owner==p.owner&&n.base.step==p.step&&n.base.action==p.action,"changed public commitment");
    logrow("{\"type\":\"native_commit\",\"world\":",e.id,",\"owner\":",n.base.owner,",\"step\":",n.base.step,
      ",\"action\":",int(n.base.action),",\"base_hash\":\"",n.base.observation,"\",\"terrain_hash\":\"",n.observation,"\"");flush();
    const auto effects=e.world->apply(p,n);const auto& r=effects.actor;const auto& nr=effects.native;
    ++paid_actions;++e.steps;
    bool transfer=a==Action::Pick&&before.holding==0&&before.cells[17].wall==0&&before.cells[17].object>0&&
      r.next.holding==before.cells[17].object&&r.next.cells[17].wall==0&&r.next.cells[17].object==0;
    logrow("{\"type\":\"receipt\",\"world\":",e.id,",\"owner\":",r.commit.owner,",\"step\":",r.commit.step,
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
struct Training {std::unique_ptr<Ep> ep;gnle7::Bytes parked;bool eligible=false;int point=0;};
using Meg=std::array<Meaning,4>;
void budget(const std::vector<Training>& t,const Meg& m,int o,size_t transient){
    size_t retained=0;for(const auto& x:t)if(x.ep&&x.ep->row->owner==o)retained+=x.parked.capacity();
    // One active navigator (inc. fixed shortest-path scratch), all this owner's
    // parked buffers incl capacity, its one ledger, each map's deep cue, plus
    // one actor-sided input/commit/receipt and small frame bookkeeping.
    size_t n=sizeof(Explorer)+m[o].private_bytes()+4*(sizeof(OwnScene)+sizeof(gnle7::Bytes)+32)+
       2*sizeof(PublicObs)+sizeof(PublicCommit)+sizeof(PublicReceipt)+sizeof(Sight)+transient+retained+128;
    peak_actor=std::max(peak_actor,n);require(n<=65536&&m[o].private_bytes()<=4096,"actor or meaning memory cap");
}
void train(const std::vector<Row>& rows,const std::array<Codes,4>& codes,Meg& models,const char* pub,const char* reply){
    std::vector<Training> slots(16);std::set<int> asked;std::ostringstream prompts;
    for(int i=0;i<16;++i){
        const auto& r=rows[i];const int k=r.ord%2;const auto& c=codes[r.owner];int truth=target_for(r,c,k);
        auto& t=slots[i];t.ep=std::make_unique<Ep>(r,i,k,-1,native_goal(r,truth));auto& e=*t.ep;
        Explorer active;budget(slots,models,r.owner,0);explore(e,active);
        t.eligible=complete(e.cue)&&!e.halted&&!distance_tie(e.cue);
        if(t.eligible){
            budget(slots,models,r.owner,4096+Explorer::CheckpointLimit);t.parked=active.checkpoint();
            require(t.parked.capacity()<=Explorer::CheckpointLimit,"parked private map cap");
            budget(slots,models,r.owner,0);int public_id=i+1;asked.insert(public_id);
            const auto& x=e.cue;prompts<<"{\"id\":"<<public_id<<",\"token\":\""<<c.token[k]<<"\",\"public_convention\":\""
              <<(((k==0)==c.a_near)?"near":"far")<<"\",\"reference_station\":"<<x.reference_station
              <<",\"reference_xy\":"<<pt(x.station)<<",\"object1_xy\":"<<pt(x.object[0])
              <<",\"object2_xy\":"<<pt(x.object[1])<<"}\n";
        }
        logrow("{\"type\":\"teach_exposure\",\"world\":",e.id,",\"public_id\":",i+1,",\"eligible\":",t.eligible,
          ",\"parked_bytes\":",t.parked.size(),",\"capacity\":",t.parked.capacity(),",\"status\":\"",e.status,"\"");
    }
    if(asked.empty()){logrow("{\"type\":\"teacher\",\"status\":\"NO_ELIGIBLE_PUBLIC_TRAINING_SCENES\",\"queries\":0");flush();throw std::runtime_error("no eligible actual teacher interaction");}
    publish(pub,prompts.str());logrow("{\"type\":\"teacher_ready\",\"n\":",asked.size(),",\"no_held_exposure\":1");flush();
    const auto then=Clock::now();for(;;){if(std::filesystem::exists(reply))break;
        if(std::chrono::duration<double>(Clock::now()-then).count()>=600){wait_wall=std::chrono::duration<double>(Clock::now()-then).count();throw std::runtime_error("teacher absent after 600s; no substitution");}
        std::this_thread::sleep_for(std::chrono::milliseconds(120));}
    wait_wall=std::chrono::duration<double>(Clock::now()-then).count();require(wait_wall<=600.25,"late teacher; no substitution");guard();
    auto answers=table(reply,2,16);require(answers.size()==asked.size(),"missing or extra actual teacher reply");
    std::set<int> consumed;for(const auto& a:answers){
        require(a[0]>=1&&a[0]<=16&&a[1]<=2&&asked.count(int(a[0]))&&consumed.insert(int(a[0])).second,"invalid/duplicate teacher reply");
        slots[a[0]-1].point=int(a[1]);
    }
    for(int i=0;i<16;++i){
        auto& t=slots[i];auto& e=*t.ep;const Row& r=*e.row;const auto& c=codes[r.owner];
        int p=t.point,k=e.tok;U token=c.token[k];int truth=target_for(r,c,k);bool attested=false;
        logrow("{\"type\":\"teacher_reply\",\"world\":",e.id,",\"eligible\":",t.eligible,",\"point\":",p,",\"token\":\"",token,
          "\",\"condition\":\"",!t.eligible?"CENSORED":!p?"ACTUAL_ABSTENTION":"ACTUAL_POINT","\"");flush();
        if(t.eligible&&p){
            budget(slots,models,r.owner,2503);Explorer a;a.resume(t.parked);a.observe(e.world->view());
            require(sc_json(scene(a.sight()))==sc_json(e.cue),"paused own scene changed");
            gnle7::Bytes{}.swap(t.parked);act(e,a,p);attested=e.pick_steps==1&&e.first>0;
        }else if(!e.halted)e.status=t.eligible?"TEACHER_ABSTAIN":"TRAIN_CENSORED";
        auto& m=models[r.owner];int before=m.mask(token);bool confirmed=m.teach(token,e.cue,p,e.first,attested);
        logrow("{\"type\":\"teach_record\",\"world\":",e.id,",\"owner\":",r.owner,",\"ordinal\":",r.ord,",\"token\":\"",token,
          "\",\"before_mask\":",before,",\"after_mask\":",int(m.mask(token)),",\"point\":",p,",\"actual\":",e.first,
          ",\"point_matches_transfer\":",p!=0&&p==e.first,",\"point_matches_intended_relation\":",truth!=0&&p==truth,
          ",\"confirmed\":",confirmed,",\"turns\":",e.steps,",\"charge\":",e.cost,",\"status\":\"",e.status,
          "\",\"research_truth\":",truth,",\"fingerprint\":\"",m.fingerprint(),"\"");
        gnle7::Bytes{}.swap(t.parked);t.ep.reset();guard();
    }
    for(int o=0;o<4;++o){require(models[o].records()==4,"teaching denominator lost");
        logrow("{\"type\":\"withdrawal\",\"owner\":",o,",\"training_records\":",models[o].records(),",\"mask_a\":",int(models[o].mask(codes[o].token[0])),
          ",\"mask_b\":",int(models[o].mask(codes[o].token[1])),",\"confirmed_a\":",models[o].confirmed(codes[o].token[0]),
          ",\"confirmed_b\":",models[o].confirmed(codes[o].token[1]),",\"private_symbol_bytes\":",models[o].private_bytes());}
    flush();
}

struct Result {int choice=0,first=0,goal=0,steps=0;OwnScene cue;};
struct Count {int n=0,choice=0,first=0,unknown=0,bad_choice=0,nav_failure=0,wrong_first=0,paid_pick=0,steps=0,cost=0,pairs=0,pairs_paid=0;};
struct Control {int n=0,exposed=0,chose=0,pick_attempts=0,transfers=0;};
constexpr std::array<int,5> armlabel{0,1,2,34,5};
bool same_point(Point a,Point b){return a.x==b.x&&a.y==b.y;}
void score(const std::vector<Row>& rows,const std::array<Codes,4>& codes,const Meg& m,const Structure& st){
    using Arms=std::array<Result,5>;using Pair=std::array<Arms,2>;std::array<Pair,32> records{};
    std::array<Count,5> stats{};std::array<std::array<Control,2>,5> controls{};std::array<U,4> custody{};
    std::array<std::array<int,2>,4> actual_direction{};
    int true_singletons=0,wrong_singletons=0,consensus_hits=0,singleton_hits=0,verified_prefixes=0,held_natural_ties=0;
    for(int o=0;o<4;o++){custody[o]=m[o].fingerprint();for(int k=0;k<2;k++){
        const int mask=m[o].mask(codes[o].token[k]),expected=((k==0)==codes[o].a_near)?1:2;
        const bool single=mask!=0&&(mask&(mask-1))==0;
        true_singletons+=single&&mask==expected;wrong_singletons+=single&&mask!=expected;
        logrow("{\"type\":\"interpretation\",\"owner\":",o,",\"token_index\":",k,",\"mask\":",mask,",\"confirmed\":",m[o].confirmed(codes[o].token[k]),
          ",\"expected_relation_mask\":",expected,",\"singleton_correct\":",single&&mask==expected,",\"singleton_other\":",single&&mask!=expected);
    }}
    std::vector<Training> no_parked;
    for(size_t i=16;i<rows.size();++i){
        const Row& r=rows[i];const auto& c=codes[r.owner];int branches=r.stage==2?2:1;
        if(r.stage==2&&r.spec.tie)++held_natural_ties;
        bool anchor=false;int anchor_steps=0;U anchor_digest=0;std::string anchor_cue;
        for(int b=0;b<branches;b++)for(size_t arm=0;arm<armlabel.size();++arm){
            int k=r.stage==2?b:r.stage==3?r.ord%2:2;U token=c.token[k];int truth=target_for(r,c,k);int a=armlabel[arm];
            Ep ep(r,i,k,a,native_goal(r,truth));Explorer actor;budget(no_parked,m,r.owner,0);explore(ep,actor);
            const auto& x=ep.cue;const auto sc=sc_json(x);
            if(!anchor){anchor=true;anchor_steps=ep.prefix_steps;anchor_digest=ep.digest;anchor_cue=sc;}
            else {bool equal=anchor_steps==ep.prefix_steps&&anchor_digest==ep.digest&&anchor_cue==sc;
                logrow("{\"type\":\"prefix_parity\",\"map\":",i+1,",\"world\":",ep.id,",\"equal\":",equal);
                require(equal,"paired observer differed before selection");++verified_prefixes;}
            const bool live_cue=!ep.halted;const bool actionable=live_cue&&complete(x)&&!distance_tie(x);int chosen=0;
            if(actionable){if(a==5){if(k!=2)chosen=referent(x,((k==0)==c.a_near)?0:1);}
                else chosen=m[r.owner].choice(a==0?U(0):token,x,a==34?3:a);}
            require(chosen>=0&&chosen<=2,"invalid committed referent");
            if(a==34)require(chosen==(actionable?m[r.owner].choice(token,x,4):0),"B3/B4 merge violated");
            logrow("{\"type\":\"decision\",\"world\":",ep.id,",\"owner\":",r.owner,",\"arm\":",a,",\"token_index\":",k,
               ",\"public_token\":\"",a==0?U(0):token,"\",\"mask\":",a==34?int(m[r.owner].mask(token)):-1,
               ",\"actionable\":",actionable,",\"chosen\":",chosen,",\"before_any_directed_step\":",ep.steps,
               ",\"scene\":",sc);flush();
            act(ep,actor,chosen);
            std::string why;
            if(!complete(x))why=ep.status==std::string("TIMEOUT")?"EXPOSURE_TIMEOUT":"EXPOSURE_CENSORED";
            else if(distance_tie(x))why="DISTANCE_TIE";
            else if(!chosen){if(ep.halted)why="NO_BUDGET_AT_CUE";else if(k==2)why="UNSEEN";else if(a==34&&m[r.owner].mask(token)==0)why="CONTRADICTION";else why="NO_UNIQUE_REFERENT";}
            else if(!ep.first)why=ep.status;
            else if(!truth)why="NO_SCORABLE_MEANING";
            else if(ep.first!=truth)why="WRONG_FIRST_TRANSFER";
            else why="CORRECT_FIRST_TRANSFER";
            logrow("{\"type\":\"world_end\",\"world\":",ep.id,",\"map\":",i+1,",\"stage\":",r.stage,",\"owner\":",r.owner,
                ",\"ord\":",r.ord,",\"arm\":",a,",\"token_index\":",k,",\"intended_id\":",truth,",\"native_evaluator_target\":",ep.world->evaluator().state().layout.target_object,
                ",\"semantic_choice\":",chosen,",\"first_paid_pick_attempts\":",ep.pick_steps,",\"actual_first_transfer\":",ep.first,
                ",\"steps\":",ep.steps,",\"charge\":",ep.cost,",\"native_success\":",ep.world->evaluator().state().success,",\"result\":\"",why,"\"");
            require(m[r.owner].fingerprint()==custody[r.owner],"held teaching mutation");
            if(r.stage==2){
                records[8*r.owner+r.ord][b][arm]={chosen,ep.first,truth,ep.steps,x};
                if(truth!=0){auto& z=stats[arm];++z.n;z.choice+=chosen==truth;z.first+=ep.first==truth;z.unknown+=chosen==0;
                    z.bad_choice+=chosen!=0&&chosen!=truth;z.nav_failure+=chosen==truth&&ep.first!=truth;
                    z.wrong_first+=ep.first!=0&&ep.first!=truth;z.paid_pick+=ep.pick_steps;z.steps+=ep.steps;z.cost+=ep.cost;
                    if(a==34&&chosen==truth){const int mask=m[r.owner].mask(token);if(mask&&(mask&(mask-1))==0)++singleton_hits;else ++consensus_hits;}
                    if(a==34&&b==0&&actionable){int left=referent(x,4);if(left)++actual_direction[r.owner][left==r.spec.near_id?0:1];}
                }
            }else {
                auto& z=controls[arm][r.stage-3];++z.n;z.exposed+=complete(x)&&live_cue&&((r.stage==3)==distance_tie(x));
                z.chose+=chosen!=0;z.pick_attempts+=ep.pick_steps;z.transfers+=ep.first!=0;
            }
            guard();
        }
    }
    const int n=2*st.unique;std::array<bool,4> transfers{};
    for(size_t j=0;j<records.size();++j)for(size_t a=0;a<armlabel.size();++a){
        const auto& p=records[j][0][a];const auto& q=records[j][1][a];
        if(p.goal!=0&&q.goal!=0){stats[a].pairs+=p.choice==p.goal&&q.choice==q.goal&&p.choice!=q.choice;
            stats[a].pairs_paid+=p.first==p.goal&&q.first==q.goal&&p.first!=q.first;}
    }
    for(int o=0;o<4;o++)for(int k=0;k<2;k++)for(int j=0;j<8;j++)for(int l=j+1;l<8;l++){
        const auto& p=records[8*o+j][k][3];const auto& q=records[8*o+l][k][3];
        if(p.goal>0&&q.goal>0&&p.first==p.goal&&q.first==q.goal&&p.choice==p.goal&&q.choice==q.goal&&
           p.goal!=q.goal&&!same_point(p.cue.object[p.goal-1],q.cue.object[q.goal-1]))transfers[o]=true;
    }
    for(size_t j=0;j<stats.size();++j){
        const auto& z=stats[j];require(z.n==n,"held denominator lost");
        logrow("{\"type\":\"arm_summary\",\"arm\":",armlabel[j],",\"unique_instructions\":",z.n,",\"semantic_correct\":",z.choice,
          ",\"actual_correct_first\":",z.first,",\"unknown\":",z.unknown,",\"wrong_semantic\":",z.bad_choice,
          ",\"correct_choice_but_no_correct_pick\":",z.nav_failure,",\"wrong_actual_first\":",z.wrong_first,
          ",\"first_pick_attempts\":",z.paid_pick,",\"semantic_both_pair\":",z.pairs,",\"actual_both_pair\":",z.pairs_paid,
          ",\"possible_pairs\":",st.unique,",\"true_actions\":",z.steps,",\"charge\":",z.cost);
        for(int k=0;k<2;k++){const auto& c=controls[j][k];logrow("{\"type\":\"control_summary\",\"arm\":",armlabel[j],",\"stage\":",k+3,
          ",\"n\":",c.n,",\"observed_complete\":",c.exposed,",\"chosen\":",c.chose,",\"paid_pick_attempts\":",c.pick_attempts,",\"transfers\":",c.transfers);}
    }
    int moved=0,actual_dir=0;for(int o=0;o<4;o++){
        moved+=transfers[o];actual_dir+=actual_direction[o][0]&&actual_direction[o][1];
        logrow("{\"type\":\"transfer_owner\",\"owner\":",o,",\"same_token_correct_distinct_id_and_position\":",transfers[o],
          ",\"actual_cue_left_near_matches\":",actual_direction[o][0],",\"actual_cue_left_near_misses\":",actual_direction[o][1]);}
    const auto& z=stats[3];const int best=std::max({stats[0].choice,stats[1].choice,stats[2].choice});
    bool sem=4*z.choice>=3*n&&5*(z.choice-best)>=n&&10*z.pairs>=7*st.unique&&moved>=3;
    bool physical=10*z.first>=7*n;const auto& ties=controls[3][0];const auto& unseen=controls[3][1];
    bool pure=ties.n==8&&unseen.n==4&&ties.chose==0&&unseen.chose==0&&ties.pick_attempts==0&&unseen.pick_attempts==0;
    require(worlds==396&&paid_actions<=50688&&paid_actions<=65536,"world or action budget mismatch");
    guard();
    logrow("{\"type\":\"summary\",\"status\":\"COMPLETE_PENDING_INDEPENDENT_AUDIT\",\"operational_invariants\":1,\"B\":",sem,
      ",\"C\":",physical,",\"control_no_unsafe_pick\":",pure,",\"control_fully_exposed\":",ties.exposed==8&&unseen.exposed==4,
      ",\"unique_instructions\":",n,",\"semantic_correct\":",z.choice,",\"best_simple_correct\":",best,",\"actual_correct_first\":",z.first,
      ",\"structural_fixed_rule_paired_upper\":",2*st.strongest,
      ",\"pairs_both_semantic\":",z.pairs,",\"pairs_both_physical\":",z.pairs_paid,",\"unique_pairs\":",st.unique,",\"transfer_owners\":",moved,
      ",\"actual_cue_direction_discordant_owners\":",actual_dir,",\"natural_held_tie_maps\":",held_natural_ties,
      ",\"singleton_expected_lexemes\":",true_singletons,",\"singleton_other_lexemes\":",wrong_singletons,",\"lexemes\":8,\"singleton_semantic_hits\":",
      singleton_hits,",\"multi_hypothesis_scene_consensus_hits\":",consensus_hits,",\"prefix_parity_checks\":",verified_prefixes,
      ",\"worlds\":",worlds,",\"paid_actions\":",paid_actions,",\"peak_charged_owner_bytes\":",peak_actor,
      ",\"cpu_s\":",cpu(),",\"active_wall_s\":",wall()-wait_wall,",\"teacher_wait_s\":",wait_wall,",\"raw_bytes_before_summary\":",raw_bytes);flush();
}
} // namespace
int main(int argc,char** argv){
    try{
        require(argc==5,"usage: gnle08 MAPS.tsv SYMBOLS.tsv PUBLIC.jsonl REPLIES.tsv");
        require(!std::filesystem::exists(argv[3])&&!std::filesystem::exists(std::string(argv[3])+".publishing")&&
                !std::filesystem::exists(argv[4])&&std::string(argv[3])!=argv[4],"teacher files must be fresh, distinct paths");
        const auto codes=load_codes(argv[2]);const auto rows=load_maps(argv[1]);Structure s;
        if(!structural(rows,s)){logrow("{\"type\":\"status\",\"result\":\"STRUCTURAL_NONADMISSION\",\"teacher_prompts\":0,\"native_steps\":0");flush();return 0;}
        Meg m{};train(rows,codes,m,argv[3],argv[4]);score(rows,codes,m,s);return 0;
    }catch(const std::exception& e){std::cerr<<"GNLE08 STOP: "<<e.what()<<"\n";
        try{logrow("{\"type\":\"status\",\"result\":\"STOP_PRESERVE_ORIGINALS\",\"worlds_opened\":",worlds,",\"paid_actions\":",paid_actions,
          ",\"peak_owner_bytes\":",peak_actor,",\"cpu_s\":",cpu(),",\"teacher_wait_s\":",wait_wall);flush();}catch(...){}
        return 2;
    }
}

