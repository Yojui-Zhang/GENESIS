#include "bounded_votes.hpp"
#include <iostream>

int main() {
    using genesis::research::BoundedVotes;
    BoundedVotes<4> old;
    BoundedVotes<4, 4, true> packed;
    BoundedVotes<1, 16, true> latest;
    BoundedVotes<4, 16, true> votes;
    BoundedVotes<4, 16, true, true> fast;
    static_assert(sizeof(old) == 32 && sizeof(packed) == 8);
    static_assert(sizeof(latest) == 32 && sizeof(votes) == 32 && sizeof(fast) == 32);

    int count;
    if (!(std::cin >> count) || count < 1 || count > 4096) return 1;
    for (int i = 0; i < count; ++i) {
        int key, bit;
        if (!(std::cin >> key) || key < 0 || key > 255) return 1;
        if (old.predict(key) != packed.predict(key) || old.contains(key) != packed.contains(key))
            return 2;
        if (latest.contains(key) != votes.contains(key) || fast.contains(key) != votes.contains(key))
            return 2;
        std::cout << old.predict(key) << ' ' << latest.predict(key) << ' '
                  << votes.predict(key) << ' ' << fast.predict(key) << ' '
                  << old.contains(key) << ' ' << votes.contains(key) << '\n';
        if (!(std::cin >> bit) || (bit != 0 && bit != 1)) return 1;
        old.observe(key, bit);
        packed.observe(key, bit);
        latest.observe(key, bit);
        votes.observe(key, bit);
        fast.observe(key, bit);
    }
    return (std::cin >> std::ws).eof() ? 0 : 1;
}
