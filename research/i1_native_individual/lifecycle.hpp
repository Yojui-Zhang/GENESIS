#pragma once
#include "individual.hpp"
#include "proposal.hpp"
#include "execution_detail.hpp"
#include <optional>

namespace genesis_nc {

enum class LifecyclePhase : std::uint8_t {
    waiting_observation,
    awaiting_world,
    stopped_rejected,
    stopped_unknown,
    stopped_missing_receipt,
    terminal
};

// Bounded local orchestration only. The actual world-side authority must
// supply observations, execution confirmations and receipt-censor decisions.
// A matched caller notification is NOT independent source authentication,
// permission to execute, or a world transaction. No fallback or resync.
class Lifecycle {
    const OwnerId owner_;
    LifecyclePhase phase_{LifecyclePhase::waiting_observation};
    Individual confirmed_;
    std::optional<Individual> candidate_;
    std::optional<Observation> accepted_;
    std::optional<ActionProposal> proposal_;
    std::optional<Choice> intent_;
    DetailedExperience experience_;

    bool pending_receipt() const noexcept {
        const auto& record=experience_.record();
        return record && record->status==ExperienceStatus::pending;
    }
    bool matches_awaiting(OwnerId owner, Tick tick) const noexcept {
        return phase_==LifecyclePhase::awaiting_world &&
               owner_!=0 && owner==owner_ && accepted_ && candidate_ &&
               proposal_ && intent_ && proposal_->owner==owner &&
               proposal_->source_tick==tick && accepted_->owner==owner &&
               accepted_->tick==tick && proposal_->choice==*intent_;
    }
    void clear_candidate() noexcept {
        candidate_.reset();
        proposal_.reset();
    }
    bool stop_attempt(OwnerId owner, Tick tick, LifecyclePhase stop) noexcept {
        if (!matches_awaiting(owner,tick)) return false;
        // No action confirmation: keep the newest accepted Own, intent and
        // any prior authentic receipt. Do not create or alter experience.
        clear_candidate();
        phase_=stop;
        return true;
    }

public:
    explicit Lifecycle(OwnerId owner) noexcept : owner_(owner), experience_(owner) {}

    OwnerId owner() const noexcept { return owner_; }
    LifecyclePhase phase() const noexcept { return phase_; }
    const std::optional<Observation>& accepted() const noexcept { return accepted_; }
    const std::optional<ActionProposal>& proposal() const noexcept { return proposal_; }
    const std::optional<Choice>& intent() const noexcept { return intent_; }
    IndividualState confirmed_state() const noexcept { return confirmed_.state(); }
    std::optional<IndividualState> candidate_state() const noexcept {
        if (!candidate_) return std::nullopt;
        return candidate_->state();
    }
    const DetailedExperience& experience() const noexcept { return experience_; }

    // True means this own observation was accepted, not that the next
    // proposal was admitted or executed. A valid previous receipt remains
    // accepted even if the next local proposal gate stops the lifecycle.
    bool observe(const Observation& own) noexcept {
        if (phase_!=LifecyclePhase::waiting_observation || owner_==0 ||
            own.owner!=owner_ || candidate_ || proposal_) return false;
        // Stage continuity and receipt shape checks before mutating either
        // confirmed state or experience. Individual is a bounded value.
        Individual next=confirmed_;
        const auto selected=next.accept(own);
        if (selected.status==StepStatus::rejected) return false;
        if (confirmed_.state().phase==IndividualPhase::active) {
            // Only a matched, consumed execution confirmation can have
            // opened this pending record. False receive preserves it.
            if (!pending_receipt() || !experience_.receive(own)) return false;
        } else if (confirmed_.state().phase!=IndividualPhase::empty ||
                   experience_.record()) return false;

        accepted_=own;
        intent_.reset();
        if (selected.status==StepStatus::terminal) {
            confirmed_=next; // valid terminal receipt, no prospective action
            clear_candidate();
            phase_=LifecyclePhase::terminal;
            return true;
        }

        intent_=selected.choice;
        if (!intent_) {
            phase_=LifecyclePhase::stopped_rejected;
            return true;
        }
        const auto formed=make_action_proposal(own,*intent_);
        if (formed.state!=ProposalState::awaiting_world || !formed.proposal) {
            // New local gate failure does not erase a valid previous receipt
            // or create an action, and cannot advance confirmed last_action.
            phase_=formed.state==ProposalState::unknown_current
                   ? LifecyclePhase::stopped_unknown
                   : LifecyclePhase::stopped_rejected;
            return true;
        }
        candidate_=next;
        proposal_=formed.proposal;
        phase_=LifecyclePhase::awaiting_world;
        return true;
    }

    // Only an externally supplied actual execution notification, matching
    // this attempt's exact source and Action (optional supplied detail must
    // agree with intent), may begin experience and install candidate state.
    bool confirm(const ExecutionConfirmation& confirmation) noexcept {
        if (!matches_awaiting(confirmation.owner,confirmation.source_tick) ||
            !matches_confirmation(*accepted_,*intent_,confirmation)) return false;
        Individual next=*candidate_;
        // For H confirmed without explicit query direction AND reason,
        // preserve the prior confirmed latch intersection only.
        if (!next.narrow_unconfirmed_query(confirmed_,confirmed_query(confirmation)))
            return false;
        if (!experience_.begin(*accepted_,*intent_,confirmation)) return false;
        confirmed_=next;
        clear_candidate();
        phase_=LifecyclePhase::waiting_observation;
        return true;
    }

    // Dispatch rejection/unknown is not a failed grant, death, or receipt.
    bool reject(OwnerId owner, Tick tick) noexcept {
        return stop_attempt(owner,tick,LifecyclePhase::stopped_rejected);
    }
    bool unknown(OwnerId owner, Tick tick) noexcept {
        return stop_attempt(owner,tick,LifecyclePhase::stopped_unknown);
    }

    // Explicit censor only for a previously confirmed action still waiting
    // for its actual adjacent Own. No late fill, new action or gap bridging.
    bool mark_receipt_missing() noexcept {
        if (phase_!=LifecyclePhase::waiting_observation || !pending_receipt() ||
            !experience_.mark_missing()) return false;
        phase_=LifecyclePhase::stopped_missing_receipt;
        return true;
    }
};

} // namespace genesis_nc
