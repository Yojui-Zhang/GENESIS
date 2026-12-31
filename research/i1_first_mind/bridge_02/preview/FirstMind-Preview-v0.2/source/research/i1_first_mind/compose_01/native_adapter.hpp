#pragma once
#include "../nc32/controller.hpp"
#include <array>
#include <cstddef>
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

// BRIDGE-01 research opt-in only. This ephemeral one-use consent is not
// a native grant, persistent identity, learner, or new operation executor.
// It binds the exact existing owner object and current observable stamp.
class PaidHistoryPermit {
public:
    PaidHistoryPermit(const PaidHistoryPermit&)=delete;
    PaidHistoryPermit& operator=(const PaidHistoryPermit&)=delete;
    PaidHistoryPermit(PaidHistoryPermit&&) noexcept;
    PaidHistoryPermit& operator=(PaidHistoryPermit&&)=delete;
    bool used() const noexcept{return !stamp_.has_value();}
private:
    struct Stamp {
        const nc32::Owner* owner=nullptr;
        std::string identity,epoch;
        RefSeq refs{};
        std::array<std::string,2> phrases;
        unsigned slot=0,arrivals=0,memory_clock=0,summary_serial=0,summary_dropped=0;
        unsigned granted=0,spent=0,remaining=0,serial=0,observation=0,operations=0;
        std::size_t binding_count=0;
    };
    explicit PaidHistoryPermit(Stamp);
    std::optional<Stamp> stamp_;
    friend std::optional<PaidHistoryPermit> authorize_paid_pair(const nc32::Owner&,std::string_view,std::string_view,const RefSeq&);
    friend std::optional<PaidHistoryPermit> authorize_paid_history(const nc32::Owner&,std::string_view,std::string_view,const RefSeq&);
    friend Execution execute_paid_history(nc32::Owner&,PaidHistoryPermit&,const NativeHooks&);
};
// Explicit consent for exactly current RECALL then EXPLAIN. No native
// mutation on issue/refusal. A valid permit is consumed before first
// prospective arrival hook; later failure stops, never refunds/replays.
std::optional<PaidHistoryPermit> authorize_paid_history(const nc32::Owner&,std::string_view expected_owner,std::string_view expected_epoch,const RefSeq&);
// BRIDGE-02 explicit ordered passive pair only. Prior legacy entry and
// Stage I fixed RECALL→EXPLAIN consent retain their exact semantics.
bool can_execute_paid_pair(const nc32::Owner&,const RefSeq&) noexcept;
std::optional<PaidHistoryPermit> authorize_paid_pair(const nc32::Owner&,std::string_view expected_owner,std::string_view expected_epoch,const RefSeq&);
Execution execute_paid_history(nc32::Owner&,PaidHistoryPermit&,const NativeHooks&);
}
