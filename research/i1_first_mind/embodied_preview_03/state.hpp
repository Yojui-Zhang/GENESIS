#pragma once
#include "../growth_14/activity.hpp"
#include "../growth_14/memory.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <string>

namespace preview03 {
using Carry=gnle12::Carry; using Memory=gnle12::Memory;
using Point=gnle12::Point; using Bytes=gnle7::Bytes;
struct Birth {
    std::uint64_t owner=0,world=0,seed=0;
    int reference=0,swap=0,law=0,first=0,third=0;
    std::array<std::uint64_t,3> selectors{};
};
struct Result { std::string status; int actions=0,cost=0,events=0; };
class Session {
public:
    static Session birth(const Birth&);
    static Session open(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
    Bytes save() const;
    const Carry& body() const {return body_;}
    const Memory& memory() const {return memory_;}
    bool stable() const;
    bool ready() const;
    const char* phase() const;
    std::string why() const;
    Result explore(int limit=128);
    Result assign(); // The only path that authorizes a task in a live session.
    Result run(int limit=128); // At most one complete physical placement per segment.
private:
    Session(Carry,Memory,int first,int third,const std::array<std::uint64_t,3>& selectors);
    Carry body_;
    Memory memory_;
    int first_,third_;
    std::array<std::uint64_t,3> selectors_;
    // Volatile ONLY while actually holding. Never included in a checkpoint.
    std::optional<Point> carrying_to_;
    int next_temporary_id() const;
    std::optional<int> next_restore_id(const gnle12::RecoveryView&,const char*& reason) const;
    gnle11::Paid pay(gnle::Action);
    void validate_settled() const;
};
} // namespace preview03
