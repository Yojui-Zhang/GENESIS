#pragma once
#include "test_support.hpp"
#include "individual.hpp"
#include "proposal.hpp"

namespace nc04a {
namespace nc01_nc03_detail {
using namespace genesis_nc;

// A second independently constructed *synthetic fixture* stands in for the
// current projection parameter. These are not observations from a world.
inline Observation stop_fixture() {
    auto o = initial(11);
    o.reserve = capacity;
    return o;
}
inline Observation move_fixture() {
    auto o = initial(12);
    o.channels[0].rays[1] = {true,16*q}; // north is finite and strictly width-clear
    return o;
}
inline Observation collect_fixture() {
    auto o = initial(13);
    auto& c = o.channels[3]; // local qualified west source (anonymous)
    c.rays[1] = {true,10*q};
    c.status = ResourceStatus::available;
    c.stock = 1;
    return o;
}
inline Observation query_fixture() {
    auto o = move_fixture();
    o.tick = 1;
    o.velocity = Direction::north;
    o.previous = Action::north;
    o.maintenance = Maintenance::not_due;
    o.grant = Grant::no_own_collect;
    o.due_in = 3;
    o.channels[1].rays[1] = {true,10*q}; // newly close east, perpendicular
    return o;
}
inline bool check_choice_and_proposal(const StepResult& decision,
                                      const Observation& own,
                                      const Observation& projected,
                                      const Choice& expected) {
    if (decision.status != StepStatus::selected || !decision.choice ||
        !(*decision.choice == expected)) return false;
    const auto output = make_action_proposal(own,*decision.choice);
    return output.state == ProposalState::awaiting_world && output.proposal &&
           output.proposal->owner == own.owner && output.proposal->source_tick == own.tick &&
           output.proposal->choice == *decision.choice &&
           check_current_proposal(*output.proposal,&projected) == ProposalState::awaiting_world;
}
inline bool reject_choice(const Observation& own,const Choice& invalid) {
    const auto output = make_action_proposal(own,invalid);
    const ActionProposal forged{own.owner,own.tick,invalid};
    return output.state == ProposalState::rejected_choice && !output.proposal &&
           check_current_proposal(forged,&own) == ProposalState::rejected_choice;
}
} // namespace nc01_nc03_detail

inline void test_nc01_nc03(Checks& checks) {
    using namespace genesis_nc;
    using namespace nc01_nc03_detail;
    const auto stop = stop_fixture();
    const auto stop_projection = stop_fixture();
    Individual stopped;
    const auto stop_step = stopped.accept(stop);
    checks.check("nc01_nc03_stop_awaiting_only",check_choice_and_proposal(
        stop_step,stop,stop_projection,{Action::hold,Direction::none,Reason::full}));

    const auto move = move_fixture();
    const auto move_projection = move_fixture();
    Individual moving;
    const auto move_step = moving.accept(move);
    const bool move_ok = check_choice_and_proposal(
        move_step,move,move_projection,{Action::north,Direction::north,Reason::finite_clear_center});
    checks.check("nc01_nc03_move_awaiting_only",move_ok);

    const auto collect = collect_fixture();
    const auto collect_projection = collect_fixture();
    Individual collector;
    const auto collect_step = collector.accept(collect);
    checks.check("nc01_nc03_collect_awaiting_only",check_choice_and_proposal(
        collect_step,collect,collect_projection,{Action::collect_one,Direction::west,Reason::local_available}));

    const auto query = query_fixture();
    const auto query_projection = query_fixture();
    const auto query_step = moving.accept(query); // same real Individual; not a fabricated Choice
    checks.check("nc01_nc03_adjacent_perpendicular_hold_awaiting_only",
        move_ok && check_choice_and_proposal(query_step,query,query_projection,
            {Action::hold,Direction::east,Reason::active_new_perpendicular_query}) &&
        moving.state().previous_close == 2 && moving.state().latch == 2);

    checks.check("nc01_nc03_init_not_action",reject_choice(move,{Action::init,Direction::none,Reason::full}));
    checks.check("nc01_nc03_invalid_action_enum",reject_choice(move,{static_cast<Action>(255),Direction::north,Reason::finite_clear_center}));
    checks.check("nc01_nc03_incompatible_direction",reject_choice(move,{Action::north,Direction::east,Reason::finite_clear_center}));
    checks.check("nc01_nc03_incompatible_reason",reject_choice(move,{Action::north,Direction::north,Reason::full}));

    // Derive the proposal from the actual previous selector output, not an
    // independently invented positive result. All outcomes are validation only.
    const auto valid = query_step.choice ? make_action_proposal(query,*query_step.choice) : ProposalResult{};
    if (!valid.proposal) {
        checks.check("nc01_nc03_wrong_owner",false);
        checks.check("nc01_nc03_stale_tick",false);
        checks.check("nc01_nc03_future_tick",false);
        checks.check("nc01_nc03_missing_projection_unknown",false);
    } else {
        const auto& proposal = *valid.proposal;
        auto other_owner = query_fixture();
        other_owner.owner = 99;
        checks.check("nc01_nc03_wrong_owner",check_current_proposal(proposal,&other_owner) == ProposalState::rejected_source);
        auto stale = query_fixture();
        stale.tick = 0;
        checks.check("nc01_nc03_stale_tick",check_current_proposal(proposal,&stale) == ProposalState::rejected_source);
        auto future = query_fixture();
        future.tick = 2;
        checks.check("nc01_nc03_future_tick",check_current_proposal(proposal,&future) == ProposalState::rejected_source);
        checks.check("nc01_nc03_missing_projection_unknown",check_current_proposal(proposal,nullptr) == ProposalState::unknown_current);
    }
}
} // namespace nc04a
