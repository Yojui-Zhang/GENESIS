#include "local_recheck.hpp"
#include <iostream>
#include <string>

namespace {
unsigned field(unsigned max) {
    unsigned value;
    if (!(std::cin >> value) || value > max) throw std::invalid_argument("field");
    return value;
}

void episode(const std::string& arm) {
    genesis::research::AttributeMemory<true> trained;
    for (int i = 0; i < 96; ++i) {
        unsigned x = field(127);
        trained.observe(x, field(1));
    }
    genesis::research::LocalRecheck model(trained);
    bool latest = arm == "latest";
    bool replay = latest || arm == "replay";
    if (!replay && arm != "none" && arm != "active" && arm != "fixed")
        throw std::invalid_argument("arm");
    if (arm != "none") {
        for (int i = 0; i < 12; ++i) {
            unsigned s = replay ? field(3) : model.choose(arm == "active");
            if (!replay) std::cout << s << std::endl;
            unsigned x = field(127);
            model.verify(s, x, field(1), latest);
        }
    }
    std::cout << model.used();
    for (int s = 0; s < 4; ++s) std::cout << ' ' << model.reverse(s, latest);
    for (int i = 0; i < 32; ++i) std::cout << ' ' << model.predict(i%4, field(127), latest);
    std::cout << std::endl;
}
}  // namespace

int main() {
    std::cin.tie(nullptr);
    try {
        std::string arm;
        while (std::cin >> arm) episode(arm);
        return std::cin.eof() ? 0 : 1;
    } catch (const std::exception&) {
        return 1;
    }
}
