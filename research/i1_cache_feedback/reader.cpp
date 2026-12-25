#include "bounded_votes.hpp"
#include <iostream>

using namespace genesis::research;

int main() {
    using Last = BoundedVotes<1, 4, true>;
    Last last;
    BoundedVotes<4, 4, true> votes;
    int known = 0;
    int d;
    while (std::cin >> d) {
        if (d < 1 || d > 4) return 1;
        const int analytic = d < 2 ? 1 : d >= 4 ? -1 : known;
        std::cout << Last{}.predict(d) << ' ' << last.predict(d) << ' '
                  << votes.predict(d) << ' ' << analytic << std::endl;
        int hit;
        if (!(std::cin >> hit) || (hit != 0 && hit != 1)) return 2;
        last.observe(d, hit);
        votes.observe(d, hit);
        if (d == 2 || d == 3) known = hit ? 1 : -1;
    }
    return std::cin.eof() ? 0 : 3;
}
