#pragma once
#include "workspace.hpp"
#include "../individual.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nc28 {
enum class Kind { B0,B1,B2,B3,B4 };

// A distinct native individual and bounded policy metadata. This type never
// receives a Workspace, SourceStore, payload/hash/path, unit or future trace.
class Policy {
    using Counter=std::uint64_t;
    struct Resident {
        Id id{};
        std::size_t bytes{};
        Counter recent{},frequency{},priority{}; // last two used only by B3
    };
    struct DemandCount { Id id{}; Counter count{}; };
    struct Pending {
        bool active=false;
        Id id{};
        std::size_t bytes{};
        Choice choice=Choice::BYPASS;
        std::array<Id,slot_cap> victims{};
        std::size_t victim_count{};
    };
    Kind kind_;
    fm17::IndividualSession self_;
    std::string context_;
    std::array<Resident,slot_cap> resident_{};
    std::size_t resident_count_=0;
    Counter ordinal_=0,inflation_=0;
    std::vector<DemandCount> counts_; // B2 only: fixed preallocated 1024 slots
    std::array<Id,32> window_{};       // B4 only: circular last32 actual reads
    std::size_t window_count_=0,window_next_=0;
    Pending pending_{};

    std::size_t find(Id) const noexcept;
    bool matches(const ActorView&,const std::array<Resident,slot_cap>&,std::size_t) const noexcept;
    Counter frequency(Id) const noexcept;
    void record_demand(Id);
    Decision candidate(Id,std::size_t) const;
    Decision ordered(Id,std::size_t) const;
    Decision ranked(Id,std::size_t) const;
public:
    Policy(Kind,std::string owner,std::string opaque_context);
    Policy(const Policy&)=delete;
    Policy& operator=(const Policy&)=delete;
    Policy(Policy&&)=default;
    Policy& operator=(Policy&&)=default;
    // The caller supplies exactly one accepted actual ReadReceipt's filtered
    // fields plus the current own view, then commits the returned decision.
    // No further call is permitted while a miss awaits its real apply receipt.
    Decision decide(Id,std::size_t,bool hit,const ActorView&);
    void commit_result(const Decision&,const ApplyReceipt&,const ActorView&);
    std::string identity() const{return self_.identity;}
    bool context_matches(std::string owner,std::string context) const;
    std::size_t own_bytes() const{return self_.logical_bytes();}
    std::size_t logical_bytes() const;
};
}
