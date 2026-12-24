// Linux engineering measurement only. Launch with taskset and timeout as documented.
#include "delayed_residual.hpp"
#include <chrono>
#include <ctime>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>

using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
using Model = genesis::research::DelayedResidual;

constexpr unsigned plan[] = {
    0, 8192, 65536, 8192, 32768, 32768, 65536, 0,
    32768, 8192, 32768, 65536, 8192, 0, 65536, 0,
    8192, 32768, 8192, 65536, 0, 65536, 0, 32768
};

static long long cpu_ns() {
    timespec ts{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts)) throw std::runtime_error("cpu clock");
    return ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static int temperature(const std::string& path) {
    int value;
    if (!(std::ifstream(path) >> value) || value < 0 || value > 150000)
        throw std::runtime_error("temperature unavailable");
    return value;
}

static auto ns(Clock::duration d) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(d).count();
}

int main(int argc, char** argv) try {
    if (argc != 2) return 2;
    const std::string dir = argv[1];
    std::string driver, label;
    std::getline(std::ifstream(dir + "/name"), driver);
    std::getline(std::ifstream(dir + "/temp2_label"), label);
    if (driver != "coretemp" || label != "Core 0") return 2;
    const auto sensor = dir + "/temp2_input";
    for (auto n : plan) std::cerr << n << ' ';
    std::cerr << std::endl;
    std::cout << "requested,done,learned_total,read_ns,start_ns,end_ns,cpu_ns,next_read_ns,initial_mC,final_mC" << std::endl;
    Model model;
    unsigned tick = 0;
    const auto zero = Clock::now();
    auto read = zero;
    int initial = temperature(sensor);
    if (initial >= 75000) throw std::runtime_error("initial temperature limit");
    for (unsigned n : plan) {
        const auto start = Clock::now();
        const auto cpu = cpu_ns();
        unsigned done = 0;
        for (; done < n; ++done) {
            if (done % 256 == 0 && Clock::now() - start >= 1s) break;
            Model::Origin input{{1., (tick%13)/13.}, .5, 0.};
            model.advance(tick, (tick%17)/17., input);
            ++tick;
        }
        const auto used = cpu_ns() - cpu;
        const auto end = Clock::now();
        std::cout << n << ',' << done << ',' << model.learned() << ',' << ns(read-zero)
                  << ',' << ns(start-zero) << ',' << ns(end-zero) << ',' << used << ',' << std::flush;
        std::this_thread::sleep_until(read + 1250ms);
        const auto next = Clock::now();
        const int final = temperature(sensor);
        std::cout << ns(next-zero) << ',' << initial << ',' << final << std::endl;
        if (final >= 75000 || done != n || end-start > 1s || next-read < 1200ms) return 1;
        initial = final;
        read = next;
    }
    return model.learned() + 2 == tick ? 0 : 1;
} catch (const std::exception& e) {
    std::cerr << e.what() << std::endl;
    return 1;
}
