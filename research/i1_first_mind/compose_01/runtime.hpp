#pragma once
#include "compose.hpp"
#include "native_adapter.hpp"
#include <array>
#include <memory>
#include <optional>
#include <string>
#include <vector>
namespace compose_01 {
struct Result {std::string status,reason;unsigned steps=0;bool exiting=false;};
class Runtime {
public:
    Result command(const std::vector<std::string>&,unsigned command_id);
    void result(const std::string& command,const Result&)const;
private:
    struct Frozen {unsigned id=0,generation=0;Pair pair{};RefSeq refs{};bool used=false;};
    std::unique_ptr<nc32::Owner> owner_;
    std::optional<Learner> learner_;
    std::array<Frozen,9> proposals_{};
    unsigned count_=0,generation_=0,command_id_=0;
    NativeHooks hooks(const char* role);
    void event(const char* kind,const char* role,unsigned part,unsigned slot)const;
    void state()const;
    void validate()const;
    std::optional<Pair> tokens(const std::string&,const std::string&)const;
};
}
