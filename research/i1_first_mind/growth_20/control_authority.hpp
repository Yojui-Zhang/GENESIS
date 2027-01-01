#pragma once
// Evaluator-only. No fixture constructor, price, coordinate or counter provided to actor.
#include "body.hpp"
#include <string>
#include <utility>
#include <vector>
namespace gnle18 {
struct ControlStep {
    Audit before,after;Commit commit;Result result;
    std::uint64_t physical_before,physical_after; // native world+actor, excludes refusal guard
    std::uint64_t body_before,body_after;         // complete canonical incl guard
};
struct ControlRow {
    std::string name;bool pass=false;int paid=0,charge=0;
    std::string detail,detail_raw;
    std::vector<ControlStep> trace;
    std::vector<std::pair<std::string,Bytes>> artifacts; // recorder archives exact original and deliberately forged bytes
};
ControlRow authority_control_row(int index); // one fixture only, 0..8
std::vector<ControlRow> authority_control_rows();
// Convenience for a separate invocation only; the formal runner calls rows exactly once.
std::vector<std::pair<std::string,bool>> authority_controls();
}
