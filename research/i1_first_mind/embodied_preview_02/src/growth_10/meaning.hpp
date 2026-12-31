#ifndef GENESIS_GROWTH10_MEANING_HPP
#define GENESIS_GROWTH10_MEANING_HPP

#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle8 {

using Symbol = std::uint64_t;

struct Point { int x = 0, y = 0; };
struct OwnScene {
    std::array<Point, 2> object{};    // Own public sightings of IDs 1 and 2.
    Point station{}, body{};         // Coordinates relative to this episode's birth.
    int heading = 0;                 // Cue pose: N, E, S, W = 0, 1, 2, 3.
    std::array<bool, 2> object_seen{};
    bool station_seen = false;
    int reference_station = 0;       // Public addressed station, 1 or 2.
};

bool complete(const OwnScene& s);
bool distance_tie(const OwnScene& s);
// 0/1 near/far, 2/3 fixed ID1/ID2, 4/5 more body-left/right at cue.
// Returns 0 if incomplete, unknown hypothesis, or this relation has no unique answer.
// Not a true-goal oracle: describes a proposed convention on own observed coordinates.
int referent(const OwnScene& s, unsigned h);

struct Evidence {
    Symbol symbol = 0;
    OwnScene scene{};
    int pointed = 0;                 // Teacher's public assertion, not a world fact.
    int actual = 0;                  // First verified front-to-hand ID, or 0.
    bool matched_transfer = false;   // Separate adapter attestation of first Pick effect.
    bool confirmed = false;          // Non-tied scene + prior own observations + matched cue/actual.
    std::uint8_t before = 63, after = 63;
};

class Meaning {
public:
    // A valid or censored opportunity appends once. Caller supplies no target/seed,
    // grade, native success flag, decoded token, subsequent retry, or peer state.
    // Returns true for a confirmed observation, false for an archived unconfirmed one.
    // Out-of-protocol fifth record/third training symbol throws prior to mutation.
    bool teach(Symbol symbol, const OwnScene& s, int pointed, int actual, bool matched_transfer);
    int predict(Symbol symbol, const OwnScene& s) const;
    int choice(Symbol symbol, const OwnScene& s, int baseline) const;
    std::uint8_t mask(Symbol symbol) const; // unseen = all six (63), not a mapping
    unsigned records() const;
    unsigned confirmed(Symbol symbol) const;
    const Evidence& record(unsigned i) const;
    std::size_t private_bytes() const;
    std::uint64_t fingerprint() const;  // stable non-security state diagnostic
private:
    struct Word {
        Symbol value = 0;
        std::uint8_t mask = 63;
        unsigned confirmed = 0;
    };
    std::array<Word, 2> words_{};
    std::array<Evidence, 4> evidence_{};
    unsigned used_words_ = 0, used_records_ = 0;
    int index(Symbol symbol) const;
};

static_assert(sizeof(Meaning) <= 4096, "meaning owner exceeded allocation cap");

} // namespace gnle8
#endif
