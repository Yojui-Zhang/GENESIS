#pragma once
#include "codec.hpp"
#include <array>
#include <cstdint>
#include <vector>

// GNLE-01 (original, offline engineering environment). Only Obs/Commit/Receipt
// cross the actor boundary; Layout, State, generate and oracle are evaluator-only.
namespace gnle {
enum class Task { Reach, Pick, Carry };
enum class Action { Forward, Left, Right, Pick, Drop, Stop };
struct Pos { int x, y; };
struct Cell { int wall=0, station=0, object=0; };
struct Layout {
    int n; std::vector<Cell> cells; Pos start; int dir;
    Task task; int target_object, target_station;
};
struct Obs {
    // (forward+2)*5+(right+2); unknown = {-1,0,0}. Direction 0=N,1=E,2=S,3=W.
    std::array<Cell,25> cells; int dir, initial_dir, holding, remaining;
    Task task; int target_object, target_station;
};
struct Commit { std::uint64_t owner; int step; std::uint64_t observation; Action action; };
struct Receipt { Commit commit; bool accepted, success, terminal; Obs next; bool moved=false; };
struct State { Layout layout; Pos pos; int dir, holding, steps; bool success, terminal; };

class World {
public:
    World(Layout, std::uint64_t);
    Obs observe() const;
    Receipt apply(const Commit&);
    State state() const; // private evaluator copy; never given to an actor
    std::uint64_t owner() const;
    int step() const;
    bool invariant() const;
    // GNLE-07 evaluator persistence only; never supplied to Navigator.
    void write_continuation(gnle7::Writer&, const Layout& birth) const;
    static World read_continuation(gnle7::Reader&, const Layout& birth, std::uint64_t owner);
private:
    State st_{};
    std::uint64_t owner_;
    std::vector<Cell> initial_;
    std::vector<int> inventory_;
    bool stopped_=false;
};
Layout generate(Task, std::uint64_t seed);
bool legal(const Layout&);
int oracle(const Layout&); // shortest legal cost incl. winning action, <=128; else -1
std::uint64_t obs_hash(const Obs&); // deterministic observation checksum, not authentication
} // namespace gnle
