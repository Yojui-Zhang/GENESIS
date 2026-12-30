#pragma once
#include "controller.hpp"
#include "checkpoint.hpp"
#include <array>
#include <cstddef>
#include <memory>
#include <string>
#include <vector>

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
    CommandResult command(const std::vector<std::string>& fields,bool test_mode,unsigned command_id);
    void print_result(const std::string& command,const CommandResult&,unsigned command_id) const;
};
}
