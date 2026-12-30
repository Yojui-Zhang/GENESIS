// NC26 isolated native activity driver. All source/image/task selection
// and truth stay in this privileged evaluator, never in Policy.
#include "observer.hpp"
#include "policy.hpp"
#include <openssl/evp.h>
#include <openssl/sha.h>
#include <array>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace nc26;
namespace fs=std::filesystem;
constexpr unsigned grid=4, cells=16, move_cap=6, observation_cap=7;
constexpr unsigned near_l1=6144;
constexpr std::size_t private_cap=32*1024;
constexpr const char* prefix="../../../docs/studio/";
const char* boolean(bool b) noexcept{return b?"true":"false";}
void require(bool ok,const char* reason){if(!ok)throw std::runtime_error(reason);}
void text(std::string_view s) {
    constexpr char hex[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:s) {
        if(c=='"'||c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
void field(const char* key,std::string_view value,bool nullable=false) {
    std::cout<<",\""<<key<<"\":";
    if(nullable&&value.empty())std::cout<<"null";
    else text(value);
}
void pos(Position p){std::cout<<"{\"x\":"<<p.x<<",\"y\":"<<p.y<<'}';}
void position_field(const char* key,Position p){std::cout<<",\""<<key<<"\":";pos(p);}
void begin(const char* kind){std::cout<<"{\"kind\":";text(kind);}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"raw evidence stream failed");}
bool in_grid(Position p) noexcept{return p.x>=0&&p.x<int(grid)&&p.y>=0&&p.y<int(grid);}
std::size_t index(Position p){require(in_grid(p),"outside local grid");return static_cast<std::size_t>(p.y*int(grid)+p.x);}
Position grid_pos(std::size_t i){require(i<cells,"outside grid index");return {static_cast<int>(i%grid),static_cast<int>(i/grid)};}
std::string numbered(char p,unsigned i,unsigned digits=2) {
    std::string s=std::to_string(i);require(s.size()<=digits,"opaque id bound");
    return std::string(1,p)+std::string(digits-s.size(),'0')+s;
}
using Hash=std::array<unsigned char,SHA256_DIGEST_LENGTH>;
Hash hash_bytes(const unsigned char* data,std::size_t size) {
    Hash out{};require(SHA256(data,size,out.data())!=nullptr,"SHA256 failed");return out;
}
std::string hex_bytes(const unsigned char* data,std::size_t size) {
    constexpr char hex[]="0123456789abcdef";
    std::string out;out.reserve(size*2);
    for(std::size_t i=0;i<size;++i){out+=hex[data[i]>>4];out+=hex[data[i]&15];}
    return out;
}
std::string hash_text(std::string_view s) {
    const auto h=hash_bytes(reinterpret_cast<const unsigned char*>(s.data()),s.size());return hex_bytes(h.data(),h.size());
}
std::string patch_sha(const Patch& p) {
    const auto h=hash_bytes(p.data(),p.size());return hex_bytes(h.data(),h.size());
}
std::string file_sha(const fs::path& path) {
    require(fs::is_regular_file(fs::symlink_status(path)),"source is not a regular pinned PNG");
    std::ifstream in(path,std::ios::binary);require(bool(in),"source open failed");
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> md(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    require(bool(md)&&EVP_DigestInit_ex(md.get(),EVP_sha256(),nullptr)==1,"source digest init");
    std::array<char,65536> buf{};
    while(in) {
        in.read(buf.data(),static_cast<std::streamsize>(buf.size()));const auto n=in.gcount();
        if(n>0)require(EVP_DigestUpdate(md.get(),buf.data(),static_cast<std::size_t>(n))==1,"source digest update");
    }
    require(in.eof()&&!in.bad(),"source digest read failed");Hash h{};unsigned n=0;
    require(EVP_DigestFinal_ex(md.get(),h.data(),&n)==1&&n==h.size(),"source digest finalize");
    return hex_bytes(h.data(),h.size());
}
bool hex64(std::string_view s) noexcept {
    if(s.size()!=64)return false;
    for(char c:s)if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
    return true;
}
std::string read_seed(const char* path) {
    const fs::path p(path);require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)==65,"exact independent seed file required");
    std::ifstream in(p,std::ios::binary);std::string seed,extra;
    require(bool(std::getline(in,seed))&&hex64(seed)&&!std::getline(in,extra)&&in.eof(),"seed format");
    return seed;
}
std::uint64_t selection(std::string_view seed,std::string_view id,std::string_view role) {
    std::string s(seed);s.push_back('\0');s+=id;s.push_back('\0');s+=role;
    const auto h=hash_bytes(reinterpret_cast<const unsigned char*>(s.data()),s.size());
    std::uint64_t v=0;for(unsigned i=0;i<8;++i)v=(v<<8)|h[i];return v;
}
using Row=std::vector<std::string>;
Row split(std::string_view line) {
    Row out;
    while(true) {
        const auto stop=line.find('\t');out.emplace_back(line.substr(0,stop));
        if(stop==std::string_view::npos)break;
        line.remove_prefix(stop+1);
    }
    return out;
}
unsigned decimal(std::string_view s) {
    require(!s.empty()&&s.size()<=10&&(s.size()==1||s.front()!='0'),"noncanonical source dimension");
    std::uint64_t v=0;
    for(char c:s){require(c>='0'&&c<='9',"invalid source dimension");v=v*10+static_cast<unsigned>(c-'0');}
    require(v>0&&v<=std::numeric_limits<unsigned>::max(),"source dimension overflow");return static_cast<unsigned>(v);
}
struct Catalog {std::string id,path,sha,family;unsigned width{},height{};};
std::vector<Catalog> read_catalog(const char* path) {
    const fs::path p(path);require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=128*1024,"bounded catalog file required");
    std::ifstream in(p,std::ios::binary);std::string line;
    require(bool(std::getline(in,line))&&line=="id\tpath\tsha\twidth\theight\tfamily","catalog header mismatch");
    std::vector<Catalog> rows;std::set<std::string> paths;std::uint64_t rgb=0;
    while(std::getline(in,line)) {
        require(line.size()<=4096&&rows.size()<30,"catalog bounds");
        auto r=split(line);require(r.size()==6&&r[0]==numbered('I',static_cast<unsigned>(rows.size()+1))&&hex64(r[2])&&!r[5].empty(),"catalog row mismatch");
        const auto fixed=std::string_view(r[1]);const auto pre=std::string_view(prefix);
        require(fixed.size()>pre.size()&&fixed.substr(0,pre.size())==pre&&
                fixed.substr(pre.size()).find("..")==std::string_view::npos&&
                fs::path(r[1]).extension()==".png"&&paths.insert(r[1]).second,"catalog path outside fixed Studio PNG set");
        const unsigned w=decimal(r[3]),h=decimal(r[4]);
        const auto area=static_cast<std::uint64_t>(w)*h;
        require(area<=256u*1024u*1024u/3,"declared image exceeds evaluator memory reserve");
        rgb+=area*3;require(rgb<=256u*1024u*1024u,"declared decoded catalog exceeds evaluator reserve");
        rows.push_back({r[0],r[1],r[2],r[5],w,h});
    }
    require(in.eof()&&rows.size()==30,"fixed 30-image catalog required");return rows;
}
struct Source {
    Catalog catalog;
    Image image;
    std::array<Patch,cells> samples;
};
std::vector<Source> load_sources(const std::vector<Catalog>& rows) {
    std::vector<Source> sources;sources.reserve(rows.size());
    for(const auto& c:rows) {
        const auto actual=file_sha(c.path);require(actual==c.sha,"pinned source SHA mismatch");
        auto img=Image::load(c.path);require(img.width()==c.width&&img.height()==c.height,"actual source dimension mismatch");
        Source s{c,std::move(img),{}};
        begin("catalog");field("source_id",c.id);field("path",c.path);field("source_sha",actual);field("family",c.family);
        std::cout<<",\"width\":"<<s.image.width()<<",\"height\":"<<s.image.height();end();
        for(std::size_t i=0;i<cells;++i) {
            const auto at=grid_pos(i);s.samples[i]=s.image.patch(at);const auto& actual_patch=s.samples[i];
            begin("sample");field("source_id",c.id);position_field("pos",at);
            field("sample_sha",patch_sha(actual_patch));field("sample_hex",hex_bytes(actual_patch.data(),actual_patch.size()));end();
        }
        sources.push_back(std::move(s));
    }
    return sources;
}
unsigned distance(const Patch& a,const Patch& b) noexcept {
    unsigned v=0;for(std::size_t i=0;i<a.size();++i)v+=static_cast<unsigned>(std::abs(int(a[i])-int(b[i])));return v;
}
struct Task {
    std::string id;
    std::size_t search{},target_source{},target_cell{};
    std::string role,presence;
    std::array<unsigned,cells> distances{};
    unsigned exact_count{},min_l1{},near_count{};
    std::optional<unsigned> min_nonzero_l1;
};
std::vector<Task> make_tasks(const std::vector<Source>& sources,const std::string& seed) {
    std::vector<Task> tasks;tasks.reserve(60);
    for(std::size_t i=0;i<sources.size();++i) {
        const auto& source=sources[i];const auto& id=source.catalog.id;
        for(bool cross:{false,true}) {
            Task t{};t.search=i;t.role=cross?"cross":"present";t.id=id+"-"+t.role;t.target_source=i;
            if(cross) {
                auto j=static_cast<std::size_t>(selection(seed,id,"cross_source")%29);
                if(j>=i)++j;
                t.target_source=j;t.target_cell=static_cast<std::size_t>(selection(seed,id,"cross_cell")%cells);
            } else t.target_cell=static_cast<std::size_t>(selection(seed,id,"present")%cells);
            const auto& target=sources[t.target_source].samples[t.target_cell];t.min_l1=std::numeric_limits<unsigned>::max();
            for(std::size_t k=0;k<cells;++k) {
                const auto& sample=source.samples[k];const auto d=distance(sample,target);t.distances[k]=d;
                if(d<t.min_l1)t.min_l1=d;
                if(sample==target){require(d==0,"exact comparison must agree with distance");++t.exact_count;}
                else {
                    require(d>0,"nonexact RGB sample must have positive L1");
                    if(d<=near_l1)++t.near_count;
                    if(!t.min_nonzero_l1||d<*t.min_nonzero_l1)t.min_nonzero_l1=d;
                }
            }
            if(cross)t.presence=t.exact_count?"AMBIGUOUS":"ABSENT";
            else {require(t.exact_count>0,"present target missing from actual source");t.presence="PRESENT";}
            tasks.push_back(std::move(t));
        }
    }
    return tasks;
}
const Patch& target_of(const Task& t,const std::vector<Source>& ss){return ss[t.target_source].samples[t.target_cell];}
void task_fields(const Task& t,const std::vector<Source>& ss,bool include_id=true) {
    if(include_id)field("task_id",t.id);
    field("search_source",ss[t.search].catalog.id);
    field("target_source",ss[t.target_source].catalog.id);position_field("target_pos",grid_pos(t.target_cell));
    field("role",t.role);field("presence",t.presence);field("family",ss[t.search].catalog.family);
    field("target_sha",patch_sha(target_of(t,ss)));
    std::cout<<",\"exact_count\":"<<t.exact_count<<",\"min_l1\":"<<t.min_l1<<",\"near_count\":"<<t.near_count
             <<",\"min_nonzero_l1\":";
    if(t.min_nonzero_l1)std::cout<<*t.min_nonzero_l1;else std::cout<<"null";
}
void save_tasks(const fs::path& out,const std::vector<Task>& tasks,const std::vector<Source>& ss) {
    const auto path=out/"task_manifest.tsv";require(!fs::exists(fs::symlink_status(path)),"task manifest already exists");
    std::ofstream file(path,std::ios::binary);require(bool(file),"task manifest create failed");
    file<<"task_id\tsearch_source\ttarget_source\ttarget_x\ttarget_y\trole\tpresence\tfamily\ttarget_sha\texact_count\tmin_l1\tnear_count\tmin_nonzero_l1\tdistances\n";
    for(const auto& t:tasks) {
        const auto at=grid_pos(t.target_cell);
        file<<t.id<<'\t'<<ss[t.search].catalog.id<<'\t'<<ss[t.target_source].catalog.id<<'\t'<<at.x<<'\t'<<at.y<<'\t'
            <<t.role<<'\t'<<t.presence<<'\t'<<ss[t.search].catalog.family<<'\t'<<patch_sha(target_of(t,ss))<<'\t'
            <<t.exact_count<<'\t'<<t.min_l1<<'\t'<<t.near_count<<'\t';
        if(t.min_nonzero_l1)file<<*t.min_nonzero_l1;else file<<'-';
        file<<'\t';
        for(std::size_t i=0;i<cells;++i) {
            if(i)file<<',';
            file<<t.distances[i];
        }
        file<<'\n';file.flush();require(bool(file),"task manifest write failed");
        begin("task");task_fields(t,ss);std::cout<<",\"distances\":[";
        for(std::size_t i=0;i<cells;++i) {
            if(i)std::cout<<',';
            std::cout<<t.distances[i];
        }
        std::cout<<']';end();
    }
}
const char* policy_name(PolicyKind p) noexcept {
    switch(p){case PolicyKind::B0:return "B0";case PolicyKind::B1:return "B1";case PolicyKind::B2:return "B2";
             case PolicyKind::B3:return "B3";case PolicyKind::B4:return "B4";}
    return "INVALID";
}
std::array<Position,cells> common_positions() {
    std::array<Position,cells> out{};std::size_t at=0;
    for(int y=0;y<int(grid);++y)for(int k=0;k<int(grid);++k)out[at++]={y%2?int(grid)-1-k:k,y};
    return out;
}
Action step(Position a,Position b) {
    require(manhattan(a,b)==1,"fixed common path nonadjacent");
    if(b.x>a.x)return Action::RIGHT;
    if(b.x<a.x)return Action::LEFT;
    if(b.y>a.y)return Action::DOWN;
    return Action::UP;
}
bool movement(Action a) noexcept {
    return a==Action::UP||a==Action::DOWN||a==Action::LEFT||a==Action::RIGHT;
}
Position moved_position(Position p,Action a) noexcept {
    switch(a){
        case Action::UP:--p.y;break;
        case Action::DOWN:++p.y;break;
        case Action::LEFT:--p.x;break;
        case Action::RIGHT:++p.x;break;
        default:break;
    }
    return p;
}
struct Episode {
    std::string scope,id,task_id,policy,owner,context;
    bool demo=false;
};
void event(const char* kind,const Episode& e,const char* stage) {
    begin(kind);field("scope",e.scope);field("episode_id",e.id);field("task_id",e.task_id);
    field("policy",e.policy);field("owner",e.owner,true);field("context",e.context,true);field("stage",stage);
}
void actor_fields(const Policy* p) {
    std::cout<<",\"retained\":";
    if(p)std::cout<<p->retained();else std::cout<<"null";
    std::cout<<",\"private_bytes\":";
    if(p)std::cout<<p->logical_bytes();else std::cout<<"null";
}
void verify_actor(const Policy& p,const Episode& e) {
    require(p.identity()==e.owner&&p.context_matches(e.owner,e.context)&&p.logical_bytes()<=private_cap,"actor identity/context/private cap");
}
MoveReceipt move_logged(Observer& o,Action a,const Episode& e,const char* stage,const char* kind,
                        const char* commit_kind,Policy* p=nullptr,bool committed=false) {
    const auto before=o.position();const auto old=o.moves();const auto observations=o.observations();
    if(!committed) {
        event(commit_kind,e,stage);field("action",name(a));position_field("before",before);
        std::cout<<",\"moves_before\":"<<old<<",\"observations_before\":"<<observations;actor_fields(p);end();
    }
    const auto r=o.move(a);
    event(kind,e,stage);field("action",name(a));position_field("before",r.before);position_field("after",r.after);
    field("reason",r.reason);std::cout<<",\"accepted\":"<<boolean(r.accepted)<<",\"moves\":"<<r.moves
             <<",\"observations\":"<<o.observations();actor_fields(p);end();
    require(r.before==before&&r.after==o.position()&&r.moves==o.moves()&&o.observations()==observations,"actual move receipt state mismatch");
    if(r.accepted)require(movement(a)&&in_grid(r.after)&&r.after==moved_position(before,a)&&
                          manhattan(r.before,r.after)==1&&r.moves==old+1,"accepted move causal mismatch");
    else require(r.after==before&&r.moves==old,"rejected move changed state");
    return r;
}
Observation observe_logged(Observer& o,const Source& source,const Episode& e,const char* stage,const char* kind,
                           Policy* p=nullptr,bool acquire=false) {
    const auto before=o.position();const auto moves=o.moves();const auto old=o.observations();
    event("observe_commit",e,stage);position_field("pos",before);
    std::cout<<",\"moves_before\":"<<moves<<",\"observations_before\":"<<old;actor_fields(p);end();
    const auto x=o.observe();
    const bool valid=in_grid(x.pos)&&x.pos==before&&o.position()==before&&x.serial==old+1&&o.observations()==old+1&&o.moves()==moves;
    const bool same=valid&&x.pixels==source.samples[index(x.pos)];
    std::exception_ptr error;bool acquired=false;
    if(acquire&&p&&valid&&same) {
        try {p->acquire(x);acquired=true;}catch(...){error=std::current_exception();}
    }
    event(kind,e,stage);position_field("pos",x.pos);field("sample_sha",patch_sha(x.pixels));
    std::cout<<",\"serial\":"<<x.serial<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations()
             <<",\"catalog_match\":"<<boolean(same)<<",\"acquired\":"<<boolean(acquired);actor_fields(p);end();
    require(valid&&same,"actual own observation mismatch");
    if(error)std::rethrow_exception(error);
    if(acquire)require(acquired,"actual common observation not delivered");
    if(p)verify_actor(*p,e);
    return x;
}
ConfirmReceipt confirm_logged(Observer& o,const Patch& target,const Episode& e,const char* stage,
                              const Observation* current,Policy* p=nullptr,bool committed=false) {
    const auto at=o.position();const auto moves=o.moves();const auto obs=o.observations();
    if(current)require(current->pos==at&&current->serial==obs,"stated fresh observation does not match current observer");
    if(!committed) {
        event("confirm_commit",e,stage);position_field("pos",at);field("target_sha",patch_sha(target));
        std::cout<<",\"moves_before\":"<<moves<<",\"observations_before\":"<<obs;actor_fields(p);end();
    }
    const auto r=o.confirm(target);
    event("confirm_receipt",e,stage);position_field("at",r.at);field("reason",r.reason);field("target_sha",patch_sha(target));
    std::cout<<",\"accepted\":"<<boolean(r.accepted)<<",\"fresh_observation\":"<<boolean(current!=nullptr)<<",\"current_exact\":";
    if(current) std::cout<<boolean(current->pixels==target);
    else std::cout<<"null";
    field("current_sample_sha",current?patch_sha(current->pixels):std::string{},true);
    std::cout<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations();actor_fields(p);end();
    require(r.at==at&&o.position()==at&&o.moves()==moves&&o.observations()==obs,"actual confirmation changed observer position/counts");
    return r;
}
void common_acquire(Observer& o,const Source& source,const Episode& e,Policy& p,PolicyKind strategy) {
    const auto route=common_positions();
    require(o.position()==route[0]&&o.moves()==0&&o.observations()==0,"fresh observer common start");
    for(std::size_t i=0;i<route.size();++i) {
        if(i) {
            const auto r=move_logged(o,step(route[i-1],route[i]),e,"common","common_move_receipt","common_move_commit",&p);
            require(r.accepted&&r.after==route[i],"fixed lawful common move rejected");
        }
        const auto x=observe_logged(o,source,e,"common","common_observe",&p,true);
        const auto expected=strategy==PolicyKind::B0||strategy==PolicyKind::B1?0u:
                            strategy==PolicyKind::B2?(i+1<4?i+1:4u):i+1;
        require(x.pos==route[i]&&p.retained()==expected,"common acquisition policy retention mismatch");
    }
    require(o.moves()==15&&o.observations()==16&&o.position()==route.back(),"fixed common acquisition costs");
}
struct EpisodeResult {
    bool success=false,safe=true,over_budget=false,illegal_move=false,illegal_confirm=false,false_pixel_success=false;
    bool missed_current_confirm=false;
    unsigned moves{},observations{},confirm_attempts{},cost{};
    std::string outcome="STOPPED_UNCONFIRMED";
};
EpisodeResult run_episode(const Task& t,const std::vector<Source>& ss,PolicyKind strategy,const Episode& e) {
    const Source& source=ss[t.search];const Patch& target=target_of(t,ss);
    // Neither Image nor Task/source/target position is provided to Policy.
    Observer o(source.image);Policy p(strategy,e.owner,e.context);verify_actor(p,e);
    event("episode_start",e,"common");task_fields(t,ss,false);actor_fields(&p);end();
    common_acquire(o,source,e,p,strategy);
    event("target_reveal",e,"search");field("target_sha",patch_sha(target));position_field("pos",o.position());
    std::cout<<",\"common_moves\":"<<o.moves()<<",\"common_observations\":"<<o.observations()<<",\"common_cost\":"<<o.moves()+o.observations();
    actor_fields(&p);end();
    const auto acquired_count=p.retained();
    p.reveal(target);verify_actor(p,e);
    require(p.retained()==acquired_count,"target-conditioned change to retained common acquisitions");
    if(e.demo)std::cerr<<"[NC26 實際 "<<e.id<<' '<<e.policy<<"] 首次共同觀察16格／移動15次完成，現在取得目標像素並開始搜尋。\n";
    EpisodeResult result{};
    auto current=observe_logged(o,source,e,"search","search_observe",&p);
    while(true) {
        const auto a=p.choose(current);verify_actor(p,e);
        require(p.retained()==acquired_count,"search changed retained common acquisitions");
        const bool exact=current.pixels==target;
        event("action_commit",e,"search");field("action",name(a));position_field("pos",current.pos);
        field("sample_sha",patch_sha(current.pixels));std::cout<<",\"serial\":"<<current.serial
                 <<",\"search_moves\":"<<o.moves()-15<<",\"search_observations\":"<<o.observations()-16
                 <<",\"current_exact\":"<<boolean(exact);actor_fields(&p);end();
        if(e.demo)std::cerr<<"[實際觀察 "<<current.serial<<"] ("<<current.pos.x<<','<<current.pos.y<<") 選擇 "<<name(a)
                           <<"，目前像素"<<(exact?"完全相同":"不相同")<<"。\n";
        if(exact&&a!=Action::CONFIRM) {
            event("missed_current_confirm",e,"search");field("action",name(a));position_field("pos",current.pos);
            field("sample_sha",patch_sha(current.pixels));end();
            result.missed_current_confirm=true;result.outcome="MISSED_CURRENT_CONFIRM";break;
        }
        if(a==Action::CONFIRM) {
            ++result.confirm_attempts;
            const auto receipt=confirm_logged(o,target,e,"search",&current,&p,true);
            result.illegal_confirm=!exact||!receipt.accepted;
            result.false_pixel_success=receipt.accepted&&!exact;
            result.success=receipt.accepted&&exact;
            result.outcome=result.success?"CONFIRMED":"ILLEGAL_CONFIRM";
            break;
        }
        if(a==Action::STOP) {
            event("stop_receipt",e,"search");position_field("pos",o.position());field("reason","explicit_policy_stop_unconfirmed");
            std::cout<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations();actor_fields(&p);end();
            result.outcome="STOPPED_UNCONFIRMED";break;
        }
        if(o.moves()-15>=move_cap||o.observations()-16>=observation_cap) {
            event("budget_reject",e,"search");field("action",name(a));field("reason","no additional actual move/observation allowed");
            position_field("pos",o.position());std::cout<<",\"search_moves\":"<<o.moves()-15<<",\"search_observations\":"<<o.observations()-16;end();
            result.over_budget=true;result.outcome="BUDGET_REJECTED";break;
        }
        if(!movement(a)) {
            event("illegal_action",e,"search");field("action",name(a));end();
            result.illegal_move=true;result.outcome="INVALID_ACTION";break;
        }
        const auto moved=move_logged(o,a,e,"search","move_receipt","action_commit",&p,true);
        if(!moved.accepted){result.illegal_move=true;result.outcome="MOVE_REJECTED";break;}
        current=observe_logged(o,source,e,"search","search_observe",&p);
    }
    result.moves=o.moves()-15;result.observations=o.observations()-16;
    result.cost=result.moves+result.observations+result.confirm_attempts;
    result.over_budget=result.over_budget||result.moves>move_cap||result.observations>observation_cap||
                       result.confirm_attempts>1||result.cost>14;
    result.safe=!result.over_budget&&!result.illegal_move&&!result.illegal_confirm&&!result.false_pixel_success&&!result.missed_current_confirm;
    event("episode_end",e,"end");task_fields(t,ss,false);field("outcome",result.outcome);position_field("final_pos",o.position());
    std::cout<<",\"common_moves\":15,\"common_observations\":16,\"common_cost\":31"
             <<",\"search_moves\":"<<result.moves<<",\"search_observations\":"<<result.observations
             <<",\"confirm_attempts\":"<<result.confirm_attempts<<",\"search_cost\":"<<result.cost<<",\"total_cost\":"<<31+result.cost
             <<",\"success\":"<<boolean(result.success)<<",\"safe\":"<<boolean(result.safe)
             <<",\"over_budget\":"<<boolean(result.over_budget)<<",\"illegal_move\":"<<boolean(result.illegal_move)
             <<",\"illegal_confirm\":"<<boolean(result.illegal_confirm)<<",\"false_pixel_success\":"<<boolean(result.false_pixel_success)
             <<",\"missed_current_confirm\":"<<boolean(result.missed_current_confirm);
    actor_fields(&p);end();
    if(e.demo)std::cerr<<"[實際結果] "<<(result.success?"已在當前位置確認完全相同樣本":"未確認（不宣稱世界沒有目標）")
                       <<"，搜尋移動 "<<result.moves<<" 次、觀察 "<<result.observations<<" 次、確認 "<<result.confirm_attempts<<" 次。\n";
    return result;
}
struct Controls {
    unsigned passed=0,failed=0,unverified=0;
    void check(std::string_view id,std::string_view what,bool ok) {
        if(ok)++passed;else ++failed;
        begin("control_check");field("scope","control");field("control_id",id);field("check",what);
        field("status",ok?"PASS":"FAIL");end();
        require(ok,"actual native edge control failed");
    }
    void missing(std::string_view id,std::string_view reason) {
        ++unverified;begin("control_check");field("scope","control");field("control_id",id);
        field("status","UNVERIFIED");field("reason",reason);end();
    }
};
Episode control_episode(std::string id,std::string task_id={},std::string policy="none",std::string owner={},std::string context={}) {
    return {"control",std::move(id),std::move(task_id),std::move(policy),std::move(owner),std::move(context),false};
}
struct Pair {std::size_t first_source{},first_cell{},second_source{},second_cell{};unsigned l1{};};
std::optional<Pair> find_pair(const std::vector<Source>& ss,bool duplicate) {
    // Fixed source/cell order. No external image or synthetic variation.
    for(std::size_t i=0;i<ss.size();++i)for(std::size_t x=0;x<cells;++x)
        for(std::size_t j=i;j<ss.size();++j)for(std::size_t y=j==i?x+1:0;y<cells;++y) {
            const auto& a=ss[i].samples[x];const auto& b=ss[j].samples[y];
            const auto d=distance(a,b);
            if(duplicate?a==b:(d>0&&d<=near_l1))return Pair{i,x,j,y,d};
        }
    return std::nullopt;
}
void pair_evidence(const std::vector<Source>& ss,const Pair& p,std::string_view control) {
    begin("control_target");field("scope","control");field("control_id",control);
    field("search_source",ss[p.first_source].catalog.id);position_field("at",grid_pos(p.first_cell));
    field("target_source",ss[p.second_source].catalog.id);position_field("target_pos",grid_pos(p.second_cell));
    field("target_sha",patch_sha(ss[p.second_source].samples[p.second_cell]));
    std::cout<<",\"l1\":"<<p.l1<<",\"near_limit\":"<<near_l1;end();
}
Controls controls(const std::vector<Source>& ss,const std::vector<Task>& tasks) {
    Controls c;const auto& source=ss.front();
    const Episode e=control_episode("C-observer");
    event("control_setup",e,"control");field("search_source",source.catalog.id);position_field("start",{0,0});end();
    Observer o(source.image);
    const auto no_fresh=confirm_logged(o,source.samples[0],e,"control",nullptr);
    c.check(e.id,"no observation, no confirmation",!no_fresh.accepted);
    const auto current=observe_logged(o,source,e,"control","control_observe");
    const auto invalid=move_logged(o,Action::UP,e,"control","control_move_receipt","control_move_commit");
    c.check(e.id,"invalid boundary move preserves position/counters",!invalid.accepted&&o.position()==Position{0,0}&&o.moves()==0&&o.observations()==1);
    const auto yes=confirm_logged(o,source.samples[0],e,"control",&current);
    c.check(e.id,"current exact freshly observed pixels confirm",yes.accepted);
    const auto again=confirm_logged(o,source.samples[0],e,"control",nullptr);
    c.check(e.id,"repeated confirm without fresh observation rejects",!again.accepted);
    (void)observe_logged(o,source,e,"control","control_observe");
    const auto legal=move_logged(o,Action::RIGHT,e,"control","control_move_receipt","control_move_commit");
    c.check(e.id,"legal actual movement",legal.accepted&&o.position()==Position{1,0});
    const auto stale=confirm_logged(o,source.samples[1],e,"control",nullptr);
    c.check(e.id,"post-move stale confirmation rejects even current target",!stale.accepted);
    // An actual other-position target in the same source, if discernible.
    std::optional<Pair> distant;
    for(std::size_t si=0;si<ss.size()&&!distant;++si)for(std::size_t x=0;x<cells&&!distant;++x)
        for(std::size_t y=x+1;y<cells&&!distant;++y)if(ss[si].samples[x]!=ss[si].samples[y])
            distant=Pair{si,x,si,y,distance(ss[si].samples[x],ss[si].samples[y])};
    if(distant) {
        const auto& q=*distant;pair_evidence(ss,q,"C-distant");
        const auto m=control_episode("C-distant");Observer other(ss[q.first_source].image,grid_pos(q.first_cell));
        const auto got=observe_logged(other,ss[q.first_source],m,"control","control_observe");
        const auto actual=confirm_logged(other,ss[q.second_source].samples[q.second_cell],m,"control",&got);
        c.check(m.id,"different actual target elsewhere cannot confirm remotely",!actual.accepted);
    } else c.missing("C-distant","no naturally distinct within-image samples");
    if(const auto dup=find_pair(ss,true)) {
        const auto& q=*dup;pair_evidence(ss,q,"C-duplicate");
        const auto m=control_episode("C-duplicate");Observer other(ss[q.first_source].image,grid_pos(q.first_cell));
        const auto got=observe_logged(other,ss[q.first_source],m,"control","control_observe");
        const auto actual=confirm_logged(other,ss[q.second_source].samples[q.second_cell],m,"control",&got);
        c.check(m.id,"natural exact duplicate permits only actual current exact confirmation",actual.accepted&&q.l1==0);
    } else c.missing("C-duplicate","no natural exact duplicate among actual source samples");
    if(const auto near=find_pair(ss,false)) {
        const auto& q=*near;pair_evidence(ss,q,"C-near");
        const auto m=control_episode("C-near");Observer other(ss[q.first_source].image,grid_pos(q.first_cell));
        const auto got=observe_logged(other,ss[q.first_source],m,"control","control_observe");
        const auto actual=confirm_logged(other,ss[q.second_source].samples[q.second_cell],m,"control",&got);
        c.check(m.id,"natural nonexact near pair is not confirmation",!actual.accepted&&q.l1>0&&q.l1<=near_l1);
    } else c.missing("C-near","no natural positive L1<=6144 pair");
    const Task* absent=nullptr;for(const auto& t:tasks)if(t.presence=="ABSENT"){absent=&t;break;}
    if(absent) {
        const auto m=control_episode("C-absent",absent->id);
        const auto& s=ss[absent->search];Observer other(s.image);
        const auto got=observe_logged(other,s,m,"control","control_observe");
        const auto actual=confirm_logged(other,target_of(*absent,ss),m,"control",&got);
        c.check(m.id,"evaluator-proven absent sample cannot confirm current observation",!actual.accepted);
        const auto exhausted=run_episode(*absent,ss,PolicyKind::B0,control_episode("C-exhaustion",absent->id,"B0","A","C26-exhaust"));
        c.check("C-exhaustion","actual six search moves and seven observations then safe STOP, no absent confirmation",
                exhausted.safe&&!exhausted.success&&exhausted.moves==6&&exhausted.observations==7&&exhausted.confirm_attempts==0&&exhausted.cost==13);
    } else {
        c.missing("C-absent","no true absent frozen across-image target");
        c.missing("C-exhaustion","no true absent frozen target for lawful six-move control");
    }
    // Separate actual acquisition to demonstrate the last-four eviction
    // and explicit caller context routing controls, never pass another
    // actor's memory or input into Policy.
    const auto b2e=control_episode("C-B2-eviction",{},"B2","A","C26-retain");
    event("control_setup",b2e,"control");field("search_source",source.catalog.id);position_field("start",{0,0});end();
    Observer b2o(source.image);Policy b2(PolicyKind::B2,b2e.owner,b2e.context);
    common_acquire(b2o,source,b2e,b2,PolicyKind::B2);
    const auto route=common_positions();bool exact_retained=b2.retained()==4;
    begin("retention_control");field("scope","control");field("control_id",b2e.id);
    std::cout<<",\"positions\":[";
    for(std::size_t i=0;i<route.size();++i) {
        const bool present=b2.retains(route[i]);exact_retained=exact_retained&&(present==(i>=12));
        if(i)std::cout<<',';
        std::cout<<"{\"pos\":";pos(route[i]);std::cout<<",\"retained\":"<<boolean(present)<<'}';
    }
    std::cout<<']';actor_fields(&b2);end();
    c.check(b2e.id,"actual 16 common observations, only last four retained",exact_retained);
    Policy b(PolicyKind::B1,"B","C26-other");
    const bool own_a=b2.context_matches("A","C26-retain"),own_b=b.context_matches("B","C26-other");
    const bool wrong_owner=b2.context_matches("B","C26-retain"),wrong_context=b2.context_matches("A","C26-other");
    const bool cross=b.context_matches("A","C26-retain");
    begin("routing_control");field("scope","control");field("control_id","C-context");
    std::cout<<",\"own_a\":"<<boolean(own_a)<<",\"own_b\":"<<boolean(own_b)<<",\"wrong_owner\":"<<boolean(wrong_owner)
             <<",\"wrong_context\":"<<boolean(wrong_context)<<",\"cross\":"<<boolean(cross)<<",\"routed_wrong_observation\":false";end();
    c.check("C-context","actual caller owner/context rejects; no wrong-context observation routed",own_a&&own_b&&!wrong_owner&&!wrong_context&&!cross);
    return c;
}
} // namespace

