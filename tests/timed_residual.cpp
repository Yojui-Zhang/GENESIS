#include "delayed_residual.hpp"
#include <cassert>

using Model = genesis::research::DelayedResidual;
using F = Model::Feedback;
using B = Model::Bounds;
using M = Model::Measurement;
using O = Model::TimedOrigin;
constexpr auto none = std::nullopt;

template<class Call> void rejected(Call call) {
    try { call(); }
    catch (const std::invalid_argument&) { return; }
    throw std::logic_error("unexpected acceptance");
}

// The oracle never receives excluded outcomes. A rejected acquisition
// must not affect any future prediction, even after several ring wraps.
template<std::size_t H> void check_windows() {
    using Control = genesis::research::HorizonResidual<H>;
    using Time = typename Control::Time;
    Control timed, oracle;
    std::array<double, 128> issued{};
    for (unsigned t = 0; t < issued.size(); ++t) {
        Time cut = 10*t;
        Time end = cut + 10*H;
        typename Control::Origin o{{1., (t%9)/9.}, .3, 0.};
        double y = (t%7)/7.;
        bool stale = t%3 == 0;
        typename Control::Bounds b{cut-(stale ? 5 : 4), cut, cut};
        auto r = timed.advance_timed(t, cut, typename Control::Measurement{t,y,b},
                                     typename Control::TimedOrigin{o,cut,{end-4,end}});
        auto expected = oracle.advance(t, stale ? none : std::optional<double>{y}, o);
        assert(expected && r.prediction == expected && timed.learned() == oracle.learned());
        issued[t] = *expected;
        assert(bool(r.gain) == (t >= H));
        if (t >= H) {
            const auto delta = [&](double truth) {
                return std::abs(.3 - truth) - std::abs(issued[t-H] - truth);
            };
            double a = delta(stale ? 0. : y), b1 = delta(stale ? 1. : y);
            assert(std::abs(r.gain->lower - std::min(a, b1)) < 1e-10);
            assert(std::abs(r.gain->upper - std::max(a, b1)) < 1e-10);
        }
        if (t >= H && !stale) {
            assert(r.feedback == Control::Feedback::Applied && r.scored_prediction == issued[t-H]);
        } else {
            assert(!r.scored_prediction);
            assert(r.feedback == (t < H ? Control::Feedback::NoOrigin : Control::Feedback::OutsideTarget));
        }
    }
}

void check_missing_gain() {
    Model m;
    const O warm{{{1.}, .2, 0.}, 0, {1,2}};
    m.advance_timed(0, 0, none, warm);
    m.advance_timed(1, 1, none, none);
    // Both forecasts use the same weights. Parent clips from 1.1 to 1.
    const O pair{{{-1.}, .9, .2}, 2, {4,5}};
    auto p = m.advance_timed(2, 2, M{2,.8,B{2,2,2}}, pair).prediction;
    assert(p && *p < .6 && *p > .4);
    auto q = m.advance_timed(3, 3, none, pair).prediction;
    assert(q == p);
    auto hit = m.advance_timed(4, 4, M{4,.7,B{4,4,4}}, none);
    assert(hit.gain && hit.gain->lower > 0 && hit.gain->lower == hit.gain->upper);
    for (auto sample : {std::optional<M>{}, std::optional<M>{{5,.1,none}},
                        std::optional<M>{{5,.9,B{5,5,6}}}, std::optional<M>{{5,.3,B{3,3,3}}}}) {
        auto copy = m;
        auto miss = copy.advance_timed(5, 5, sample, none);
        assert(!miss.scored_prediction && copy.learned() == 2);
        assert(miss.gain && miss.gain->lower == -(1.-*p) && miss.gain->upper == 1.-*p);
        assert(hit.gain->lower + miss.gain->lower < 0);
    }
}

