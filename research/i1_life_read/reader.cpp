#include <array>
#include <iostream>

// Two bits per distance: previously observed absent, present, both or neither.
using Evidence = std::array<unsigned char, 65>;
static_assert(sizeof(Evidence) * 2 <= 130);

int vote(int mask) { return mask == 1 ? -1 : mask == 2 ? 1 : 0; }

int main() {
    Evidence all{}, last{};
    int rest;
    while (std::cin >> rest) {
        std::array<int, 4> key;
        for (int& k : key)
            if (!(std::cin >> k) || k < 0 || k > 64) return 1;
        for (int k : key) std::cout << vote(all[k]) << ' ' << vote(last[k]) << ' ';
        std::cout << std::endl;
        if (!rest) continue;
        Evidence batch{};
        for (int k : key) {
            int available;
            if (!(std::cin >> available) || (available != 0 && available != 1)) return 2;
            batch[k] |= 1 << available;
        }
        for (int k : key) {
            all[k] |= batch[k];
            last[k] = batch[k];
        }
    }
    return std::cin.eof() ? 0 : 3;
}
