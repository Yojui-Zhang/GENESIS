#pragma once
#include "goal.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <string_view>

namespace genesis_nc {

// No selection is represented by useful=false and no source handle.
// Candidate counts and possible-answer counts are intentionally separate.
// scored_candidates counts eligible teacher events evaluated, not predicates.
struct GoalInquiry {
    bool useful{};
    std::optional<Tick> source_tick{};
    std::size_t current_candidates{},yes_candidates{},no_candidates{},worst_candidates{};
    std::size_t current_answers{},yes_answers{},no_answers{},worst_answers{};
    std::size_t scored_candidates{};
    bool unnecessary{}; // simple control queried an already resolved goal
};

namespace goal_inquiry_detail {

// At most 16 fixed task handles plus one no-match outcome. This is an
// ephemeral set of possible answers, never an observation or teacher label.
using Answers=std::uint32_t;
constexpr Answers no_match_bit=Answers{1}<<16;
inline std::size_t cardinality(Answers m) noexcept {
    std::size_t n=0;
    while(m) { m&=m-1; ++n; }
    return n;
}

template<class M>
Answers possible_answers(const M& memory,const GoalScope& scope,Predicate p) noexcept {
    Answers result=0;
    // Sorted fixed scope, newest first. Unknown can be a matching newest
    // answer OR permit an older answer. A definite yes stops the latter
    // path. A missing retained task is unknown, never silently denied.
    for (std::size_t i=scope.task_count;i>0;--i) {
        const auto* event=concept_detail::retained(memory,scope.tasks[i-1]);
        const auto truth=event?evaluate(p,*event):Truth::unknown;
        if (truth!=Truth::no) result|=Answers{1}<<(i-1);
        if (truth==Truth::yes) return result;
    }
    // No definite yes, so all unknowns could be no.
    return result|no_match_bit;
}

struct Branches {
    std::size_t yes_candidates{},no_candidates{};
    Answers yes{},no{};
};
inline std::size_t worst(std::size_t yes,std::size_t no) noexcept { return yes>no?yes:no; }

template<class Book,class M>
bool eligible_teacher(const Book& book,const M& memory,std::string_view word,
                      const GoalScope& scope,Tick tick) noexcept {
    if (tick>scope.horizon || !concept_detail::retained(memory,tick)) return false;
    for (std::size_t i=0;i<scope.task_count;++i)
        if (scope.tasks[i]==tick) return false; // never query a task answer directly
    const auto* entry=book.find(word);
    if (!entry || entry->mark_count>=mark_limit) return false;
    for (std::size_t j=0;j<entry->mark_count;++j)
        if (entry->marks[j].source_tick==tick) return false;
    return true;
}

enum class Rule { earliest,concept_minimax,goal_minimax };

template<class Book,class M>
GoalInquiry choose(const Book& book,const M& memory,std::string_view word,
                   const GoalScope& scope,Rule rule) noexcept {
    GoalInquiry out{};
    if (!book.owner() || memory.owner()!=book.owner() || memory.closed() ||
        !scope.task_count || scope.task_count>16 || scope.teaching_count>16)
        return out;
    const auto goal=goal_latest(book,memory,word,scope);
    if (!goal.valid || !goal.scope_complete || goal.status==GoalStatus::contradiction)
        return out;
    const auto* entry=book.find(word);
    if (!entry || entry->mark_count>=mark_limit) return out;
    const auto candidates=book.view(memory,word);
    if (!candidates.effective_marks || !candidates.count) return out;

    out.current_candidates=candidates.count;
    std::array<Answers,hypothesis_limit> per_predicate{};
    Answers all=0;
    for (std::size_t j=0;j<candidates.count;++j) {
        per_predicate[j]=possible_answers(memory,scope,candidates.candidates[j]);
        all|=per_predicate[j];
    }
    out.current_answers=cardinality(all);
    const bool resolved=goal.status==GoalStatus::found || goal.status==GoalStatus::no_match;
    if (resolved && rule==Rule::goal_minimax) return out;

    const auto original_measure=rule==Rule::concept_minimax?out.current_candidates:out.current_answers;
    std::size_t best_measure=original_measure;
    for (std::size_t i=0;i<scope.teaching_count;++i) {
        const Tick tick=scope.teaching[i];
        if (!eligible_teacher(book,memory,word,scope,tick)) continue;
        const auto* event=concept_detail::retained(memory,tick);
        Branches b{};
        for (std::size_t j=0;j<candidates.count;++j) {
            const auto truth=evaluate(candidates.candidates[j],*event);
            // UNKNOWN is compatible with both hypothetical labels.
            if (truth!=Truth::no) { ++b.yes_candidates; b.yes|=per_predicate[j]; }
            if (truth!=Truth::yes) { ++b.no_candidates; b.no|=per_predicate[j]; }
        }
        ++out.scored_candidates;
        const auto yes=cardinality(b.yes),no=cardinality(b.no);
        const auto wc=worst(b.yes_candidates,b.no_candidates),wa=worst(yes,no);
        const auto measure=rule==Rule::concept_minimax?wc:wa;
        // G1 is an earliest legal control; G2/G3 require strict respective
        // minimax improvement. Ticks are only deterministic routing ties.
        const bool select=rule==Rule::earliest
            ? (!out.useful || tick<*out.source_tick)
            : (measure<best_measure ||
               (out.useful && measure==best_measure && tick<*out.source_tick));
        if (!select) continue;
        out.useful=true;
        out.source_tick=tick;
        out.yes_candidates=b.yes_candidates;out.no_candidates=b.no_candidates;
        out.worst_candidates=wc;
        out.yes_answers=yes;out.no_answers=no;out.worst_answers=wa;
        out.unnecessary=resolved;
        best_measure=measure;
        if (rule==Rule::earliest) break; // scope validated sorted; no extra baseline search
    }
    return out;
}

} // namespace goal_inquiry_detail

template<class Book,class M>
inline GoalInquiry earliest_clarify(const Book& book,const M& memory,std::string_view word,
                                    const GoalScope& scope) noexcept {
    return goal_inquiry_detail::choose(book,memory,word,scope,goal_inquiry_detail::Rule::earliest);
}

template<class Book,class M>
inline GoalInquiry concept_clarify(const Book& book,const M& memory,std::string_view word,
                                   const GoalScope& scope) noexcept {
    return goal_inquiry_detail::choose(book,memory,word,scope,goal_inquiry_detail::Rule::concept_minimax);
}

template<class Book,class M>
inline GoalInquiry goal_clarify(const Book& book,const M& memory,std::string_view word,
                                const GoalScope& scope) noexcept {
    return goal_inquiry_detail::choose(book,memory,word,scope,goal_inquiry_detail::Rule::goal_minimax);
}

} // namespace genesis_nc
