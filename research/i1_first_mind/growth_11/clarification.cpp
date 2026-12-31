#include "clarification.hpp"
#include <stdexcept>

namespace gnle9 {
namespace {
bool available(const OwnScene& current, bool live) {
    return live && gnle8::complete(current) && !gnle8::distance_tie(current);
}
} // namespace

Split disagreement(std::uint8_t mask, const OwnScene& scene, bool live) {
    Split r;
    r.legal = available(scene, live);
    for (unsigned h = 0; h < 6; ++h) {
        const auto bit = static_cast<std::uint8_t>(1U << h);
        if ((mask & bit) == 0) continue;
        const int id = r.legal ? gnle8::referent(scene, h) : 0;
        if (id == 1) r.id1 |= bit;
        else if (id == 2) r.id2 |= bit;
        else r.undefined |= bit; // no vote; never invent a counterprediction
    }
    return r;
}

bool needs_clarification(std::uint8_t mask, const OwnScene& scene, bool live) {
    return disagreement(mask, scene, live).definite();
}

Policy::Policy(int arm, std::array<Symbol, 2> forms, std::array<int, 2> scheduled) {
    if (arm < 0 || arm > 4 || forms[0] == forms[1])
        throw std::invalid_argument("need one valid strategy and two distinct opaque words");
    arm_ = static_cast<std::uint8_t>(arm == 4 ? 3 : arm);
    for (unsigned i = 0; i < words_.size(); ++i) {
        words_[i].form = forms[i];
        if (arm_ == 2) {
            if (scheduled[i] < 0 || scheduled[i] >= 6)
                throw std::invalid_argument("B2 ordinal must be committed in [0,5]");
            words_[i].chosen = static_cast<std::int8_t>(scheduled[i]);
        }
    }
}

int Policy::index(Symbol form) const {
    if (words_[0].form == form) return 0;
    if (words_[1].form == form) return 1;
    return -1;
}

int Policy::next_ordinal(Symbol form) const {
    const int i = index(form);
    if (i < 0 || arm_ == 0) return -1;
    const Word& w = words_[i];
    if (w.request >= 0 || w.considered >= 6 ||
        (arm_ == 2 && w.considered > w.chosen)) return -1;
    return w.considered;
}

bool Policy::consider(Symbol form, const Meaning& own, const OwnScene& current,
                      int ord, bool live) {
    // Reject closed/out-of-order input before touching the scene or own state.
    if (ord < 0 || ord != next_ordinal(form)) return false;
    Word& w = words_[index(form)];
    ++w.considered;
    if (!live) return false;
    ++w.observed;
    if (!available(current, true)) return false;
    ++w.eligible;

    bool ask = arm_ == 1 || (arm_ == 2 && ord == w.chosen);
    if (arm_ == 3) ask = needs_clarification(own.mask(form), current, true);
    if (!ask) return false;
    w.request = static_cast<std::int8_t>(ord); // charge once; never refund/retry
    return true;
}

int Policy::requested_at(Symbol form) const {
    const int i = index(form);
    return i < 0 ? -1 : words_[i].request;
}
unsigned Policy::considered(Symbol form) const {
    const int i = index(form);
    return i < 0 ? 0U : words_[i].considered;
}
unsigned Policy::observed(Symbol form) const {
    const int i = index(form);
    return i < 0 ? 0U : words_[i].observed;
}
unsigned Policy::eligible(Symbol form) const {
    const int i = index(form);
    return i < 0 ? 0U : words_[i].eligible;
}
unsigned Policy::requests() const {
    return unsigned(words_[0].request >= 0) + unsigned(words_[1].request >= 0);
}
} // namespace gnle9
