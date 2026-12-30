#pragma once
#include "operation.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace genesis_nc13 {

// Actor-side decision record. No raw data, path, identity, split label,
// digest, other-arm outcome, CPU weighting, or oracle enters this API.
struct PolicyChoice {
    bool accepted{};
    Op op{Op::raw};
    std::array<double,3> predictions{};
    bool exploration{};
};

namespace learner_detail {
constexpr std::array<Op,3> arms{Op::raw,Op::fast,Op::dense};
inline std::size_t arm(Op op) noexcept {return static_cast<std::size_t>(op);}
inline bool valid_features(const Features& f) noexcept {
    for(double x:f.x)if(!std::isfinite(x)||x<0||x>1)return false;
    return true;
}
inline bool same_features(const Features& a,const Features& b) noexcept {return a.x==b.x;}
inline std::optional<double> reward(const Receipt& r) noexcept {
    if(arm(r.op)>=arms.size() || !r.ok || !r.roundtrip_verified ||
       !r.input_bytes || r.input_bytes>262144u || !r.output_bytes)return std::nullopt;
    if(r.op==Op::raw && r.input_bytes!=r.output_bytes)return std::nullopt;
    // Exact size reward, including negative savings for expansion. CPU
    // and workspace remain separately reported own operation metadata.
    return 1.0-static_cast<double>(r.output_bytes)/static_cast<double>(r.input_bytes);
}
} // namespace learner_detail

// No-training B4: pre-result fixed generic prefix thresholds. The length
// feature is log1p(bytes)/log1p(262144), entropy feature is Shannon/8.
inline Op fixed_rule(const Features& f) noexcept {
    if(!learner_detail::valid_features(f))return Op::raw;
    const double short_limit=std::log1p(64.0)/std::log1p(262144.0);
    if(f.x[0]<short_limit || f.x[2]>=0.95)return Op::raw;
    return f.x[2]>=0.80?Op::fast:Op::dense;
}

struct RunningMean {
    double sum{};
    std::uint32_t count{};
    double prediction() const noexcept {return count?sum/static_cast<double>(count):0.0;}
    void add(double reward) noexcept {sum+=reward;++count;}
    bool operator==(const RunningMean& other) const noexcept {
        return sum==other.sum && count==other.count;
    }
};

// B3: only empirical per-operation means from the actor's own valid
// training receipts. Unobserved operations have no learned advantage.
struct MeanModel {
    std::array<RunningMean,3> means{};
    std::array<double,3> predict(const Features&) const noexcept {
        std::array<double,3> p{};
        for(std::size_t i=0;i<p.size();++i)p[i]=means[i].prediction();
        return p;
    }
    void update(const Features&,Op op,double y) noexcept {means[learner_detail::arm(op)].add(y);}
    bool operator==(const MeanModel& other) const noexcept {return means==other.means;}
};

// B5: fixed linear online regression on five normalized public features
// and a bias. Fixed alpha=.1, L2=.01 (including bias), zero initialization,
// predictions clipped to [-16,1], weights clipped to [-16,16]. Only the
// selected arm is adjusted; no held-example optimization or replay.
struct LinearModel {
    std::array<std::array<double,6>,3> weights{};
    static constexpr double alpha=0.1,regularization=0.01;
    double predict_arm(const Features& f,std::size_t i) const noexcept {
        double result=weights[i][0];
        for(std::size_t j=0;j<f.x.size();++j)result+=weights[i][j+1]*f.x[j];
        return std::clamp(result,-16.0,1.0);
    }
    std::array<double,3> predict(const Features& f) const noexcept {
        std::array<double,3> p{};
        for(std::size_t i=0;i<p.size();++i)p[i]=predict_arm(f,i);
        return p;
    }
    void update(const Features& f,Op op,double y) noexcept {
        const auto i=learner_detail::arm(op);
        const double error=y-predict_arm(f,i);
        for(std::size_t j=0;j<weights[i].size();++j) {
            const double x=j==0?1.0:f.x[j-1];
            auto& w=weights[i][j];
            w=std::clamp(w+alpha*(error*x-regularization*w),-16.0,16.0);
        }
    }
    bool operator==(const LinearModel& other) const noexcept {return weights==other.weights;}
};

