#ifndef GENESIS_GROWTH11_CLARIFICATION_HPP
#define GENESIS_GROWTH11_CLARIFICATION_HPP

#include "../growth_10/meaning.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle9 {
using gnle8::Meaning;
using gnle8::OwnScene;
using gnle8::Symbol;

struct Split {
    // Disjoint masks of the six existing hypotheses, not teacher labels or scores.
    std::uint8_t id1 = 0, id2 = 0, undefined = 0;
    bool legal = false;
    bool definite() const { return legal && id1 != 0 && id2 != 0; }
};

Split disagreement(std::uint8_t mask, const OwnScene& scene, bool live = true);
bool needs_clarification(std::uint8_t mask, const OwnScene& scene, bool live = true);

class Policy {
public:
    // One instance per owner and strategy; B4 dispatches exactly B3.
    // Only B2 retains its two independently supplied ordinal commitments, 0..5.
    Policy(int arm, std::array<Symbol, 2> words, std::array<int, 2> scheduled);
    int next_ordinal(Symbol word) const; // -1: unknown word, stopped, or unused budget
    bool scouting(Symbol word) const { return next_ordinal(word) >= 0; }
    // Exactly one CURRENT candidate at a time. True reserves the request before
    // any teacher answer. Duplicate, future, unknown and post-stop calls are inert.
    bool consider(Symbol word, const Meaning& own, const OwnScene& current,
                  int ord, bool live);
    int requested_at(Symbol word) const;    // -1 if no request, including B2 miss
    unsigned considered(Symbol word) const; // ordinal opportunities consumed
    unsigned observed(Symbol word) const;   // live contexts among those consumed
    unsigned eligible(Symbol word) const;   // live + complete + not a distance tie
    unsigned requests() const;              // charged post-initial requests; not confirmations
    std::size_t private_bytes() const { return sizeof(*this); }
private:
    struct Word {
        Symbol form = 0;
        std::int8_t chosen = -1, request = -1;
        std::uint8_t considered = 0, observed = 0, eligible = 0;
    };
    std::array<Word, 2> words_{};
    std::uint8_t arm_ = 0;
    int index(Symbol word) const;
};

static_assert(sizeof(Policy) <= 64, "clarification state should stay much smaller than 2560 B");
} // namespace gnle9
#endif
