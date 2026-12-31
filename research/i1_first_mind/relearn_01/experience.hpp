#pragma once
#include "../compose_01/compose.hpp"
#include "../compose_01/native_adapter.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>
#include <string_view>

namespace relearn_01 {
enum class Kind : std::uint8_t {DEMO,CORRECTION};
enum class Transition : std::uint8_t {REDUCED,FIRST_UNIQUE,UNCHANGED,CONTRADICTION,CORRECTION};
enum class Functional : std::uint8_t {ACCEPTED,UNKNOWN};
const char* kind_name(Kind) noexcept;
const char* transition_name(Transition) noexcept;
const char* functional_name(Functional) noexcept;
// Exactly three own, uniquely available passive bindings; duplicate/missing
// scope is not an executable or full-demonstration authority.
bool binding_scope_current(const nc32::Owner&) noexcept;
struct Primitive {
    std::uint8_t work_id=0,slot=0,binding_index=0;
    fm17::Op op=fm17::Op::STATUS;
    Functional outcome=Functional::UNKNOWN;
};
struct Record {
    Kind kind=Kind::DEMO;
    Transition transition=Transition::UNCHANGED;
    std::uint8_t id=0,token1=0,token2=0,observed_slot=0,observed_arrivals=0;
    std::array<Primitive,2> actual{};
    std::uint16_t mask_before=0,mask_after=0;
    unsigned generation_before=0,generation_after=0;
    std::uint8_t correction_binding=0;
    fm17::Op old_op=fm17::Op::STATUS,new_op=fm17::Op::STATUS;
    unsigned correction_summary_serial=0;
    std::array<char,64> original_epoch{};
    std::uint8_t original_epoch_size=0;
    std::string_view origin_epoch() const noexcept{return {original_epoch.data(),original_epoch_size};}
};
// One bounded research-local ledger belongs to one actual native owner
// and its current epoch, with immutable per-record original epochs.
// Restore reconstructs only the finite derived learner from validated own
// complete records, never replays native work or learning actions.
class Ledger {
public:
    static constexpr std::size_t capacity=8;
    explicit Ledger(const nc32::Owner&);
    Ledger(const Ledger&)=default;
    Ledger& operator=(const Ledger&)=default;
    Ledger(Ledger&&)=default;
    Ledger& operator=(Ledger&&)=default;
    bool matches(const nc32::Owner&) const noexcept;
    bool can_admit(const nc32::Owner&) const noexcept;
    bool rebind(const nc32::Owner& freshly_paused,unsigned new_generation) noexcept;
    unsigned boundaries() const noexcept{return boundaries_;}
    unsigned epoch_generation() const noexcept{return epoch_generation_;}
    // The sole checkpoint reconstruction path: blank learner only, immutable
    // own evidence and native snapshot independently validated before use.
    static Ledger restore(const nc32::Owner&,compose_01::Learner& blank,const std::vector<Record>&,unsigned generation,unsigned boundaries,unsigned epoch_generation);
    void validate(const nc32::Owner&,const compose_01::Learner&,unsigned generation) const;
    // Called only after exactly two completed actual own native attempts.
    // Sole admission updates the existing Learner once, capturing its
    // actual before/after masks itself, never accepting supplied masks.
    bool admit_demo(const nc32::Owner&,compose_01::Learner&,compose_01::Pair,const compose_01::Execution&,unsigned generation_before);
    // Caller captured old ref before actual accepted native correction.
    // Correlate new exact binding and genuine native correction summary;
    // Reset only the current derived finite learner to its opaque prior after
    // that accepted correction; historical records never change.
    bool record_correction(const nc32::Owner&,compose_01::Learner&,compose_01::BindingRef old,unsigned generation_before);
    // Historical fact and current evidence are different. The current stage
    // has no evidence until a new complete actual demo after the latest
    // real correction; singleton/full-scope/current proposal are additional
    // independent runtime authorization prerequisites.
    unsigned last_correction_id() const noexcept;
    unsigned current_demo_count() const noexcept;
    unsigned historical_demo_count() const noexcept;
    bool has_correction() const noexcept{return last_correction_id()!=0;}
    bool invalidated() const noexcept{return has_correction()&&current_demo_count()==0;}
    std::size_t size() const noexcept{return count_;}
    std::size_t dropped() const noexcept{return 0;}
    const Record& at(std::size_t i) const{return records_.at(i<count_?i:capacity);}
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
private:
    std::array<char,4> owner_{};
    std::array<char,64> epoch_{};
    std::uint8_t owner_size_=0,epoch_size_=0,count_=0;
    std::array<Record,capacity> records_{};
    unsigned boundaries_=0,epoch_generation_=0;
    void set_origin(Record&) const noexcept;
    bool monotonic(const nc32::Owner&,const compose_01::Learner&,unsigned generation_before) const noexcept;
};
static_assert(sizeof(Ledger)<=1536,"RELEARN-01 ledger exceeds bounded reservation");
}
