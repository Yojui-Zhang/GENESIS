// NC04-B synthetic engineering inputs only. Trusted notifications below
// exercise the interface contract; they do not authenticate real world events.
#include "test_support.hpp"
#include "lifecycle.hpp"
using namespace genesis_nc;
using nc04a::Checks;
using nc04a::initial;

static ExecutionConfirmation bare(const Lifecycle& life,Action a) {
    const auto& p=life.proposal();
    return ExecutionConfirmation{p ? p->owner : 0,p ? p->source_tick : 0,a,std::nullopt,std::nullopt};
}
static Observation next(Observation o,Action previous,Direction velocity) {
    ++o.tick; --o.due_in; o.previous=previous; o.velocity=velocity;
    o.maintenance=Maintenance::not_due; o.grant=Grant::no_own_collect;
    o.continuation=Continuation::none; return o;
}
static Observation moving_fixture(OwnerId id) {
    auto o=initial(id); o.channels[0].rays[1]={true,16*q}; return o;
}
static Observation query_fixture(const Observation& o) {
    auto p=next(o,Action::north,Direction::north); p.channels[1].rays[1]={true,10*q}; return p;
}
static bool has_intent(const Lifecycle& life, Choice c) {
    return life.intent() && *life.intent()==c;
}
static bool pending(const Lifecycle& l,Tick t) {
    return l.experience().record() && l.experience().record()->source_tick==t &&
           l.experience().record()->status==ExperienceStatus::pending && !l.experience().record()->receipt;
}
static bool associated(const Lifecycle& l,Tick source,Tick receipt) {
    const auto& r=l.experience().record();
    return r && r->source_tick==source && r->status==ExperienceStatus::confirmed &&
           r->receipt && r->receipt->tick==receipt;
}
static bool open_query(Lifecycle& l, const Observation& o, const Observation& qobs) {
    return l.observe(o) && l.confirm(bare(l,Action::north)) && pending(l,o.tick) &&
           l.observe(qobs) && associated(l,o.tick,qobs.tick) &&
           has_intent(l,{Action::hold,Direction::east,Reason::active_new_perpendicular_query}) &&
           l.candidate_state() && l.candidate_state()->latch==2;
}
int main() {
    Checks c;
    auto full=initial(10);full.reserve=capacity;
    Lifecycle stopped(full.owner);
    const bool first=stopped.observe(full);
    c.check("B_proposal_only_not_executed", first && stopped.phase()==LifecyclePhase::awaiting_world &&
        stopped.accepted() && stopped.accepted()->tick==full.tick && stopped.proposal() &&
        stopped.confirmed_state().phase==IndividualPhase::empty && stopped.candidate_state() &&
        !stopped.experience().record());
    const bool rejected=stopped.reject(full.owner,full.tick);
    c.check("B_rejected_preserves_own_no_action", rejected && stopped.phase()==LifecyclePhase::stopped_rejected &&
        stopped.accepted() && stopped.accepted()->tick==full.tick && !stopped.proposal() && !stopped.candidate_state() &&
        has_intent(stopped,{Action::hold,Direction::none,Reason::full}) && !stopped.experience().record() &&
        stopped.confirmed_state().phase==IndividualPhase::empty);
    c.check("B_rejected_continuity_fail_closed", !stopped.observe(next(full,Action::hold,Direction::none)) &&
        !stopped.confirm(ExecutionConfirmation{full.owner,full.tick,Action::hold,{},{}}) &&
        stopped.phase()==LifecyclePhase::stopped_rejected && !stopped.experience().record());

    full.owner=11;
    Lifecycle uncertain(full.owner);
    const bool open_uncertain=uncertain.observe(full);
    const bool invalid_unknown=uncertain.unknown(full.owner+1,full.tick);
    c.check("B_wrong_source_unknown_unchanged",open_uncertain && !invalid_unknown &&
        uncertain.phase()==LifecyclePhase::awaiting_world && uncertain.proposal() && !uncertain.experience().record());
    c.check("B_unknown_separate_not_death",uncertain.unknown(full.owner,full.tick) &&
        uncertain.phase()==LifecyclePhase::stopped_unknown && uncertain.accepted() &&
        uncertain.accepted()->alive && !uncertain.experience().record() && !uncertain.candidate_state());
    c.check("B_unknown_no_late_confirmation_or_resume",!uncertain.confirm(ExecutionConfirmation{full.owner,full.tick,Action::hold,{},{}}) &&
        !uncertain.observe(next(full,Action::hold,Direction::none)) &&
        uncertain.phase()==LifecyclePhase::stopped_unknown);

    const auto m=moving_fixture(20), query=query_fixture(m);
    Lifecycle query_denied(m.owner);
    const bool qopen=open_query(query_denied,m,query);
    c.check("B_actual_first_action_receipt_kept_before_new_proposal",qopen &&
        query_denied.confirmed_state().tick==m.tick && query_denied.confirmed_state().last_action==Action::north &&
        query_denied.accepted()->tick==query.tick && associated(query_denied,m.tick,query.tick));
    c.check("B_query_rejected_keeps_prior_receipt",qopen && query_denied.reject(query.owner,query.tick) &&
        query_denied.phase()==LifecyclePhase::stopped_rejected && query_denied.accepted()->tick==query.tick &&
        associated(query_denied,m.tick,query.tick) && query_denied.confirmed_state().tick==m.tick &&
        query_denied.confirmed_state().latch==0 && !query_denied.candidate_state());
    Lifecycle query_unknown(m.owner);
    const bool qu=open_query(query_unknown,m,query);
    c.check("B_query_unknown_keeps_prior_receipt",qu && query_unknown.unknown(query.owner,query.tick) &&
        query_unknown.phase()==LifecyclePhase::stopped_unknown && associated(query_unknown,m.tick,query.tick) &&
        query_unknown.accepted()->tick==query.tick && !query_unknown.candidate_state());

    Lifecycle partial(m.owner);
    const bool pq=open_query(partial,m,query);
    auto mismatch=bare(partial,Action::north);
    const bool wrong_action=partial.confirm(mismatch);
    mismatch=bare(partial,Action::hold);++mismatch.source_tick;
    const bool stale_action=partial.confirm(mismatch);
    mismatch=bare(partial,Action::hold);++mismatch.owner;
    const bool foreign_action=partial.confirm(mismatch);
    mismatch=bare(partial,Action::hold);mismatch.confirmed_direction=Direction::west;
    const bool wrong_direction=partial.confirm(mismatch);
    mismatch=bare(partial,Action::hold);mismatch.confirmed_reason=Reason::full;
    const bool wrong_reason=partial.confirm(mismatch);
    c.check("B_confirmation_mismatch_no_history_pollution",pq && !wrong_action && !stale_action && !foreign_action &&
        !wrong_direction && !wrong_reason && partial.phase()==LifecyclePhase::awaiting_world &&
        partial.confirmed_state().last_action==Action::north && associated(partial,m.tick,query.tick) &&
        partial.candidate_state() && partial.candidate_state()->latch==2);
    const auto partial_conf=bare(partial,Action::hold);
    const bool actual_hold=partial.confirm(partial_conf);
    const auto& pd=partial.experience().detail();
    c.check("B_partial_hold_keeps_query_intent_not_confirmed_detail",actual_hold && pending(partial,query.tick) &&
        pd && pd->intent==Choice{Action::hold,Direction::east,Reason::active_new_perpendicular_query} &&
        pd->confirmation.actual==Action::hold && !pd->confirmation.confirmed_direction &&
        !pd->confirmation.confirmed_reason && partial.confirmed_state().last_action==Action::hold &&
        partial.confirmed_state().latch==0 && !partial.candidate_state());
    c.check("B_duplicate_confirmation_refused_without_reopening",!partial.confirm(partial_conf) &&
        partial.phase()==LifecyclePhase::waiting_observation && pending(partial,query.tick));
    auto own_after=next(query,Action::hold,Direction::none);
    own_after.channels[1].status=ResourceStatus::available;
    own_after.channels[1].stock=1;
    auto wrong_own=own_after; ++wrong_own.owner;
    auto wrong_prev=own_after; wrong_prev.previous=Action::north;
    c.check("B_invalid_adjacent_receipt_preserves_pending",!partial.observe(wrong_own) &&
        !partial.observe(wrong_prev) && pending(partial,query.tick) && partial.accepted()->tick==query.tick);
    c.check("B_actual_hold_receipt_then_next_legal_collect",partial.observe(own_after) &&
        associated(partial,query.tick,own_after.tick) && partial.proposal() &&
        partial.proposal()->choice==Choice{Action::collect_one,Direction::east,Reason::local_available});

    Lifecycle complete(m.owner);
    bool complete_open=open_query(complete,m,query);
    auto exact=bare(complete,Action::hold);
    exact.confirmed_direction=Direction::east;
    exact.confirmed_reason=Reason::active_new_perpendicular_query;
    const bool explicit_query=complete.confirm(exact);
    const auto& cd=complete.experience().detail();
    c.check("B_explicit_query_detail_keeps_latch",complete_open && explicit_query && pending(complete,query.tick) &&
        cd && cd->confirmation.confirmed_direction==Direction::east &&
        cd->confirmation.confirmed_reason==Reason::active_new_perpendicular_query &&
        complete.confirmed_state().latch==2);
    c.check("B_missing_actual_receipt_is_unknown",complete.mark_receipt_missing() &&
        complete.phase()==LifecyclePhase::stopped_missing_receipt && complete.experience().record() &&
        complete.experience().record()->status==ExperienceStatus::unknown &&
        !complete.experience().record()->receipt && complete.accepted()->alive);
    c.check("B_missing_late_receipt_no_backfill",!complete.observe(own_after) &&
        complete.experience().record()->status==ExperienceStatus::unknown &&
        complete.confirmed_state().tick==query.tick);

    Lifecycle mortal(70);
    auto live=initial(70); live.reserve=0;
    bool prefix=mortal.observe(live) && mortal.confirm(bare(mortal,Action::north));
    for (unsigned step=1;step<=3;++step) {
        live=next(live,Action::north,Direction::north);
        const bool seen=mortal.observe(live);
        const bool confirmed=mortal.confirm(bare(mortal,step==3?Action::hold:Action::north));
        prefix=prefix && seen && confirmed && pending(mortal,live.tick);
    }
    auto dead=live; ++dead.tick; dead.due_in=cadence; dead.alive=false;
    dead.velocity=Direction::none; dead.previous=Action::hold;
    dead.maintenance=Maintenance::missed_terminal;
    const bool dead_seen=mortal.observe(dead);
    c.check("B_terminal_receipt_preserved_no_next_proposal",prefix && dead_seen &&
        mortal.phase()==LifecyclePhase::terminal && mortal.accepted() && !mortal.accepted()->alive &&
        associated(mortal,live.tick,dead.tick) && mortal.experience().closed() &&
        mortal.confirmed_state().phase==IndividualPhase::terminal && !mortal.candidate_state() && !mortal.proposal());
    auto rise=dead; ++rise.tick; rise.alive=true; rise.maintenance=Maintenance::not_due; rise.due_in=3;
    c.check("B_terminal_permanent_and_no_new_confirmation",!mortal.observe(rise) &&
        !mortal.confirm(ExecutionConfirmation{dead.owner,dead.tick,Action::hold,{},{}}) &&
        mortal.phase()==LifecyclePhase::terminal && mortal.experience().closed());

    std::cout << "SIZES " << sizeof(Lifecycle) << ' ' << sizeof(Individual) << ' '
              << sizeof(DetailedExperience) << ' ' << sizeof(Observation) << ' '
              << sizeof(ExecutionConfirmation) << '\n';
    std::cout << "SUMMARY " << c.total << ' ' << c.failures << '\n';
    return c.total==0 || c.failures!=0 ? 1 : 0;
}
