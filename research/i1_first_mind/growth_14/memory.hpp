#pragma once
#include "../growth_13/carry.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <utility>

namespace gnle12 {
using Carry = gnle11::Carry;
using Point = gnle11::Point;
using Bytes = gnle7::Bytes;

struct MoveEvent {
    int seq=0, id=0, activity=0;    // one-based bounded sequence; activity 1 means temporary borrowing
    Point from{}, to{};             // witnessed fronts, relative to the individual's birth pose
    int pick_step=0,drop_step=0;    // before applying the two actual native hand actions
    int pick_total=0,drop_total=0;  // accumulated charge immediately after each action
    bool result=false;              // true only for a completed, changed ordinary placement
    std::uint64_t pick_pre=0,pick_post=0,drop_pre=0,drop_post=0;
};
struct RecoveryView {
    bool pending=false,certifies_original=false;
    std::array<std::optional<Point>,2> destination{};
    std::size_t history_bytes=0;   // exact size of the permitted private-history payload
private:
    friend class Memory;
    std::uint64_t owner_=0,world_=0;
    int arm_=-1,cut_=-1;
};

class Memory {
public:
    static constexpr int MaxEvents=8;
    static constexpr std::size_t MemoryLimit=1024,JointLimit=16*1024;
    static Memory birth(std::uint64_t owner,std::uint64_t world);
    void grant(const Carry&);  // one external request, after both objects have been perceived
    void paid(const gnle8::PublicObs& pre,Point pre_body,const gnle11::Paid&,const Carry& post);
    bool granted() const{return grant_step_>=0;}
    bool finished() const{return close_step_>=0;}
    bool pending_move() const{return hand_id_!=0;}
    int event_count() const{return n_;}
    const MoveEvent& event(int i) const;
    int grant_step() const{return grant_step_;}
    int step() const{return step_;}
    int cost() const{return cost_;}
    std::uint64_t owner() const{return owner_;}
    std::uint64_t world() const{return world_;}
    std::size_t own_bytes() const{return sizeof(*this);}
    Bytes history_payload(int baseline) const;
    RecoveryView project(int baseline) const;
    bool finish_if_observed(const Carry&,const RecoveryView&);
private:
    Memory(std::uint64_t,std::uint64_t);
    friend Bytes pack_joint(const Carry&,const Memory&);
    friend std::pair<Carry,Memory> open_joint(const Bytes&,std::uint64_t,std::uint64_t);
    void validate() const;
    void settled_with(const Carry&) const;
    Bytes encode() const;
    static Memory decode(const Bytes&,std::uint64_t,std::uint64_t);
    std::uint64_t owner_=0,world_=0;
    int step_=0,cost_=0,grant_step_=-1,grant_cost_=0,close_step_=-1,close_cost_=0,n_=0;
    std::array<MoveEvent,MaxEvents> moves_{};
    // A successful Pick is not yet a completed move. Never serialized while non-empty.
    int hand_id_=0,hand_step_=0,hand_cost_=0;
    Point hand_from_{};
    std::uint64_t hand_pre_=0,hand_post_=0;
};

Bytes pack_joint(const Carry&,const Memory&);    // settled only, existing atomic-file transport
std::pair<Carry,Memory> open_joint(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
} // namespace gnle12
