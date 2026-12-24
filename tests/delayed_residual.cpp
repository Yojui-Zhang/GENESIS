#include "delayed_residual.hpp"
#include <iomanip>
#include <iostream>
#ifdef TEST_HORIZON
using Model = genesis::research::HorizonResidual<TEST_HORIZON>;
#else
using Model = genesis::research::DelayedResidual;
#endif

int main() {
    Model model;
    std::cout << std::setprecision(17);
    unsigned tick;
    int mode;
    double reading;
    while (std::cin >> tick >> reading >> mode) {
        std::optional<Model::Origin> origin;
        if (mode) {
            origin.emplace();
            if (!(std::cin >> origin->anchor >> origin->offset)) return 1;
            for (double& x : origin->features) if (!(std::cin >> x)) return 1;
            if (mode == 2) origin->features[0] = std::numeric_limits<double>::quiet_NaN();
        }
        try {
            auto y = model.advance(tick, reading == -1 ? std::nullopt : std::optional<double>(reading),
                                   origin);
            std::cout << y.value_or(-1);
        } catch (const std::logic_error&) {
            std::cout << "reject";
        }
        std::cout << ' ' << model.learned() << '\n';
    }
    return std::cin.eof() ? 0 : 1;
}
