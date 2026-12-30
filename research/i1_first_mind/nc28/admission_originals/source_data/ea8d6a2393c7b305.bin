#pragma once
#include <array>
#include <cstdint>
#include <cstdlib>
#include <stdexcept>

namespace genesis::research {
// A bounded, single-pass selector for the M03 binary attribute experiment.
// All learned state expires with the episode. No access to IDs or test outcomes.
template<bool Pairs, bool Gated = true>
class AttributeMemory {
    static constexpr int terms = Pairs ? 28 : 7;
    std::array<std::int8_t, terms> votes{};
    std::uint8_t count = 0;

    static auto features(unsigned x) {
        if (x >= 128) throw std::out_of_range("seven bits required");
        std::array<int, terms> f{};
        for (int i = 0; i < 7; ++i) f[i] = (x >> i & 1) ? 1 : -1;
        if constexpr (Pairs) {
            int k = 7;
            for (int i = 0; i < 7; ++i)
                for (int j = i + 1; j < 7; ++j) f[k++] = f[i] * f[j];
        }
        return f;
    }

public:
    void observe(unsigned x, bool positive) {
        if (count >= 96) throw std::length_error("episode full");
        auto f = features(x);
        for (int i = 0; i < terms; ++i) votes[i] += positive ? f[i] : -f[i];
        ++count;
    }

    int predict(unsigned x) const {
        auto f = features(x);
        int best = 0;
        bool tied = false;
        for (int i = 1; i < terms; ++i) {
            if (std::abs(votes[i]) > std::abs(votes[best])) {
                best = i;
                tied = false;
            } else if (std::abs(votes[i]) == std::abs(votes[best])) {
                tied = true;
            }
        }
        if (Gated && (count < 24 || tied || 5 * std::abs(votes[best]) < 2 * count))
            return 0;
        return votes[best] < 0 ? -f[best] : f[best];
    }
};
}  // namespace genesis::research
