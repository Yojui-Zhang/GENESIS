#pragma once
#include "../i1_native_recall/memory.hpp"
#include "../i1_native_concept/inquiry.hpp"
#include <array>
#include <cstddef>
#include <string_view>

namespace genesis_nc {

// Caller-owned record of a single admitted arrival, before any new teacher
// label for that arrival. It is not retained as an unbounded local log.
struct ContinuousStepResult {
    bool accepted{}, watched{};
    ConceptStatus status{ConceptStatus::unknown};
    std::size_t candidate_count{};
    Tick source_tick{};
};

// Each owner sees only its own ordered, resolved arrival stream. No world
// execution, provenance fabrication, future observations or source-file access.
template<std::size_t N,class Book=ConceptBook>
class Continuous {
    Memory<N> memory_;
    Book book_;
    std::array<char,word_limit> watched_{};
    std::size_t watched_len_{};

public:
    using StepResult=ContinuousStepResult;
    explicit Continuous(OwnerId owner) noexcept : memory_(owner),book_(owner) {}
    const Memory<N>& memory() const noexcept { return memory_; }
    const Book& book() const noexcept { return book_; }

    // Existing taught word only; retain the watch even when its raw teacher
    // events are subsequently evicted. Historical reads after terminal are
    // allowed, but neither changing the watch nor new teacher actions are.
    bool watch(std::string_view word) noexcept {
        if (memory_.closed() || !memory_.owner() ||
            !concept_detail::valid_token(word)) return false;
        const auto* entry=book_.find(word);
        if (!entry) return false;
        const auto token=entry->token();
        watched_={};
        watched_len_=token.size();
        for (std::size_t i=0;i<watched_len_;++i) watched_[i]=token[i];
        return true;
    }

    std::optional<std::uint32_t> teach(std::string_view word,Tick tick,bool label) noexcept {
        if (memory_.closed()) return std::nullopt;
        return book_.teach(memory_,word,tick,label);
    }
    bool correct(std::uint32_t id,bool label) noexcept {
        if (memory_.closed()) return false;
        return book_.correct(memory_,id,label);
    }

    StepResult next(OwnerId owner,const OwnEvent& event) noexcept {
        StepResult result{};
        result.source_tick=event.source_tick;
        // This is the sole mutating arrival operation. Admission, owner,
        // exact source/receipt chronology, terminal closure and eviction
        // are enforced by the original Memory component.
        if (!memory_.append(owner,event)) return result;
        result.accepted=true;
        if (!watched_len_) return result;
        result.watched=true;
        const std::string_view word(watched_.data(),watched_len_);

        // Ring eviction has already happened. Use only this book's existing
        // teacher constraints, not an external expected label. A future
        // teacher call cannot change the copied result returned here.
        const auto available=book_.view(memory_,word);
        result.candidate_count=available.count;
        result.status=book_.ask(memory_,word,event.source_tick);
        return result;
    }
};

} // namespace genesis_nc
