#include "policy.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <string_view>
#include <tuple>
#include <utility>

namespace nc27 {
namespace {
constexpr unsigned observation_cap=7,move_cap=6,max_environments=30;
constexpr std::size_t private_cap=128*1024;
// Conservative bounded scratch charge including returned Decision,
// local features, fixed planner arrays and DFS frame depth<=6. Not an
// allocator/RSS measurement; all retained storage separately accounted.
constexpr std::size_t scratch_charge=4096;
constexpr double tolerance=1e-12;
constexpr std::array<Action,4> action_order{{Action::UP,Action::LEFT,Action::RIGHT,Action::DOWN}};
constexpr std::array<Position,16> cycle{{
    {0,0},{1,0},{2,0},{3,0},{3,1},{2,1},{1,1},{1,2},
    {2,2},{3,2},{3,3},{2,3},{1,3},{0,3},{0,2},{0,1}
}};
bool valid(Position p) noexcept{return p.x>=0&&p.x<4&&p.y>=0&&p.y<4;}
unsigned idx(Position p) noexcept{return static_cast<unsigned>(4*p.y+p.x);}
Position pos(unsigned i) noexcept{return {static_cast<int>(i%4),static_cast<int>(i/4)};}
std::uint16_t bit(Position p) noexcept{return static_cast<std::uint16_t>(1u<<idx(p));}
std::uint16_t bit(unsigned i) noexcept{return static_cast<std::uint16_t>(1u<<i);}
bool context_ok(std::string_view s) noexcept {
    if(s.empty()||s.size()>128)return false;
    for(char c:s)if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='.'||c==':'||c=='-'))return false;
    return true;
}
bool has_memory(Kind k){
    switch(k){
        case Kind::B0:case Kind::B1:return false;
        case Kind::B2:case Kind::B3:case Kind::B4:case Kind::B4S:return true;
    }
    throw std::invalid_argument("invalid exploration strategy");
}
bool adaptive(Kind k) noexcept{return k==Kind::B4||k==Kind::B4S;}
bool weighted(Kind k) noexcept{return k==Kind::B3||adaptive(k);}
Position step(Position p,Action a) noexcept{
    switch(a){
        case Action::UP:--p.y;break;
        case Action::DOWN:++p.y;break;
        case Action::LEFT:--p.x;break;
        case Action::RIGHT:++p.x;break;
        case Action::CONFIRM:case Action::STOP:break;
    }
    return p;
}
Action toward(Position p,Position goal) noexcept{
    const int d=nc26::manhattan(p,goal);
    if(d<=0)return Action::STOP;
    for(auto a:action_order){
        const auto v=step(p,a);
        if(valid(v)&&nc26::manhattan(v,goal)==d-1)return a;
    }
    return Action::STOP;
}
Action systematic(Position p,std::uint16_t seen) noexcept{
    unsigned goal=0;bool found=false;
    for(unsigned i=0;i<16;++i){
        if(seen&bit(i))continue;
        if(!found||std::make_tuple(nc26::manhattan(p,pos(i)),i)<std::make_tuple(nc26::manhattan(p,pos(goal)),goal)){
            goal=i;found=true;
        }
    }
    return found?toward(p,pos(goal)):Action::STOP;
}
void normalize(std::array<double,16>& m,std::uint16_t seen) noexcept{
    double total=0;
    for(unsigned i=0;i<16;++i){
        if(seen&bit(i))m[i]=0;
        total+=m[i];
    }
    if(total>0&&std::isfinite(total))for(auto& x:m)x/=total;
    else m={};
}
std::array<double,16> uniform(std::uint16_t seen) noexcept{
    std::array<double,16> d{};d.fill(1.0);normalize(d,seen);return d;
}
// Exact finite search of candidate action sequences, not actual operations.
// Store only path ranks, scores and one <=16-bit within-path visit mask.
// Accumulate mass only when a path first reaches a cell not already seen.
struct Planner{
    const std::array<double,16>& mass;
    unsigned limit;
    std::array<unsigned,move_cap> current{},best{};
    unsigned best_length=0;
    double best_score=0;
    bool found=false;
    Planner(const std::array<double,16>& p,unsigned n):mass(p),limit(n){}
    void consider(unsigned length,double score) noexcept{
        bool replace=!found||score>best_score+tolerance;
        if(found&&std::abs(score-best_score)<=tolerance){
            replace=length<best_length||(length==best_length&&
                    std::lexicographical_compare(current.begin(),current.begin()+length,best.begin(),best.begin()+best_length));
        }
        if(replace){found=true;best_score=score;best_length=length;best=current;}
    }
    void dfs(Position p,std::uint16_t visited,unsigned depth,double score) noexcept{
        if(depth>=limit)return;
        for(unsigned rank=0;rank<action_order.size();++rank){
            const auto q=step(p,action_order[rank]);
            if(!valid(q))continue;
            const auto mark=bit(q);
            const double next=score+((visited&mark)?0.0:mass[idx(q)]);
            current[depth]=rank;consider(depth+1,next);
            dfs(q,static_cast<std::uint16_t>(visited|mark),depth+1,next);
        }
    }
    Action run(Position p,std::uint16_t seen) noexcept{
        dfs(p,seen,0,0.0);
        return found&&best_score>0&&best_length>0?action_order[best[0]]:systematic(p,seen);
    }
};
}
Policy::Policy(Kind k,std::string owner,std::string context,Experience memory,const Patch& target,Position start)
    :kind_(k),self_(fm17::create_individual(owner)),context_(std::move(context)),
     memory_(std::move(memory)),target_(target),expected_(start){
    if(!context_ok(context_)||!valid(start))throw std::invalid_argument("invalid opaque exploration context or start");
    const bool uses=has_memory(kind_);
    if((uses&&memory_.empty())||(!uses&&!memory_.empty())||memory_.size()>max_environments)
        throw std::invalid_argument("invalid private training memory for strategy");
    if(uses)target_feature_=feature(target_);
    if(weighted(kind_)){
        // Target-feature location weights from chronologically owned past
        // maps only. No current image, position label, family or target ID.
        target_weights_.resize(memory_.size());
        for(std::size_t e=0;e<memory_.size();++e)
            for(unsigned i=0;i<16;++i)
                target_weights_[e][i]=1.0/(1.0+static_cast<double>(distance(target_feature_,memory_[e][i]))/256.0);
    }
    if(adaptive(kind_))residual_sums_.resize(memory_.size());
    if(own_bytes()>fm17::PRIVATE_LIMIT||logical_bytes()>private_cap)
        throw std::runtime_error("private exploration byte cap exceeded");
}
std::size_t Policy::logical_bytes() const{
    return own_bytes()+sizeof(*this)-sizeof(self_)+context_.capacity()+1+
        memory_.capacity()*sizeof(FeatureMap)+target_weights_.capacity()*sizeof(std::array<double,16>)+
        residual_sums_.capacity()*sizeof(unsigned)+scratch_charge;
}
bool Policy::context_matches(std::string owner,std::string context) const{
    // Caller-side routing guard, not process-level isolation.
    return owner==self_.identity&&context==context_;
}
Decision Policy::choose(const Observation& current){
    Decision out;
    out.remaining=observations_?observation_cap-observations_:move_cap;
    if(closed_||observations_>=observation_cap||current.serial!=observations_+1||
       !valid(current.pos)||current.pos!=expected_)return out;
    ++observations_;
    out.remaining=observation_cap-observations_;
    const auto p=current.pos;
    const auto mark=bit(p);
    if(!(seen_&mark)){
        seen_=static_cast<std::uint16_t>(seen_|mark);++unique_;
        if(adaptive(kind_)){
            const Feature actual=feature(current.pixels);
            // Each distinct actual position contributes once, including
            // an exact final observation. Revisit does not change residual.
            for(std::size_t e=0;e<memory_.size();++e)
                residual_sums_[e]+=distance(actual,memory_[e][idx(p)]);
        }
    }
    bool exemplar=false;unsigned goal=0;
    if(kind_==Kind::B0||kind_==Kind::B1){
        out.prior=uniform(seen_);out.posterior=out.prior;
    }else if(kind_==Kind::B2){
        unsigned best_d=0;std::size_t best_e=0;
        for(std::size_t e=0;e<memory_.size();++e)for(unsigned i=0;i<16;++i){
            if(seen_&bit(i))continue;
            const unsigned d=distance(target_feature_,memory_[e][i]);
            if(!exemplar||std::make_tuple(d,nc26::manhattan(p,pos(i)),i,e)<
                         std::make_tuple(best_d,nc26::manhattan(p,pos(goal)),goal,best_e)){
                exemplar=true;goal=i;best_d=d;best_e=e;
            }
        }
        if(exemplar)out.prior[goal]=1.0;
        else out.prior=uniform(seen_);
        out.posterior=out.prior;
    }else{
        // Sum in training order then normalize over currently unvisited
        // positions in row-major order; no source or family metadata.
        for(std::size_t e=0;e<memory_.size();++e){
            const double env_weight=adaptive(kind_)?
                std::exp(-(static_cast<double>(residual_sums_[e])/static_cast<double>(unique_))/1024.0):1.0;
            for(unsigned i=0;i<16;++i){
                out.prior[i]+=target_weights_[e][i];
                out.posterior[i]+=env_weight*target_weights_[e][i];
            }
        }
        normalize(out.prior,seen_);normalize(out.posterior,seen_);
        if(adaptive(kind_)){
            for(unsigned i=0;i<16;++i)
                if(std::abs(out.posterior[i]-out.prior[i])>tolerance){out.changed=true;break;}
        }
    }
    // Always exact raw current observation before any other action/budget
    // branch. A proposed candidate never confirms a distant/approximate
    // position; actual confirmation must be separately receipted by driver.
    if(current.pixels==target_){out.action=Action::CONFIRM;closed_=true;return out;}
    if(!out.remaining){closed_=true;return out;}
    if(kind_==Kind::B0){
        const auto it=std::find(cycle.begin(),cycle.end(),p);
        if(it!=cycle.end()){
            const auto i=static_cast<std::size_t>(it-cycle.begin());
            out.action=toward(p,cycle[(i+1)%cycle.size()]);
        }
    }else if(kind_==Kind::B1)out.action=systematic(p,seen_);
    else if(kind_==Kind::B2)out.action=exemplar?toward(p,pos(goal)):systematic(p,seen_);
    else {
        Planner planner(out.posterior,out.remaining);
        out.action=planner.run(p,seen_);
    }
    if(out.action==Action::STOP){closed_=true;return out;}
    expected_=step(p,out.action); // prospective next observation routing only
    return out;
}
}
