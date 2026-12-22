#include "history.hpp"
#include <iomanip>
#include <iostream>
#include <stdexcept>

int main() {
    try {
        int count = 0;
        sandbox::require(bool(std::cin >> count) && count >= 1 && count <= 10000, "count");
        std::cout << std::setprecision(17);
        for (int i = 0; i < count; ++i) {
            double z = 0, v = 0, g = 0;
            sandbox::require(bool(std::cin >> z >> v >> g) && z >= 1.0 && z <= 4.0 && v >= -2.0 && v <= 2.0 && g >= -15.0 && g <= -3.0, "input");
            sandbox::History h(":memory:", "active", sandbox::State{0, z, v, g});
            sandbox::require(h.head() == 1, "head");
            const qint64 id = h.submit("advance", 1, 1, 60);
            const auto head0 = h.head();
            const QByteArray dig0 = h.read(id).digest;
            bool threw = false;
            try {
                (void)h.observe(id, 61);
            } catch (const std::runtime_error&) {
                threw = true;
            }
            sandbox::require(threw, "future");
            const auto s60 = h.observe(id, 60);
            const auto s15a = h.observe(id, 15);
            const auto s0 = h.observe(id, 0);
            const auto s30 = h.observe(id, 30);
            const auto s15b = h.observe(id, 15);
            sandbox::require(s15a.tick == s15b.tick && s15a.z == s15b.z && s15a.v == s15b.v && s15a.g == s15b.g, "repeat");
            sandbox::require(h.head() == head0 && h.read(id).digest == dig0, "immut");
            std::cout << s0.z << " " << s15a.z << " " << s30.z << " " << s60.z << "\n";
        }
        return 0;
    } catch (...) {
        return 1;
    }
}
