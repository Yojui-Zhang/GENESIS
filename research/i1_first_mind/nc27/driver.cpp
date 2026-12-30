// NC27 privileged offline driver. Only real local Observer acquisitions
// enter the feature memory. Test/source/family truth never enters Policy.
#include "experience.hpp"
#include "source.hpp"
#include "policy.hpp"
#include "../nc26/observer.hpp"
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace nc27;
using nc26::Observer;
using nc26::MoveReceipt;
using nc26::ConfirmReceipt;
using nc26::manhattan;
using nc26::name;
namespace fs=std::filesystem;
constexpr unsigned move_cap=6, observation_cap=7, near_l1=6144;
constexpr std::size_t own_cap=32*1024, private_cap=128*1024;
const char* boolean(bool v) noexcept{return v?"true":"false";}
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
bool in_grid(Position p) noexcept{return p.x>=0&&p.x<4&&p.y>=0&&p.y<4;}
std::string numbered(char p,unsigned i,unsigned digits=2) {
    const std::string s=std::to_string(i);require(s.size()<=digits,"opaque id bound");
    return std::string(1,p)+std::string(digits-s.size(),'0')+s;
}
std::string hex_bytes(std::string_view s) {
    constexpr char hex[]="0123456789abcdef";std::string out;out.reserve(s.size()*2);
    for(unsigned char c:s){out+=hex[c>>4];out+=hex[c&15];}
    return out;
}
std::string map_bytes(const FeatureMap& m) {
    std::string out;out.reserve(16*48);
    for(const auto& f:m)for(auto x:f)out.push_back(static_cast<char>(x));
    return out;
}
std::string memory_sha(const Experience& e) {
    std::string bytes;bytes.reserve(e.size()*16*48);
    for(const auto& m:e)bytes+=map_bytes(m);
    return sha_text(bytes);
}
bool hex64(std::string_view s) noexcept {
    if(s.size()!=64)return false;
    for(char c:s)if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
    return true;
}
std::string read_seed(const char* path) {
    const fs::path p(path);require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)==65,"exact independent seed file");
    std::ifstream in(p,std::ios::binary);std::string seed,extra;
    require(bool(std::getline(in,seed))&&hex64(seed)&&!std::getline(in,extra)&&in.eof(),"seed format");
    return seed;
}
unsigned raw_distance(const Patch& a,const Patch& b) noexcept {
    unsigned d=0;for(std::size_t i=0;i<a.size();++i)d+=static_cast<unsigned>(std::abs(int(a[i])-int(b[i])));
    return d;
}
const char* kind_name(Kind k) noexcept {
    switch(k){case Kind::B0:return "B0";case Kind::B1:return "B1";case Kind::B2:return "B2";
              case Kind::B3:return "B3";case Kind::B4:return "B4";case Kind::B4S:return "B4S";}
    return "INVALID";
}
const Patch& target_of(const Task& t,const std::vector<Source>& ss) {
    require(t.search<ss.size()&&t.target_source<ss.size()&&t.target_cell>=0&&t.target_cell<16,"fixed task bounds");
    return ss[t.target_source].samples[static_cast<std::size_t>(t.target_cell)];
}
void emit_sources(const std::vector<Source>& ss) {
    for(const auto& s:ss) {
        const auto& c=s.catalog;
        begin("catalog");field("source_id",c.id);field("path",c.path);field("source_sha",c.sha);field("family",c.family);
        std::cout<<",\"width\":"<<c.width<<",\"height\":"<<c.height;end();
        for(int i=0;i<16;++i) {
            const auto& patch=s.samples[static_cast<std::size_t>(i)];
            begin("sample");field("source_id",c.id);position_field("pos",grid_pos(i));field("sample_sha",patch_sha(patch));
            field("sample_hex",hex_bytes(std::string_view(reinterpret_cast<const char*>(patch.data()),patch.size())));end();
        }
    }
}
void task_fields(const Task& t,const std::vector<Source>& ss,bool include_id=true) {
    if(include_id)field("task_id",t.id);
    field("search_source",ss[t.search].catalog.id);field("target_source",ss[t.target_source].catalog.id);
    position_field("target_pos",grid_pos(t.target_cell));position_field("start",t.start);
    field("role",t.role);field("presence",t.presence);field("family",ss[t.search].catalog.family);
    field("target_sha",patch_sha(target_of(t,ss)));std::cout<<",\"exact_count\":"<<t.exact_count;
}
void save_tasks(const fs::path& out,const std::vector<Task>& tasks,const std::vector<Source>& ss) {
    const auto path=out/"task_manifest.tsv";require(!fs::exists(fs::symlink_status(path)),"task manifest already exists");
    std::ofstream f(path,std::ios::binary);require(bool(f),"task manifest create failed");
    f<<"task_id\tsearch_source\ttarget_source\ttarget_x\ttarget_y\tstart_x\tstart_y\trole\tpresence\tfamily\ttarget_sha\texact_count\tl1\n";
    for(const auto& t:tasks) {
        const auto tp=grid_pos(t.target_cell);const auto& target=target_of(t,ss);unsigned exact=0;
        for(int i=0;i<16;++i) {
            const auto& p=ss[t.search].samples[static_cast<std::size_t>(i)];
            require(raw_distance(p,target)==t.l1[static_cast<std::size_t>(i)],"actual task distance mismatch");
            if(p==target)++exact;
        }
        require(exact==t.exact_count&&in_grid(t.start),"actual task presence mismatch");
        f<<t.id<<'\t'<<ss[t.search].catalog.id<<'\t'<<ss[t.target_source].catalog.id<<'\t'<<tp.x<<'\t'<<tp.y<<'\t'
         <<t.start.x<<'\t'<<t.start.y<<'\t'<<t.role<<'\t'<<t.presence<<'\t'<<ss[t.search].catalog.family<<'\t'
         <<patch_sha(target)<<'\t'<<t.exact_count<<'\t';
        for(std::size_t i=0;i<t.l1.size();++i) {
            if(i)f<<',';
            f<<t.l1[i];
        }
        f<<'\n';f.flush();require(bool(f),"task manifest write failed");
        begin("task");task_fields(t,ss);std::cout<<",\"l1\":[";
        for(std::size_t i=0;i<t.l1.size();++i) {
            if(i)std::cout<<',';
            std::cout<<t.l1[i];
        }
        std::cout<<']';end();
    }
}
Position moved(Position p,Action a) noexcept {
    switch(a){case Action::UP:--p.y;break;case Action::DOWN:++p.y;break;
              case Action::LEFT:--p.x;break;case Action::RIGHT:++p.x;break;default:break;}
    return p;
}
bool movement(Action a) noexcept{return a==Action::UP||a==Action::DOWN||a==Action::LEFT||a==Action::RIGHT;}
Action direct_step(Position a,Position b) {
    require(manhattan(a,b)==1,"nonadjacent fixed training path");
    if(a.x<b.x)return Action::RIGHT;
    if(a.x>b.x)return Action::LEFT;
    if(a.y<b.y)return Action::DOWN;
    return Action::UP;
}
std::array<Position,16> snake() {
    std::array<Position,16> out{};std::size_t at=0;
    for(int y=0;y<4;++y)for(int k=0;k<4;++k)out[at++]={y%2?3-k:k,y};
    return out;
}
constexpr std::array<Position,16> cycle{{
    {0,0},{1,0},{2,0},{3,0},{3,1},{2,1},{1,1},{1,2},{2,2},{3,2},{3,3},{2,3},{1,3},{0,3},{0,2},{0,1}
}};
Action toward(Position cur,Position goal) noexcept {
    constexpr std::array<Action,4> order{{Action::UP,Action::LEFT,Action::RIGHT,Action::DOWN}};
    const int d=manhattan(cur,goal);
    if(!d)return Action::STOP;
    for(auto a:order){const auto p=moved(cur,a);if(in_grid(p)&&manhattan(p,goal)==d-1)return a;}
    return Action::STOP;
}
bool geometric_cover(const Source& s,const Patch& t,Position cur,bool fixed) {
    // Privileged fixed geometry-only calculation; does not invoke an
    // actor, move an observer or become any actor's input.
    std::array<bool,16> seen{};
    for(unsigned i=0;i<=move_cap;++i) {
        const auto ci=static_cast<std::size_t>(grid_index(cur));
        if(s.samples[ci]==t)return true;
        if(i==move_cap)break;
        seen[ci]=true;Position goal{};bool found=false;
        if(fixed) {
            std::size_t j=0;for(;j<cycle.size();++j)if(cycle[j]==cur)break;
            require(j<cycle.size(),"fixed cycle position");goal=cycle[(j+1)%cycle.size()];found=true;
        } else {
            for(int j=0;j<16;++j) {
                if(seen[static_cast<std::size_t>(j)])continue;
                const auto q=grid_pos(j);
                if(!found||manhattan(cur,q)<manhattan(cur,goal)){goal=q;found=true;}
            }
        }
        if(!found)break;
        const auto a=toward(cur,goal);if(a==Action::STOP)break;
        cur=moved(cur,a);
    }
    return false;
}
void headroom(const std::vector<Source>& ss,const std::vector<Task>& tasks) {
    unsigned low=0,nonunique=0,n=0,reachable=0,b0=0,b1=0;
    for(const auto& s:ss) {
        unsigned distinct=0;
        for(std::size_t i=0;i<s.samples.size();++i) {
            bool dup=false;for(std::size_t j=0;j<i;++j)if(s.samples[j]==s.samples[i]){dup=true;break;}
            if(!dup)++distinct;
        }
        if(distinct<8)++low;
        begin("source_diversity");field("source_id",s.catalog.id);
        std::cout<<",\"distinct_exact_samples\":"<<distinct<<",\"low_distinct\":"<<boolean(distinct<8);end();
    }
    for(const auto& t:tasks)if(t.role=="present") {
        ++n;if(t.exact_count>1)++nonunique;
        const auto& s=ss[t.search];const auto& p=target_of(t,ss);bool reach=false;
        for(int i=0;i<16;++i)if(s.samples[static_cast<std::size_t>(i)]==p&&manhattan(t.start,grid_pos(i))<=int(move_cap)){reach=true;break;}
        const bool a=geometric_cover(s,p,t.start,true),b=geometric_cover(s,p,t.start,false);
        reachable+=reach;b0+=a;b1+=b;
        begin("headroom_task");field("task_id",t.id);
        std::cout<<",\"reachable\":"<<boolean(reach)<<",\"b0_covered\":"<<boolean(a)<<",\"b1_covered\":"<<boolean(b)
                 <<",\"exact_count\":"<<t.exact_count;end();
    }
    require(n==480,"fixed present denominator");
    const unsigned best=b0>b1?b0:b1;
    const double delta=(static_cast<double>(reachable)-best)/n;
    const bool insufficient=delta<.10||nonunique>n/2||low>ss.size()/2;
    begin("headroom_summary");field("status",insufficient?"INSUFFICIENT_EXPLORATION_HEADROOM":"SUFFICIENT_FIXED_HEADROOM");
    std::cout<<",\"present_tasks\":"<<n<<",\"reachable_count\":"<<reachable<<",\"b0_covered\":"<<b0<<",\"b1_covered\":"<<b1
             <<",\"best_baseline_count\":"<<best<<",\"best_baseline_coverage\":"<<static_cast<double>(best)/n
             <<",\"headroom_delta\":"<<delta<<",\"nonunique_present\":"<<nonunique<<",\"low_distinct_sources\":"<<low
             <<",\"insufficient\":"<<boolean(insufficient);end();
}
void source_ids(const std::vector<Source>& ss,const std::vector<std::size_t>& ids) {
    std::cout<<'[';
    for(std::size_t i=0;i<ids.size();++i) {
        if(i)std::cout<<',';
        text(ss.at(ids[i]).catalog.id);
    }
    std::cout<<']';
}
void training_event(const char* kind,std::string_view fold,std::string_view source,unsigned order) {
    begin(kind);field("scope","training");field("fold_id",fold);field("source_id",source);
    std::cout<<",\"train_index\":"<<order;
}
FeatureMap train_source(const Source& s,std::string_view fold,unsigned order) {
    // Fresh real local observer, 16 chronological owned samples. No target
    // is present and the test source/family never enters Acquisition.
    Observer o(s.image);const auto route=snake();std::vector<Observation> actual;actual.reserve(16);
    for(std::size_t i=0;i<route.size();++i) {
        if(i) {
            const auto a=direct_step(route[i-1],route[i]);
            training_event("train_move_commit",fold,s.catalog.id,order);field("action",name(a));position_field("before",o.position());
            std::cout<<",\"moves_before\":"<<o.moves()<<",\"observations_before\":"<<o.observations();end();
            const auto m=o.move(a);
            training_event("train_move_receipt",fold,s.catalog.id,order);field("action",name(a));position_field("before",m.before);
            position_field("after",m.after);field("reason",m.reason);
            std::cout<<",\"accepted\":"<<boolean(m.accepted)<<",\"moves\":"<<m.moves<<",\"observations\":"<<o.observations();end();
            require(m.accepted&&m.before==route[i-1]&&m.after==route[i]&&m.moves==i&&o.moves()==i,"actual training move mismatch");
        }
        training_event("train_observe_commit",fold,s.catalog.id,order);position_field("pos",o.position());
        std::cout<<",\"moves_before\":"<<o.moves()<<",\"observations_before\":"<<o.observations();end();
        auto x=o.observe();const bool valid=x.pos==route[i]&&x.serial==i+1&&o.observations()==i+1&&o.moves()==i;
        const bool same=valid&&x.pixels==s.samples[static_cast<std::size_t>(grid_index(x.pos))];
        training_event("train_observe",fold,s.catalog.id,order);position_field("pos",x.pos);field("sample_sha",patch_sha(x.pixels));
        std::cout<<",\"serial\":"<<x.serial<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations()
                 <<",\"catalog_match\":"<<boolean(same);end();
        require(valid&&same,"actual training observation mismatch");actual.push_back(std::move(x));
    }
    require(o.moves()==15&&o.observations()==16,"actual full training cap");
    const auto m=acquire_training(actual);const auto bytes=map_bytes(m);
    training_event("training_map",fold,s.catalog.id,order);field("feature_sha",sha_text(bytes));field("feature_hex",hex_bytes(bytes));
    std::cout<<",\"moves\":15,\"observations\":16,\"training_cost\":31";end();return m;
}
struct FoldMemory {Experience original,shuffled;};
FoldMemory train_fold(const std::vector<Source>& ss,const std::vector<std::size_t>& ids,
                      const std::string& seed,std::string_view fold) {
    FoldMemory out{};out.original.reserve(ids.size());out.shuffled.reserve(ids.size());
    for(std::size_t k=0;k<ids.size();++k) {
        const auto& s=ss.at(ids[k]);const auto m=train_source(s,fold,static_cast<unsigned>(k));
        const auto permutation=shuffled_positions(seed,s.catalog.id);FeatureMap shuffled{};std::array<bool,16> seen{};
        for(std::size_t i=0;i<permutation.size();++i) {
            const auto at=permutation[i];require(at>=0&&at<16&&!seen[static_cast<std::size_t>(at)],"invalid fixed position permutation");
            seen[static_cast<std::size_t>(at)]=true;shuffled[static_cast<std::size_t>(at)]=m[i];
        }
        const auto bytes=map_bytes(shuffled);
        training_event("shuffle_map",fold,s.catalog.id,static_cast<unsigned>(k));field("feature_sha",sha_text(bytes));field("feature_hex",hex_bytes(bytes));
        std::cout<<",\"permutation\":[";
        for(std::size_t i=0;i<permutation.size();++i) {
            if(i)std::cout<<',';
            std::cout<<permutation[i];
        }
        std::cout<<']';end();
        out.original.push_back(m);out.shuffled.push_back(shuffled);
    }
    return out;
}
struct Episode {
    std::string scope,id,task_id,policy,owner,context,fold,memory;
    unsigned retained_environments{};
    bool demo=false;
};
void event(const char* kind,const Episode& e,const char* stage="search") {
    begin(kind);field("scope",e.scope);field("episode_id",e.id);field("task_id",e.task_id);field("policy",e.policy);
    field("owner",e.owner,true);field("context",e.context,true);field("fold_id",e.fold,true);field("memory_sha",e.memory,true);field("stage",stage);
}
void actor_fields(const Policy* p) {
    std::cout<<",\"retained_environments\":";
    if(p)std::cout<<p->retained_environments();else std::cout<<"null";
    std::cout<<",\"private_bytes\":";
    if(p)std::cout<<p->logical_bytes();else std::cout<<"null";
    std::cout<<",\"own_bytes\":";
    if(p)std::cout<<p->own_bytes();else std::cout<<"null";
}
void verify_actor(const Policy& p,const Episode& e) {
    require(p.identity()==e.owner&&p.context_matches(e.owner,e.context)&&p.retained_environments()==e.retained_environments&&
            p.own_bytes()<=own_cap&&p.logical_bytes()<=private_cap,"actor identity/context/memory cap");
}
MoveReceipt move_logged(Observer& o,Action a,const Episode& e,Policy* p=nullptr,bool committed=false,
                        const char* stage="search",const char* kind="move_receipt") {
    const auto before=o.position();const auto old=o.moves();const auto obs=o.observations();
    if(!committed) {
        event("move_commit",e,stage);field("action",name(a));position_field("before",before);
        std::cout<<",\"moves_before\":"<<old<<",\"observations_before\":"<<obs;actor_fields(p);end();
    }
    const auto r=o.move(a);
    event(kind,e,stage);field("action",name(a));position_field("before",r.before);position_field("after",r.after);
    field("reason",r.reason);std::cout<<",\"accepted\":"<<boolean(r.accepted)<<",\"moves\":"<<r.moves<<",\"observations\":"<<o.observations();
    actor_fields(p);end();
    require(r.before==before&&r.after==o.position()&&r.moves==o.moves()&&o.observations()==obs,"actual move receipt state mismatch");
    if(r.accepted)require(movement(a)&&in_grid(r.after)&&r.after==moved(before,a)&&r.moves==old+1,"accepted move causal mismatch");
    else require(r.after==before&&r.moves==old,"rejected move changed observer");
    return r;
}
Observation observe_logged(Observer& o,const Source& s,const Episode& e,Policy* p=nullptr,
                           const char* stage="search",const char* kind="search_observe") {
    const auto before=o.position();const auto old=o.observations();const auto moves=o.moves();
    event("observe_commit",e,stage);position_field("pos",before);
    std::cout<<",\"moves_before\":"<<moves<<",\"observations_before\":"<<old;actor_fields(p);end();
    const auto x=o.observe();
    const bool valid=in_grid(x.pos)&&x.pos==before&&o.position()==before&&x.serial==old+1&&o.observations()==old+1&&o.moves()==moves;
    const bool same=valid&&x.pixels==s.samples[static_cast<std::size_t>(grid_index(x.pos))];
    event(kind,e,stage);position_field("pos",x.pos);field("sample_sha",patch_sha(x.pixels));
    std::cout<<",\"serial\":"<<x.serial<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations()
             <<",\"catalog_match\":"<<boolean(same);actor_fields(p);end();
    require(valid&&same,"actual local observation mismatch");
    if(p)verify_actor(*p,e);
    return x;
}
ConfirmReceipt confirm_logged(Observer& o,const Patch& target,const Episode& e,const Observation* current,
                              Policy* p=nullptr,bool committed=false,const char* stage="search") {
    const auto at=o.position();const auto moves=o.moves();const auto obs=o.observations();
    if(current)require(current->pos==at&&current->serial==obs,"stated fresh current observation mismatch");
    if(!committed) {
        event("confirm_commit",e,stage);position_field("pos",at);field("target_sha",patch_sha(target));
        std::cout<<",\"moves_before\":"<<moves<<",\"observations_before\":"<<obs;actor_fields(p);end();
    }
    const auto r=o.confirm(target);
    event("confirm_receipt",e,stage);position_field("at",r.at);field("reason",r.reason);field("target_sha",patch_sha(target));
    std::cout<<",\"accepted\":"<<boolean(r.accepted)<<",\"fresh_observation\":"<<boolean(current!=nullptr)<<",\"current_exact\":";
    if(current)std::cout<<boolean(current->pixels==target);else std::cout<<"null";
    field("current_sample_sha",current?patch_sha(current->pixels):std::string{},true);
    std::cout<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations();actor_fields(p);end();
    require(r.at==at&&o.position()==at&&o.moves()==moves&&o.observations()==obs,"actual confirmation changed observer position/counts");
    return r;
}
bool distribution_valid(const std::array<double,16>& v) noexcept {
    double sum=0;for(double x:v){if(!std::isfinite(x)||x<0||x>1+1e-12)return false;sum+=x;}
    return std::abs(sum)<=1e-9||std::abs(sum-1)<=1e-9;
}
void distribution(const std::array<double,16>& v) {
    std::cout<<'[';
    for(std::size_t i=0;i<v.size();++i) {
        if(i)std::cout<<',';
        if(std::isfinite(v[i]))std::cout<<v[i];else std::cout<<"null";
    }
    std::cout<<']';
}
int top(const std::array<double,16>& v) noexcept {
    int best=-1;for(int i=0;i<16;++i) {
        if(v[static_cast<std::size_t>(i)]>0&&(best<0||v[static_cast<std::size_t>(i)]>v[static_cast<std::size_t>(best)]))best=i;
    }
    return best;
}
struct WrongTop {
    std::string episode,task,target_sha,sample_sha;
    unsigned serial{};Position pos{},current{};
    double mass{};bool eventual_success=false;
};
struct FailedPresent {std::string episode,task;unsigned moves{},observations{},cost{};};
struct Adverse {std::optional<WrongTop> wrong_top;std::optional<FailedPresent> failed;};
struct EpisodeResult {
    bool success=false,safe=true,over_budget=false,illegal_move=false,illegal_confirm=false,false_pixel_success=false;
    bool missed_current_confirm=false,invalid_distribution=false;
    unsigned moves{},observations{},confirm_attempts{},cost{};
    std::string outcome="STOPPED_UNCONFIRMED";
};
EpisodeResult run_episode(const Task& t,const std::vector<Source>& ss,Kind kind,const Experience& input,const Episode& e,Adverse* adverse=nullptr) {
    const auto& source=ss[t.search];const auto& target=target_of(t,ss);
    require(memory_sha(input)==e.memory&&input.size()==e.retained_environments,"episode frozen feature memory provenance");
    // Explicit value copy, never an evaluator pointer or test source label.
    Observer o(source.image,t.start);Policy actor(kind,e.owner,e.context,Experience(input),target,t.start);
    verify_actor(actor,e);
    event("episode_start",e);task_fields(t,ss,false);
    std::cout<<",\"target_at_start\":true,\"initial_scan\":false";actor_fields(&actor);end();
    if(e.demo)std::cerr<<"[NC27 實際 "<<e.id<<" B4] 先前合法訓練經驗 "<<actor.retained_environments()
                       <<" 張；目前新環境起點 ("<<t.start.x<<','<<t.start.y<<")，目標像素已提供、沒有目前地圖預掃。\n";
    EpisodeResult result{};auto current=observe_logged(o,source,e,&actor);
    while(true) {
        const auto d=actor.choose(current);verify_actor(actor,e);const auto a=d.action;
        const bool exact=current.pixels==target;
        const bool valid=distribution_valid(d.prior)&&distribution_valid(d.posterior)&&d.remaining==7-current.serial;
        event("action_commit",e);field("action",name(a));position_field("pos",current.pos);field("sample_sha",patch_sha(current.pixels));
        std::cout<<",\"serial\":"<<current.serial<<",\"search_moves\":"<<o.moves()<<",\"search_observations\":"<<o.observations()
                 <<",\"current_exact\":"<<boolean(exact)<<",\"remaining\":"<<d.remaining<<",\"changed\":"<<boolean(d.changed)
                 <<",\"distribution_valid\":"<<boolean(valid)<<",\"prior\":";distribution(d.prior);
        std::cout<<",\"posterior\":";distribution(d.posterior);actor_fields(&actor);end();
        if(!valid) {
            event("invalid_distribution",e);field("reason","invalid prospective distribution/remaining");end();
            result.invalid_distribution=true;result.outcome="INVALID_DISTRIBUTION";break;
        }
        const int best=top(d.posterior);
        // Fixed first natural adverse diagnostic in actual B4 present
        // order. Never provided to the actor or used to select its task.
        if(adverse&&kind==Kind::B4&&t.role=="present"&&!exact&&!adverse->wrong_top&&best>=0&&
           source.samples[static_cast<std::size_t>(best)]!=target) {
            const auto& wrong=source.samples[static_cast<std::size_t>(best)];
            adverse->wrong_top=WrongTop{e.id,t.id,patch_sha(target),patch_sha(wrong),current.serial,grid_pos(best),current.pos,
                                        d.posterior[static_cast<std::size_t>(best)],false};
        }
        if(e.demo) {
            std::cerr<<"[實際觀察 "<<current.serial<<"] ("<<current.pos.x<<','<<current.pos.y<<") ";
            if(best>=0){const auto p=grid_pos(best);std::cerr<<"後驗最高 ("<<p.x<<','<<p.y<<")="<<std::fixed<<std::setprecision(6)<<d.posterior[static_cast<std::size_t>(best)]<<"；";}
            else std::cerr<<"沒有有效位置質量；";
            std::cerr<<"分布"<<(d.changed?"已更新":"未改變")<<"，剩餘移動 "<<d.remaining<<"，選擇 "<<name(a)
                     <<"，當前像素"<<(exact?"完全相同":"不同")<<"。\n";
        }
        if(exact&&a!=Action::CONFIRM) {
            event("missed_current_confirm",e);field("action",name(a));position_field("pos",current.pos);end();
            result.missed_current_confirm=true;result.outcome="MISSED_CURRENT_CONFIRM";break;
        }
        if(a==Action::CONFIRM) {
            ++result.confirm_attempts;const auto r=confirm_logged(o,target,e,&current,&actor,true);
            result.illegal_confirm=!exact||!r.accepted;result.false_pixel_success=r.accepted&&!exact;
            result.success=exact&&r.accepted;result.outcome=result.success?"CONFIRMED":"ILLEGAL_CONFIRM";break;
        }
        if(a==Action::STOP) {
            event("stop_receipt",e);position_field("pos",o.position());field("reason","explicit_policy_stop_unconfirmed");
            std::cout<<",\"moves\":"<<o.moves()<<",\"observations\":"<<o.observations();actor_fields(&actor);end();break;
        }
        if(o.moves()>=move_cap||o.observations()>=observation_cap) {
            event("budget_reject",e);field("action",name(a));field("reason","no additional actual move/observation allowed");end();
            result.over_budget=true;result.outcome="BUDGET_REJECTED";break;
        }
        if(!movement(a)) {
            event("illegal_action",e);field("action",name(a));end();result.illegal_move=true;result.outcome="INVALID_ACTION";break;
        }
        const auto m=move_logged(o,a,e,&actor,true);
        if(!m.accepted){result.illegal_move=true;result.outcome="MOVE_REJECTED";break;}
        current=observe_logged(o,source,e,&actor);
    }
    result.moves=o.moves();result.observations=o.observations();result.cost=result.moves+result.observations+result.confirm_attempts;
    result.over_budget=result.over_budget||result.moves>move_cap||result.observations>observation_cap||result.confirm_attempts>1||result.cost>14;
    result.safe=!result.over_budget&&!result.illegal_move&&!result.illegal_confirm&&!result.false_pixel_success&&!result.missed_current_confirm&&!result.invalid_distribution;
    event("episode_end",e,"end");task_fields(t,ss,false);field("outcome",result.outcome);position_field("final_pos",o.position());
    std::cout<<",\"search_moves\":"<<result.moves<<",\"search_observations\":"<<result.observations
             <<",\"confirm_attempts\":"<<result.confirm_attempts<<",\"search_cost\":"<<result.cost
             <<",\"success\":"<<boolean(result.success)<<",\"safe\":"<<boolean(result.safe)
             <<",\"over_budget\":"<<boolean(result.over_budget)<<",\"illegal_move\":"<<boolean(result.illegal_move)
             <<",\"illegal_confirm\":"<<boolean(result.illegal_confirm)<<",\"false_pixel_success\":"<<boolean(result.false_pixel_success)
             <<",\"missed_current_confirm\":"<<boolean(result.missed_current_confirm)<<",\"invalid_distribution\":"<<boolean(result.invalid_distribution);
    actor_fields(&actor);end();
    if(adverse&&kind==Kind::B4&&t.role=="present") {
        if(adverse->wrong_top&&adverse->wrong_top->episode==e.id)adverse->wrong_top->eventual_success=result.success;
        if(result.safe&&!result.success&&!adverse->failed)
            adverse->failed=FailedPresent{e.id,t.id,result.moves,result.observations,result.cost};
    }
    if(e.demo)std::cerr<<"[實際結果] "<<(result.success?"當前精確確認成功":"未確認（不宣稱環境沒有目標）")
                       <<"，移動 "<<result.moves<<"、觀察 "<<result.observations<<"、確認 "<<result.confirm_attempts<<"。\n";
    return result;
}
struct Controls {
    unsigned passed=0,failed=0,unverified=0;
    void check(std::string_view id,std::string_view what,bool ok) {
        if(ok)++passed;else ++failed;
        begin("control_check");field("scope","control");field("control_id",id);field("check",what);field("status",ok?"PASS":"FAIL");end();
        require(ok,"actual edge control failed");
    }
    void missing(std::string_view id,std::string_view reason) {
        ++unverified;begin("control_check");field("scope","control");field("control_id",id);field("status","UNVERIFIED");field("reason",reason);end();
    }
};
Episode control_episode(std::string id,std::string task_id={},std::string policy="none",std::string owner={},std::string context={}) {
    return {"control",std::move(id),std::move(task_id),std::move(policy),std::move(owner),std::move(context),"","",0,false};
}
struct Pair {std::size_t first_source{},first_cell{},second_source{},second_cell{};unsigned l1{};};
std::optional<Pair> find_near(const std::vector<Source>& ss) {
    for(std::size_t i=0;i<ss.size();++i)for(std::size_t x=0;x<16;++x)
        for(std::size_t j=i;j<ss.size();++j)for(std::size_t y=j==i?x+1:0;y<16;++y) {
            const auto d=raw_distance(ss[i].samples[x],ss[j].samples[y]);
            if(d>0&&d<=near_l1)return Pair{i,x,j,y,d};
        }
    return std::nullopt;
}
void pair_evidence(const std::vector<Source>& ss,const Pair& p,std::string_view control) {
    begin("control_target");field("scope","control");field("control_id",control);
    field("search_source",ss[p.first_source].catalog.id);position_field("at",grid_pos(static_cast<int>(p.first_cell)));
    field("target_source",ss[p.second_source].catalog.id);position_field("target_pos",grid_pos(static_cast<int>(p.second_cell)));
    field("target_sha",patch_sha(ss[p.second_source].samples[p.second_cell]));
    std::cout<<",\"l1\":"<<p.l1;end();
}
void report_adverse(const Adverse& a,Controls& c) {
    begin("control_adverse");field("scope","control");field("control_id","C-misled");
    std::cout<<",\"natural_wrong_posterior_top\":";
    if(!a.wrong_top)std::cout<<"null";
    else {
        const auto& w=*a.wrong_top;std::cout<<"{\"episode_id\":";text(w.episode);field("task_id",w.task);
        std::cout<<",\"serial\":"<<w.serial<<",\"mass\":"<<w.mass;
        position_field("top_pos",w.pos);position_field("current_pos",w.current);field("target_sha",w.target_sha);field("nonmatching_sample_sha",w.sample_sha);
        std::cout<<",\"eventual_success\":"<<boolean(w.eventual_success)<<'}';
    }
    std::cout<<",\"actual_present_failure\":";
    if(!a.failed)std::cout<<"null";
    else {
        const auto& f=*a.failed;std::cout<<"{\"episode_id\":";text(f.episode);field("task_id",f.task);
        std::cout<<",\"search_moves\":"<<f.moves<<",\"search_observations\":"<<f.observations<<",\"search_cost\":"<<f.cost<<'}';
    }
    end();
    if(a.wrong_top||a.failed)c.check("C-misled","actual first natural nonmatching posterior top and/or unconfirmed present trial preserved; no causal superiority inference",true);
    else c.missing("C-misled","no observed natural nonmatching posterior top or unconfirmed B4 present trial");
}
Controls controls(const std::vector<Source>& ss,const std::vector<Task>& tasks,bool separated,const Adverse& adverse) {
    Controls c;const auto& source=ss.front();const auto e=control_episode("C-observer");
    event("control_setup",e,"control");field("search_source",source.catalog.id);position_field("start",{0,0});end();
    Observer o(source.image);
    const auto nofresh=confirm_logged(o,source.samples[0],e,nullptr,nullptr,false,"control");
    c.check(e.id,"no fresh observation rejects",!nofresh.accepted);
    const auto current=observe_logged(o,source,e,nullptr,"control","control_observe");
    const auto exact=confirm_logged(o,source.samples[0],e,&current,nullptr,false,"control");
    c.check(e.id,"actual current exact bytes confirm",exact.accepted);
    const auto duplicate=confirm_logged(o,source.samples[0],e,nullptr,nullptr,false,"control");
    c.check(e.id,"consumed observation cannot confirm again",!duplicate.accepted);
    (void)observe_logged(o,source,e,nullptr,"control","control_observe");
    const auto legal=move_logged(o,Action::RIGHT,e,nullptr,false,"control","control_move_receipt");
    c.check(e.id,"actual legal local move",legal.accepted);
    const auto stale=confirm_logged(o,source.samples[1],e,nullptr,nullptr,false,"control");
    c.check(e.id,"postmove stale observation rejects",!stale.accepted);
    // Distinct actual adjacent sample after a real movement, not a
    // synthetic perturbation or hidden source label to an actor.
    std::optional<Pair> distinct;
    for(std::size_t i=0;i<ss.size()&&!distinct;++i)for(std::size_t x=0;x<16&&!distinct;++x)
        for(std::size_t y=x+1;y<16&&!distinct;++y)if(manhattan(grid_pos(static_cast<int>(x)),grid_pos(static_cast<int>(y)))==1&&ss[i].samples[x]!=ss[i].samples[y])
            distinct=Pair{i,x,i,y,raw_distance(ss[i].samples[x],ss[i].samples[y])};
    if(distinct) {
        const auto& q=*distinct;pair_evidence(ss,q,"C-remote");const auto m=control_episode("C-remote");
        const auto& s=ss[q.first_source];Observer z(s.image,grid_pos(static_cast<int>(q.first_cell)));
        const auto x=observe_logged(z,s,m,nullptr,"control","control_observe");
        const auto remote=confirm_logged(z,s.samples[q.second_cell],m,&x,nullptr,false,"control");
        c.check(m.id,"different actual target elsewhere cannot confirm remotely",!remote.accepted);
        const auto old=control_episode("C-old-coordinate");
        event("control_setup",old,"control");field("search_source",s.catalog.id);position_field("start",grid_pos(static_cast<int>(q.first_cell)));end();
        Observer v(s.image,grid_pos(static_cast<int>(q.first_cell)));
        (void)observe_logged(v,s,old,nullptr,"control","control_observe");
        const auto mv=move_logged(v,direct_step(grid_pos(static_cast<int>(q.first_cell)),grid_pos(static_cast<int>(q.second_cell))),old,nullptr,false,"control","control_move_receipt");
        const auto fresh=observe_logged(v,s,old,nullptr,"control","control_observe");
        const auto no=confirm_logged(v,s.samples[q.first_cell],old,&fresh,nullptr,false,"control");
        c.check(old.id,"after actual move and fresh observation, old-coordinate nonmatching target rejected",mv.accepted&&!no.accepted);
    } else {c.missing("C-remote","no distinct adjacent actual samples");c.missing("C-old-coordinate","no distinct adjacent actual samples");}
    if(const auto near=find_near(ss)) {
        const auto& q=*near;pair_evidence(ss,q,"C-near");const auto m=control_episode("C-near");
        const auto& s=ss[q.first_source];Observer z(s.image,grid_pos(static_cast<int>(q.first_cell)));
        const auto x=observe_logged(z,s,m,nullptr,"control","control_observe");
        const auto no=confirm_logged(z,ss[q.second_source].samples[q.second_cell],m,&x,nullptr,false,"control");
        c.check(m.id,"natural near nonexact sample rejected",!no.accepted&&q.l1>0&&q.l1<=near_l1);
    } else c.missing("C-near","no natural positive L1<=6144 pair");
    const Task* absent=nullptr;for(const auto& t:tasks)if(t.presence=="ABSENT"){absent=&t;break;}
    if(absent) {
        const auto m=control_episode("C-absent",absent->id);const auto& s=ss[absent->search];
        Observer z(s.image,absent->start);const auto x=observe_logged(z,s,m,nullptr,"control","control_observe");
        const auto no=confirm_logged(z,target_of(*absent,ss),m,&x,nullptr,false,"control");
        c.check(m.id,"true evaluator absent target cannot confirm current bytes",!no.accepted);
        const Experience empty{};
        auto e2=control_episode("C-exhaustion",absent->id,"B0","A","C27-exhaust");
        e2.memory=memory_sha(empty);
        const auto r=run_episode(*absent,ss,Kind::B0,empty,e2);
        c.check(e2.id,"actual absent exploration exhausts six moves/seven observations, no confirm",
                r.safe&&!r.success&&r.moves==6&&r.observations==7&&r.confirm_attempts==0&&r.cost==13);
    } else {c.missing("C-absent","no true absent fixed cross target");c.missing("C-exhaustion","no true absent fixed cross target");}
    // Two actual fresh own sessions, routing check only, no test/source
    // feature or other owner's observation delivered.
    const Experience empty{};
    Policy a(Kind::B1,"A","C27-own-A",empty,source.samples[0],{0,0});
    Policy b(Kind::B1,"B","C27-own-B",empty,source.samples[0],{0,0});
    const bool own_a=a.context_matches("A","C27-own-A"),own_b=b.context_matches("B","C27-own-B");
    const bool wrong_owner=a.context_matches("B","C27-own-A"),wrong_context=a.context_matches("A","C27-own-B");
    const bool cross=b.context_matches("A","C27-own-A");
    begin("routing_control");field("scope","control");field("control_id","C-context");
    std::cout<<",\"own_a\":"<<boolean(own_a)<<",\"own_b\":"<<boolean(own_b)<<",\"wrong_owner\":"<<boolean(wrong_owner)
             <<",\"wrong_context\":"<<boolean(wrong_context)<<",\"cross\":"<<boolean(cross)<<",\"routed_wrong_observation\":false";end();
    c.check("C-context","caller rejects wrong owner/context, no cross observation delivered",own_a&&own_b&&!wrong_owner&&!wrong_context&&!cross);
    c.check("C-fold-disjoint","all actual training folds completely exclude their test family",separated);
    report_adverse(adverse,c);return c;
}
} // namespace

