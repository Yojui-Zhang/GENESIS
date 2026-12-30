#include "policy.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
#include <string_view>
#include <tuple>
#include <utility>

namespace nc26 {
namespace {
constexpr unsigned n_common=16,max_search_observations=7;
bool in_bounds(Position p) noexcept{return p.x>=0&&p.x<4&&p.y>=0&&p.y<4;}
bool context_ok(std::string_view s) noexcept{
    if(s.empty()||s.size()>128)return false;
    for(char c:s)if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='.'||c==':'||c=='-'))return false;
    return true;
}
std::size_t capacity(PolicyKind k){
    switch(k){
        case PolicyKind::B0:case PolicyKind::B1:return 0;
        case PolicyKind::B2:return 4;
        case PolicyKind::B3:case PolicyKind::B4:return 16;
    }
    throw std::invalid_argument("invalid opaque policy strategy");
}
Position common(unsigned i) noexcept{
    const auto row=static_cast<int>(i/4),offset=static_cast<int>(i%4);
    return {row%2==0?offset:3-offset,row};
}
unsigned common_index(Position p) noexcept{
    return static_cast<unsigned>(4*p.y+(p.y%2==0?p.x:3-p.x));
}
unsigned row_major(Position p) noexcept{return static_cast<unsigned>(4*p.y+p.x);}
std::uint16_t mask(Position p) noexcept{return static_cast<std::uint16_t>(1u<<row_major(p));}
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
Action toward(Position cur,Position goal) noexcept{
    // Deterministic row-major tie among immediate legal shortest steps.
    constexpr std::array<Action,4> order{{Action::UP,Action::LEFT,Action::RIGHT,Action::DOWN}};
    const int d=manhattan(cur,goal);
    if(d<=0)return Action::STOP;
    for(const auto a:order){
        const auto p=step(cur,a);
        if(in_bounds(p)&&manhattan(p,goal)==d-1)return a;
    }
    return Action::STOP;
}
unsigned difference(const Patch& a,const Patch& b) noexcept{
    unsigned score=0;
    for(std::size_t i=0;i<a.size();++i){
        const auto x=static_cast<unsigned>(a[i]),y=static_cast<unsigned>(b[i]);
        score+=x>y?x-y:y-x;
    }
    return score;
}
bool systematic(Position cur,std::uint16_t seen,Position& out) noexcept{
    bool found=false;
    for(int y=0;y<4;++y)for(int x=0;x<4;++x){
        const Position p{x,y};
        if(seen&mask(p))continue;
        if(!found||std::make_tuple(manhattan(cur,p),row_major(p))<std::make_tuple(manhattan(cur,out),row_major(out))){
            out=p;found=true;
        }
    }
    return found;
}
}
Policy::Policy(PolicyKind k,std::string owner,std::string context)
    :kind_(k),self_(fm17::create_individual(owner)),context_(std::move(context)){
    if(!context_ok(context_))throw std::invalid_argument("invalid opaque episode context");
    retained_.reserve(capacity(kind_));
    if(logical_bytes()>fm17::PRIVATE_LIMIT)throw std::runtime_error("private episode exceeds bound");
}
std::size_t Policy::logical_bytes() const{
    // Embedded self header counted by its native logical_bytes, not twice.
    // Conservative charge for actual reserved retained vector and context
    // capacity (including SSO overcount); all other fields incl target patch
    // and search mask counted by sizeof(Policy). No external image or cache.
    return self_.logical_bytes()+sizeof(*this)-sizeof(self_)+
           retained_.capacity()*sizeof(Observation)+context_.capacity()+1;
}
bool Policy::context_matches(std::string owner,std::string context) const{
    // A caller-side routing guard, not process-level memory isolation or
    // proof of genuine observation provenance.
    return owner==self_.identity&&context==context_;
}
bool Policy::retains(Position p) const noexcept{
    return std::any_of(retained_.begin(),retained_.end(),[&](const Observation& v){return v.pos==p;});
}
void Policy::acquire(const Observation& v){
    if(revealed_||closed_||acquired_>=n_common||v.serial!=acquired_+1||v.pos!=common(acquired_))
        throw std::invalid_argument("common observation order/phase mismatch");
    const auto cap=capacity(kind_);
    if(cap){
        if(retained_.size()==cap)retained_.erase(retained_.begin());
        retained_.push_back(v); // actual local sample received before target
    }
    ++acquired_;
    // Retained capacity precharged at construction; no target-conditioned
    // memory admission or later search-observation history expansion.
}
void Policy::reveal(const Patch& target){
    if(acquired_!=n_common||revealed_||closed_)throw std::invalid_argument("target reveal requires complete common phase");
    target_=target;revealed_=true;
}
Action Policy::choose(const Observation& current){
    // The driver supplies only its new actual local observation, not an
    // action answer. Refuse a duplicate/out-of-phase/noncausal position
    // before changing any state. The driver owns actual movement receipts.
    if(!revealed_||closed_||searched_>=max_search_observations||
       current.serial!=n_common+searched_+1||!in_bounds(current.pos)||current.pos!=expected_pos_)
        return Action::STOP;
    ++searched_;
    if(kind_!=PolicyKind::B0)search_seen_=static_cast<std::uint16_t>(search_seen_|mask(current.pos));
    // Semantic/approximate target navigation is not exact confirmation.
    // Only the current fresh actual bytes can justify this proposed CONFIRM;
    // Observer::confirm is separately required to establish real success.
    if(current.pixels==target_){closed_=true;return Action::CONFIRM;}
    if(searched_==max_search_observations){closed_=true;return Action::STOP;}
    Position goal{};bool found=false;
    if(kind_==PolicyKind::B0){
        const unsigned i=common_index(current.pos);
        if(i>0){goal=common(i-1);found=true;} // fixed reverse route, no memory content or visited updates
    }else{
        if(kind_==PolicyKind::B2||kind_==PolicyKind::B3||kind_==PolicyKind::B4){
            const Observation* best=nullptr;unsigned best_difference=0;
            for(const auto& v:retained_){
                // Positions actually searched can no longer be candidate
                // destinations. Any fresh exact observation already confirmed
                // above; do not revisit a disproven sample location.
                if(search_seen_&mask(v.pos))continue;
                unsigned d=0;
                if(kind_==PolicyKind::B4){
                    if(v.pixels!=target_)continue; // exact byte lookup only, no approximate score
                }else d=difference(v.pixels,target_);
                if(!best||std::make_tuple(d,manhattan(current.pos,v.pos),row_major(v.pos))<
                          std::make_tuple(best_difference,manhattan(current.pos,best->pos),row_major(best->pos))){
                    best=&v;best_difference=d;
                }
            }
            if(best){goal=best->pos;found=true;}
        }
        if(!found)found=systematic(current.pos,search_seen_,goal);
    }
    if(!found){closed_=true;return Action::STOP;}
    const auto next=toward(current.pos,goal);
    if(next==Action::STOP){closed_=true;return next;}
    expected_pos_=step(current.pos,next); // prospective route handle only
    // A shortest step may transit a prior visited cell to reach an
    // unvisited destination; no revisits without an outstanding purpose.
    return next;
}
}
