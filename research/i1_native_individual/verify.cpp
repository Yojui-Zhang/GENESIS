// Pure adapter only: no archive reader, expected answers, world, or runtime.
#include "individual.hpp"
#include <iostream>
#include <locale>
#include <sstream>
#include <string>

namespace {
using namespace genesis_nc;
bool parse(const std::string& line, Observation& p) {
    std::istringstream row(line);
    row.imbue(std::locale::classic());
    std::int64_t n{};
    auto integer = [&](std::int64_t lo, std::int64_t hi) {
        return bool(row >> n) && n >= lo && n <= hi;
    };
    if (!integer(1, std::numeric_limits<OwnerId>::max())) return false;
    p.owner = static_cast<OwnerId>(n);
    if (!integer(0, std::numeric_limits<Tick>::max())) return false;
    p.tick = static_cast<Tick>(n);
    if (!integer(0,1)) return false;
    p.alive = n != 0;
    if (!integer(0,4)) return false;
    p.velocity = static_cast<Direction>(n);
    if (!integer(0,255)) return false;
    p.reserve = static_cast<std::uint8_t>(n);
    if (!integer(0,255)) return false;
    p.cap = static_cast<std::uint8_t>(n);
    if (!integer(0,255)) return false;
    p.due_in = static_cast<std::uint8_t>(n);
    if (!integer(0,7)) return false;
    p.previous = static_cast<Action>(n);
    if (!integer(0,3)) return false;
    p.maintenance = static_cast<Maintenance>(n);
    if (!integer(0,6)) return false;
    p.grant = static_cast<Grant>(n);
    if (!integer(0,2)) return false;
    p.continuation = static_cast<Continuation>(n);
    for (auto& channel : p.channels) {
        for (auto& ray : channel.rays) {
            if (!(row >> ray.distance)) return false;
            ray.hit = ray.distance != 0;
        }
        if (!integer(0,2)) return false;
        channel.status = static_cast<ResourceStatus>(n);
        if (!integer(-1, std::numeric_limits<std::int16_t>::max())) return false;
        channel.stock = static_cast<std::int16_t>(n);
        if (!integer(0,1)) return false;
        channel.peer = n != 0;
    }
    row >> std::ws;
    return row.eof();
}
} // namespace

int main() {
    std::array<genesis_nc::Individual,3> individuals{};
    std::string line;
    bool invalid = false;
    while (std::getline(std::cin, line)) {
        genesis_nc::Observation p;
        if (line.size() > 4096 || !parse(line, p)) {
            invalid = true;
            std::cout << "REJECTED\n";
            continue;
        }
        genesis_nc::Individual* found = nullptr;
        genesis_nc::Individual* unused = nullptr;
        for (auto& actor : individuals) {
            if (actor.state().owner == p.owner) { found = &actor; break; }
            if (!unused && actor.state().phase == genesis_nc::IndividualPhase::empty) unused = &actor;
        }
        if (!found) found = unused;
        const auto result = found ? found->accept(p) : genesis_nc::StepResult{};
        if (result.status == genesis_nc::StepStatus::selected) {
            const auto& c = *result.choice;
            std::cout << unsigned(c.action) << ' ' << unsigned(c.direction) << ' ' << unsigned(c.reason) << '\n';
        } else if (result.status == genesis_nc::StepStatus::terminal) {
            std::cout << "TERMINAL\n";
        } else {
            invalid = true;
            std::cout << "REJECTED\n";
        }
    }
    return invalid || std::cin.bad() || !std::cout ? 1 : 0;
}
