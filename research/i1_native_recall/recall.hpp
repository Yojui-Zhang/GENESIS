#pragma once
#include "recall_types.hpp"

namespace genesis_nc {
namespace recall_detail {

inline bool successful_collection(const OwnEvent& e) noexcept {
    return e.actual == Action::collect_one && e.outcome == RecallOutcome::confirmed &&
           e.grant == Grant::granted;
}
inline bool maintenance_event(Maintenance m) noexcept {
    return m == Maintenance::paid || m == Maintenance::missed_terminal;
}
inline bool consent_event(Continuation c) noexcept {
    return c == Continuation::applied || c == Continuation::not_applied;
}
inline bool query_intent(const Choice& c) noexcept {
    return c.action == Action::hold && c.direction <= Direction::west &&
           c.reason == Reason::active_new_perpendicular_query;
}
inline RecallAnswer answer(RecallStatus status, std::optional<std::uint32_t> value,
                          EvidenceKind evidence, std::uint8_t scope, bool complete) noexcept {
    return {status,value,evidence,scope,complete};
}

} // namespace recall_detail

// Memory supplies chronological admitted own events only. No dependency on
// its implementation or any archive. Terminal memories remain readable.
// "complete" describes captured-window coverage, not certainty or lifetime.
template<class M>
inline RecallAnswer recall(const M& memory, RecallQuery query) noexcept {
    using namespace recall_detail;
    if (memory.owner()==0) return {};
    const auto count=memory.size();
    const auto scope=static_cast<std::uint8_t>(count);
    const bool complete=!memory.evicted();
    const auto unknown=answer(RecallStatus::unknown,std::nullopt,EvidenceKind::none,scope,complete);

    if (query==RecallQuery::confirmed_query_success) {
        // Even confirmed query detail is only execution metadata. No field
        // in OwnEvent independently establishes a successful query effect.
        return unknown;
    }

    if (query==RecallQuery::collection_directions || query==RecallQuery::collection_count) {
        std::uint32_t collected=0, mask=0;
        bool direction_unknown=false;
        for (decltype(memory.size()) i=0;i<count;++i) {
            const auto& e=memory.at(i);
            if (!successful_collection(e)) continue;
            ++collected;
            if (e.confirmed_direction && *e.confirmed_direction<=Direction::west)
                mask |= std::uint32_t{1} << static_cast<unsigned>(*e.confirmed_direction);
            else direction_unknown=true;
        }
        const bool directions=query==RecallQuery::collection_directions;
        const bool partial=!complete || (directions && direction_unknown);
        return answer(partial ? RecallStatus::partial : RecallStatus::known,
                      directions ? mask : collected,EvidenceKind::retained_aggregate,scope,complete);
    }

    if (query==RecallQuery::query_intent) {
        for (decltype(memory.size()) i=0;i<count;++i)
            if (query_intent(memory.at(i).intent))
                return answer(RecallStatus::known,1u,EvidenceKind::intent,scope,complete);
        return complete ? answer(RecallStatus::known,0u,EvidenceKind::retained_aggregate,scope,complete)
                        : unknown;
    }

    // A latest matching suffix event establishes the latest captured result
    // even if older history was evicted. Missing from an incomplete suffix
    // is not evidence of absence.
    for (auto i=count;i>0;--i) {
        const auto& e=memory.at(i-1);
        switch(query) {
        case RecallQuery::last_action:
            if (e.actual<=Action::birth_consent)
                return answer(RecallStatus::known,static_cast<std::uint32_t>(e.actual),
                              EvidenceKind::actual_action,scope,complete);
            break;
        case RecallQuery::last_successful_collection:
            if (successful_collection(e))
                return answer(RecallStatus::known,e.receipt_tick,EvidenceKind::own_receipt,scope,complete);
            break;
        case RecallQuery::last_maintenance:
            if (maintenance_event(e.maintenance))
                return answer(RecallStatus::known,static_cast<std::uint32_t>(e.maintenance),
                              EvidenceKind::own_receipt,scope,complete);
            break;
        case RecallQuery::last_consent:
            if (e.actual==Action::birth_consent && consent_event(e.continuation))
                return answer(RecallStatus::known,static_cast<std::uint32_t>(e.continuation),
                              EvidenceKind::own_receipt,scope,complete);
            break;
        default:return unknown;
        }
    }
    switch(query) {
    case RecallQuery::last_action:
    case RecallQuery::last_successful_collection:
    case RecallQuery::last_maintenance:
    case RecallQuery::last_consent:
        if (complete)
            return answer(RecallStatus::known,std::nullopt,EvidenceKind::retained_aggregate,scope,complete);
        break;
    default:break;
    }
    return unknown;
}

// Strong current-only control: direct latest labels when the current
// receipt itself answers a query. No inferred prior action history.
inline RecallAnswer recall_current(const CurrentOwn& own, RecallQuery query) noexcept {
    using namespace recall_detail;
    if (own.owner==0) return {};
    constexpr std::uint8_t scope=1;
    constexpr bool complete=false;
    const auto unknown=answer(RecallStatus::unknown,std::nullopt,EvidenceKind::none,scope,complete);
    if (own.previous>Action::birth_consent) return unknown;
    const bool collected=own.previous==Action::collect_one && own.grant==Grant::granted;
    switch(query) {
    case RecallQuery::last_action:
        return answer(RecallStatus::known,static_cast<std::uint32_t>(own.previous),
                      EvidenceKind::current_own,scope,complete);
    case RecallQuery::last_successful_collection:
        if (collected) return answer(RecallStatus::known,own.tick,EvidenceKind::current_own,scope,complete);
        break;
    case RecallQuery::collection_count:
        if (collected) return answer(RecallStatus::partial,1u,EvidenceKind::current_own,scope,complete);
        break;
    case RecallQuery::last_maintenance:
        if (maintenance_event(own.maintenance))
            return answer(RecallStatus::known,static_cast<std::uint32_t>(own.maintenance),
                          EvidenceKind::current_own,scope,complete);
        break;
    case RecallQuery::last_consent:
        if (own.previous==Action::birth_consent && consent_event(own.continuation))
            return answer(RecallStatus::known,static_cast<std::uint32_t>(own.continuation),
                          EvidenceKind::current_own,scope,complete);
        break;
    case RecallQuery::collection_directions:
    case RecallQuery::query_intent:
    case RecallQuery::confirmed_query_success:
        break;
    }
    return unknown;
}

} // namespace genesis_nc
