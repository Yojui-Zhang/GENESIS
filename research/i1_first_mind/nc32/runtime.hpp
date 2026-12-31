#pragma once
#include "controller.hpp"
#include "checkpoint.hpp"
#include <array>
#include <cstddef>
#include <memory>
#include <string>
#include <vector>
#ifdef GENESIS_BRIDGE_02
#include "../bridge_02/codec.hpp"
#include <optional>
#include <utility>
#endif

namespace nc32 {
struct CommandResult {
    std::string status,reason,reason_zh;
    unsigned steps=0;
    int display=-1;
    bool exit=false;
};

// Finite, explicit user-driven candidate; no input fixture, teacher, clock,
// autonomous shared allocation, network, or persistent service.
class Runtime {
    std::array<std::unique_ptr<Owner>,2> owners_{};
    std::size_t count_=0,selected_=0;
    unsigned command_id_=0;
#ifdef GENESIS_BRIDGE_02
    struct FrozenBridge {
        unsigned id=0,generation=0,slot=0,arrivals=0;
        compose_01::Pair pair{};
        compose_01::RefSeq refs{};
        bool used=false;
    };
    struct BridgeState {
        compose_01::Learner learner;
        bridge_02::Ledger ledger;
        std::array<FrozenBridge,9> proposals{};
        unsigned proposal_count=0,generation=0;
        BridgeState(compose_01::Learner l,bridge_02::Ledger h,unsigned g=0):learner(std::move(l)),ledger(std::move(h)),generation(g){}
    };
    static_assert(sizeof(BridgeState)+sizeof(std::unique_ptr<BridgeState>)+alignof(std::unique_ptr<BridgeState>)<=2048,"BRIDGE-02 extra private state exceeds bound");
    bool bridge_mode_=false;
    LifetimeProfile lifetime_profile_=LifetimeProfile::Legacy24;
    std::unique_ptr<BridgeState> bridge_;
    static constexpr std::size_t bridge_bytes=sizeof(BridgeState)+sizeof(std::unique_ptr<BridgeState>)+alignof(std::unique_ptr<BridgeState>);
    std::optional<CommandResult> bridge_command(const std::vector<std::string>&,bool test_mode,bool& actual_commit);
    void bridge_validate() const;
    void bridge_state() const;
    const char* bridge_stage() const;
    bool bridge_authority() const;
    bool bridge_proposal_current(const FrozenBridge&) const;
    std::optional<compose_01::Pair> bridge_tokens(const std::string&,const std::string&) const;
    compose_01::NativeHooks bridge_hooks(const char* role);
    void bridge_event(const char* kind,const char* role,unsigned part,unsigned slot) const;
    void bridge_record(const bridge_02::Record&) const;
    void bridge_evidence(const char* role) const;
    CommandResult bridge_query(const std::vector<std::string>&) const;
#endif
    unsigned granted() const noexcept;
    int find(const std::string&) const noexcept;
    Owner& selected();
    void validate() const;
    CandidateSnapshot snapshot() const;
    void actor_state(const Owner&) const;
    void state() const;
    void event(const char* kind,const Owner&,unsigned slot) const;
    CommandResult run(const std::vector<std::string>&);
public:
    Runtime()=default;
#ifdef GENESIS_BRIDGE_02
    explicit Runtime(bool bridge_mode,LifetimeProfile profile=LifetimeProfile::Legacy24):bridge_mode_(bridge_mode),lifetime_profile_(profile){}
#endif
    CommandResult command(const std::vector<std::string>& fields,bool test_mode,unsigned command_id);
    void print_result(const std::string& command,const CommandResult&,unsigned command_id) const;
};
}
