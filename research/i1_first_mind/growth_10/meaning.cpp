#include "meaning.hpp"

#include <stdexcept>

namespace gnle8 {
namespace {
using Wide = std::int64_t;

Wide abs_w(Wide x) { return x < 0 ? -x : x; }
Wide manhattan(Point a, Point b) {
    return abs_w(Wide(a.x) - b.x) + abs_w(Wide(a.y) - b.y);
}
int ordered(Wide a, Wide b, bool larger) {
    if (a == b) return 0;
    return (larger ? a > b : a < b) ? 1 : 2;
}
// Projection from cue body onto its right axis (world x east, world y south).
Wide lateral(const OwnScene& s, Point p) {
    const Wide dx = Wide(p.x) - s.body.x, dy = Wide(p.y) - s.body.y;
    switch (s.heading) {
        case 0: return dx;
        case 1: return dy;
        case 2: return -dx;
        default: return -dy; // complete() ensures heading 3 here.
    }
}
int shortcut(const OwnScene& s, unsigned h) {
    if (h < 6) return referent(s, h);
    // Birth-origin near/far are B1 shortcuts, not B4 candidates.
    return ordered(manhattan(s.object[0], {}), manhattan(s.object[1], {}), h == 7);
}
} // namespace

bool complete(const OwnScene& s) {
    return s.object_seen[0] && s.object_seen[1] && s.station_seen &&
           (s.reference_station == 1 || s.reference_station == 2) &&
           s.heading >= 0 && s.heading < 4;
}
bool distance_tie(const OwnScene& s) {
    return complete(s) && manhattan(s.station, s.object[0]) == manhattan(s.station, s.object[1]);
}
int referent(const OwnScene& s, unsigned h) {
    if (!complete(s)) return 0;
    switch (h) {
        case 0: case 1:
            return ordered(manhattan(s.station, s.object[0]), manhattan(s.station, s.object[1]), h == 1);
        case 2: return 1;
        case 3: return 2;
        case 4: case 5:
            return ordered(lateral(s, s.object[0]), lateral(s, s.object[1]), h == 5);
        default: return 0;
    }
}

int Meaning::index(Symbol symbol) const {
    for (unsigned i = 0; i < used_words_; ++i)
        if (words_[i].value == symbol) return static_cast<int>(i);
    return -1;
}
std::uint8_t Meaning::mask(Symbol symbol) const {
    const int i = index(symbol);
    return i < 0 ? std::uint8_t{63} : words_[i].mask;
}
unsigned Meaning::confirmed(Symbol symbol) const {
    const int i = index(symbol);
    return i < 0 ? 0U : words_[i].confirmed;
}
unsigned Meaning::records() const { return used_records_; }
const Evidence& Meaning::record(unsigned i) const {
    if (i >= used_records_) throw std::out_of_range("no recorded teaching opportunity");
    return evidence_[i];
}
std::size_t Meaning::private_bytes() const { return sizeof(*this); }

bool Meaning::teach(Symbol symbol, const OwnScene& s, int pointed, int actual, bool matched_transfer) {
    if (used_records_ == evidence_.size()) throw std::length_error("four teaching opportunities consumed");
    int i = index(symbol);
    if (i < 0) {
        if (used_words_ == words_.size()) throw std::length_error("two training symbols consumed");
        i = static_cast<int>(used_words_++);
        words_[i].value = symbol;
    }
    Word& word = words_[i];
    Evidence e{symbol, s, pointed, actual, matched_transfer, false, word.mask, word.mask};
    e.confirmed = complete(s) && !distance_tie(s) && (pointed == 1 || pointed == 2) &&
                  matched_transfer && actual == pointed;
    if (e.confirmed) {
        for (unsigned h = 0; h < 6; ++h) {
            const int id = referent(s, h);
            // An undefined relation neither supports nor refutes a teacher point.
            // Eliminate only a candidate with a definite, conflicting prediction.
            if (id != 0 && id != pointed)
                e.after = static_cast<std::uint8_t>(e.after & ~(1U << h));
        }
        word.mask = e.after;
        ++word.confirmed;
    }
    evidence_[used_records_++] = e;
    return e.confirmed;
}

int Meaning::predict(Symbol symbol, const OwnScene& s) const {
    const int i = index(symbol);
    if (i < 0 || !words_[i].confirmed || !complete(s) || distance_tie(s)) return 0;
    int result = 0;
    for (unsigned h = 0; h < 6; ++h) {
        if (!(words_[i].mask & (1U << h))) continue;
        const int id = referent(s, h);
        if (id == 0 || (result != 0 && result != id)) return 0;
        result = id;
    }
    return result; // includes 0 for contradiction (empty mask).
}

int Meaning::choice(Symbol symbol, const OwnScene& s, int baseline) const {
    if (!complete(s) || distance_tie(s)) return 0;
    if (baseline == 0) return 1; // B0 cannot inspect or condition on the symbol.
    if (!confirmed(symbol)) return 0;
    if (baseline == 1) {
        // Pick a fixed shortcut per symbol by confirmed teaching hits only; ties
        // keep the first in this specified order, never consult held labels.
        int best_score = -1;
        unsigned best_h = 2;
        for (unsigned h = 2; h <= 7; ++h) {
            int hits = 0;
            for (unsigned j = 0; j < used_records_; ++j) {
                const Evidence& e = evidence_[j];
                if (e.symbol == symbol && e.confirmed && shortcut(e.scene, h) == e.pointed) ++hits;
            }
            if (hits > best_score) { best_score = hits; best_h = h; }
        }
        return shortcut(s, best_h);
    }
    if (baseline == 2) {
        for (unsigned j = used_records_; j != 0; --j) {
            const Evidence& e = evidence_[j - 1U];
            if (e.symbol == symbol && e.confirmed) return e.pointed;
        }
        return 0;
    }
    if (baseline == 3 || baseline == 4) return predict(symbol, s); // pre-merged B3=B4
    return 0;
}

std::uint64_t Meaning::fingerprint() const {
    // Canonical value fields (not padding), modulo 2^64. Diagnostic only.
    std::uint64_t digest = 14695981039346656037ULL;
    const auto add = [&digest](std::uint64_t value) {
        for (unsigned k = 0; k < 8; ++k) {
            digest ^= (value & 255U); digest *= 1099511628211ULL; value >>= 8;
        }
    };
    const auto point = [&add](Point p) {
        add(static_cast<std::uint64_t>(p.x)); add(static_cast<std::uint64_t>(p.y));
    };
    add(1); add(used_words_); add(used_records_);
    for (unsigned i = 0; i < used_words_; ++i) {
        add(words_[i].value); add(words_[i].mask); add(words_[i].confirmed);
    }
    for (unsigned i = 0; i < used_records_; ++i) {
        const Evidence& e = evidence_[i];
        const OwnScene& s = e.scene;
        add(e.symbol); point(s.object[0]); point(s.object[1]); point(s.station); point(s.body);
        add(static_cast<std::uint64_t>(s.heading)); add(s.object_seen[0]); add(s.object_seen[1]);
        add(s.station_seen); add(static_cast<std::uint64_t>(s.reference_station));
        add(static_cast<std::uint64_t>(e.pointed)); add(static_cast<std::uint64_t>(e.actual));
        add(e.matched_transfer); add(e.confirmed); add(e.before); add(e.after);
    }
    return digest;
}
} // namespace gnle8
