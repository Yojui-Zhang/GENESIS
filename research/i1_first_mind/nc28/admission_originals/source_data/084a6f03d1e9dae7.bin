#pragma once
#include "test_support.hpp"
#include "individual.hpp"
#include "experience.hpp"
#include "proposal.hpp"
#include <initializer_list>

namespace nc04a {

// NC04-A synthetic engineering fixtures only: no world dispatch, actual
// physics, E126 replay, source hash, or proof of source authorization.
// The caller deliberately keeps an unconfirmed proposal separate from an
// experience entry. This tests component behavior, not an enforced routing
// wrapper; NC04-B would require actual authoritative action/receipt routing.
inline void test_boundaries(Checks& t) {
    using namespace genesis_nc;
    Individual a,b;
    auto oa=initial(101,4), ob=initial(702,47);
    auto aa=a.accept(oa), ab=b.accept(ob);
    const Choice north{Action::north,Direction::north,Reason::bounded_miss_clear};
    t.check("NC04A_X_identity_time_invariant_init",
            aa.status==StepStatus::selected && ab.status==StepStatus::selected &&
            aa.choice && ab.choice && *aa.choice==north && *ab.choice==north);

    auto qa=oa, qb=ob;
    for (auto* o:{&qa,&qb}) {
        ++o->tick;
        o->due_in=3;
        o->velocity=Direction::north;
        o->previous=Action::north;
        o->maintenance=Maintenance::not_due;
        o->grant=Grant::no_own_collect;
        o->channels[1].rays[1]={true,10*q};
    }
    const Choice query{Action::hold,Direction::east,Reason::active_new_perpendicular_query};
    const auto ra=a.accept(qa), rb=b.accept(qb);
    t.check("NC04A_X_identity_time_invariant_adjacent_query",
            ra.status==StepStatus::selected && rb.status==StepStatus::selected &&
            ra.choice && rb.choice && *ra.choice==query && *rb.choice==query);

    const auto before=a.state();
    auto mis=qa;
    ++mis.tick;
    mis.due_in=2;
    mis.velocity=Direction::none;
    mis.previous=Action::hold;
    mis.owner=qb.owner;
    const auto bad_owner=a.accept(mis);
    mis.owner=qa.owner;
    ++mis.tick; // wrong time for the same owner, also no state advance expected
    const auto bad_tick=a.accept(mis);
    const auto after=a.state();
    t.check("NC04A_X_continuity_reject_preserves_state",
            bad_owner.status==StepStatus::rejected && !bad_owner.choice &&
            bad_tick.status==StepStatus::rejected && !bad_tick.choice &&
            before.phase==after.phase && before.owner==after.owner &&
            before.tick==after.tick && before.previous_close==after.previous_close &&
            before.latch==after.latch && before.last_action==after.last_action);

    Experience unexecuted(qa.owner);
    const auto qp=ra.choice ? make_action_proposal(qa,*ra.choice) : ProposalResult{};
    // This pointer is only a synthetic local projection to exercise matching
    // shape; no source identity, dispatch or authorization is manufactured.
    t.check("NC04A_X_proposal_only_not_experience",
            qp.state==ProposalState::awaiting_world && qp.proposal &&
            qp.proposal->owner==qa.owner && qp.proposal->source_tick==qa.tick &&
            qp.proposal->choice==query &&
            check_current_proposal(*qp.proposal,&qa)==ProposalState::awaiting_world &&
            check_current_proposal(*qp.proposal,nullptr)==ProposalState::unknown_current &&
            !unexecuted.record() && !unexecuted.closed());

    Individual ordinary;
    auto full=initial(903,9);
    full.reserve=capacity;
    const auto sr=ordinary.accept(full);
    const Choice hold{Action::hold,Direction::none,Reason::full};
    const auto hp=sr.choice ? make_action_proposal(full,*sr.choice) : ProposalResult{};
    // Known NC02 gap: begin/ExperienceRecord store Action, not Choice;
    // identical Action::hold cannot encode direction/reason. Do not begin
    // experience from either proposal. Actual distinction is retained by NC01/03.
    t.check("NC04A_X_choice_distinct_action_label_alias",
            sr.status==StepStatus::selected && sr.choice && *sr.choice==hold &&
            hp.state==ProposalState::awaiting_world && hp.proposal &&
            qp.proposal && hp.proposal->choice==hold &&
            !(hp.proposal->choice==qp.proposal->choice) &&
            hp.proposal->choice.action==qp.proposal->choice.action &&
            hp.proposal->choice.direction!=qp.proposal->choice.direction &&
            hp.proposal->choice.reason!=qp.proposal->choice.reason);

    // Independent hypothetical executed-action/receipt fixtures exercise NC02
    // interface labels only. They are NOT derived from the proposals above.
    auto msrc=initial(1201,12), rsrc=initial(1202,12);
    for (auto* o:{&msrc,&rsrc}) {
        o->channels[1].rays[1]={true,10*q};
        o->channels[1].status=ResourceStatus::available;
        o->channels[1].stock=1;
    }
    auto late=msrc, reject=rsrc;
    for (auto* o:{&late,&reject}) {
        ++o->tick; o->due_in=3;
        o->previous=Action::collect_one;
        o->maintenance=Maintenance::not_due;
        o->grant=Grant::contended;
        o->channels[1].status=ResourceStatus::empty;
        o->channels[1].stock=0;
    }
    Experience missing(msrc.owner), received(rsrc.owner);
    const bool opened_missing=missing.begin(msrc,Action::collect_one);
    const bool made_unknown=missing.mark_missing();
    const bool late_admitted=missing.receive(late);
    const bool opened_received=received.begin(rsrc,Action::collect_one);
    const bool explicit_received=received.receive(reject);
    const auto& mr=missing.record();
    const auto& rr=received.record();
    t.check("NC04A_X_missing_not_negative_receipt",
            opened_missing && made_unknown && !late_admitted && mr &&
            mr->status==ExperienceStatus::unknown && !mr->receipt &&
            opened_received && explicit_received && rr &&
            rr->status==ExperienceStatus::rejected && rr->receipt);
    // A supplied receipt label is independent of local classification; a
    // local record is not a grant, owner identity proof or world state.
    t.check("NC04A_X_record_does_not_modify_receipt",
            rr && rr->receipt && rr->receipt->tick==reject.tick &&
            rr->receipt->previous==reject.previous &&
            rr->receipt->maintenance==reject.maintenance &&
            rr->receipt->grant==reject.grant &&
            rr->receipt->continuation==reject.continuation &&
            rr->receipt->due_in==reject.due_in &&
            rr->receipt->reserve==reject.reserve &&
            rr->receipt->alive==reject.alive &&
            reject.owner==rsrc.owner && reject.tick==rsrc.tick+1 &&
            reject.grant==Grant::contended && reject.reserve==rsrc.reserve &&
            reject.alive && late.grant==Grant::contended && mr && !mr->receipt);

    Individual terminal_actor;
    auto x=initial(2101,0);
    x.reserve=0;
    const auto init=terminal_actor.accept(x);
    bool prefix_ok=init.status==StepStatus::selected && init.choice && *init.choice==north;
    for (unsigned step=1;step<=3;++step) {
        ++x.tick;
        --x.due_in;
        x.velocity=Direction::north;
        x.previous=Action::north;
        x.maintenance=Maintenance::not_due;
        x.grant=Grant::no_own_collect;
        const auto got=terminal_actor.accept(x);
        const Choice expected=step==3 ? Choice{Action::hold,Direction::none,Reason::zero_at_next_due} : north;
        prefix_ok=prefix_ok && got.status==StepStatus::selected && got.choice && *got.choice==expected;
    }
    ++x.tick;
    x.due_in=cadence;
    x.alive=false;
    x.velocity=Direction::none;
    x.previous=Action::hold;
    x.maintenance=Maintenance::missed_terminal;
    const auto dead=terminal_actor.accept(x);
    auto invalid_resume=x;
    ++invalid_resume.tick;
    invalid_resume.due_in=3;
    invalid_resume.alive=true;
    invalid_resume.maintenance=Maintenance::not_due;
    const auto after_death=terminal_actor.accept(invalid_resume);
    const auto end=terminal_actor.state();
    t.check("NC04A_X_terminal_no_future_decision",
            prefix_ok && dead.status==StepStatus::terminal && !dead.choice &&
            after_death.status==StepStatus::rejected && !after_death.choice &&
            end.phase==IndividualPhase::terminal && end.owner==x.owner && end.tick==x.tick);
}
} // namespace nc04a
