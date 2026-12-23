#include "attribute_memory.hpp"
#include "bounded_votes.hpp"
#include <iostream>

namespace {
// Two bits per feature vector: observed negative, positive, or unseen.
struct Nearest {
    std::array<std::uint8_t, 32> data{};
    int read(int x) const { return (data[x/4] >> (2*(x%4))) & 3; }

    void observe(int x, bool positive) {
        data[x/4] |= (1 + positive) << (2*(x%4));
    }

    int predict(int x) const {
        int distance = 8, sum = 0;
        for (int i = 0; i < 128; ++i) {
            if (!read(i)) continue;
            int d = 0;
            for (int diff = i ^ x; diff; diff &= diff - 1) ++d;
            if (d < distance) {
                distance = d;
                sum = 0;
            }
            if (d == distance) sum += read(i) == 2 ? 1 : -1;
        }
        return (sum > 0) - (sum < 0);
    }
};

bool episode() {
    using namespace genesis::research;
    BoundedVotes<4, 16, true> ids;
    Nearest nearest;
    AttributeMemory<false> single;
    AttributeMemory<true> pair;
    AttributeMemory<true, false> raw;
    static_assert(sizeof(ids) == 32 && sizeof(nearest) == 32);
    static_assert(sizeof(single) == 8 && sizeof(pair) == 29 && sizeof(raw) == 29);
    int n;
    if (!(std::cin >> n) || n < 1 || n > 96) return false;
    for (int i = 0; i < n + 32; ++i) {
        int id, x, bit;
        if (!(std::cin >> id >> x) || id < 0 || id > 255 || x < 0 || x > 127) return false;
        if (i < n) {
            if (nearest.read(x) || !(std::cin >> bit) || (bit != 0 && bit != 1)) return false;
            ids.observe(id, bit);
            nearest.observe(x, bit);
            single.observe(x, bit);
            pair.observe(x, bit);
            raw.observe(x, bit);
        } else {
            std::cout << ids.predict(id) << ' ' << nearest.predict(x) << ' '
                      << single.predict(x) << ' ' << pair.predict(x) << ' '
                      << raw.predict(x) << '\n';
        }
    }
    return true;
}
}  // namespace

int main() {
    int cases;
    if (!(std::cin >> cases) || cases < 1 || cases > 2048) return 1;
    while (cases--) if (!episode()) return 1;
    return (std::cin >> std::ws).eof() ? 0 : 1;
}
