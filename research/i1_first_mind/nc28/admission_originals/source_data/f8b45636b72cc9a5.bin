#pragma once
#include "retrieval.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace genesis_nc14 {

// Conditional strategy only, after the external development headroom gate.
// Features and selected yes/no feedback, not query text, corpus, target,
// other-operation result, task ID, filename, path, or split identity.
struct PolicyChoice {
    bool accepted{};
    Op op{Op::title};
    std::array<double,3> predictions{};
    bool exploration{};
};
struct Feedback { Op op{};bool positive{}; };

namespace policy_detail {
constexpr std::array<Op,3> arms{Op::title,Op::body,Op::combined};
inline bool valid(const Features& f) noexcept {
    for(double x:f.x)if(!std::isfinite(x)||x<0||x>1)return false;
    return true;
}
} // namespace policy_detail

// Fixed pre-result query-only baseline, no target or outcome.
inline Op fixed_rule(const Features& f) noexcept {
    if(!policy_detail::valid(f))return Op::title;
    if(f.x[0]<=12.0/1024.0&&f.x[1]<0.5)return Op::title;
    if(f.x[0]>=48.0/1024.0||f.x[1]>=0.5)return Op::body;
    return Op::combined;
}

// B3: observed selected-arm positive fraction, unseen zero.
struct MeanModel {
    std::array<std::uint32_t,3> positive{},count{};
    std::array<double,3> predict(const Features&) const noexcept {
        std::array<double,3> p{};
        for(std::size_t i=0;i<p.size();++i)
            p[i]=count[i]?static_cast<double>(positive[i])/count[i]:0.0;
        return p;
    }
    void update(const Features&,Op op,bool y) noexcept {
        const auto i=static_cast<std::size_t>(op);
        positive[i]+=y;++count[i];
    }
    bool operator==(const MeanModel& m) const noexcept {return positive==m.positive&&count==m.count;}
};

// B5: same bounded online linear update form as NC13; five generic
// features+bias, zero init, alpha=.1 L2=.01, weights[-16,16] and
// positive-fraction prediction clipped [0,1]. Not calibrated probability.
struct LinearModel {
    std::array<std::array<double,6>,3> weights{};
    static constexpr double alpha=.1,regularization=.01;
    double arm(const Features& f,std::size_t i) const noexcept {
        double z=weights[i][0];
        for(std::size_t j=0;j<f.x.size();++j)z+=weights[i][j+1]*f.x[j];
        return std::clamp(z,0.0,1.0);
    }
    std::array<double,3> predict(const Features& f) const noexcept {
        std::array<double,3> p{};
        for(std::size_t i=0;i<p.size();++i)p[i]=arm(f,i);
        return p;
    }
    void update(const Features& f,Op op,bool y) noexcept {
        const auto i=static_cast<std::size_t>(op);
        const double err=static_cast<double>(y)-arm(f,i);
        for(std::size_t j=0;j<weights[i].size();++j){
            auto& w=weights[i][j];
            const double x=j==0?1.0:f.x[j-1];
            w=std::clamp(w+alpha*(err*x-regularization*w),-16.0,16.0);
        }
    }
    bool operator==(const LinearModel& m) const noexcept {return weights==m.weights;}
};

template<class Model>
class Policy {
    struct Pending { Features features{};Op op{};bool training{}; };
    Model model_{};
    std::optional<Pending> pending_{};
    std::optional<Feedback> last_{};
    std::uint32_t choices_{},training_choices_{},updates_{},receipts_{};
public:
    Policy() noexcept=default;
    const Model& model() const noexcept {return model_;}
    std::uint32_t choices() const noexcept {return choices_;}
    std::uint32_t training_choices() const noexcept {return training_choices_;}
    std::uint32_t training_updates() const noexcept {return updates_;}
    std::uint32_t updates() const noexcept {return updates_;}
    std::uint32_t receipts() const noexcept {return receipts_;}
    bool pending() const noexcept {return pending_.has_value();}
    const std::optional<Feedback>& last_feedback() const noexcept {return last_;}
    std::array<double,3> predict(const Features& f) const noexcept {
        return policy_detail::valid(f)?model_.predict(f):std::array<double,3>{};
    }
    PolicyChoice choose(const Features& f,bool training) noexcept {
        if(pending_||!policy_detail::valid(f))return {};
        const auto p=model_.predict(f);
        for(double v:p)if(!std::isfinite(v))return {};
        const bool exploration=training&&training_choices_<9;
        std::size_t i=0;
        if(exploration)i=training_choices_%3;
        else for(std::size_t j=1;j<p.size();++j)if(p[j]>p[i])i=j;
        const auto op=policy_detail::arms[i];
        pending_=Pending{f,op,training};
        ++choices_;
        if(training)++training_choices_;
        return {true,op,p,exploration};
    }
    bool learn(const Features& f,Op op,bool reward,bool training) noexcept {
        if(!pending_||pending_->op!=op||pending_->training!=training||
           pending_->features.x!=f.x)return false;
        pending_.reset();last_=Feedback{op,reward};++receipts_;
        if(training){model_.update(f,op,reward);++updates_;}
        return true;
    }
};
using MeanPolicy=Policy<MeanModel>;
using LinearPolicy=Policy<LinearModel>;
static_assert(sizeof(MeanPolicy)<=16384&&sizeof(LinearPolicy)<=16384,
              "NC14 bounded private strategy and one chosen-feedback state");

} // namespace genesis_nc14
