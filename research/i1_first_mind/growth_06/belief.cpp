#include "belief.hpp"
#include <stdexcept>

namespace gnle4 {
namespace {
constexpr double prior=3.5;
constexpr std::uint32_t capacity=65536; // same per-cell ceiling as the native mean
int key(int surface,int hand) {
    if(hand<0||hand>1||surface < -1||surface>2)
        throw std::invalid_argument("invalid observed surface/hand");
    return surface<0?-1:3*hand+surface;
}
} // namespace

Belief::Belief(int arm):arm_(arm) {
    if(arm<0||arm>3)throw std::invalid_argument("unknown belief arm");
}

bool Belief::known(int s,int h) const {
    const int k=key(s,h);
    return k>=0&&cells_[k].observations!=0;
}

double Belief::predict(int s,int h) const {
    const int k=key(s,h);
    if(k<0||cells_[k].observations==0)return prior;
    return arm_==2?mean_.predict(s,h):static_cast<double>(cells_[k].incumbent);
}

CellBelief Belief::cell(int s,int h) const {
    const int k=key(s,h);
    if(k<0)return {prior,-1,0,0,0};
    const auto& c=cells_[k];
    return {predict(s,h),c.candidate,c.candidate<0?0:1,
            static_cast<int>(c.observations),static_cast<int>(c.revisions)};
}

void Belief::update(int s,int h,int actual_cost) {
    const int k=key(s,h);
    if(k<0||actual_cost<1||actual_cost>6)
        throw std::invalid_argument("not a complete observed entry cost");
    auto& c=cells_[k];
    if(c.observations>=capacity)throw std::overflow_error("entry capacity");
    if(arm_==2) {
        // A new valid sample changes the cumulative mean iff it differs from
        // the old mean. A nonintegral old mean is >=1/65536 from an integer.
        const bool revised=c.observations!=0 && mean_.predict(s,h)!=actual_cost;
        mean_.update(s,h,actual_cost);
        if(revised)++c.revisions;
    } else if(c.observations==0) {
        c.incumbent=static_cast<std::int8_t>(actual_cost);
    } else if(arm_==1) {
        if(c.incumbent!=actual_cost) {
            c.incumbent=static_cast<std::int8_t>(actual_cost);
            ++c.revisions;
        }
    } else if(arm_==3) {
        if(actual_cost==c.incumbent) {
            c.candidate=-1; // agreement with the incumbent cancels pending evidence
        } else if(actual_cost==c.candidate) {
            c.incumbent=c.candidate;
            c.candidate=-1; // second same-condition match commits; no pending candidate
            ++c.revisions;
        } else {
            c.candidate=static_cast<std::int8_t>(actual_cost); // replaces prior candidate, support=1
        }
    } // arm 0 never changes its first observed value
    ++c.observations;
}

gnle3::CostModel Belief::planner_view() const {
    for(const auto& c:cells_)
        if(c.observations==0)throw std::logic_error("planner view requires full own entry coverage");
    if(arm_==2)return mean_; // actual own observations only; no pseudo-observations
    gnle3::Law estimates{};
    for(int h=0;h<2;++h)for(int s=0;s<3;++s)
        estimates[h][s]=cells_[3*h+s].incumbent;
    // Mode 1 is only the original planner's read-only integer-table format.
    // This method accepts NO outside law or scenario and does not call law().
    gnle3::CostModel view(1);
    view.set_known(estimates);
    return view;
}

std::uint64_t Belief::fingerprint() const {
    // Stable little-endian logical-field encoding; trace comparison, not identity proof.
    std::uint64_t out=14695981039346656037ULL;
    auto word=[&out](std::uint32_t v) {
        for(int i=0;i<4;++i){out^=v&255U;out*=1099511628211ULL;v>>=8;}
    };
    word(static_cast<std::uint32_t>(arm_));
    for(const auto& c:cells_) {
        word(c.observations);word(c.revisions);
        word(static_cast<std::uint32_t>(c.incumbent+1));
        word(static_cast<std::uint32_t>(c.candidate+1)); // also encodes pending support 0/1
    }
    const auto m=mean_.fingerprint();
    word(static_cast<std::uint32_t>(m));word(static_cast<std::uint32_t>(m>>32));
    return out;
}

std::size_t Belief::private_bytes() const {
    return sizeof(Belief)+sizeof(gnle3::CostModel); // counts one transient planner view too
}
} // namespace gnle4
