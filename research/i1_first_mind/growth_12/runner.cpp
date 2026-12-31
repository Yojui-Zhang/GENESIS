// GNLE10 one-batch research evaluator. This file is the trusted coordinator,
// not an agent interface. No evaluator expectation is supplied to choose().
#include "grounded.hpp"
#include "lineage.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <csignal>
#include <cstdint>
#include <cstdlib>
#include <limits>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using U=std::uint64_t; using Bytes=gnle7::Bytes; using G=gnle10::Grounded;
namespace fs=std::filesystem;
using gnle8::OwnScene; using gnle8::PublicObs;
constexpr int cases=16, H=128;
static_assert(cases*3*H<=8192,"total physical-action bound");
std::ofstream logf; std::size_t raw_size=0,raw_bound=0,max_own=0;
unsigned actions=0,charge=0; bool pending_test=false;
void chk(bool b,const char*s){if(!b)throw std::runtime_error(s);}
template<class... T> void row(const T&... t){
    std::ostringstream s;(s<<...<<t);s<<"}\n";std::string b=s.str();
    chk(raw_size+b.size()<=raw_bound,"native raw bound");raw_size+=b.size();
    logf.write(b.data(),static_cast<std::streamsize>(b.size()));logf.flush();
    chk(bool(logf),"audit log write failure");
}
void startlog(const fs::path& file,std::size_t bytes){
    if(fs::exists(file))throw std::runtime_error("output log already present; no replay");
    raw_bound=bytes;logf.open(file,std::ios::binary);chk(bool(logf),"cannot open new log");
}
std::string stem(int n){std::ostringstream s;s<<"case-"<<std::setw(2)<<std::setfill('0')<<n;return s.str();}
std::string resname(int n){std::ostringstream s;s<<"resume-"<<std::setw(2)<<std::setfill('0')<<n<<".jsonl";return s.str();}
U num(const std::string& s){U n=0;const auto f=std::from_chars(s.data(),s.data()+s.size(),n);
    chk(!s.empty()&&f.ec==std::errc()&&f.ptr==s.data()+s.size(),"invalid unsigned decimal");return n;}
std::vector<std::vector<U>> tsv(const char* path,int count,int width){
    std::ifstream f(path);chk(bool(f),"required input absent");std::string line;
    std::vector<std::vector<U>> out;
    while(std::getline(f,line)){chk(int(out.size())<count&&line.size()<=512,"manifest bound");
        std::istringstream is(line);std::string tok;std::vector<U> v;
        while(is>>tok){chk(int(v.size())<width,"extra field");v.push_back(num(tok));}
        chk(int(v.size())==width,"manifest field count");out.push_back(std::move(v));}
    chk(f.eof()&&int(out.size())==count,"manifest row count");return out;}
void fresh_write(const fs::path&p,const Bytes& b){chk(!fs::exists(p)&&b.size()<=16384,"duplicate/oversize audit artifact");
    std::ofstream o(p,std::ios::binary);chk(bool(o),"new artifact unavailable");
    if(!b.empty())o.write(reinterpret_cast<const char*>(b.data()),static_cast<std::streamsize>(b.size()));
    o.close();chk(bool(o),"artifact write failure");}
