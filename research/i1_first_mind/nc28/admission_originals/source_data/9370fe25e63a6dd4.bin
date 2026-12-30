#pragma once
#include "test_support.hpp"
#include "experience.hpp"

namespace nc04a::nc02_detail {
using namespace genesis_nc;

inline bool same_receipt(const std::optional<OwnReceipt>& a,
                         const std::optional<OwnReceipt>& b) {
    if (a.has_value() != b.has_value()) return false;
    return !a || (a->tick == b->tick && a->previous == b->previous &&
                  a->maintenance == b->maintenance && a->grant == b->grant &&
                  a->continuation == b->continuation && a->due_in == b->due_in &&
                  a->reserve == b->reserve && a->alive == b->alive);
}

inline bool same_record(const std::optional<ExperienceRecord>& a,
                        const std::optional<ExperienceRecord>& b) {
    if (a.has_value() != b.has_value()) return false;
    return !a || (a->source_tick == b->source_tick && a->action == b->action &&
                  a->source_due_in == b->source_due_in &&
                  a->source_reserve == b->source_reserve &&
                  a->status == b->status && same_receipt(a->receipt, b->receipt));
}

// Include every logical field, not implementation padding or object bytes.
template<class Operation>
inline void refused(Checks& checks, const char* name, Experience& exp, Operation op) {
    const auto old_owner = exp.owner();
    const auto old_closed = exp.closed();
    const auto old_record = exp.record();
    const bool accepted = op();
    const bool unchanged = exp.owner() == old_owner && exp.closed() == old_closed &&
                           same_record(exp.record(), old_record);
    checks.check(name, !accepted && unchanged);
}

inline bool matches(const Experience& exp, const Observation& source, Action action,
                    ExperienceStatus status, const Observation* receipt = nullptr) {
    std::optional<OwnReceipt> expected;
    if (receipt)
        expected = OwnReceipt{receipt->tick, receipt->previous, receipt->maintenance,
                              receipt->grant, receipt->continuation, receipt->due_in,
                              receipt->reserve, receipt->alive};
    const std::optional<ExperienceRecord> want =
        ExperienceRecord{source.tick, action, source.due_in, source.reserve, status, expected};
    return exp.owner() == source.owner && exp.closed() == (receipt && !receipt->alive) &&
           same_record(exp.record(), want);
}
} // namespace nc04a::nc02_detail

