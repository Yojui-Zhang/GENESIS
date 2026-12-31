#pragma once
#include "../compose_01/compose.hpp"
#include "../compose_01/native_adapter.hpp"
#include "codec.hpp"
#include <array>
#include <memory>
#include <optional>
#include <string>
#include <vector>
namespace relearn_01 {
using compose_01::Pair;
using compose_01::Learner;
using compose_01::RefSeq;
using compose_01::NativeHooks;
struct Result {std::string status,reason;unsigned steps=0;bool exiting=false;};
class Runtime {
public:
    explicit Runtime(bool test_mode=false) noexcept:test_mode_(test_mode){}
    Result command(const std::vector<std::string>&,unsigned command_id);
    void result(const std::string& command,const Result&)const;
private:
    struct Frozen {unsigned id=0,generation=0;Pair pair{};RefSeq refs{};bool used=false;};
    std::unique_ptr<nc32::Owner> owner_;
    std::optional<Learner> learner_;
    std::optional<Ledger> ledger_;
    std::array<Frozen,9> proposals_{};
    unsigned count_=0,generation_=0,command_id_=0;
    bool test_mode_=false;
    NativeHooks hooks(const char* role);
    void event(const char* kind,const char* role,unsigned part,unsigned slot)const;
    void state()const;
    void validate()const;
    void record_state(const Record&)const;
    void evidence_event(const char* role)const;
    bool binding_scope_current()const;
    bool authority_current()const;
    const char* current_stage()const;
    Result query(const std::vector<std::string>& fields);
    std::optional<Pair> tokens(const std::string&,const std::string&)const;
};
static_assert(sizeof(Runtime)<=2048,"RELEARN-01 all added runtime, learner, ledger and proposal storage exceeds private bound");
}
