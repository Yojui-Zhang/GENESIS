#pragma once
#include "../growth_13/carry.hpp"
#include <array>
#include <functional>
#include <optional>
#include <vector>

namespace gnle12 {
using Carry=gnle11::Carry;
using Point=gnle11::Point;
using Targets=std::array<std::optional<Point>,2>; // indexed by lawful object id minus 1
// Sinks only. Physical control never reads a recorder/auditor result. on_paid receives
// pre-body front (birth-relative) and the genuine, already applied, paid receipt.
struct Hooks {
    std::function<void(const Carry&,gnle::Action)> on_before;
    std::function<void(const Carry&,const gnle8::PublicCommit&)> on_commit;
    std::function<void(const Carry&,const gnle11::Paid&,Point)> on_paid;
    std::function<void(int,int,std::uint64_t,const std::vector<Point>&,std::optional<Point>)> on_sites; // 1-based move#, id, draw, pool, selection
    std::function<void(const Carry&)> on_goal; // one external authorization, after seeing both; never on reopen
    std::function<void(int,std::optional<Point>,const char*)> on_decision;
};
struct Progress {
    const char* status="INCOMPLETE";
    int moves=0;              // actual completed changed relocations in THIS call
    int replans=0;            // additional object-choice deferrals due to occupied destinations
    bool endpoints=false;    // observed nominated endpoints, not proof of original coordinates
};
Progress perform_prefix(Carry&,int first_id,int third_id,
                        const std::array<std::uint64_t,3>& selectors,const Hooks&);
Progress perform_restore(Carry&,const Targets& nominations,bool active,const Hooks&);
// For negative controls only: a genuine paid native attempt routed through the SAME hooks.
gnle11::Paid paid_action(Carry&,gnle::Action,const Hooks&);
} // namespace gnle12
