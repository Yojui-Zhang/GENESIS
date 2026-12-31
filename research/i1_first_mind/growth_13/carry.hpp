#pragma once
#include "../growth_10/adapter.hpp"
#include "../growth_10/meaning.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <utility>
#include <vector>

namespace gnle11 {
using Point=gnle8::Point;
struct Paid {
    gnle8::PublicCommit commit{};
    gnle8::PublicObs next{};
    bool moved=false,picked=false,dropped=false,halted=false;
    int picked_id=0,dropped_id=0,cost=0,total=0;
};
struct Spot {
    // floor=-1 unknown, 0 open, 1 wall. Object is never retained at a held token's old site.
    std::int8_t wall=-1,station=0,object=0,terrain=-1;
};
struct CarryOwn {
    static constexpr int N=25, K=N*N; // fixed, birth-relative; not the hidden board size
    std::array<Spot,K> map{};
    Point body{},origin{};
    bool has_origin=false,halted=false;
    int total=0;
    gnle8::PublicObs view{};
    std::uint64_t owner=0,world=0;
};
// Gate between a real native Carry world and policy. Navigation sees CarryOwn only.
// A trusted recorder may take authority bytes, never give them to a teacher/policy.
class Carry {
public:
    using Bytes=gnle7::Bytes;
    static constexpr std::size_t ActorBudget=24*1024;  // owned map/view, routing scratch, sites, codec
    static constexpr std::size_t ActorWireLimit=3072, WorldWireLimit=732;
    static Carry birth(std::uint64_t seed,int reference,bool swap_ids,gnle3::Law law,
                       std::uint64_t owner,std::uint64_t world);
    static Carry restore(const Bytes& worldpack,const Bytes& actorpack,
                         std::uint64_t owner,std::uint64_t world);
    const gnle8::PublicObs& view()const{return own_.view;}
    gnle8::OwnScene scene()const;
    bool ready()const; bool pending()const{return has_pending_;}
    bool done()const{return own_.halted;}
    int step()const{return 128-own_.view.remaining;}
    int cost()const{return own_.total;}
    std::uint64_t owner()const{return own_.owner;}
    std::uint64_t world()const{return own_.world;}
    std::optional<Point> held_origin()const;
    std::optional<int> item_at(Point p)const;
    // nullopt: no legal next action from current own history (or already ready).
    std::optional<gnle::Action> scout()const,pursue(int object_id)const,place(Point)const;
    std::vector<Point> drop_sites()const; // canonical y-major/x-minor order
    std::optional<Point> choose_drop(std::uint64_t frozen_draw)const;
    gnle8::PublicCommit begin(gnle::Action);
    Paid finish();
    Bytes world_bytes()const,actor_bytes()const;  // settled only
    std::size_t own_bytes()const{return ActorBudget;}
    gnle::State audit_state()const{return authority_.state();} // trusted recorder only
    gnle3::TerrainCommit native_commit_for_recorder()const; // only after public begin
private:
    explicit Carry(gnle3::TerrainWorld authority):authority_(std::move(authority)){}
    gnle3::TerrainWorld authority_;
    CarryOwn own_{};
    bool has_pending_=false;
    gnle8::PublicCommit pending_commit_{};
    void require_settled()const;
};
} // namespace gnle11
