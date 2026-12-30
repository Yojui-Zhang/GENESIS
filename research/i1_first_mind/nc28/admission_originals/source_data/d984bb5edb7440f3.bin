#pragma once
#include "selective_memory.hpp"
#include "../i1_native_concept/inquiry.hpp"
#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

namespace genesis_nc {

enum class RetentionMode : std::uint8_t { fifo6,earliest_marked,latest_marked,concept_delta };

struct RetentionDecision {
    std::optional<Tick> drop{};
    std::size_t loss{},contradictions_lost{},scored_candidates{},concept_views{};
};

template<class Store> class SelectiveActor;

// One sticky bit per bounded concept. Underlying ledger and current raw
// view are unchanged. A contradiction lost by actual eviction must not
// silently become a positive or negative concept judgment.
class GuardedBook {
    ConceptBook base_;
    std::array<bool,concept_limit> unresolved_{};

    template<class> friend class SelectiveActor;

    std::size_t index(std::string_view word) const noexcept {
        for (std::size_t i=0;i<base_.size();++i)
            if (base_.at(i).token()==word) return i;
        return base_.size();
    }

    template<class M>
    std::array<bool,concept_limit> contradictions(const M& memory) const noexcept {
        std::array<bool,concept_limit> result{};
        for (std::size_t i=0;i<base_.size();++i)
            result[i]=base_.view(memory,base_.at(i).token()).status==ConceptStatus::contradiction;
        return result;
    }

