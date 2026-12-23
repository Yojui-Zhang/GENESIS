#include "bounded_votes.hpp"
#include <deque>
#include <iostream>
#include <utility>

int main() {
    using genesis::research::BoundedVotes;
    BoundedVotes<1> latest;
    BoundedVotes<4> votes;
    std::deque<std::pair<int, int>> fifo;
    std::cout << sizeof(votes) << " " << sizeof(latest) << '\n';
    int count;
    if (!(std::cin >> count) || count < 1 || count > 4096) return 1;
    for (int i = 0; i < count; ++i) {
        int key, bit;
        if (!(std::cin >> key) || key < 0 || key > 255) return 1;
        int last = 0;
        for (auto [k, v] : fifo) if (k == key) last = v;
        std::cout << last << ' ' << latest.predict(key) << ' ' << votes.predict(key) << '\n';
        if (!(std::cin >> bit) || (bit != 0 && bit != 1)) return 1;
        latest.observe(key, bit);
        votes.observe(key, bit);
        fifo.emplace_back(key, bit ? 1 : -1);
        if (fifo.size() > 4) fifo.pop_front();
    }
    return (std::cin >> std::ws).eof() ? 0 : 1;
}