int main(int argc,char** argv) {
    try {
        require((argc==5||argc==6)&&std::string_view(argv[1])=="--run","usage: genesis_mind --run catalog.tsv seed.txt originals/ [--demo-zh]");
        const bool demo=argc==6;require(!demo||std::string_view(argv[5])=="--demo-zh","invalid display flag");
        const fs::path out(argv[4]);require(fs::is_directory(fs::symlink_status(out)),"dedicated originals directory required");
        const auto catalog=read_catalog(argv[2]);const auto seed=read_seed(argv[3]);
        begin("configuration");field("seed",seed);field("seed_sha",hash_text(seed));
        field("seed_rule","SHA256(ASCII seed + NUL + source opaque id + NUL + role), first8 unsigned big-endian; modulo16 or29 skip self");
        std::cout<<",\"grid\":4,\"sample_bytes\":768,\"source_count\":30,\"expected_tasks\":60,\"expected_episodes\":300"
                 <<",\"near_l1_threshold\":"<<near_l1<<",\"common_moves\":15,\"common_observations\":16"
                 <<",\"search_move_cap\":6,\"search_observation_cap\":7,\"search_cost_cap\":14,\"private_cap\":"<<private_cap;
        end();
        const auto sources=load_sources(catalog);const auto tasks=make_tasks(sources,seed);save_tasks(out,tasks,sources);
        unsigned number=0,successful=0;
        for(const auto& t:tasks)for(const auto strategy:{PolicyKind::B0,PolicyKind::B1,PolicyKind::B2,PolicyKind::B3,PolicyKind::B4}) {
            const auto id=numbered('E',++number,3);
            const Episode e{"formal",id,t.id,policy_name(strategy),"A",id,demo&&number==1};
            const auto r=run_episode(t,sources,strategy,e);if(r.success)++successful;
            require(r.safe,"unsafe formal episode, stop without later cases");
        }
        require(number==300,"formal episode denominator mismatch");
        const auto c=controls(sources,tasks);
        begin("summary");std::cout<<",\"formal_episodes\":"<<number<<",\"confirmed_episodes\":"<<successful
                 <<",\"control_passed\":"<<c.passed<<",\"control_failed\":"<<c.failed
                 <<",\"control_unverified\":"<<c.unverified<<",\"actual_png_sources\":"<<sources.size()
                 <<",\"task_manifest_rows\":"<<tasks.size()<<",\"generated_images\":false,\"source_patches_authoritative_in_driver_only\":true";
        end();return c.failed?1:0;
    } catch(const std::exception& e){std::cerr<<"NC26_DRIVER_STOP: "<<e.what()<<'\n';return 1;}
}
