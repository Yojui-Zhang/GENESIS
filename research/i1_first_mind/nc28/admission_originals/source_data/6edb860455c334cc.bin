#pragma once
#include "attribute_memory.hpp"

namespace genesis::research {
// Episode-local calibration. Four signed margins (5 bits each) and a
// four-bit receipt count. Never edit the learned association.
class LocalRecheck {
    AttributeMemory<true> base;
    std::array<std::uint8_t, 3> state{};

    unsigned packed() const {
        return state[0] | (unsigned(state[1]) << 8) | (unsigned(state[2]) << 16);
    }

    static unsigned shift(unsigned scene) {
        if (scene >= 4) throw std::out_of_range("scene");
        return 5 * scene;
    }

public:
    explicit LocalRecheck(const AttributeMemory<true>& trained) : base(trained) {}

    unsigned used() const { return packed() >> 20; }

    int margin(unsigned scene) const {
        int v = (packed() >> shift(scene)) & 31;
        return v < 16 ? v : v - 32;
    }

    unsigned choose(bool active) const {
        if (used() >= 12) throw std::length_error("verification budget exhausted");
        unsigned start = used() % 4, best = start;
        if (active && used() >= 4) {
            auto gap = [&](unsigned s) { return std::abs(2 * margin(s) + 3); };
            for (unsigned i = 1; i < 4; ++i) {
                unsigned s = (start + i) % 4;
                if (gap(s) < gap(best)) best = s;
            }
        }
        return best;
    }

    void verify(unsigned scene, unsigned x, bool positive, bool latest = false) {
        if (used() >= 12) throw std::length_error("verification budget exhausted");
        unsigned offset = shift(scene);
        int support = base.predict(x) * (positive ? 1 : -1);
        int next = latest ? support : margin(scene) + support;
        unsigned word = (packed() & ~(31u << offset)) | ((unsigned(next) & 31u) << offset);
        word += 1u << 20;
        for (unsigned i = 0; i < 3; ++i) state[i] = (word >> (8*i)) & 255;
    }

    bool reverse(unsigned scene, bool latest = false) const {
        return latest ? margin(scene) < 0 : 2 * margin(scene) + 3 < 0;
    }

    int predict(unsigned scene, unsigned x, bool latest = false) const {
        return base.predict(x) * (reverse(scene, latest) ? -1 : 1);
    }
};
static_assert(sizeof(LocalRecheck) == 32);
}  // namespace genesis::research
