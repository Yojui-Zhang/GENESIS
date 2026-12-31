// GNLE-07 evidence harness. Native World, Local Individual, measured fees only.
// No worker fork, teacher, generation on restore, private owner file or network.
#include "joint.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <csignal>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <fcntl.h>
#include <iomanip>
#include <iostream>
#include <memory>
#include <set>
#include <sstream>
#include <string>
#include <system_error>
#include <unistd.h>
#include <vector>
#include <utility>
namespace {
using namespace gnle7;
using gnle3::TerrainWorld;using gnle3::TerrainObs;using gnle3::TerrainCommit;
using gnle::Action;using gnle::State;using gnle3::TerrainLayout;
using U=std::uint64_t;using std::string;namespace fs=std::filesystem;
constexpr U RootOwner=0x474e070000000001ull,RootWorld=0x5744070000000000ull;
constexpr std::size_t MiB=1024*1024;
int paid=0;std::size_t actual_written=0,phase_cap=0;
void ck(bool ok,const string&s){if(!ok)throw std::runtime_error(s);}
U own(int g){ck(g>=0&&g<4,"owner index");return RootOwner+U(g);}
U wid(int stage,int g,int j){return RootWorld+U(stage*100+g*10+j+1);}
U dec(const string&s){U x=0;auto p=std::from_chars(s.data(),s.data()+s.size(),x);ck(!s.empty()&&p.ec==std::errc{}&&p.ptr==s.data()+s.size(),"unsigned decimal");return x;}
void bill(std::size_t n){ck(actual_written<=phase_cap&&n<=phase_cap-actual_written,"phase originals cap");actual_written+=n;}
string path(const string&d,const string&k,int id,const string&ext){std::ostringstream s;s<<d<<'/'<<k<<'-'<<std::setfill('0')<<std::setw(2)<<id<<ext;return s.str();}
string jstr(const string&s){std::ostringstream z;z<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')z<<'\\'<<c;else if(c<32)z<<' ';else z<<c;}z<<'"';return z.str();}
void log(const string&route,int id,const string&event){
    std::ostringstream s;s<<"{\"route\":"<<jstr(route)<<",\"case\":"<<id<<",\"pid\":"<<::getpid()<<",\"event\":"<<event<<'}';
    auto line=s.str();bill(line.size()+1);std::cout<<line<<'\n'<<std::flush;ck(bool(std::cout),"stdout write");
}
struct Output{
    std::FILE* f=nullptr;
    explicit Output(const string&p){int fd=::open(p.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(fd<0)throw std::system_error(errno,std::generic_category(),"create "+p);
        f=::fdopen(fd,"w");if(!f){int e=errno;::close(fd);throw std::system_error(e,std::generic_category(),"fdopen");}}
    Output(const Output&)=delete;Output&operator=(const Output&)=delete;
    ~Output(){if(f)std::fclose(f);}
    void put(const string&s){bill(s.size()+1);ck(std::fwrite(s.data(),1,s.size(),f)==s.size()&&std::fputc('\n',f)!=EOF&&std::fflush(f)==0,"evidence write");}
};
void once(const string&p,const string&s){Output f(p);f.put(s);}
string read_text(const string&p,std::size_t cap=4*MiB){
    std::ifstream f(p,std::ios::binary);ck(bool(f),"missing "+p);string s;char buf[4096];
    while(f){f.read(buf,sizeof buf);auto n=std::size_t(f.gcount());ck(s.size()<=cap&&n<=cap-s.size(),"evidence input cap");s.append(buf,n);}
    ck(f.eof(),"evidence input");return s;
}
std::vector<U> ints(const string&line,std::size_t width){std::istringstream s(line);std::vector<U>v;string t;while(s>>t){ck(v.size()<width,"extra field");v.push_back(dec(t));}ck(v.size()==width,"field width");return v;}
int cell(gnle::Cell x,int s){return (((x.wall+1)*3+x.station)*3+x.object)*4+s+1;}
string obs(const TerrainObs&o){const auto&b=o.base;std::ostringstream z;
    z<<'['<<b.dir<<','<<b.initial_dir<<','<<b.holding<<','<<b.remaining<<','<<int(b.task)<<','<<b.target_object<<','<<b.target_station<<",[";
    for(std::size_t i=0;i<25;++i){if(i)z<<',';z<<cell(b.cells[i],o.surface[i]);}z<<"]]";return z.str();}
string layout(const TerrainLayout&l){const auto&b=l.base;std::ostringstream z;
    z<<'['<<b.n<<','<<b.start.x<<','<<b.start.y<<','<<b.dir<<','<<int(b.task)<<','<<b.target_object<<','<<b.target_station<<",[";
    for(std::size_t i=0;i<b.cells.size();++i){if(i)z<<',';z<<cell(b.cells[i],l.surface[i]);}z<<"]]";return z.str();}
string law_text(const gnle3::Law&l){std::ostringstream z;z<<'[';for(int h=0;h<2;++h)for(int s=0;s<3;++s){if(h||s)z<<',';z<<l[h][s];}z<<']';return z.str();}
string pose(const State&s){std::ostringstream z;z<<'['<<s.pos.x<<','<<s.pos.y<<','<<s.dir<<','<<s.holding<<','<<s.steps<<','<<int(s.success)<<','<<int(s.terminal)<<']';return z.str();}
string objects(const State&s){std::ostringstream z;z<<'[';bool first=true;for(std::size_t i=0;i<s.layout.cells.size();++i){int v=s.layout.cells[i].object;if(v){if(!first)z<<',';first=false;z<<'['<<i<<','<<v<<']';}}z<<']';return z.str();}
string mem(const Individual&a){auto p=a.relative_pos();std::ostringstream z;z<<"{\"life\":["<<a.lifetime_steps()<<','<<a.lifetime_entries()<<"],\"rp\":["<<p.x<<','<<p.y<<"],\"knowncells\":"<<a.known_cells()<<",\"nav\":"<<a.nav_fingerprint()<<",\"model\":"<<a.cost_fingerprint()<<",\"resident\":"<<a.private_bytes()<<",\"bins\":[";
    for(int h=0;h<2;++h){for(int t=0;t<3;++t){if(h||t)z<<',';z<<'['<<a.samples(t,h)<<','<<int(a.known(t,h))<<','<<a.predict(t,h)<<']';}}z<<"]}";return z.str();}
string commit(const TerrainCommit&c){std::ostringstream z;z<<'['<<c.base.owner<<','<<c.base.step<<','<<c.base.observation<<','<<int(c.base.action)<<','<<c.observation<<']';return z.str();}
bool same(const gnle::Commit&a,const gnle::Commit&b){return a.owner==b.owner&&a.step==b.step&&a.action==b.action&&a.observation==b.observation;}
struct Row{int step=0,action=0,x=0,y=0,dir=0,hand=0,surface=-1,known=0,twice_price=0,moved=0,price=0,total=0,success=0,terminal=0;U ob=0;};
struct Tail{std::vector<Row> v;int final_cost=0,success=0;};
string rowline(const Row&r){std::ostringstream z;z<<r.step<<' '<<r.action<<' '<<r.x<<' '<<r.y<<' '<<r.dir<<' '<<r.hand<<' '<<r.surface+1<<' '<<r.known<<' '<<r.twice_price<<' '<<r.moved<<' '<<r.price<<' '<<r.total<<' '<<r.success<<' '<<r.terminal<<' '<<r.ob;return z.str();}
Tail read_tail(const string&p){Tail t;std::istringstream f(read_text(p,64*1024));string s;
    while(std::getline(f,s)){auto v=ints(s,15);Row r{int(v[0]),int(v[1]),int(v[2]),int(v[3]),int(v[4]),int(v[5]),int(v[6])-1,int(v[7]),int(v[8]),int(v[9]),int(v[10]),int(v[11]),int(v[12]),int(v[13]),v[14]};ck(r.price>=1&&r.price<=6&&t.v.size()<128,"tail rows");t.v.push_back(r);}
    ck(!t.v.empty()&&t.v.back().terminal,"missing terminal tail");t.final_cost=t.v.back().total;t.success=t.v.back().success;return t;}
struct Track{
    string route;int id;std::unique_ptr<Output> trace,tab;
    Track(string n,int i,const string&d,bool keep):route(std::move(n)),id(i){
        if(keep){trace=std::make_unique<Output>(path(d,route,id,".jsonl"));tab=std::make_unique<Output>(path(d,route,id,".rows"));}}
    void emit(const string&s){if(trace)trace->put(s);log(route,id,s);}
};
struct Applied{Row row;bool pickup;};
Applied act(TerrainWorld&w,Individual&a,bool train,Track&out){
    ck(!a.terminal()&&!a.pending()&&a.step()<128&&paid<16384,"native action bound");
    auto before=w.state();auto op=w.observe();auto pub=obs(op);auto pre=a.lifetime_steps();
    ck(obs(a.observation())==pub,"actor perception before decide");int oldcost=w.total_cost();
    int terrain=op.surface[17],h=!!op.base.holding;
    int k=terrain>=0?int(a.known(terrain,h)):0,p2=terrain>=0?int(2*a.predict(terrain,h)):0;
    auto m=mem(a);auto c=a.decide(op,train);
    ck(a.pending()&&c.base.owner==a.owner()&&c.base.step==before.steps&&c.base.observation==gnle::obs_hash(op.base)&&c.observation==gnle3::obs_hash(op),"unmatched commitment");
    std::ostringstream q;q<<"{\"k\":\"commit\",\"world\":"<<a.world_id()<<",\"c\":"<<commit(c)<<",\"obs\":"<<pub<<",\"pose\":"<<pose(before)<<",\"objects\":"<<objects(before)<<",\"total\":"<<oldcost<<",\"mem\":"<<m<<",\"front\":["<<terrain<<','<<h<<','<<k<<','<<p2<<"]}";out.emit(q.str());
    // Actual native call occurs only after the committed row has flushed.
    ++paid;auto r=w.apply(c);
    ck(r.base.accepted&&same(r.base.commit,c.base)&&same(r.commit.base,c.base)&&r.commit.observation==c.observation,"unmatched native receipt");
    auto after=w.state();auto np=obs(r.next);
    ck(r.cost>=1&&r.cost<=6&&r.total==oldcost+r.cost&&r.total==w.total_cost()&&after.steps==before.steps+1&&r.base.terminal==after.terminal&&r.base.success==after.success&&np==obs(w.observe())&&np==obs(TerrainObs{r.base.next,r.next.surface}),"receipt state mismatch");
    ck(r.base.moved==(before.pos.x!=after.pos.x||before.pos.y!=after.pos.y),"receipt pose mismatch");
    if(r.base.moved)ck(c.base.action==Action::Forward&&terrain>=0&&terrain==r.next.surface[12],"not an actual forward entry");
    a.confirm(r);validate_pair(w,a);ck(!a.pending()&&a.lifetime_steps()==pre+1&&a.private_bytes()<=65536,"actor post receipt");
    Row rr{before.steps,int(c.base.action),before.pos.x,before.pos.y,before.dir,h,terrain,k,p2,int(r.base.moved),r.cost,r.total,int(after.success),int(after.terminal),c.observation};
    std::ostringstream v;v<<"{\"k\":\"receipt\",\"world\":"<<a.world_id()<<",\"c\":"<<commit(r.commit)<<",\"base_c\":["<<r.base.commit.owner<<','<<r.base.commit.step<<','<<r.base.commit.observation<<','<<int(r.base.commit.action)<<"],\"accepted\":1,\"moved\":"<<int(r.base.moved)<<",\"cost\":"<<r.cost<<",\"total\":"<<r.total<<",\"obs\":"<<np<<",\"pose\":"<<pose(after)<<",\"objects\":"<<objects(after)<<",\"mem\":"<<mem(a)<<"}";out.emit(v.str());
    if(out.tab)out.tab->put(rowline(rr));
    bool pick=c.base.action==Action::Pick&&before.holding==0&&after.holding==after.layout.target_object&&after.holding!=0&&!after.terminal&&!after.success;
    return {rr,pick};
}
Tail tail(TerrainWorld&w,Individual&a,Track&t){Tail out;while(!a.terminal())out.v.push_back(act(w,a,false,t).row);ck(!out.v.empty(),"empty cut continuation");out.final_cost=w.total_cost();out.success=a.success();return out;}
struct Map{int stage,g,n;U seed;TerrainLayout board;};
std::vector<Map> seeds(const string&p){
    std::ifstream f(p);ck(bool(f),"seed manifest");std::vector<Map> all;std::set<U> used;std::set<string> shape;
    for(int stage:{1,2})for(int g=0;g<4;++g)for(int j=0;j<(stage==1?8:4);++j){
        string s;ck(bool(std::getline(f,s)),"short manifest");auto v=ints(s,4);
        ck(v[0]==U(stage)&&v[1]==U(g)&&v[2]==U(j)&&used.insert(v[3]).second,"manifest order/uniqueness");auto b=gnle3::generate(gnle::Task::Carry,v[3]);
        ck(gnle3::legal(b)&&shape.insert(layout(b)).second,"layout legal+unique");all.push_back({stage,g,j,v[3],std::move(b)});
    }string extra;ck(!std::getline(f,extra)&&f.eof(),"trailing manifest");return all;
}
void start(const Map&m,TerrainWorld&w,Individual&a){
    auto world=wid(m.stage,m.g,m.n);w.bind_world_id(world);a.begin_world(world,w.observe());validate_pair(w,a);
    std::ostringstream z;z<<"{\"k\":\"initial\",\"stage\":"<<m.stage<<",\"g\":"<<m.g<<",\"n\":"<<m.n<<",\"seed\":"<<m.seed<<",\"owner\":"<<a.owner()<<",\"world\":"<<world<<",\"layout\":"<<layout(m.board)<<",\"law\":"<<law_text(gnle3::law(m.g))<<",\"mem\":"<<mem(a)<<"}";log("initial",m.stage==1?8*m.g+m.n:4*m.g+m.n,z.str());
}
void save_new(const string&p,const TerrainWorld&w,const Individual&a){
    ck(!fs::exists(p)&&!fs::exists(p+".new"),"existing original");auto bytes=pack_joint(w,a);bill(bytes.size());save_joint(p,w,a);ck(read_joint_file(p)==bytes,"joint save/read bytes");
}

void bytes_new(const string&p,const Bytes&b){ck(!fs::exists(p)&&!fs::exists(p+".new"),"existing fixture");bill(b.size());atomic_bytes(p,b);ck(read_joint_file(p)==b,"fixture write");}
U word(const Bytes&b,std::size_t at,int n){ck(at<=b.size()&&std::size_t(n)<=b.size()-at,"fixture read range");U v=0;for(int i=0;i<n;++i)v|=U(b[at+i])<<(8*i);return v;}
void setword(Bytes&b,std::size_t at,int n,U x){ck(at<=b.size()&&std::size_t(n)<=b.size()-at,"fixture edit range");for(int i=0;i<n;++i)b[at+i]=std::uint8_t(x>>(8*i));}
bool checksum_ok(const Bytes&b){return b.size()>=8&&word(b,b.size()-8,8)==checksum(Bytes(b.begin(),b.end()-8));}
void reseal(Bytes&b){auto z=checksum(Bytes(b.begin(),b.end()-8));setword(b,b.size()-8,8,z);ck(checksum_ok(b),"fixture checksum");}
void negatives(const string&d,int id,const TerrainWorld&cutworld,const Individual&cutactor,const TerrainWorld&endworld,const Individual&endactor){
    const auto cut=read_joint_file(path(d,"cut",id,".bin")),end=pack_joint(endworld,endactor);ck(cut==pack_joint(cutworld,cutactor)&&cut!=end,"fixture provenance");
    const std::array<string,4> labels{{"truncated","world-binding","missing-held-object","inconsistent-expense"}};
    const std::array<string,4> causes{{"joint corruption checksum","world version or binding mismatch","invalid native pose, held/current inventory or terminal state","step, entry count or movement charge contradiction"}};
    for(int n=0;n<4;++n){Bytes b=cut;const auto t=JointHeader;
        if(n==0)b.resize(b.size()-1);
        if(n==1)setword(b,t+4,8,word(b,t+4,8)^1ull);
        if(n==2){auto dim=word(b,t+76,4);auto pos=t+116+4*dim*dim;ck(word(b,pos,4)==U(cutactor.observation().base.target_object),"not a held target");setword(b,pos,4,0);}
        if(n==3)setword(b,t+20,4,word(b,t+20,4)+1);
        if(n)reseal(b);
        auto file=path(d,"negative-"+labels[n],id,".bin");bytes_new(file,b);
        string why;try{auto invalid=unpack_joint(read_joint_file(file),cutactor.owner(),cutactor.world_id());(void)invalid;}catch(const std::runtime_error&e){why=e.what();}catch(const std::invalid_argument&e){why=e.what();}
        log("negative",id,"{\"k\":\"reject\",\"type\":"+jstr(labels[n])+",\"checksum_valid\":"+std::to_string(checksum_ok(b))+",\"reason\":"+jstr(why)+",\"bytes\":"+std::to_string(b.size())+"}");
        ck(why==causes[n]&&(n==0||checksum_ok(b)),"wrong rejection stage "+labels[n]);
    }
    const auto p=path(d,"negative-pending-prior",id,".bin");bytes_new(p,cut);Individual a=cutactor;auto pending=a.decide(cutworld.observe(),false);
    ck(a.pending()&&pending.base.step==cutactor.step(),"missing isolated pending");
    string why;try{save_joint(p,cutworld,a);}catch(const std::exception&e){why=e.what();}
    ck(why=="pending action is not a save boundary"&&read_joint_file(p)==cut&&!fs::exists(p+".new"),"pending guard/prior preservation");
    log("negative",id,"{\"k\":\"reject\",\"type\":\"pending\",\"proposed_only\":"+commit(pending)+",\"native_apply_calls\":0,\"prior_intact\":1,\"reason\":"+jstr(why)+"}");
    const auto atom=path(d,"negative-atomic-prior",id,".bin");bytes_new(atom,cut);Bytes marker{'o','c','c','u','p','i','e','d'};bytes_new(atom+".new",marker);int code=0;
    try{save_joint(atom,endworld,endactor);}catch(const std::system_error&e){code=e.code().value();}
    ck(code==EEXIST&&read_joint_file(atom)==cut&&read_joint_file(atom+".new")==marker,"atomic staging guard/prior preservation");
    ck(read_joint_file(path(d,"cut",id,".bin"))==cut,"official cut modified");
    log("negative",id,"{\"k\":\"reject\",\"type\":\"exclusive-stage-collision\",\"errno\":"+std::to_string(code)+",\"attempted_distinct_end\":1,\"prior_intact\":1,\"staging_intact\":1}");
}
void cut_description(const string&t,int i,const TerrainWorld&w,const Individual&a,std::size_t bytes,U sum){
    std::ostringstream z;z<<"{\"k\":\"boundary\",\"owner\":"<<a.owner()<<",\"world\":"<<a.world_id()<<",\"pose\":"<<pose(w.state())<<",\"objects\":"<<objects(w.state())<<",\"total\":"<<w.total_cost()<<",\"obs\":"<<obs(w.observe())<<",\"mem\":"<<mem(a)<<",\"joint_bytes\":"<<bytes<<",\"joint_checksum\":"<<sum<<"}";log(t,i,z.str());
}
int prepare(const string&seedfile,const string&d){
    phase_cap=30*MiB;ck(fs::is_directory(d)&&fs::is_empty(d),"prepare needs fresh empty output directory");
    const auto ms=seeds(seedfile);once(d+"/producer.pid",std::to_string(::getpid()));int negative_count=0,eligible=0,train_actions=0;
    bool all_covered=true;std::array<Individual,4> a{{Individual(own(0)),Individual(own(1)),Individual(own(2)),Individual(own(3))}};
    for(const auto&m:ms){if(m.stage!=1)continue;auto&owner=a[m.g];TerrainWorld world(m.board,gnle3::law(m.g),owner.owner());
        start(m,world,owner);Track t("train",8*m.g+m.n,d,false);
        while(!owner.terminal())act(world,owner,true,t);
        if(m.n==7){bool covered=true;for(int h=0;h<2;++h)for(int s=0;s<3;++s)covered=covered&&owner.known(s,h)&&owner.samples(s,h)>0;
            all_covered=all_covered&&covered;save_new(path(d,"learned",m.g,".bin"),world,owner);
            log("train-final",m.g,"{\"k\":\"coverage\",\"all_six\":"+std::to_string(covered)+",\"mem\":"+mem(owner)+"}");}
    }train_actions=paid;ck(all_covered,"missing real acquisition, cohort stops without redraw");
    for(const auto&m:ms){if(m.stage!=2)continue;int id=4*m.g+m.n;auto&owner=a[m.g];TerrainWorld world(m.board,gnle3::law(m.g),owner.owner());start(m,world,owner);
        Track pre("prefix",id,d,false);bool found=false;
        while(!owner.terminal()&&!found)found=act(world,owner,false,pre).pickup;
        if(!found){once(path(d,"missing",id,".txt"),"no_nonterminal_target_pick");log("prefix",id,"{\"k\":\"no_legal_cut\"}");continue;}
        ++eligible;const auto cp=path(d,"cut",id,".bin");save_new(cp,world,owner);auto original=read_joint_file(cp);
        cut_description("cut",id,world,owner,original.size(),checksum(original));const int cutstep=owner.step(),cutcost=owner.world_cost();
        // Snapshot one live semantic frontier. C0 retains original references; C2 receives
        // independent copies, only the learned six-bin model ablated, not a second deployment.
        auto fixedworld=world;auto fixedowner=owner;auto c2world=world;auto c2=owner.unknown_cost_control();
        validate_pair(c2world,c2);ck(c2world.export_state(c2world.world_id())==world.export_state(world.world_id()),"C2 physical cut drift");ck(c2.is_control()&&c2.nav_fingerprint()==owner.nav_fingerprint()&&c2.known_cells()==owner.known_cells()&&c2.lifetime_steps()==owner.lifetime_steps()&&c2.lifetime_entries()==owner.lifetime_entries(),"C2 cut drift");
        for(int h=0;h<2;++h)for(int s=0;s<3;++s)ck(c2.samples(s,h)==0&&!c2.known(s,h)&&c2.predict(s,h)==3.5&&owner.known(s,h),"not blank cost C2/learned C0");
        cut_description("C2-cut",id,c2world,c2,0,0);
        Track t0("C0",id,d,true);auto b=tail(world,owner,t0);save_new(path(d,"end",id,".bin"),world,owner);
        auto eb=pack_joint(world,owner);cut_description("C0-end",id,world,owner,eb.size(),checksum(eb));
        Track t2("C2",id,d,true);auto ctl=tail(c2world,c2,t2);cut_description("C2-end",id,c2world,c2,0,0);
        ck(int(b.v.size())+cutstep==owner.step()&&int(ctl.v.size())+cutstep==c2.step()&&read_joint_file(cp)==original,"suffix/reset drift");
        if(!negative_count){negatives(d,id,fixedworld,fixedowner,world,owner);negative_count=6;once(d+"/negative.case",std::to_string(id));}
        std::ostringstream z;z<<"{\"k\":\"prepare_case\",\"cut\":["<<cutstep<<','<<cutcost<<"],\"suffix_actions\":["<<b.v.size()<<','<<ctl.v.size()<<"],\"final_costs\":["<<b.final_cost<<','<<ctl.final_cost<<"],\"success\":["<<b.success<<','<<ctl.success<<"]}";log("prepare",id,z.str());
    }
    ck(paid<=32*128+16*2*128,"producer action ceiling");
    once(d+"/prepare.total",std::to_string(paid)+" "+std::to_string(train_actions)+" "+std::to_string(eligible)+" "+std::to_string(negative_count));
    log("prepare",-1,"{\"k\":\"complete\",\"paid\":"+std::to_string(paid)+",\"training_paid\":"+std::to_string(train_actions)+",\"cuts\":"+std::to_string(eligible)+",\"negatives\":"+std::to_string(negative_count)+"}");return 0;
}
struct DS{int pred=0,shared=0,cutfront=0,anyaction=0,firstaction=0,relearn=0;int first_diff_step=-1;};
DS compare(const Tail&c1,const Tail&c2,const TerrainObs&cut,int id){
    DS d;auto n=std::min(c1.v.size(),c2.v.size());ck(n,"empty suffix comparison");
    d.firstaction=c1.v.front().action!=c2.v.front().action;bool common=true;
    for(std::size_t k=0;k<n;++k){auto&a=c1.v[k];auto&b=c2.v[k];if(common)ck(a.step==b.step&&a.x==b.x&&a.y==b.y&&a.dir==b.dir&&a.hand==b.hand&&a.ob==b.ob,"same-action physical prefix differs");
        if(a.action!=b.action){d.anyaction=1;if(d.first_diff_step<0)d.first_diff_step=a.step;common=false;}
        if(common&&a.moved&&b.moved&&a.surface==b.surface&&a.hand==b.hand&&a.known&&!b.known&&a.twice_price==2*a.price&&b.price==a.price&&b.twice_price!=2*b.price)d.shared=1;
    }
    if(c1.v.size()!=c2.v.size())ck(d.anyaction,"different lengths without prior chosen action divergence");
    for(const auto&b:c2.v)if(b.moved&&!b.known)++d.relearn;
    // Only actual accepted entries (not six hypothetical table values). Different
    // routes may hit the same stable price context at different times; label that.
    for(auto&a:c1.v)for(auto&b:c2.v){if(!a.moved||!b.moved||a.surface!=b.surface||a.hand!=b.hand||!a.known||b.known||a.price!=b.price||a.twice_price!=2*a.price||b.twice_price==2*b.price||a.twice_price==b.twice_price)continue;
        if(!d.pred){std::ostringstream z;z<<"{\"k\":\"first_matched_paid_context\",\"C1_step\":"<<a.step<<",\"C2_step\":"<<b.step<<",\"context\":["<<a.surface<<','<<a.hand<<"],\"twice_price\":["<<a.twice_price<<','<<b.twice_price<<"],\"true_cost\":"<<a.price<<"}";log("compare",id,z.str());}
        d.pred=1;if(a.surface==cut.surface[17]&&a.hand==int(cut.base.holding!=0))d.cutfront=1;
    }return d;
}
int resume(const string&d,int id){
    phase_cap=MiB+MiB/2;auto producer=ints(read_text(d+"/producer.pid",64),1)[0];ck(producer>0&&producer<=0x7fffffffull&&producer!=U(::getpid()),"not a fresh PID");
    errno=0;ck(::kill(static_cast<pid_t>(producer),0)==-1&&errno==ESRCH,"producer still present/unverifiable");
    ck(!fs::exists(path(d,"verdict",id,".txt")),"case already resumed");
    const auto cp=path(d,"cut",id,".bin");if(!fs::exists(cp)){
        ck(fs::exists(path(d,"missing",id,".txt")),"undocumented missing cut");once(path(d,"no-resume",id,".txt"),std::to_string(::getpid()));log("resume",id,"{\"k\":\"missing_cut_no_action\"}");return 0;}
    auto data=read_joint_file(cp);auto expected_owner=own(id/4),expected_world=wid(2,id/4,id%4);
    auto pair=unpack_joint(data,expected_owner,expected_world);auto&w=pair.world;auto&a=pair.individual;const auto cutobs=w.observe();
    ck(a.step()>0&&!a.terminal()&&!a.success()&&cutobs.base.holding==cutobs.base.target_object&&cutobs.base.holding>0&&paid==0,"not a paid target holding cut");
    const auto cutstep=a.step(),cutcost=w.total_cost();ck(pack_joint(w,a)==data,"cut canonical mismatch");cut_description("C1-restore",id,w,a,data.size(),checksum(data));
    Track t("C1",id,d,true);auto one=tail(w,a,t);save_new(path(d,"restored-end",id,".bin"),w,a);
    auto eb=pack_joint(w,a);cut_description("C1-end",id,w,a,eb.size(),checksum(eb));
    // No C0/C2 outcome, trace, seed, layout generator or teacher was read
    // anywhere in the fresh continuation above; comparison begins only here.
    ck(int(one.v.size())==paid&&paid+cutstep==a.step()&&paid<=128&&read_joint_file(cp)==data,"restore charged actions");
    const bool trace_equal=read_text(path(d,"C0",id,".jsonl"))==read_text(path(d,"C1",id,".jsonl"));
    const bool rows_equal=read_text(path(d,"C0",id,".rows"))==read_text(path(d,"C1",id,".rows"));
    const bool exact_end=eb==read_joint_file(path(d,"end",id,".bin"));const int C=trace_equal&&rows_equal&&exact_end;
    auto ctl=read_tail(path(d,"C2",id,".rows"));auto ds=compare(one,ctl,cutobs,id);
    std::ostringstream z;z<<"{\"k\":\"verdict\",\"A\":1,\"B\":1,\"C\":"<<C<<",\"same_raw_trace\":"<<trace_equal<<",\"same_paid_rows\":"<<rows_equal<<",\"same_final_bytes\":"<<exact_end<<",\"matched_prediction\":"<<ds.pred<<",\"shared_prediction\":"<<ds.shared<<",\"cutfront_prediction\":"<<ds.cutfront<<",\"action_diff\":"<<ds.anyaction<<",\"first_action_diff\":"<<ds.firstaction<<",\"first_diff_step\":"<<ds.first_diff_step<<",\"C2_relearn\":"<<ds.relearn<<",\"producer_pid\":"<<producer<<",\"cut_step_cost\":["<<cutstep<<','<<cutcost<<"],\"postcut_paid\":["<<one.v.size()<<','<<ctl.v.size()<<"],\"postcut_cost\":["<<one.final_cost-cutcost<<','<<ctl.final_cost-cutcost<<"],\"success\":["<<one.success<<','<<ctl.success<<"]}";log("verdict",id,z.str());
    std::ostringstream meta;meta<<1<<' '<<1<<' '<<C<<' '<<ds.pred<<' '<<ds.anyaction<<' '<<ds.shared<<' '<<ds.cutfront<<' '<<ds.firstaction<<' '<<ds.relearn<<' '<<paid<<' '<<one.final_cost<<' '<<ctl.final_cost<<' '<<one.success<<' '<<ctl.success<<' '<<::getpid();
    once(path(d,"verdict",id,".txt"),meta.str());ck(C,"C0/C1 semantic continuation differs");return 0;
}
int summarize(const string&d){
    phase_cap=MiB;auto p=ints(read_text(d+"/prepare.total",512),4);int a=0,b=0,c=0,dp=0,da=0,ds=0,df=0,di=0,re=0,cheaper=0,ties=0,dearer=0,win1=0,win2=0;U actions=p[0],c1_actions=0;
    auto producer=ints(read_text(d+"/producer.pid",64),1)[0];std::set<U> pids{producer};int missing=0;
    for(int j=0;j<16;++j){auto f=path(d,"verdict",j,".txt");if(!fs::exists(f)){auto blank=ints(read_text(path(d,"no-resume",j,".txt"),64),1)[0];ck(pids.insert(blank).second,"reused resume PID");++missing;continue;}
        auto v=ints(read_text(f,512),15);ck(pids.insert(v[14]).second,"reused resume PID");a+=int(v[0]);b+=int(v[1]);c+=int(v[2]);dp+=int(v[3]);da+=int(v[4]);ds+=int(v[5]);df+=int(v[6]);di+=int(v[7]);re+=int(v[8]);c1_actions+=v[9];cheaper+=v[10]<v[11];ties+=v[10]==v[11];dearer+=v[10]>v[11];win1+=int(v[12]);win2+=int(v[13]);}
    actions+=c1_actions;ck(p[2]==U(16-missing)&&actions<=16384&&actions<=10240&&pids.size()==17,"campaign resources/outcomes");
    const bool ABC=a==16&&b==16&&c==16&&p[3]==6;const bool D=dp>=8&&da>=4;
    std::ostringstream z;z<<"{\"k\":\"summary\",\"A\":"<<a<<",\"B\":"<<b<<",\"C\":"<<c<<",\"cases\":16,\"missing\":"<<missing<<",\"six_negatives\":"<<p[3]<<",\"engineering\":"<<jstr(ABC?"PASS":"NOT_PASS")<<",\"matched_prediction\":"<<dp<<",\"shared_prediction\":"<<ds<<",\"cutfront_prediction\":"<<df<<",\"any_action_difference\":"<<da<<",\"first_action_difference\":"<<di<<",\"D\":"<<jstr(D?"DECISION_DISCRIMINATION":"INSUFFICIENT_MEMORY_ACTION_DISCRIMINATION")<<",\"C1_vs_C2_cost_lower_equal_higher\":["<<cheaper<<','<<ties<<','<<dearer<<"],\"success_C1_C2\":["<<win1<<','<<win2<<"],\"C2_entries_relearnt\":"<<re<<",\"training_actions\":"<<p[1]<<",\"producer_paid\":"<<p[0]<<",\"fresh_pid_paid\":"<<c1_actions<<",\"actual_paid\":"<<actions<<",\"native_pids\":"<<pids.size()<<"}";once(d+"/summary.json",z.str());log("summary",-1,z.str());return 0;
}
}
int main(int argc,char**argv){
    try{if(argc==4&&string(argv[1])=="prepare")return prepare(argv[2],argv[3]);if(argc==4&&string(argv[1])=="resume"){auto id=dec(argv[3]);ck(id<16,"case index");return resume(argv[2],int(id));}if(argc==3&&string(argv[1])=="summarize")return summarize(argv[2]);throw std::runtime_error("CLI: prepare SEEDS.tsv OUTDIR | resume OUTDIR CASE | summarize OUTDIR");}
    catch(const std::exception&e){std::cerr<<"STOP pid="<<::getpid()<<" native_calls="<<paid<<" original_bytes_charged="<<actual_written<<" reason="<<e.what()<<'\n';return 2;}
}

