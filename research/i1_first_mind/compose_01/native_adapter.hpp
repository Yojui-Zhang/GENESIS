#pragma once
#include "../nc32/controller.hpp"
#include <array>
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace compose_01 {
struct BindingRef {std::uint8_t index=0;fm17::Op op=fm17::Op::STATUS;};
std::optional<BindingRef> binding_ref(const nc32::Owner&,std::string_view phrase);
std::optional<BindingRef> primitive_ref(const nc32::Owner&,fm17::Op);
bool binding_current(const nc32::Owner&,BindingRef) noexcept;
using RefSeq=std::array<BindingRef,2>;
struct NativeStep {
    std::string owner,epoch,phrase;
    BindingRef binding;
    unsigned work_id=0,slot=0;
    nc31::ObservationReceipt observation;
    nc31::StepReceipt receipt;
    std::vector<nc31::Work> expired;
};
struct NativeHooks {
    // External user command and actual prospective decision are separately
    // committed before the corresponding native operation is consumed.
    std::function<void(BindingRef,std::string_view,unsigned,unsigned,unsigned)> arrival_commit;
    std::function<void(const nc31::ObservationReceipt&,unsigned)> observation_receipt;
    std::function<void(const nc31::View&,unsigned)> decision_commit;
    std::function<void(const NativeStep&,unsigned)> step_receipt;
    std::function<void(const NativeStep&,unsigned)> expiry_receipt;
};
struct Execution {std::string status,reason;std::vector<NativeStep> actual;};
// No new authority. Both exact current refs and full requested horizon
// checked before first submit; reject unchanged. Count1 only explicit
// operator work/incomplete demo, count2 complete demo/confirmed proposal.
bool can_execute(const nc32::Owner&,const RefSeq&,unsigned count) noexcept;
Execution execute(nc32::Owner&,const RefSeq&,unsigned count,const NativeHooks&);
}
