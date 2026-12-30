#pragma once
#include "../nc31/controller.hpp"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nc32 {
using Work=nc31::Work;
using View=nc31::View;
using ObservationReceipt=nc31::ObservationReceipt;
using StepReceipt=nc31::StepReceipt;
using Action=nc31::Action;
inline constexpr unsigned OPPORTUNITY_LIMIT=24, ARRIVAL_LIMIT=48, GRANT_LIMIT=4, AVAILABLE_LIMIT=1;
inline constexpr std::size_t QUEUE_LIMIT=6, RECENT_LIMIT=12, MANAGEMENT_LIMIT=8192;
struct OwnerSnapshot {
    fm17::IndividualSession native;
    std::vector<Work> queue;
    std::vector<std::string> recent;
    unsigned slot=0,arrivals=0;
    std::uint64_t known_mask=0,attempted_mask=0,valid_mask=0,expired_mask=0;
    std::string display_name;
};
class Owner {
public:
    Owner(const std::string& id,const std::string& epoch,const std::string& display_name={});
    explicit Owner(const OwnerSnapshot&);
    Owner(const Owner&);
    Owner& operator=(const Owner&);
    Owner(Owner&&)=default;
    Owner& operator=(Owner&&)=default;
    OwnerSnapshot snapshot() const;
    const fm17::IndividualSession& state() const noexcept{return native_;}
    const std::string& identity() const noexcept{return native_.identity;}
    const std::string& display_name() const noexcept{return display_name_;}
    const std::string& context() const noexcept{return native_.curiosity.epoch;}
    bool active() const noexcept{return native_.activity.enabled;}
    unsigned current_slot() const noexcept{return slot_;}
    unsigned seen_arrivals() const noexcept{return arrivals_;}
    unsigned slot() const noexcept{return slot_;}
    unsigned arrivals() const noexcept{return arrivals_;}
    const std::vector<Work>& queue() const noexcept{return queue_;}
    const std::vector<std::string>& recent() const noexcept{return recent_;}
    std::uint64_t known_mask() const noexcept{return known_mask_;}
    std::uint64_t attempted_mask() const noexcept{return attempted_mask_;}
    std::uint64_t valid_mask() const noexcept{return valid_mask_;}
    std::uint64_t expired_mask() const noexcept{return expired_mask_;}
    std::size_t own_bytes() const{return native_.logical_bytes();}
    std::size_t management_bytes() const noexcept;
    ObservationReceipt submit(const std::string& phrase);
    std::string teach(const std::string& phrase,fm17::Op op,bool correction=false);
    std::string respond(const std::string& qid,const std::string& response,fm17::Op op=fm17::Op::STATUS);
    std::string grant_one(const std::string& expected_identity);
    void pause(const std::string& fresh_epoch);
    void resume();
    View view() const;
    // Accepted WORK/TEACH consumes exactly one opportunity. Caller must
    // immediately expire() to complete the closed-step custody boundary.
    // Idle/rejected returns WAIT/accepted=false and leaves state untouched.
    StepReceipt step();
    std::vector<Work> expire();
private:
    fm17::IndividualSession native_;
    std::vector<Work> queue_;
    std::vector<std::string> recent_;
    unsigned slot_=0,arrivals_=0;
    std::uint64_t known_mask_=0,attempted_mask_=0,valid_mask_=0,expired_mask_=0;
    bool needs_expire_=false;
    std::string display_name_;
    void check_bounds() const;
    void require_closed() const;
};
}
