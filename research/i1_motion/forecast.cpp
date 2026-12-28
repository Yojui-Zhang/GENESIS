#include "../../native/world/delayed_residual.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

// One process per continuous owner stream. Tick checks ordering only.
int main() {
    using Model = genesis::research::HorizonResidual<1>;
    Model model;
    std::cout << std::setprecision(17);
    std::string line;
    for (unsigned t = 0; std::getline(std::cin, line); ++t) {
        std::istringstream in(line);
        unsigned tick;
        double v, u;
        char extra;
        if (!(in >> tick >> v) || tick != t || !(std::abs(v) <= 1)) return 2;
        const double y = (v + 1) / 2;
        if ((in >> std::ws).eof()) {
            if (!t) return 2;
            model.advance(t, y, std::nullopt);
            if (std::getline(std::cin, line) || !std::cin.eof()) return 2;
            std::cout << "settled " << model.learned() << std::endl;
            return 0;
        }
        if (!(in >> u) || !(std::abs(u) <= 1) || (in >> extra)) return 2;
        Model::Origin origin{{1, v, u, (u-v)/2}, y, 0};
        const auto next = model.advance(t, y, origin);
        std::cout << tick << ' ' << (2 * next.value() - 1) << std::endl;
    }
    return 2;  // incomplete stream
}
