#pragma once
#include "../i1_continuous_concept/continuous.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>

namespace genesis_nc {

// Native local classification-to-output only: NOTIFY is not a network
// message, a world action, a transaction or authority to perform one.
enum class FunctionalAction : std::uint8_t { notify,silent,abstain };

struct FunctionalChoice {
    bool accepted{},eligible{},emitted{};
    OwnerId owner{};
    Tick source_tick{};
    FunctionalAction action{FunctionalAction::abstain};
    ConceptStatus concept_status{ConceptStatus::unknown};
    std::size_t candidate_count{},effective_marks{};
    std::array<char,word_limit> word{};
    std::uint8_t word_size{};
    std::string_view token() const noexcept { return {word.data(),word_size}; }
};

struct StandingIntention {
    std::array<char,word_limit> word{};
    std::uint8_t word_size{};
    bool active{};
    std::string_view token() const noexcept { return {word.data(),word_size}; }
};

class StandingActor {
    Continuous<16> base_;
    StandingIntention intention_{};
    std::optional<FunctionalChoice> last_{};

public:
    explicit StandingActor(OwnerId owner) noexcept : base_(owner) {}
    const Memory<16>& memory() const noexcept { return base_.memory(); }
    const ConceptBook& book() const noexcept { return base_.book(); }
    bool active() const noexcept { return intention_.active; }
    std::string_view token() const noexcept { return intention_.token(); }
    // Most recent eligible choice as originally observed, not a fresh
    // assessment. The caller may copy this bounded value if desired.
    const std::optional<FunctionalChoice>& last_choice() const noexcept { return last_; }

    bool watch(std::string_view word) noexcept {
        if (!base_.watch(word)) return false;
        // Copy from the canonical immutable book entry (the input view
        // may itself reference this actor's previous intention buffer).
        const auto token=base_.book().find(word)->token();
        intention_={};
        intention_.word_size=static_cast<std::uint8_t>(token.size());
        for (std::size_t i=0;i<token.size();++i) intention_.word[i]=token[i];
        intention_.active=true;
        return true;
    }
    bool cancel() noexcept {
        if (!active()) return false;
        intention_={};
        // The copied historical last choice is not altered. Continuous
        // retains its internal watch, but no inactive output may use it.
        return true;
    }
    std::optional<std::uint32_t> teach(std::string_view word,Tick tick,bool label) noexcept {
        return base_.teach(word,tick,label);
    }
    bool correct(std::uint32_t id,bool label) noexcept {
        return base_.correct(id,label);
    }

    FunctionalChoice next(OwnerId owner,const OwnEvent& event) noexcept {
        FunctionalChoice result{};
        result.owner=owner;
        result.source_tick=event.source_tick;
        // Exactly one own arrival via the original Continuous component.
        // The returned classification already precedes any same-event
        // teacher label supplied later by the external caller.
        const auto arrived=base_.next(owner,event);
        if (!arrived.accepted) return result;
        result.accepted=true;
        if (base_.memory().closed()) {
            intention_={}; // terminal arrival never emits or opens a choice
            return result;
        }
        if (!active() || !arrived.watched) return result;
        result.eligible=true;
        result.concept_status=arrived.status;
        result.candidate_count=arrived.candidate_count;
        result.word=intention_.word;
        result.word_size=intention_.word_size;
        result.effective_marks=base_.book().view(base_.memory(),intention_.token()).effective_marks;
        if (arrived.status==ConceptStatus::supported) result.action=FunctionalAction::notify;
        else if (arrived.status==ConceptStatus::denied) result.action=FunctionalAction::silent;
        // Unknown and contradiction remain abstentions, not negative or
        // positive claims. Only the eligible positive case emits locally.
        result.emitted=result.action==FunctionalAction::notify;
        last_=result;
        return result;
    }
};

static_assert(sizeof(StandingActor)-sizeof(Continuous<16>)<=256,
              "NC11 bounded added standing-intention and copied choice state");

} // namespace genesis_nc
