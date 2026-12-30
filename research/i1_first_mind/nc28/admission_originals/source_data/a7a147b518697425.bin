#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <type_traits>

namespace genesis::research {
// Private observations only. Zero is unknown, including a tied vote.
template<int Limit, std::size_t Slots = 4, bool Compact = false, bool Fast = false>
class BoundedVotes {
    static_assert(Slots > 0 && (Limit == 1 || Limit == 4));
    static_assert(!Fast || Limit == 4);
    using Key = std::conditional_t<Compact, std::uint8_t, int>;
    using Score = std::conditional_t<Compact, std::int8_t, int>;
    static constexpr int empty = 127;
    struct Entry { Key key{}; Score score = empty; };
    std::array<Entry, Slots> recent{};  // newest observation first

    auto find(unsigned char key) const {
        return std::find_if(recent.begin(), recent.end(),
                            [key](Entry e){ return e.score != empty && e.key == key; });
    }

    static int update(int score, int vote) {
        if constexpr (Limit == 1) return vote;
        if constexpr (Fast) {
            // +/-5 remembers one contradiction to a saturated belief.
            if (score == -5 * vote) return vote;
            if (score == -4 * vote) return -5 * vote;
        }
        return std::clamp(score + vote, -Limit, Limit);
    }

public:
    bool contains(unsigned char key) const { return find(key) != recent.end(); }

    int predict(unsigned char key) const {
        const auto it = find(key);
        if (it == recent.end()) return 0;
        return (it->score > 0) - (it->score < 0);
    }

    void observe(unsigned char key, bool positive) {
        auto index = find(key) - recent.cbegin();
        int vote = positive ? 1 : -1;
        if (index == static_cast<decltype(index)>(Slots)) --index;
        else vote = update(recent[index].score, vote);
        std::move_backward(recent.begin(), recent.begin() + index, recent.begin() + index + 1);
        recent.front() = {key, static_cast<Score>(vote)};
    }
};
}  // namespace genesis::research