    // Invoked only by the actor after an accepted real arrival with an
    // actual discarded event. Compare raw concept constraints, not labels
    // fabricated to force contradiction.
    template<class M>
    void note_loss(const std::array<bool,concept_limit>& before,
                   const M& memory) noexcept {
        for (std::size_t i=0;i<base_.size();++i) {
            if (before[i] && base_.view(memory,base_.at(i).token()).status!=ConceptStatus::contradiction)
                unresolved_[i]=true;
        }
    }

public:
    explicit GuardedBook(OwnerId owner) noexcept : base_(owner) {}
    OwnerId owner() const noexcept { return base_.owner(); }
    std::size_t size() const noexcept { return base_.size(); }
    const ConceptEntry* find(std::string_view word) const noexcept { return base_.find(word); }
    const ConceptEntry& at(std::size_t i) const noexcept { return base_.at(i); }
    const ConceptBook& raw() const noexcept { return base_; }
    bool unresolved(std::string_view word) const noexcept {
        const auto i=index(word);
        return i<size() && unresolved_[i];
    }
    template<class M>
    std::optional<std::uint32_t> teach(const M& memory,std::string_view word,
                                       Tick tick,bool label) noexcept {
        return base_.teach(memory,word,tick,label);
    }
    template<class M>
    bool correct(const M& memory,std::uint32_t id,bool label) noexcept {
        // Retained explicit corrections still use the NC07 ledger. If a
        // contradiction lost evidence irrecoverably, correcting a retained
        // mark alone cannot prove the absent constraint and never clears
        // a sticky flag. Fully retained contradictions need no sticky bit.
        return base_.correct(memory,id,label);
    }
    template<class M>
    ConceptView view(const M& memory,std::string_view word) const noexcept {
        auto current=base_.view(memory,word);
        if (owner() && owner()==memory.owner() && unresolved(word)) {
            ConceptView guarded{};
            guarded.effective_marks=current.effective_marks;
            guarded.status=ConceptStatus::contradiction;
            return guarded;
        }
        return current;
    }
    template<class M>
    ConceptStatus ask(const M& memory,std::string_view word,Tick tick) const noexcept {
        if (!owner() || memory.owner()!=owner() || !concept_detail::retained(memory,tick))
            return ConceptStatus::unknown;
        if (unresolved(word)) return ConceptStatus::contradiction;
        return base_.ask(memory,word,tick);
    }
};

namespace retention_detail {

// Remove exactly one eligible older candidate from the transient <=7
// event view. Do not copy, retain or use any discarded event fields.
class Without {
    const RetentionPool& pool_;
    std::size_t drop_;
public:
    Without(const RetentionPool& pool,std::size_t drop) noexcept : pool_(pool),drop_(drop) {}
    OwnerId owner() const noexcept { return pool_.owner(); }
    std::size_t size() const noexcept { return pool_.size()-1; }
    bool closed() const noexcept { return pool_.closed(); }
    bool evicted() const noexcept { return true; }
    const OwnEvent& at(std::size_t i) const noexcept { return pool_.at(i+(i>=drop_)); }
};

inline bool marked(const GuardedBook& book,Tick tick) noexcept {
    // Caller only passes currently visible source handles, so a mark
    // matching this exact source is effective in that local view.
    for (std::size_t i=0;i<book.size();++i) {
        const auto& e=book.at(i);
        for (std::size_t j=0;j<e.mark_count;++j)
            if (e.marks[j].source_tick==tick) return true;
    }
    return false;
}

} // namespace retention_detail

inline RetentionDecision choose_retention(const GuardedBook& book,
                                           const RetentionPool& pool,
                                           RetentionMode mode) noexcept {
    RetentionDecision out{};
    if (!book.owner() || pool.owner()!=book.owner() || pool.closed() ||
        pool.older_size()<=2) return out;
    const auto n=pool.older_size();
    if (mode==RetentionMode::fifo6) {
        out.drop=pool.older_at(0).source_tick;
        out.scored_candidates=n;
        return out;
    }
    if (mode==RetentionMode::earliest_marked || mode==RetentionMode::latest_marked) {
        // No preference among unmarked events except chronological tie.
        // When all are marked, retain earliest two or latest two exactly.
        std::size_t drop=mode==RetentionMode::earliest_marked?n-1:0;
        for (std::size_t i=0;i<n;++i) {
            if (!retention_detail::marked(book,pool.older_at(i).source_tick)) {
                drop=i;
                break;
            }
        }
        out.drop=pool.older_at(drop).source_tick;
        out.scored_candidates=n;
        return out;
    }
    if (mode!=RetentionMode::concept_delta) return out;

    // Current concept candidates come only from the full transient
    // own view, including the just arrived unlabeled event. No teacher
    // value for that arrival is known. Contradictory concepts are
    // protected first and not rewarded for restoring candidates.
    std::array<std::size_t,concept_limit> base_count{};
    std::array<bool,concept_limit> contradictory{},score{};
    for (std::size_t k=0;k<book.size();++k) {
        const auto word=book.at(k).token();
        const auto current=book.raw().view(pool,word);
        ++out.concept_views;
        base_count[k]=current.count;
        contradictory[k]=current.status==ConceptStatus::contradiction;
        score[k]=!contradictory[k] && !book.unresolved(word);
    }

    // D is the sum of increased candidate counts for noncontradictory
    // concepts after dropping a candidate. Lower D loses less grounded
    // constraint information. Stable oldest tie is only local routing.
    for (std::size_t i=0;i<n;++i) {
        const retention_detail::Without filtered(pool,i);
        std::size_t loss=0,lost_contradictions=0;
        for (std::size_t k=0;k<book.size();++k) {
            if (!contradictory[k] && !score[k]) continue;
            const auto after=book.raw().view(filtered,book.at(k).token());
            ++out.concept_views;
            if (contradictory[k]) {
                if (after.status!=ConceptStatus::contradiction) ++lost_contradictions;
            } else if (after.count>base_count[k]) {
                loss+=after.count-base_count[k];
            }
        }
        ++out.scored_candidates;
        if (!out.drop || lost_contradictions<out.contradictions_lost ||
            (lost_contradictions==out.contradictions_lost && loss<out.loss)) {
            out.drop=pool.older_at(i).source_tick;
            out.loss=loss;
            out.contradictions_lost=lost_contradictions;
        }
    }
    return out;
}

} // namespace genesis_nc