namespace nc04a {
// All observations below are explicit artificial engineering fixtures.
// They do not authenticate an actual world action, grant, or receipt.
inline void test_nc02(Checks& checks) {
    using namespace genesis_nc;
    using namespace nc02_detail;

    Experience exp(41);
    auto source = initial(41);
    checks.check("NC02_initial_empty", exp.owner() == 41 && !exp.closed() && !exp.record());

    auto foreign_source = source;
    foreign_source.owner = 42;
    refused(checks, "NC02_wrong_owner_begin_preserved", exp,
            [&]{ return exp.begin(foreign_source, Action::collect_one); });

    const bool opened = exp.begin(source, Action::collect_one);
    checks.check("NC02_begin_pending", opened &&
                 matches(exp, source, Action::collect_one, ExperienceStatus::pending));

    auto granted = initial(41, 1);
    granted.previous = Action::collect_one;
    granted.maintenance = Maintenance::not_due;
    granted.grant = Grant::granted;
    granted.due_in = 3;
    granted.reserve = 3;
    refused(checks, "NC02_pending_no_overwrite", exp,
            [&]{ return exp.begin(granted, Action::hold); });

    auto foreign = granted;
    foreign.owner = 42;
    refused(checks, "NC02_wrong_owner_receipt_preserved", exp,
            [&]{ return exp.receive(foreign); });
    auto nonadjacent = granted;
    nonadjacent.tick = 2;
    refused(checks, "NC02_nonadjacent_receipt_preserved", exp,
            [&]{ return exp.receive(nonadjacent); });
    auto wrong_action = granted;
    wrong_action.previous = Action::hold;
    wrong_action.grant = Grant::no_own_collect;
    refused(checks, "NC02_wrong_previous_action_preserved", exp,
            [&]{ return exp.receive(wrong_action); });

    const bool grant_received = exp.receive(granted);
    checks.check("NC02_adjacent_grant_confirmed", grant_received &&
                 matches(exp, source, Action::collect_one, ExperienceStatus::confirmed, &granted));

    const bool reopen = exp.begin(granted, Action::collect_one);
    checks.check("NC02_resolved_slot_next_pending", reopen &&
                 matches(exp, granted, Action::collect_one, ExperienceStatus::pending));
    auto denied = initial(41, 2);
    denied.previous = Action::collect_one;
    denied.maintenance = Maintenance::not_due;
    denied.grant = Grant::contended;
    denied.due_in = 2;
    denied.reserve = 3;
    const bool denial_received = exp.receive(denied);
    checks.check("NC02_explicit_grant_rejected", denial_received &&
                 matches(exp, granted, Action::collect_one, ExperienceStatus::rejected, &denied));

    const bool pending = exp.begin(denied, Action::hold);
    checks.check("NC02_open_for_missing", pending &&
                 matches(exp, denied, Action::hold, ExperienceStatus::pending));
    const bool missing = exp.mark_missing();
    checks.check("NC02_missing_unknown_no_receipt", missing &&
                 matches(exp, denied, Action::hold, ExperienceStatus::unknown));
    auto late = initial(41, 3);
    late.previous = Action::hold;
    late.maintenance = Maintenance::not_due;
    late.grant = Grant::no_own_collect;
    late.due_in = 1;
    late.reserve = 3;
    refused(checks, "NC02_late_receipt_unknown_preserved", exp,
            [&]{ return exp.receive(late); });

    // A later live source can open a new slot without filling the old gap.
    const bool later_begin = exp.begin(late, Action::hold);
    checks.check("NC02_new_slot_after_unknown", later_begin &&
                 matches(exp, late, Action::hold, ExperienceStatus::pending));
    auto paid = initial(41, 4);
    paid.previous = Action::hold;
    paid.maintenance = Maintenance::paid;
    paid.grant = Grant::no_own_collect;
    paid.due_in = 4;
    paid.reserve = 2;
    const bool paid_received = exp.receive(paid);
    checks.check("NC02_due_paid_confirmed_alive", paid_received &&
                 matches(exp, late, Action::hold, ExperienceStatus::confirmed, &paid));

    Experience retiring(51);
    auto empty_due = initial(51, 7);
    empty_due.reserve = 0;
    empty_due.due_in = 1;
    const bool retire_pending = retiring.begin(empty_due, Action::hold);
    checks.check("NC02_terminal_source_pending", retire_pending &&
                 matches(retiring, empty_due, Action::hold, ExperienceStatus::pending));
    auto terminal = initial(51, 8);
    terminal.previous = Action::hold;
    terminal.maintenance = Maintenance::missed_terminal;
    terminal.grant = Grant::no_own_collect;
    terminal.alive = false;
    terminal.reserve = 0;
    terminal.due_in = 4;
    const bool terminal_received = retiring.receive(terminal);
    checks.check("NC02_terminal_receipt_closes", terminal_received &&
                 matches(retiring, empty_due, Action::hold, ExperienceStatus::confirmed, &terminal));
    refused(checks, "NC02_after_terminal_begin_preserved", retiring,
            [&]{ return retiring.begin(initial(51, 9), Action::hold); });
    refused(checks, "NC02_after_terminal_receipt_preserved", retiring,
            [&]{ return retiring.receive(terminal); });
    refused(checks, "NC02_after_terminal_missing_preserved", retiring,
            [&]{ return retiring.mark_missing(); });
}
} // namespace nc04a
