#pragma once
#include "local_recheck.hpp"

namespace genesis::research {
// M05 private, episode-local research. Inputs are raw distances, not a source ID.
class SourceAttribution {
    struct Site {
        std::uint8_t anchor{}, old{}, central{}, delta{}, fid_flip{};
    };
    LocalRecheck local;
    std::array<Site, 4> sites{};
    bool qualified{true};

    static int bits(unsigned v) {
        int n = 0;
        while (v) { v &= v - 1; ++n; }
        return n;
    }

    bool matches(int site, unsigned physical) const {
        int errors = 0;
        for (int s = 0; s < 4; ++s) {
            const auto& m = sites[s];
            unsigned e = m.delta ^ (s == site ? physical : 0u);
            if (!m.central && e != m.fid_flip) return false;
            errors += bits(e);
        }
        return errors <= 1;  // One re-seated guide among 4 x 8, not one per site.
    }

public:
    explicit SourceAttribution(const AttributeMemory<true>& fit) : local(fit) {}
    unsigned used() const { return local.used(); }

    int original(unsigned s, unsigned word) const {
        return local.predict(s, word) * (local.reverse(s) ? -1 : 1);
    }
    int ordinary(unsigned s, unsigned word) const { return local.predict(s, word); }

    void scan(unsigned word, unsigned noisy, const std::array<std::uint8_t,24>& raw) {
        unsigned step = used(), s = step % 4, phase = step / 4;
        if (step >= 12 || word > 127 || noisy > 1) throw std::invalid_argument("scan");
        auto& m = sites[s];
        int direction = phase == 2 ? -1 : 1;
        unsigned observed = 0, mirror = 0;
        bool central = raw[2] == 12;
        for (unsigned j = 0; j < 8; ++j) {
            int rest = raw[3*j], moved = raw[3*j+1], fid = raw[3*j+2];
            if ((rest != 6 && rest != 18) || moved != rest + 2*direction ||
                (fid != 4 && fid != 12 && fid != 20) || (fid == 12) != central)
                qualified = false;
            if (rest == 18) observed |= 1u << j;
            if (fid == 20) mirror |= 1u << j;
        }
        if (phase == 0) {
            if (mirror || (observed & 127u) != word) qualified = false;
            m.anchor = word; m.old = observed; m.central = central;
        } else {
            if (m.anchor != word || m.central != central) qualified = false;
            unsigned d = m.old ^ observed;
            if (phase == 1) { m.delta = d; m.fid_flip = mirror; }
            else if (m.delta != d || m.fid_flip != mirror) qualified = false;
        }
        local.verify(s, word, noisy != 0);
    }

    // Bit 0 stable; bits 1..4 rule at each site; bits 5..8 sensor at each site.
    unsigned support() const {
        if (used() != 12) throw std::logic_error("incomplete");
        if (!qualified) return 511; // No certificate; ordinary noisy votes have full support.
        unsigned mask = matches(-1, 0) ? 1 : 0;
        for (int s = 0; s < 4; ++s) {
            if (matches(s, 128)) mask |= 2u << s;
            for (unsigned j = 0; j < 7; ++j)
                if (matches(s, 128u | (1u << j))) mask |= 32u << s;
        }
        return mask;
    }
    static unsigned verdict(unsigned mask) {
        if (!mask || (mask & (mask-1))) return 0;
        unsigned v = 1;
        while ((mask >>= 1)) ++v;
        return v;
    }
    int corrected(unsigned verdict, unsigned site, unsigned word) const {
        if (verdict > 9 || site >= 4) throw std::invalid_argument("verdict");
        if (!verdict) return ordinary(site, word);
        return original(site, word) * (verdict == 2+site || verdict == 6+site ? -1 : 1);
    }
};
static_assert(sizeof(SourceAttribution) <= 32+48);
} // namespace genesis::research
