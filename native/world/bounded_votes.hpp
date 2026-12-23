#pragma once
#include <algorithm>
#include <array>

namespace genesis::research {
// Private observations only. Zero is unknown, including a tied vote.
template<int Limit>
class BoundedVotes {
    static_assert(Limit == 1 || Limit == 4);
    struct Entry { int key = -1, score = 0; };
    std::array<Entry, 4> recent{};  // newest observation first
public:
    int predict(unsigned char key) const {
        for (auto e : recent)
            if (e.key == key) return (e.score > 0) - (e.score < 0);
        return 0;
    }

    void observe(unsigned char key, bool positive) {
        auto it = std::find_if(recent.begin(), recent.end(),
                               [key](Entry e){ return e.key == key; });
        int vote = positive ? 1 : -1;
        if (it == recent.end()) {
            --it;
        } else if constexpr (Limit > 1) {
            vote = std::clamp(it->score + vote, -Limit, Limit);
        }
        std::move_backward(recent.begin(), it, it + 1);
        recent.front() = {key, vote};
    }
};
}  // namespace genesis::research
