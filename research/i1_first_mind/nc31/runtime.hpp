#pragma once
#include "controller.hpp"
#include "checkpoint.hpp"
#include "../nc30/policy.hpp"
#include <array>
#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace nc31 {
struct CommandResult {std::string status,reason;bool exit=false;};

// User-supplied, finite single-process native runtime. Only explicit current
// commands can alter it; no time polling, future stream or external teacher.
class Runtime {
    struct ExternalResponse {std::string question_id;bool answer=false;fm17::Op op=fm17::Op::STATUS;};
    struct Buffer {
        std::array<std::string,2> arrivals{};
        std::array<ExternalResponse,4> responses{};
        std::size_t arrival_count=0,response_count=0;
        std::size_t logical_bytes() const noexcept;
    };
    struct Pair {
        std::array<Controller,2> actors;
        Pool pool;
        bool reserved;
        nc30::Policy allocator;
        Pair(Controller a,Controller b,Pool p,bool reserve,int tie);
        explicit Pair(const PairSnapshot&);
    };
    std::unique_ptr<Pair> pair_;
    std::array<Buffer,2> buffers_{};
    unsigned command_id_=0;
    bool active() const;
    void validate_pair(const Pair&) const;
    PairSnapshot snapshot() const;
    void advance(); // admitted complete current slot only; unexpected failure is fatal
    void actor_state(const Controller&,std::size_t) const;
    void pool_state(const Pair&) const;
    void state() const;
    void event(const char* kind,unsigned slot) const;
    void actor_event(const char* kind,const Controller&,unsigned slot) const;
public:
    Runtime()=default;
    bool buffered() const noexcept;
    CommandResult command(const std::vector<std::string>& fields,bool test_mode,unsigned command_id);
    void print_result(const std::string& command,const CommandResult&,unsigned command_id) const;
};
}
