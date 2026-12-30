#pragma once
#include "retention_policy.hpp"
#include "../i1_continuous_concept/continuous.hpp"
#include <array>
#include <string_view>
#include <type_traits>

namespace genesis_nc {

// Same pre-label arrival seam as Continuous, with only the bounded
// selected memory, sticky contradiction guard and last decision metadata.
template<class Store=SelectiveMemory>
class SelectiveActor {
    Store memory_;
    GuardedBook book_;
    RetentionMode mode_;
    std::array<char,word_limit> watched_{};
    std::size_t watched_len_{};
    RetentionResult last_retention_{};
    RetentionDecision last_decision_{};

public:
    using StepResult=ContinuousStepResult;
    explicit SelectiveActor(OwnerId owner,RetentionMode mode=RetentionMode::concept_delta) noexcept
        : memory_(owner),book_(owner),mode_(mode) {}

    const Store& memory() const noexcept { return memory_; }
    const GuardedBook& book() const noexcept { return book_; }
    const RetentionResult& last_retention() const noexcept { return last_retention_; }
    const RetentionDecision& last_decision() const noexcept { return last_decision_; }

    bool watch(std::string_view word) noexcept {
        if (memory_.closed() || !memory_.owner() || !concept_detail::valid_token(word)) return false;
        const auto* entry=book_.find(word);
        if (!entry) return false;
        const auto token=entry->token();
        watched_={};
        watched_len_=token.size();
        for (std::size_t i=0;i<watched_len_;++i) watched_[i]=token[i];
        return true;
    }

    std::optional<std::uint32_t> teach(std::string_view word,Tick tick,bool label) noexcept {
        return book_.teach(memory_,word,tick,label);
    }
    bool correct(std::uint32_t id,bool label) noexcept { return book_.correct(memory_,id,label); }

    StepResult next(OwnerId owner,const OwnEvent& event) noexcept {
        StepResult result{};
        result.source_tick=event.source_tick;
        // Snapshot genuine contradiction state before any possible loss.
        // If arrival is refused, no persistent actor fields are changed.
        const auto before=book_.contradictions(memory_);
        RetentionDecision decision{};
        RetentionResult retention{};
        if constexpr (std::is_same_v<Store,SelectiveMemory>) {
            retention=memory_.append(owner,event,[&](const RetentionPool& pool) noexcept {
                decision=choose_retention(book_,pool,mode_);
                return decision.drop;
            });
        } else {
            retention=memory_.append(owner,event); // raw FIFO comparator, no selector
        }
        if (!retention.accepted) return result;
        if (retention.dropped_tick) book_.note_loss(before,memory_);
        last_retention_=retention;
        last_decision_=decision;
        result.accepted=true;
        // All retention/loss accounting occurs before this copied
        // classification result and before any new teacher label.
        if (!watched_len_) return result;
        result.watched=true;
        const std::string_view word(watched_.data(),watched_len_);
        const auto current=book_.view(memory_,word);
        result.candidate_count=current.count;
        result.status=book_.ask(memory_,word,event.source_tick);
        return result;
    }
};

} // namespace genesis_nc
