#include "source_attribution.hpp"
#include <iostream>
#include <string>

using genesis::research::SourceAttribution;
using Fit = genesis::research::AttributeMemory<true>;

namespace {
unsigned get(unsigned max = 255) {
    int x = std::cin.get();
    if (x < 0 || static_cast<unsigned>(x) > max) throw std::invalid_argument("field");
    return static_cast<unsigned>(x);
}
Fit train() {
    Fit fit;
    for (int i = 0; i < 96; ++i) {
        unsigned w = get(127), y = get(1);
        fit.observe(w, y != 0);
    }
    return fit;
}
void episode() {
    SourceAttribution model(train());  // Training temporary ends here.
    for (unsigned i = 0; i < 12; ++i) {
        unsigned w = get(127);
        std::cout.put(1 + model.ordinary(i % 4, w)).flush(); // before ANY receipt
        unsigned y = get(1);
        std::array<std::uint8_t,24> raw{};
        for (auto& b : raw) b = get();
        model.scan(w, y, raw);
    }
    unsigned m = model.support(), v = SourceAttribution::verdict(m);
    std::cout.put(m & 255).put(m >> 8).put(v).flush();
    for (unsigned i = 0; i < 32; ++i) {
        unsigned w = get(127), s = i%4;
        std::cout.put(model.original(s,w)+1).put(model.ordinary(s,w)+1)
                 .put(model.corrected(v,s,w)+1);
    }
    std::cout.flush();
}
} // namespace
int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--sizes") {
        std::cout << sizeof(Fit) << ' ' << sizeof(genesis::research::LocalRecheck)
                  << ' ' << sizeof(SourceAttribution) << '\n';
        return 0;
    }
    if (argc != 1) return 1;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    try {
        while (std::cin.peek() != std::char_traits<char>::eof()) episode();
        return std::cin.bad() ? 1 : 0;
    } catch (const std::exception&) { return 1; }
}
