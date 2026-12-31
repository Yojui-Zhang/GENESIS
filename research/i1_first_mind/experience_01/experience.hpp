#pragma once
#include "../compose_01/compose.hpp"
#include "../compose_01/native_adapter.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace experience_01 {
enum class Kind : std::uint8_t {DEMO,CORRECTION};
enum class Transition : std::uint8_t {REDUCED,FIRST_UNIQUE,UNCHANGED,CONTRADICTION,CORRECTION};
enum class Functional : std::uint8_t {ACCEPTED,UNKNOWN};
const char* kind_name(Kind) noexcept;
const char* transition_name(Transition) noexcept;
const char* functional_name(Functional) noexcept;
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
};
// One bounded research-local ledger belongs to one actual native owner
// and its exact session epoch. No persisted/archive imports, text copies,
// query mutation, candidate replay or cloned mutable learner.
class Ledger {
public:
    static constexpr std::size_t capacity=8;
    explicit Ledger(const nc32::Owner&);
    Ledger(const Ledger&)=delete;
    Ledger& operator=(const Ledger&)=delete;
    bool matches(const nc32::Owner&) const noexcept;
    bool can_admit(const nc32::Owner&) const noexcept;
    // Called only after exactly two completed actual own native attempts.
    // Sole admission updates the existing Learner once, capturing its
    // actual before/after masks itself, never accepting supplied masks.
    bool admit_demo(const nc32::Owner&,compose_01::Learner&,compose_01::Pair,const compose_01::Execution&,unsigned generation_before);
    // Caller captured old ref before actual accepted native correction.
    // Correlate new exact binding and genuine native correction summary;
    // do not modify the learner or past evidence.
    bool record_correction(const nc32::Owner&,const compose_01::Learner&,compose_01::BindingRef old,unsigned generation_before);
    // This bounded research scope has no reauthorization mechanism after correction.
    bool invalidated() const noexcept{for(std::size_t i=0;i<count_;++i)if(records_[i].kind==Kind::CORRECTION)return true;return false;}
    std::size_t size() const noexcept{return count_;}
    std::size_t dropped() const noexcept{return 0;}
    const Record& at(std::size_t i) const{return records_.at(i<count_?i:capacity);}
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
private:
    std::array<char,4> owner_{};
    std::array<char,64> epoch_{};
    std::uint8_t owner_size_=0,epoch_size_=0,count_=0;
    std::array<Record,capacity> records_{};
    bool monotonic(const nc32::Owner&,const compose_01::Learner&,unsigned generation_before) const noexcept;
};
static_assert(sizeof(Ledger)<=1024,"EXPERIENCE-01 ledger exceeds conservative reserved sub-budget");
}