// B6: fixed four cells, entropy>=.75 and printable>=.8. A missing cell
// falls back to the global own-receipt mean for that arm, unseen to zero.
struct BucketModel {
    std::array<RunningMean,3> global{};
    std::array<std::array<RunningMean,3>,4> cells{};
    static std::size_t bin(const Features& f) noexcept {
        return (f.x[2]>=0.75?2u:0u)+(f.x[4]>=0.8?1u:0u);
    }
    std::array<double,3> predict(const Features& f) const noexcept {
        std::array<double,3> p{};const auto& cell=cells[bin(f)];
        for(std::size_t i=0;i<p.size();++i)
            p[i]=cell[i].count?cell[i].prediction():global[i].prediction();
        return p;
    }
    void update(const Features& f,Op op,double y) noexcept {
        const auto i=learner_detail::arm(op);
        global[i].add(y);cells[bin(f)][i].add(y);
    }
    bool operator==(const BucketModel& other) const noexcept {
        return global==other.global && cells==other.cells;
    }
};

template<class Model>
class Policy {
    struct Pending { Features features{};Op op{Op::raw};bool training{}; };
    Model model_{};
    std::optional<Pending> pending_{};
    std::optional<Receipt> last_{};
    std::uint32_t choices_{},training_choices_{},receipts_{},updates_{},invalid_receipts_{};

public:
    Policy() noexcept=default;

    // Exact logical model snapshot is available for held-freeze checks,
    // not a raw memory/padding hash. It contains no receipt or raw sample.
    const Model& model() const noexcept {return model_;}
    std::uint32_t choices() const noexcept {return choices_;}
    std::uint32_t training_choices() const noexcept {return training_choices_;}
    std::uint32_t updates() const noexcept {return updates_;}
    std::uint32_t training_updates() const noexcept {return updates_;}
    std::uint32_t receipts() const noexcept {return receipts_;}
    std::uint32_t invalid_receipts() const noexcept {return invalid_receipts_;}
    bool pending() const noexcept {return pending_.has_value();}
    const std::optional<Receipt>& last_receipt() const noexcept {return last_;}

    std::array<double,3> predict(const Features& f) const noexcept {
        if(!learner_detail::valid_features(f))return {};
        return model_.predict(f);
    }
    PolicyChoice choose(const Features& f,bool training) noexcept {
        if(pending_||!learner_detail::valid_features(f))return {};
        const auto p=model_.predict(f);
        for(double x:p)if(!std::isfinite(x))return {};
        const bool explore=training && training_choices_<9u;
        std::size_t chosen=0;
        if(explore)chosen=training_choices_%learner_detail::arms.size();
        else for(std::size_t i=1;i<p.size();++i)
            if(p[i]>p[chosen])chosen=i; // fixed RAW/FAST/DENSE tie order
        const auto op=learner_detail::arms[chosen];
        pending_=Pending{f,op,training};
        ++choices_;
        if(training)++training_choices_;
        return {true,op,p,explore};
    }

    // The external operation authority must supply the actual chosen own
    // receipt. Match exact bounded feature/operation/phase, never accept
    // another arm or train from an unchosen receipt. No sample ID or raw
    // bytes are available to authenticate the actor's caller itself.
    bool learn(const Features& f,const Receipt& r,bool training) noexcept {
        if(!pending_||training!=pending_->training || r.op!=pending_->op ||
           !learner_detail::same_features(f,pending_->features))return false;
        pending_.reset();
        last_=r;
        ++receipts_;
        const auto y=learner_detail::reward(r);
        if(!y) {++invalid_receipts_;return false;}
        // Held evaluation may record its own receipt/clear pending, but
        // the exact model state and training update count cannot change.
        if(training) {model_.update(f,r.op,*y);++updates_;}
        return true;
    }
};

using MeanPolicy=Policy<MeanModel>;
using LinearPolicy=Policy<LinearModel>;
using BucketPolicy=Policy<BucketModel>;
static_assert(sizeof(MeanPolicy)<=16384 && sizeof(LinearPolicy)<=16384 &&
              sizeof(BucketPolicy)<=16384,"NC13 bounded private policy state");

} // namespace genesis_nc13
