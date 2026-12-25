#include <array>
#include <cstdint>
#include <iostream>

struct Experience {
    std::int8_t x, vote;
};

struct Memory {
    std::array<Experience, 10> rows{};
    unsigned count = 0;

    int predict(int x, bool require_both, bool rotate = false) const {
        int left = 1000, right = 1000, lv = 0, rv = 0;
        for (unsigned i = 0; i < count; ++i) {
            const int d = x - rows[i].x;
            const int vote = rows[(i + unsigned(rotate)) % count].vote;
            if (d == 0) return vote;
            if (d > 0 && d < left) { left = d; lv = vote; }
            if (d < 0 && -d < right) { right = -d; rv = vote; }
        }
        if (require_both || left == right) return lv == rv ? lv : 0;
        return left < right ? lv : rv;
    }
};
static_assert(sizeof(Memory) <= 32);

int main() {
    Memory m;
    int x;
    while (std::cin >> x) {
        if (!x || x < -99 || x > 99) return 1;
        int last = m.count ? m.rows[m.count - 1].vote : 0;
        std::cout << Memory{}.predict(x, true) << ' ' << last << ' '
                  << m.predict(x, false) << ' ' << m.predict(x, true) << ' '
                  << m.predict(x, true, true) << std::endl;
        if (m.count < m.rows.size()) {
            int vote;
            if (!(std::cin >> vote) || (vote != -1 && vote != 1)) return 2;
            m.rows[m.count++] = {std::int8_t(x), std::int8_t(vote)};
        }
    }
    return std::cin.eof() && m.count == m.rows.size() ? 0 : 3;
}