int main() {
    check_missing_gain();
    check_windows<1>();
    check_windows<2>();
    check_windows<10>();
    const O input{{{1.}, .2, 0.}, 100, {101,120}};
    const O second{input.value, 100, {111,130}};
    const O third{input.value, 100, {121,140}};
    const O fourth{input.value, 100, {131,150}};
    Model model;
    auto first = model.advance_timed(0, 100, none, input);
    assert(first.feedback == F::NoOrigin && first.prediction == .2);
    model.advance_timed(1, 110, none, second);
    const M valid{2, .7, B{101, 115, 120}};
    auto before = model;
    rejected([&]{ model.advance(2, .7, input.value); });
    rejected([&]{ model.advance_timed(2, 110, valid, none); });
    rejected([&]{ model.advance_timed(2, 120, valid, O{input.value, 121, {121,140}}); });
    rejected([&]{ model.advance_timed(2, 120, M{1,.7,valid.bounds}, none); });
    rejected([&]{ model.advance_timed(2, 120, M{2,.7,B{119,118,120}}, none); });
    rejected([&]{ model.advance_timed(2, 120, M{2,.7,B{115,119,118}}, none); });
    assert(model.learned() == 0);
    auto applied = model.advance_timed(2, 120, valid, third);
    assert(applied.feedback == F::Applied && model.learned() == 1);
    // Same causal evidence must give the unclocked reference result.
    Model ref;
    ref.advance(0, none, input.value);
    ref.advance(1, none, input.value);
    assert(applied.prediction == ref.advance(2, .7, input.value));
    rejected([&]{ ref.advance_timed(3, 130, none, none); });
    // Tick 3 resolves origin 1 at cut 110, not origin 0 at 100.
    auto overlap = model.advance_timed(3, 130, M{3,.9,B{110,114,120}}, none);
    assert(overlap.feedback == F::Uncertain && model.learned() == 1);

    for (auto r : {M{2,.1,none}, M{2,.1,B{99,103,103}}, M{2,.9,B{101,119,121}}}) {
        auto candidate = before;
        auto missing = before;
        auto skip = candidate.advance_timed(2, 120, r, third);
        auto empty = missing.advance_timed(2, 120, none, third);
        assert(empty.feedback == F::Missing);
        assert(skip.feedback == (r.value == .9 ? F::Late : r.bounds ? F::OutsideTarget : F::Uncertain));
        assert(skip.prediction == empty.prediction && candidate.learned() == 0);
        rejected([&]{ candidate.advance_timed(3, 130, r, none); });
        const M next{3,.5,B{111,119,130}};
        auto after = candidate.advance_timed(3, 130, next, fourth);
        assert(after.prediction == missing.advance_timed(3, 130, next, fourth).prediction);
        assert(candidate.learned() == 1);
    }

    // Sample-and-hold: one acquisition can appear at several ticks.
    Model held;
    const O origin{{{1.}, .5, 0.}, 0, {1,20}};
    const O later{origin.value, 0, {11,30}};
    const O future{origin.value, 0, {21,40}};
    held.advance_timed(0, 0, none, origin);
    held.advance_timed(1, 10, none, later);
    auto invalid = future;
    invalid.value.anchor = -1;
    const M sample{2,.4,B{15,15,16}};
    try {
        held.advance_timed(2, 20, sample, invalid);
        assert(false);
    } catch (const std::domain_error&) {}
    assert(held.advance_timed(2, 20, sample, future).feedback == F::Applied);
    auto baseline = held;
    const auto expected = baseline.advance_timed(3, 30, none, none);
    for (auto bounds : {B{15,15,16}, B{11,14,16}, B{14,17,18}, B{15,19,20}}) {
        auto copy = held;
        auto result = copy.advance_timed(3, 30, M{3,.4,bounds}, none);
        assert(result.feedback == F::Uncertain && copy.learned() == 1);
        assert(result.prediction == expected.prediction);
        assert(copy.advance_timed(4, 40, M{4,.4,B{35,35,36}}, none).feedback == F::Applied);
        assert(copy.learned() == 2);
    }

    using Long = genesis::research::HorizonResidual<10>;
    Long slow;
    for (unsigned t = 0; t < 16; ++t) {
        auto result = slow.advance_timed(t, 10*t,
            t < 10 ? none : std::optional<Long::Measurement>{{t,.4,Long::Bounds{91,95,99}}},
            Long::TimedOrigin{{{1.}, .5, 0.}, 0, {10*t+1,10*t+100}});
        assert(result.feedback == (t < 10 ? Long::Feedback::NoOrigin :
            t == 10 ? Long::Feedback::Applied : Long::Feedback::Uncertain));
    }
    assert(slow.learned() == 1);

    Long scheduled;
    const Long::Origin features{{1.}, .5, 0.};
    rejected([&]{ scheduled.advance_timed(0, 0, none, Long::TimedOrigin{features,0,{0,100}}); });
    rejected([&]{ scheduled.advance_timed(0, 0, none, Long::TimedOrigin{features,0,{100,91}}); });
    for (unsigned t = 0; t < 10; ++t)
        scheduled.advance_timed(t, 10*t, none, Long::TimedOrigin{features,0,{91+10*t,100+10*t}});
    for (auto b : {Long::Bounds{1,1,100}, Long::Bounds{90,91,100}, Long::Bounds{90,100,100}}) {
        auto copy = scheduled;
        auto r = copy.advance_timed(10, 100, Long::Measurement{10,.9,b}, none);
        assert(r.feedback == Long::Feedback::OutsideTarget && !r.scored_prediction);
        assert(copy.learned() == 0);
    }
    auto beyond = scheduled;
    assert(beyond.advance_timed(10, 110, Long::Measurement{10,.9,Long::Bounds{100,101,105}},
                                none).feedback == Long::Feedback::OutsideTarget);
    assert(beyond.learned() == 0);
    const Long::Measurement actual{10,.9,Long::Bounds{91,100,100}};
    rejected([&]{ scheduled.advance_timed(10, 100, actual, Long::TimedOrigin{features,0,{99,200}}); });
    auto result = scheduled.advance_timed(10, 100, actual, Long::TimedOrigin{features,0,{191,200}});
    assert(result.feedback == Long::Feedback::Applied && result.scored_prediction == .5);
    assert(result.prediction && *result.prediction > .5 && scheduled.learned() == 1);
    auto following = scheduled.advance_timed(11, 110, Long::Measurement{11,.8,Long::Bounds{101,101,105}}, none);
    assert(following.scored_prediction == .5 && scheduled.learned() == 2);
}
