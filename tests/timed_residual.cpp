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

int main() {
    const O input{{{1.}, .2, 0.}, 100};
    Model model;
    auto first = model.advance_timed(0, 100, none, input);
    assert(first.feedback == F::NoOrigin && first.prediction == .2);
    model.advance_timed(1, 110, none, input);
    const M valid{2, .7, B{101, 115, 120}};
    auto before = model;
    rejected([&]{ model.advance(2, .7, input.value); });
    rejected([&]{ model.advance_timed(2, 110, valid, none); });
    rejected([&]{ model.advance_timed(2, 120, valid, O{input.value, 121}); });
    rejected([&]{ model.advance_timed(2, 120, M{1,.7,valid.bounds}, none); });
    rejected([&]{ model.advance_timed(2, 120, M{2,.7,B{119,118,120}}, none); });
    rejected([&]{ model.advance_timed(2, 120, M{2,.7,B{115,119,118}}, none); });
    assert(model.learned() == 0);
    auto applied = model.advance_timed(2, 120, valid, input);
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
        auto skip = candidate.advance_timed(2, 120, r, input);
        auto empty = missing.advance_timed(2, 120, none, input);
        assert(empty.feedback == F::Missing);
        assert(skip.feedback == (r.value == .9 ? F::Late : F::Uncertain));
        assert(skip.prediction == empty.prediction && candidate.learned() == 0);
        rejected([&]{ candidate.advance_timed(3, 130, r, none); });
        const M next{3,.5,B{111,119,130}};
        auto after = candidate.advance_timed(3, 130, next, input);
        assert(after.prediction == missing.advance_timed(3, 130, next, input).prediction);
        assert(candidate.learned() == 1);
    }

    // Sample-and-hold: one acquisition can appear at several ticks.
    Model held;
    const O origin{{{1.}, .5, 0.}, 0};
    held.advance_timed(0, 0, none, origin);
    held.advance_timed(1, 10, none, origin);
    auto invalid = origin;
    invalid.value.anchor = -1;
    const M sample{2,.4,B{15,15,16}};
    try {
        held.advance_timed(2, 20, sample, invalid);
        assert(false);
    } catch (const std::domain_error&) {}
    assert(held.advance_timed(2, 20, sample, origin).feedback == F::Applied);
    auto baseline = held;
    const auto expected = baseline.advance_timed(3, 30, none, origin);
    for (auto bounds : {B{15,15,16}, B{11,14,16}, B{14,17,18}, B{15,19,20}}) {
        auto copy = held;
        auto result = copy.advance_timed(3, 30, M{3,.4,bounds}, origin);
        assert(result.feedback == F::Uncertain && copy.learned() == 1);
        assert(result.prediction == expected.prediction);
        assert(copy.advance_timed(4, 40, M{4,.4,B{35,35,36}}, origin).feedback == F::Applied);
        assert(copy.learned() == 2);
    }

    using Long = genesis::research::HorizonResidual<10>;
    Long slow;
    for (unsigned t = 0; t < 16; ++t) {
        auto result = slow.advance_timed(t, 10*t,
            t < 10 ? none : std::optional<Long::Measurement>{{t,.4,Long::Bounds{91,95,99}}},
            Long::TimedOrigin{{{1.}, .5, 0.}, 0});
        assert(result.feedback == (t < 10 ? Long::Feedback::NoOrigin :
            t == 10 ? Long::Feedback::Applied : Long::Feedback::Uncertain));
    }
    assert(slow.learned() == 1);
}
