#include "model.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <stdexcept>

namespace gnle2 {
namespace {
using Prob = std::array<double,3>;
using Features = std::array<double,16>;

constexpr double kTie = 1e-12;
constexpr int kBlank = -1, kConflict = -2;

bool bit(int x) { return x == 0 || x == 1; }
void check(Context c, int h) {
    if (!bit(c.holding) || !bit(c.known) || !bit(c.wall) ||
        !bit(c.object) || !bit(h) || (!c.known && (c.wall || c.object)))
        throw std::invalid_argument("invalid local context or handle");
}

int outcome(Effect e) {
    const int y = static_cast<int>(e);
    if (y < 0 || y > 3) throw std::invalid_argument("invalid effect");
    return y;
}

unsigned key(Context c, int h) {
    return static_cast<unsigned>(((((h*2+c.holding)*2+c.known)*2+c.wall)*2)+c.object);
}

Features features(Context c, int h) {
    const std::array<int,5> v{{2*h-1, 2*c.holding-1, 2*c.known-1,
                              2*c.wall-1, 2*c.object-1}};
    Features x{};
    unsigned n = 0;
    x[n++] = 0.25;
    for (int t : v) x[n++] = 0.25*t;
    for (unsigned i=0; i<v.size(); ++i)
        for (unsigned j=i+1; j<v.size(); ++j) x[n++] = 0.25*v[i]*v[j];
    return x;
}

int winner(const Prob& p) {
    int k = 0;
    for (int i=1; i<3; ++i) if (p[i] > p[k]) k = i;
    return k;
}

double margin(const Prob& p, int k) {
    return p[k] - std::max(p[(k+1)%3], p[(k+2)%3]);
}

Prediction uniform() {
    return {{{1.0/3.0, 1.0/3.0, 1.0/3.0}}, false};
}

Prediction exact(Effect y) {
    Prediction q{{{0.,0.,0.}}, true};
    q.p[static_cast<int>(y)] = 1.;
    return q;
}

Prediction with_confidence(const Prob& p, bool evidence) {
    const int k = winner(p);
    return {p, evidence && p[k] >= 0.5 && margin(p,k) >= 0.10};
}

// Explicit, little-endian logical field encoding (no structure padding).
void mix(std::uint64_t& v, std::uint64_t x, unsigned bytes) {
    for (unsigned j=0; j<bytes; ++j) {
        v ^= (x & 0xffU);
        v *= UINT64_C(1099511628211);
        x >>= 8;
    }
}
} // namespace

Effect predicted_effect(const Prediction& q) noexcept {
    if (!q.certain) return Effect::Unknown;
    const int k=winner(q.p);
    return margin(q.p,k)>kTie ? static_cast<Effect>(k) : Effect::Unknown;
}

Model::Model(int arm) : arm_(arm) {
    if (arm < 1 || arm > 4)
        throw std::invalid_argument("arm must be 1..4");
}

Prediction Model::predict(Context c, int h) const {
    check(c,h);
    if (arm_ == 1) return uniform();

    if (arm_ == 2) {
        if (acquire_handle_ == kBlank || acquire_handle_ == kConflict) return uniform();
        const bool take = h == acquire_handle_;
        if ((take && c.holding) || (!take && !c.holding)) return exact(Effect::NoChange);
        if (!c.known) return uniform();
        if (take && !c.wall && c.object) return exact(Effect::Acquire);
        if (!take && !c.wall && !c.object) return exact(Effect::Place);
        return exact(Effect::NoChange);
    }

    if (arm_ == 3) {
        const auto& row=counts_[key(c,h)];
        const double n=static_cast<double>(row[0])+row[1]+row[2];
        Prob p{};
        for (int j=0;j<3;++j) p[j]=(1.+row[j])/(3.+n);
        return with_confidence(p,n>0.);
    }

    const Features x=features(c,h);
    Prob p{};
    for (int y=0; y<3; ++y)
        for (unsigned j=0; j<x.size(); ++j) p[y] += weights_[y][j]*x[j];
    const double mx=*std::max_element(p.begin(),p.end());
    double sum=0.;
    for (double& v:p) { v=std::exp(v-mx); sum+=v; }
    for (double& v:p) v/=sum;
    return with_confidence(p,records_>0);
}

void Model::update(Context c, int h, Effect e) {
    check(c,h);
    const int y=outcome(e);
    if (arm_==1 || e==Effect::Unknown) return;
    if (records_==std::numeric_limits<int>::max())
        throw std::overflow_error("model receipt counter exhausted");

    if (arm_==2 && e!=Effect::NoChange && acquire_handle_!=kConflict) {
        const int candidate=(e==Effect::Acquire) ? h : 1-h;
        if (acquire_handle_==kBlank) acquire_handle_=candidate;
        else if (acquire_handle_!=candidate) acquire_handle_=kConflict;
    } else if (arm_==3) {
        ++counts_[key(c,h)][y];
    } else if (arm_==4) {
        const Features x=features(c,h);
        const Prob p=predict(c,h).p; // probabilities before this receipt
        const double eta=0.8/std::sqrt(1.+static_cast<double>(records_)/256.);
        for (int k=0; k<3; ++k) {
            const double d=eta*((k==y ? 1. : 0.)-p[k]);
            for (unsigned j=0; j<x.size(); ++j) weights_[k][j]+=d*x[j];
        }
    }
    ++records_;
}

int Model::choose(Context c, Effect desired, int attempt) const {
    check(c,0);
    if (attempt<0) throw std::invalid_argument("negative attempt ordinal");
    const int y=outcome(desired);
    if (arm_==1 || desired==Effect::Unknown) return attempt%2;
    const double a=predict(c,0).p[y], b=predict(c,1).p[y];
    if (std::abs(a-b)<=kTie) return attempt%2;
    return b>a ? 1 : 0;
}

std::size_t Model::private_bytes() const { return sizeof(*this); }
int Model::records() const { return records_; }

std::uint64_t Model::fingerprint() const {
    static_assert(sizeof(double)==8 && std::numeric_limits<double>::is_iec559,
                  "binary64 required for stable weight encoding");
    std::uint64_t v=UINT64_C(14695981039346656037);
    for (int x : {arm_,records_,acquire_handle_})
        mix(v,static_cast<std::uint32_t>(x),4);
    for (const auto& r:counts_) for (auto x:r) mix(v,x,4);
    for (const auto& r:weights_) for (double w:r) {
        std::uint64_t b=0;
        std::memcpy(&b,&w,sizeof(b));
        mix(v,b,8);
    }
    return v;
}
} // namespace gnle2
