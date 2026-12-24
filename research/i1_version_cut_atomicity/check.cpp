// VC01: one controlled two-instance cut. Only the existing numerical header.
#include "delayed_residual.hpp"
#include <cassert>
#include <iostream>
#include <iomanip>
#include <string>

using Model = genesis::research::DelayedResidual;
using Feedback = Model::Feedback;
using Origin = Model::TimedOrigin;
using Measurement = Model::Measurement;
using Bounds = Model::Bounds;
constexpr auto none = std::nullopt;

int main() {
    Model old_version, new_version;
    auto report = [&](const char* event, const char* feedback, const Model::Result* r=nullptr) {
        std::cout << event << ' ' << feedback;
        if (r && r->prediction) std::cout << " predicted=" << *r->prediction;
        if (r && r->scored_prediction) std::cout << " scored=" << *r->scored_prediction;
        std::cout << " learned_old=" << old_version.learned()
                  << " learned_new=" << new_version.learned() << '\n';
    };
    std::cout << std::setprecision(17);
    const Origin o0{{{1.}, .125, 0.}, 0, {11,20}};
    const Origin n1{{{1.}, .625, 0.}, 10, {21,30}};
    const Origin n2{{{1.}, .625, 0.}, 20, {31,40}};
    auto wrong = n2;
    wrong.value.anchor = -1.;

    const auto start = old_version.advance_timed(0, 0, none, o0);
    assert(start.feedback == Feedback::NoOrigin && start.prediction == .125 && !start.scored_prediction);
    assert(new_version.advance_timed(0, 0, none, none).feedback == Feedback::NoOrigin);
    report("t0 old", "NoOrigin", &start);
    assert(old_version.advance_timed(1, 10, none, none).feedback == Feedback::NoOrigin);
    const auto first_new = new_version.advance_timed(1, 10, none, n1);
    assert(first_new.feedback == Feedback::NoOrigin && first_new.prediction == .625);
    report("t1 new", "NoOrigin", &first_new);
    const Measurement first_sample{2, .375, Bounds{17,18,19}};
    const auto one = old_version.advance_timed(2, 20, first_sample, none);
    assert(one.feedback == Feedback::Applied && one.scored_prediction == .125 && !one.prediction);
    assert(old_version.learned() == 1 && new_version.learned() == 0);
    report("t2 old", "Applied", &one);
    try {
        new_version.advance_timed(2, 20, none, wrong);
        assert(false && "invalid origin accepted");
    } catch (const std::domain_error& e) {
        assert(std::string(e.what()) == "normalized reading");
        assert(old_version.learned() == 1 && new_version.learned() == 0);
        report("t2 new invalid", "domain_error");
    }
    try {
        old_version.advance_timed(2, 20, first_sample, none);
        assert(false && "duplicate old cut accepted");
    } catch (const std::invalid_argument& e) {
        assert(std::string(e.what()) == "inconsistent clock");
        assert(old_version.learned() == 1 && new_version.learned() == 0);
        report("t2 old replay", "invalid_argument");
    }
    // Here the caller knows the old call was accepted and retains its score;
    // it retries only the rejected side. Not a generic recovery algorithm.
    const auto two = new_version.advance_timed(2, 20, none, n2);
    assert(two.feedback == Feedback::NoOrigin && two.prediction == .625 && !two.scored_prediction);
    assert(old_version.learned() == 1 && new_version.learned() == 0);
    report("t2 corrected new", "NoOrigin", &two);
    const auto old_idle = old_version.advance_timed(3, 30, none, none);
    assert(old_idle.feedback == Feedback::NoOrigin && !old_idle.prediction && !old_idle.scored_prediction);
    report("t3 old", "NoOrigin", &old_idle);
    const auto next = new_version.advance_timed(3, 30, Measurement{3, .5, Bounds{26,26,27}}, none);
    assert(next.feedback == Feedback::Applied && next.scored_prediction == .625 && !next.prediction);
    assert(old_version.learned() == 1 && new_version.learned() == 1);
    report("t3 new", "Applied", &next);
}
