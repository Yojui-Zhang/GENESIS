#pragma once
#include "../growth_03/world.hpp"
#include <array>
#include <cstdint>
#include <vector>

// Reduced offline GNLE-03 only. Layout, Law, Structural, State are evaluator
// data; only the extended local observation, own commit and receipt reach actors.
namespace gnle3 {
using Law = std::array<std::array<int,3>,2>;
Law law(int life);
struct TerrainLayout { gnle::Layout base; std::vector<int> surface; };
TerrainLayout generate(gnle::Task, std::uint64_t seed);
bool legal(const TerrainLayout&);

struct TerrainObs { gnle::Obs base; std::array<int,25> surface; };
struct TerrainCommit { gnle::Commit base; std::uint64_t observation; };
struct TerrainReceipt { TerrainCommit commit; gnle::Receipt base; TerrainObs next; int cost,total; };
std::uint64_t obs_hash(const TerrainObs&);
class TerrainWorld {
public:
    TerrainWorld(TerrainLayout, Law, std::uint64_t owner);
    TerrainObs observe() const;
    TerrainReceipt apply(const TerrainCommit&);
    gnle::State state() const;
    int total_cost() const;
    bool invariant() const;
    std::uint64_t owner() const;
private:
    TerrainLayout layout_;
    Law law_;
    gnle::World world_;
    int total_=0,nonmoves_=0;
    std::array<std::array<int,3>,2> entries_{};
    TerrainObs project(const gnle::Obs&,gnle::Pos) const;
};

struct Structural {int min_steps,min_cost_at_min_steps,min_cost;};
// A negative field is uncertified; the runner must STOP the structural gate.
Structural structural(const TerrainLayout&, const Law&);
} // namespace gnle3
