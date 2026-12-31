#pragma once
#include "../growth_14/activity.hpp"
#include "../growth_14/memory.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <vector>

namespace gnle14 {
using Carry=gnle11::Carry;
using Point=gnle11::Point;
using Hooks=gnle12::Hooks;
using Targets=gnle12::Targets;
enum class Task:int { Swap=0, OneWay=1, Ordinary=2 }; // world builder / trusted evaluation only
struct Move {
    const char* status="INCOMPLETE"; bool moved=false;
    std::optional<Point> from,to; // actual Pick source, actual changed Drop; not nominations
};
struct Prefix { const char* status="INCOMPLETE"; int moves=0; bool ready=false; };
struct Result { const char* status="INCOMPLETE"; int moves=0,staged=0,replans=0; bool restored=false; };
// All targeted transfers use only the current own map and real paid native actions. No new grant.
Move perform_move(Carry&,int id,Point target,const Hooks&);
// Ordinary, already known EMPTY cell with a facing stance reachable on the observed map.
bool known_empty_site(const Carry&,Point target);
// For presentation/audit; a decision must use the stream-based selector below instead of retaining the list.
std::vector<Point> known_sites(const Carry&,const Targets& exclude);
std::optional<Point> buffer_site(const Carry&,const Targets& exclude,Point blocker_source);
// One blank birth, one external grant, two/three true changed transfers; never issue again on resume.
Prefix establish(Carry&,Task,int first,std::array<std::uint64_t,2> selectors,const Hooks&);
// B0 existing direct, B1 fixed two-token buffer, B2 actual full-log reverse. Hooks update that same Memory.
// Prefix/task class, selectors, truth coordinates, and historical staging proposal are NOT arguments.
Result baseline(Carry&,gnle12::Memory&,int arm,const Hooks&);
} // namespace gnle14
