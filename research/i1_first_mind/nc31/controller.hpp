#pragma once
#include "../individual.hpp"
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace nc31 {
enum class Action {WORK,TEACH,WAIT};
enum class NeedSignal : std::uint8_t {NONE,REQUEST,REPEATED};
const char* signal_name(NeedSignal) noexcept;
const char* action_name(Action) noexcept;
bool valid_input_phrase(std::string_view) noexcept;
struct Work {unsigned id=0,arrived=0,due=0;std::string phrase;fm17::Op op=fm17::Op::STATUS;};
struct View {
    unsigned slot=0;bool work_legal=false,teach_legal=false;Work work;std::string teach_phrase;
    unsigned due_now=0,recent_count=0,remaining=0,spent=0,queue_count=0;
};
struct ObservationReceipt {
    unsigned id=0,slot=0;std::string phrase;bool known=false;fm17::Op op=fm17::Op::STATUS;
    fm17::LearningDecision native;unsigned due=0;
};
struct StepReceipt {
    bool accepted=false;Action action=Action::WAIT;unsigned work_id=0;std::string phrase;fm17::Op op=fm17::Op::STATUS;
    fm17::Receipt functional;fm17::LearningDecision learning;std::string reason;
};

struct ActorSnapshot {
    fm17::IndividualSession native;
    std::vector<Work> queue;
    std::vector<std::string> recent;
    unsigned slot=0,arrivals=0,in_slot=0;
    bool open=false,acted=false;
    std::uint64_t known_mask=0,attempted_mask=0,valid_mask=0,expired_mask=0;
};
class Controller {
public:
    Controller(std::string owner,std::string epoch,const std::vector<std::pair<std::string,fm17::Op>>& initial);
    explicit Controller(const ActorSnapshot&);
    Controller(const Controller&);
    Controller& operator=(const Controller&);
    Controller(Controller&&)=default;
    Controller& operator=(Controller&&)=default;
    ActorSnapshot snapshot() const;
    void pause(const std::string& fresh_epoch);
    void resume();
    void open_slot(unsigned slot);
    std::string respond(const std::string& id,const std::string& response,fm17::Op op=fm17::Op::STATUS);
    ObservationReceipt observe(unsigned id,const std::string& phrase);
    View view() const;
    // Only the coarse current own need signal reaches the allocator.
    NeedSignal signal() const;
    bool can_receive() const;
    std::string grant_one(const std::string& expected_owner);
    Action internal_action() const;
    StepReceipt act(Action);
    std::vector<Work> expire();
    // Privileged actual state and custody only, not policy inputs.
    const fm17::IndividualSession& state() const noexcept{return state_;}
    const std::vector<Work>& queue() const noexcept{return queue_;}
    const std::vector<std::string>& recent() const noexcept{return recent_;}
    unsigned current_slot() const noexcept{return slot_;}
    unsigned seen_arrivals() const noexcept{return arrivals_;}
    unsigned arrivals_in_slot() const noexcept{return in_slot_;}
    bool slot_open() const noexcept{return open_;}
    bool acted() const noexcept{return acted_;}
    std::uint64_t known_mask() const noexcept{return known_mask_;}
    std::uint64_t attempted_mask() const noexcept{return attempted_mask_;}
    std::uint64_t valid_mask() const noexcept{return valid_mask_;}
    std::uint64_t expired_mask() const noexcept{return expired_mask_;}
    const std::string& identity() const noexcept{return state_.identity;}
    const std::string& context() const noexcept{return state_.curiosity.epoch;}
    bool context_matches(const std::string& owner,const std::string& epoch) const noexcept {
        return owner==identity()&&epoch==context();
    }
    std::size_t own_bytes() const{return state_.logical_bytes();}
    std::size_t management_bytes() const noexcept;
private:
    fm17::IndividualSession state_;
    std::vector<Work> queue_;
    std::vector<std::string> recent_;
    unsigned slot_=0,arrivals_=0,in_slot_=0;
    bool open_=false,acted_=false;
    std::uint64_t known_mask_=0,attempted_mask_=0,valid_mask_=0,expired_mask_=0;
    void check_bounds() const;
};
// Shared ledger contains no private actor data or phrase reference.
struct PoolState {
    unsigned unreleased=4,pool=0,reserved_a=0,reserved_b=0,
             allocated_a=0,allocated_b=0,slot=0,last_transfer_slot=0;
};
class Pool {
public:
    explicit Pool(bool reserved);
    Pool(bool reserved,PoolState);
    void release(unsigned slot);
    // index is the authorized recipient slot: 0=A, 1=B.
    bool available(unsigned index) const noexcept;
    bool transfer(unsigned index,Controller& recipient);
    PoolState ledger() const noexcept{return state_;}
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
private:
    bool reserved_;
    PoolState state_{};
    void check_bounds() const;
};
} // namespace nc31