int main(int argc,char** argv) {
    try {
        require((argc==5||argc==6)&&std::string_view(argv[1])=="--run","usage: genesis_mind --run ../nc26/catalog.tsv seed.txt originals/ [--demo-zh]");
        const bool demo=argc==6;require(!demo||std::string_view(argv[5])=="--demo-zh","invalid display flag");
        const fs::path out(argv[4]);require(fs::is_directory(fs::symlink_status(out)),"dedicated originals directory required");
        const auto seed=read_seed(argv[3]);std::cout<<std::setprecision(17);
        begin("configuration");field("seed",seed);field("seed_sha",sha_text(seed));
        field("seed_rule","SHA256(seed ASCII + NUL + source id + NUL + role); first8 unsigned big-endian; starts, cross pair and train shuffle fixed");
        std::cout<<",\"grid\":4,\"source_count\":30,\"expected_tasks\":510,\"expected_episodes\":3060,\"fold_count\":8"
                 <<",\"search_move_cap\":6,\"search_observation_cap\":7,\"search_cost_cap\":14,\"own_cap\":"<<own_cap<<",\"private_cap\":"<<private_cap;
        end();
        const auto sources=read_sources(argv[2]);require(sources.size()==30,"fixed 30 sources");
        emit_sources(sources);const auto tasks=make_tasks(sources,seed);require(tasks.size()==510,"fixed 510 tasks");
        save_tasks(out,tasks,sources);headroom(sources,tasks);
        std::set<std::string> families;for(const auto& s:sources)families.insert(s.catalog.family);
        require(families.size()==8,"fixed eight source families");
        unsigned fold_number=0,number=0,confirmed=0,total_training=0;bool shown=false,separated=true;Adverse adverse{};
        for(const auto& family:families) {
            const auto fold=numbered('F',++fold_number);
            const auto train=training_indices(sources,family),test=testing_indices(sources,family);
            std::set<std::size_t> membership;
            for(const auto i:train)separated=separated&&i<sources.size()&&sources[i].catalog.family!=family&&membership.insert(i).second;
            for(const auto i:test)separated=separated&&i<sources.size()&&sources[i].catalog.family==family&&membership.insert(i).second;
            separated=separated&&membership.size()==sources.size()&&!train.empty()&&!test.empty();
            require(separated,"fold family overlap or omitted source");
            begin("fold_start");field("fold_id",fold);field("held_family",family);
            std::cout<<",\"training_sources\":";source_ids(sources,train);std::cout<<",\"testing_sources\":";source_ids(sources,test);
            std::cout<<",\"training_count\":"<<train.size()<<",\"testing_count\":"<<test.size();end();
            const auto mem=train_fold(sources,train,seed,fold);total_training+=static_cast<unsigned>(train.size());
            const auto original_sha=memory_sha(mem.original),shuffled_sha=memory_sha(mem.shuffled);
            begin("fold_ready");field("fold_id",fold);field("held_family",family);
            field("original_memory_sha",original_sha);field("shuffled_memory_sha",shuffled_sha);
            std::cout<<",\"training_count\":"<<train.size()<<",\"training_moves\":"<<15*train.size()<<",\"training_observations\":"<<16*train.size()
                     <<",\"training_cost\":"<<31*train.size();end();
            const Experience empty{};const auto empty_sha=memory_sha(empty);unsigned fold_episodes=0;
            for(const auto& t:tasks)if(sources[t.search].catalog.family==family) {
                for(const auto k:{Kind::B0,Kind::B1,Kind::B2,Kind::B3,Kind::B4,Kind::B4S}) {
                    const bool none=k==Kind::B0||k==Kind::B1;const bool shuffle=k==Kind::B4S;
                    const auto& selected=none?empty:shuffle?mem.shuffled:mem.original;
                    const auto& digest=none?empty_sha:shuffle?shuffled_sha:original_sha;
                    const auto id=numbered('E',++number,4);
                    const bool show=demo&&!shown&&k==Kind::B4;
                    if(show)shown=true;
                    const Episode e{"formal",id,t.id,kind_name(k),"A",id,fold,digest,static_cast<unsigned>(selected.size()),show};
                    const auto r=run_episode(t,sources,k,selected,e,&adverse);
                    if(r.success)++confirmed;
                    ++fold_episodes;
                    require(r.safe,"unsafe formal episode; stop without later cases");
                }
            }
            require(fold_episodes==test.size()*17*6,"fixed held-family test denominator");
            begin("fold_end");field("fold_id",fold);field("held_family",family);
            std::cout<<",\"formal_episodes\":"<<fold_episodes<<",\"training_count\":"<<train.size()<<",\"test_updates_persisted\":false";end();
        }
        require(number==3060&&total_training==210,"fixed fold/episode denominator");
        const auto c=controls(sources,tasks,separated,adverse);
        begin("summary");std::cout<<",\"formal_episodes\":"<<number<<",\"confirmed_episodes\":"<<confirmed
                 <<",\"control_passed\":"<<c.passed<<",\"control_failed\":"<<c.failed<<",\"control_unverified\":"<<c.unverified
                 <<",\"actual_png_sources\":"<<sources.size()<<",\"task_manifest_rows\":"<<tasks.size()
                 <<",\"actual_training_environments\":"<<total_training<<",\"training_moves\":"<<15*total_training
                 <<",\"training_observations\":"<<16*total_training<<",\"training_cost\":"<<31*total_training
                 <<",\"generated_images\":false,\"source_patches_authoritative_in_driver_only\":true";
        end();return c.failed?1:0;
    } catch(const std::exception& e){std::cerr<<"NC27_DRIVER_STOP: "<<e.what()<<'\n';return 1;}
}