U world_id(int i){return U(120001+i);} U owner_id(int i){return U(i/4+1);}
int word_number(int i){return i%4/2;}
std::string coord(gnle8::Point p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string coord(gnle::Pos p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string ownscene(const OwnScene&s){std::ostringstream q;q<<"{\"o\":["<<coord(s.object[0])<<","<<coord(s.object[1])
    <<"],\"seen\":["<<s.object_seen[0]<<","<<s.object_seen[1]<<","<<s.station_seen<<"],\"ref\":"<<s.reference_station
    <<",\"s\":"<<coord(s.station)<<",\"body\":"<<coord(s.body)<<",\"dir\":"<<s.heading<<"}";return q.str();}
char digit(int k){chk(k>=-1&&k<=9,"invalid cell");return k<0?'-':char('0'+k);}
void tile(std::string& s,const gnle::Cell& c,int z){s+=digit(c.wall);s+=digit(c.station);s+=digit(c.object);s+=digit(z);}
std::string obs(const PublicObs&p){std::string cells;for(std::size_t i=0;i<25;++i)tile(cells,p.cells[i],p.surface[i]);
    std::ostringstream q;q<<"{\"cell\":\""<<cells<<"\",\"dir\":"<<p.dir<<",\"initial\":"<<p.initial_dir<<",\"hand\":"<<p.holding
     <<",\"remaining\":"<<p.remaining<<",\"ref\":"<<p.reference<<"}";return q.str();}
template<class F> void rejected(const char* tag,F call){bool no=false;try{call();}catch(const std::exception&){no=true;}
    row("{\"type\":\"control\",\"name\":\"",tag,"\",\"rejected\":",no);chk(no,"required invalid condition accepted");}
void private_budget(const G& g){const auto b=g.own_bytes();chk(b<=65536,"own logical memory cap");max_own=std::max(max_own,std::size_t(b));}

// Independent read-only judge: implemented from the finite public conventions,
// NOT Meaning::predict(), accepted masks, held labels, previously picked holder,
// or a follow-up teacher. No values from this function go into the actor.
int proposed(const OwnScene&q,int h){
    if(!q.object_seen[0]||!q.object_seen[1]||!q.station_seen||q.reference_station<1||q.reference_station>2
       ||q.heading<0||q.heading>3)return 0;
    if(h==2||h==3)return h-1;
    auto dist=[&](int i){return std::abs(q.object[i].x-q.station.x)+std::abs(q.object[i].y-q.station.y);};
    auto lateral=[&](int i){int x=q.object[i].x-q.body.x,y=q.object[i].y-q.body.y;return std::array<int,4>{x,y,-x,-y}[q.heading];};
    int a=h<2?dist(0):lateral(0),b=h<2?dist(1):lateral(1);
    if(a==b)return 0;
    return ((h==0||h==4)?a<b:a>b)?1:2;
}
struct V {int mask=63,confirmations=0,p1=0,p2=0,unknown=0,id=0;};
V judge(const gnle10::Lineage& l,U sym,const OwnScene&q,bool live){
    V v;for(unsigned j=0;j<l.count;++j){const auto& e=l.records[j];if(e.symbol!=sym)continue;
        if(!e.matched||!e.point||e.actual!=e.point||!proposed(e.scene,0))continue;
        ++v.confirmations;
        for(int h=0;h<6;++h){int p=proposed(e.scene,h);if(p&&p!=e.point)v.mask&=~(1<<h);}
    }
    for(int h=0;h<6;++h)if(v.mask&(1<<h)){int p=proposed(q,h);if(p==1)v.p1|=1<<h;else if(p==2)v.p2|=1<<h;else v.unknown|=1<<h;}
    if(live&&v.confirmations&&proposed(q,0)&&!v.unknown&&bool(v.p1)!=bool(v.p2))v.id=v.p1?1:2;
    return v;
}
void step(G& g,int i,const char* arm,bool scouting){
    chk(!g.paused()&&!g.finished()&&g.steps()<H&&actions<16*3*H,"no paid action after stop");
    private_budget(g);const auto seen=g.observe();const int prior_cost=g.expense(),nstep=g.steps();auto in=g.begin();
    const auto& p=in.pub;const auto& n=in.native;
    chk(p.owner==g.owner()&&p.world==g.world_id()&&p.step==nstep&&p.observation==gnle8::public_hash(seen)&&
        gnle8::public_hash(in.before)==p.observation&&p.action==n.base.action&&p.owner==n.base.owner&&p.step==n.base.step,"commit binding");
    if(scouting)chk(!in.target&&p.action!=gnle::Action::Pick&&p.action!=gnle::Action::Drop,"scout leaked target/pick");
    else chk(in.target==g.choice()&&p.action!=gnle::Action::Drop,"directed commitment differs from own decision");
    row("{\"type\":\"commit\",\"case\":",i,",\"arm\":\"",arm,"\",\"owner\":",p.owner,",\"world\":",p.world,
        ",\"step\":",p.step,",\"action\":",int(p.action),",\"target\":",in.target,",\"prior_cost\":",prior_cost,
        ",\"public_hash\":\"",p.observation,"\",\"base_hash\":\"",n.base.observation,"\",\"terrain_hash\":\"",n.observation,
        "\",\"before\":",obs(seen));
    if(!pending_test&&std::string(arm)=="prefix"){pending_test=true;rejected("pending_save",[&]{(void)g.pack();});}
    auto out=g.finish();const auto& r=out.pub;++actions;charge+=r.cost;
    chk(r.accepted&&out.native_accepted&&r.commit.owner==p.owner&&r.commit.world==p.world&&r.commit.step==p.step&&
        r.commit.action==p.action&&r.commit.observation==p.observation&&g.steps()==nstep+1&&r.total==prior_cost+r.cost&&
        g.expense()==r.total&&r.cost>=1&&r.cost<=6&&r.next.remaining==seen.remaining-1,"native receipt binding or expense drift");
    bool got=p.action==gnle::Action::Pick&&!seen.holding&&seen.cells[17].wall==0&&seen.cells[17].object>0&&
        r.next.holding==seen.cells[17].object&&r.next.cells[17].object==0;
    chk(r.picked==got&&r.picked_id==(got?r.next.holding:0)&&gnle8::public_hash(g.observe())==gnle8::public_hash(r.next),"unverified front-to-hand receipt");
    row("{\"type\":\"receipt\",\"case\":",i,",\"arm\":\"",arm,"\",\"owner\":",r.commit.owner,",\"world\":",r.commit.world,
        ",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"accepted\":",r.accepted,",\"moved\":",r.moved,
        ",\"picked\":",r.picked_id,",\"transfer\":",got,",\"cost\":",r.cost,",\"total\":",r.total,",\"halted\":",r.halted,
        ",\"native_accepted\":",out.native_accepted,",\"native_success\":",out.native_success,",\"native_terminal\":",out.native_terminal,
        ",\"after_hash\":\"",gnle8::public_hash(r.next),"\",\"after\":",obs(r.next));private_budget(g);
}
void capture(const fs::path& dir,G& g,int i,const char* arm,const char* stage){
    chk(!g.has_pending()&&g.owner()==owner_id(i)&&g.world_id()==world_id(i),"wrong settled identity");
    private_budget(g);const auto l=g.lineage();const auto& know=g.knowledge();const auto pub=g.observe();
    const auto body=g.trace_body(),world=g.trace_world();
    const auto base=stem(i)+"-"+arm+"-"+stage;
    fresh_write(dir/(base+".body"),body);fresh_write(dir/(base+".world"),world);
    const std::string life=l.count?std::to_string(gnle7::checksum(gnle10::encode_lineage(l))):"0";
    const auto st=g.evaluator_state();
    row("{\"type\":\"state\",\"case\":",i,",\"arm\":\"",arm,"\",\"stage\":\"",stage,"\",\"owner\":",g.owner(),
        ",\"world\":",g.world_id(),",\"token\":\"",g.symbol(),"\",\"step\":",g.steps(),",\"expense\":",g.expense(),
        ",\"paused\":",g.paused(),",\"pending\":",g.has_pending(),",\"decided\":",g.decided(),",\"choice\":",g.choice(),
        ",\"finished\":",g.finished(),",\"ready\":",g.ready(),",\"scene\":",ownscene(g.scene()),",\"ob\":",obs(pub),
        ",\"pos\":",coord(st.pos),",\"native_clock\":",st.steps,",\"native_hand\":",st.holding,",\"native_dir\":",st.dir,
        ",\"records\":",l.count+0,",\"mrecords\":",know.records(),",\"confirmed\":",know.confirmed(g.symbol()),
        ",\"mask\":",int(know.mask(g.symbol())),",\"meaning_fp\":\"",know.fingerprint(),"\",\"lineage_fp\":\"",life,
        "\",\"body_bytes\":",body.size(),",\"world_bytes\":",world.size(),",\"body_fp\":\"",gnle7::checksum(body),
        "\",\"world_fp\":\"",gnle7::checksum(world),"\",\"own_bytes\":",g.own_bytes());
}
void suffix(const fs::path& dir,G& g,int i,const char* arm){
    chk(g.paused()&&!g.decided()&&!g.has_pending(),"suffix requires paused pristine cut");
    int prepaid=g.steps(),cost0=g.expense();const auto mask=g.knowledge().mask(g.symbol());
    const auto kfp=g.knowledge().fingerprint();const auto cue=g.scene();
    bool live=!g.finished()&&g.observe().remaining>0;
    g.resume();int chosen=g.decide();chk(g.choice()==chosen&&g.decided()&&chosen>=0&&chosen<=2,"bad own decision");
    row("{\"type\":\"decision\",\"case\":",i,",\"arm\":\"",arm,"\",\"owner\":",g.owner(),",\"world\":",g.world_id(),
        ",\"token\":\"",g.symbol(),"\",\"live\":",live,",\"prepaid_step\":",prepaid,",\"prepaid_cost\":",cost0,
        ",\"choice\":",chosen,",\"mask\":",int(mask),",\"scene\":",ownscene(cue));
    const V direct=judge(g.lineage(),g.symbol(),cue,live);
    row("{\"type\":\"judge\",\"case\":",i,",\"arm\":\"",arm,"\",\"mask\":",direct.mask,",\"confirmed\":",direct.confirmations,
        ",\"id1\":",direct.p1,",\"id2\":",direct.p2,",\"undefined\":",direct.unknown,",\"expected\":",direct.id);
    chk(direct.mask==mask&&direct.confirmations==int(g.knowledge().confirmed(g.symbol()))&&direct.id==chosen,"own decision disagrees with read-only same-information judge");
    if(!chosen)chk(g.finished()&&g.steps()==prepaid&&g.expense()==cost0,"refusal not zero-step");
    while(!g.finished()){chk(chosen!=0,"unplanned action after refusal");step(g,i,arm,false);}
    chk(g.knowledge().fingerprint()==kfp,"teaching mutated after withdrawal");
    g.pause();capture(dir,g,i,arm,"end");
    if(std::string(arm)!="C2")chk(g.lineage().count==4,"lost evidence in suffix");
}
void controls(const fs::path& dir,const Bytes& a,const Bytes& b){
    using namespace gnle10;
    rejected("foreign_owner",[&]{(void)G::open(a,2,world_id(0));});
    rejected("foreign_world",[&]{(void)G::open(a,1,world_id(1));});
    // An ordinary malformed research record; transport corruption checks are
    // not authentication. Semantic validation is required on its own merits.
    const auto inconsistent=inconsistent_candidate_for_control(a);
    fresh_write(dir/"control-inconsistent.ggr",inconsistent);
    rejected("inconsistent_evidence_mask",[&]{(void)G::open(inconsistent,1,world_id(0));});
    Bytes short_file=a;chk(!short_file.empty(),"empty legitimate cut");short_file.pop_back();
    fresh_write(dir/"control-truncated.ggr",short_file);
    rejected("truncated",[&]{(void)G::open(short_file,1,world_id(0));});
    const auto path=(dir/"control-interrupt.ggr").string();
    chk(a!=b&&!fs::exists(path),"interruption needs distinct legitimate cuts and new path");
    atomic_grounded(path,a);int fds[2];chk(::pipe(fds)==0,"interrupt control pipe");
    const pid_t child=::fork();chk(child>=0,"interrupt control fork");
    if(child==0){::close(fds[0]);try{atomic_grounded(path,b,fds[1]);::_exit(91);}catch(...){::_exit(92);}}
    ::close(fds[1]);char signal_byte=0;ssize_t n;
    do{n=::read(fds[0],&signal_byte,1);}while(n<0&&errno==EINTR);::close(fds[0]);
    int st=0;pid_t reaped;do{reaped=::waitpid(child,&st,WUNTRACED);}while(reaped<0&&errno==EINTR);
    chk(n==1&&signal_byte=='R'&&reaped==child&&WIFSTOPPED(st)&&WSTOPSIG(st)==SIGSTOP,"save did not reach real partial-write stop");
    chk(::kill(child,SIGKILL)==0,"could not terminate only owned interrupted-save child");
    do{reaped=::waitpid(child,&st,0);}while(reaped<0&&errno==EINTR);
    chk(reaped==child&&WIFSIGNALED(st)&&WTERMSIG(st)==SIGKILL,"interrupted child did not exit as expected");
    auto after=read_grounded(path);const bool unchanged=after==a;auto check=G::open(after,1,world_id(0));
    auto part=read_grounded(path+".new");
    chk(part.size()==b.size()/2&&std::equal(part.begin(),part.end(),b.begin()),"interruption staging not first half of actual replacement");
    row("{\"type\":\"control\",\"name\":\"interrupted_write\",\"original_equal\":",unchanged,",\"fresh_open\":",check->paused(),
        ",\"partial_bytes\":",part.size(),",\"partial_prefix_exact\":1,\"child_pid\":",child,",\"actual_stop\":",SIGSTOP,",\"actual_exit_signal\":",WTERMSIG(st),
        ",\"original_bytes\":",a.size(),",\"replacement_bytes\":",b.size(),",\"distinct_replacement\":",a!=b);
    chk(unchanged&&check->paused()&&check->pack()==a,"previous valid save changed");
}
struct MapRow {gnle8::MapSpec spec;U seed;int ref,perm,goal;};
int prepare(const char* maps,const char* curr,const char* source,const fs::path& dir){
    chk(fs::is_directory(dir)&&fs::is_empty(dir),"prepare requires fresh empty native directory");
    startlog(dir/"prepare.jsonl",8u<<20);
    row("{\"type\":\"process\",\"role\":\"producer\",\"pid\":",::getpid(),",\"ppid\":",::getppid());
    auto rows=tsv(maps,16,6),codes=tsv(curr,4,7);
    std::array<gnle10::Lineage,4> lives;int all=0,good=0;
    for(int o=0;o<4;++o){
        lives[o]=gnle10::load_source(source,U(o+1));const auto& l=lives[o];
        chk(l.owner==U(o+1)&&l.count==4&&codes[o][0]==U(o)&&codes[o][1]==l.words[0]&&codes[o][2]==l.words[1]
            &&codes[o][4]<=1,"EXPERIENCE_LINEAGE_UNQUALIFIED: owner/curriculum");
        auto m=l.rebuild();chk(m.records()==4,"EXPERIENCE_LINEAGE_UNQUALIFIED: missing history");
        for(unsigned j=0;j<l.count;++j){const auto& e=l.records[j];
            row("{\"type\":\"historical_source\",\"owner\":",l.owner,",\"index\":",j,",\"phase\":",e.phase+0,",\"word\":",e.word+0,
                ",\"symbol\":\"",e.symbol,"\",\"source_world\":",e.world,",\"native_world\":",e.native_world,",\"source_map\":",e.map,
                ",\"public_id\":",e.public_id+0,",\"cue_line\":",e.cue_line,",\"fork_line\":",e.fork_line,",\"reply_line\":",e.reply_line,
                ",\"commit_line\":",e.commit_line,",\"receipt_line\":",e.receipt_line,",\"teach_line\":",e.teach_line,",\"scene\":",ownscene(e.scene),
                ",\"receipt_action\":",e.action+0,",\"receipt_charge\":",e.charge+0,",\"front_before\":",e.front_before+0,",\"hand_before\":",e.hand_before+0,
                ",\"front_after\":",e.front_after+0,",\"hand_after\":",e.hand_after+0,",\"native_owner\":",e.native_owner+0,
                ",\"point\":",e.point+0,",\"actual\":",e.actual+0,",\"matched\":",e.matched+0,",\"confirmed\":",e.confirmed+0,
                ",\"before_mask\":",e.before+0,",\"after_mask\":",e.after+0,",\"new_actions\":0,\"new_teacher_charges\":0");
            ++all;good+=e.confirmed;
        }
        for(int k=0;k<2;++k){auto j=judge(l,l.words[k],OwnScene{},false);
            chk(j.mask==int(m.mask(l.words[k]))&&j.confirmations==int(m.confirmed(l.words[k])),"EXPERIENCE_LINEAGE_UNQUALIFIED: reconstruction");
            row("{\"type\":\"reconstructed\",\"owner\":",l.owner,",\"word\":",k,",\"symbol\":\"",l.words[k],
                "\",\"mask\":",j.mask,",\"confirmed\":",j.confirmations,",\"source_records\":",m.records(),",\"lineage_bytes\":",gnle10::encode_lineage(l).size());}
    }
    chk(all==16&&good==15,"EXPERIENCE_LINEAGE_UNQUALIFIED: expected 15 confirmations, one real censor");
    std::vector<MapRow> ms;std::set<U> unique;
    for(int i=0;i<cases;++i){const auto& r=rows[i];int o=i/4,k=word_number(i);
        chk(r[0]==U(o)&&r[1]==U(k)&&r[2]==U(i%2)&&r[4]>=1&&r[4]<=2&&r[5]<=1&&unique.insert(r[3]).second,"invalid new manifest");
        int ref=int(r[4]),perm=int(r[5]);auto spec=gnle8::prepare_map(r[3],ref,perm,false);
        int goal=spec.tie?0:((k==0)==bool(codes[o][4])?spec.near_id:spec.far_id);
        std::string tiles;for(std::size_t j=0;j<spec.layout.surface.size();++j)tile(tiles,spec.layout.base.cells[j],spec.layout.surface[j]);
        row("{\"type\":\"layout\",\"case\":",i,",\"owner\":",o+1,",\"word\":",k,",\"token\":\"",lives[o].words[k],"\",\"world\":",world_id(i),
            ",\"seed\":\"",r[3],"\",\"ref\":",ref,",\"perm\":",perm,",\"a_near\":",codes[o][4],",\"n\":",spec.layout.base.n,
            ",\"start\":",coord(spec.layout.base.start),",\"dir\":",spec.layout.base.dir,",\"tiles\":\"",tiles,
            "\",\"objects\":[",coord(spec.objects[0]),",",coord(spec.objects[1]),"],\"station\":",coord(spec.station),
            ",\"dist\":[",spec.distance[0],",",spec.distance[1],"],\"minsteps\":[",spec.minimum_steps[0],",",spec.minimum_steps[1],
            "],\"valid\":",spec.valid,",\"tie\":",spec.tie,",\"eval_goal\":",goal);
        chk(spec.valid&&spec.minimum_steps[0]>0&&spec.minimum_steps[0]<=H&&spec.minimum_steps[1]>0&&spec.minimum_steps[1]<=H,
            "NEW_MAP_SOURCE_UNQUALIFIED: retain all seeds, no substitution");
        ms.push_back({std::move(spec),r[3],ref,perm,goal});
    }
    for(int i=0;i<cases;++i){int o=i/4,k=word_number(i);const auto& map=ms[i];
        auto g=G::birth(map.spec,map.goal,gnle3::law(o),lives[o],world_id(i));chk(g->paused(),"birth should be paused");
        g->request(lives[o].words[k]);g->resume();chk(!g->decided()&&!g->has_pending(),"decision leaked to scout");
        while(!g->ready()&&!g->finished())step(*g,i,"prefix",true);
        g->pause();chk(!g->decided()&&!g->has_pending(),"cut not predecision");capture(dir,*g,i,"C0","cut");
        auto file=dir/(stem(i)+".ggr");chk(!fs::exists(file),"cut collision");
        g->save(file.string());const auto raw=gnle10::read_grounded(file.string());
        chk(raw==g->pack()&&raw.size()<=16384,"joint differs from settled save");
        row("{\"type\":\"saved\",\"case\":",i,",\"owner\":",g->owner(),",\"world\":",g->world_id(),",\"pid\":",::getpid(),
            ",\"bytes\":",raw.size(),",\"checksum\":\"",gnle7::checksum(raw),"\",\"before_decision\":",!g->decided());
        suffix(dir,*g,i,"C0");
    }
    auto one=gnle10::read_grounded((dir/(stem(0)+".ggr")).string()),two=gnle10::read_grounded((dir/(stem(1)+".ggr")).string());
    controls(dir,one,two);chk(pending_test,"indeterminate pending boundary test: no eligible scout intent");
    {std::ofstream m(dir/"producer.pid");m<<::getpid()<<"\n";m.close();chk(bool(m),"cannot record producer PID");}
    row("{\"type\":\"process_end\",\"role\":\"producer\",\"pid\":",::getpid(),",\"new_actions\":",actions,",\"new_expense\":",charge,
        ",\"max_own_bytes\":",max_own,",\"new_teachers\":0");return 0;
}
int reopen(const fs::path& dir,int i){
    chk(i>=0&&i<cases&&fs::is_directory(dir),"case or run dir invalid");
    startlog(dir/resname(i),1u<<20);U o=owner_id(i),w=world_id(i);
    auto pm=tsv((dir/"producer.pid").string().c_str(),1,1);U old=pm[0][0];
    chk(old>1&&old<=U(std::numeric_limits<pid_t>::max())&&old!=U(::getpid()),"missing/distinct producer PID required");
    errno=0;chk(::kill(static_cast<pid_t>(old),0)==-1&&errno==ESRCH,"producer still present or PID already reused");
    row("{\"type\":\"process\",\"role\":\"fresh_resume\",\"case\":",i,",\"pid\":",::getpid(),",\"ppid\":",::getppid(),
        ",\"prior_pid\":",old,",\"prior_process_absent\":1");
    auto path=dir/(stem(i)+".ggr");const auto original=gnle10::read_grounded(path.string());
    {
        auto g=G::open(original,o,w);
        chk(g->paused()&&!g->decided()&&!g->has_pending()&&g->pack()==original,"reopened C1 not canonical paused cut");
        capture(dir,*g,i,"C1","cut");suffix(dir,*g,i,"C1");
    }
    {
        auto g=G::open_blank_cut(original,o,w);
        chk(g->paused()&&!g->decided()&&!g->has_pending()&&!g->lineage().count&&!g->knowledge().records()&&
            !g->knowledge().confirmed(g->symbol())&&g->knowledge().mask(g->symbol())==63,"C2 retained cognitive target or evidence");
        capture(dir,*g,i,"C2","cut");suffix(dir,*g,i,"C2");
    }
    chk(gnle10::read_grounded(path.string())==original,"C1 specimen changed");
    row("{\"type\":\"process_end\",\"role\":\"fresh_resume\",\"case\":",i,",\"pid\":",::getpid(),",\"new_actions\":",actions,
        ",\"new_expense\":",charge,",\"max_own_bytes\":",max_own,",\"cut_unmodified\":1,\"new_teachers\":0");return 0;
}
} // namespace
int main(int argc,char** argv){
    try{
        if(argc==6&&std::string(argv[1])=="prepare")return prepare(argv[2],argv[3],argv[4],argv[5]);
        if(argc==4&&std::string(argv[1])=="resume"){U i=num(argv[3]);chk(i<16,"case outside batch");return reopen(argv[2],int(i));}
        throw std::runtime_error("usage: gnle10 prepare MAPS.tsv OLD_SYMBOLS.tsv LINEAGE_DIR RUN_DIR | resume RUN_DIR INDEX");
    }catch(const std::exception& e){std::cerr<<"GNLE10 STOP, preserve original artifacts: "<<e.what()<<"\n";return 2;}
}
