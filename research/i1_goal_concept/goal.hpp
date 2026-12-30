#pragma once
#include "../i1_native_concept/concept.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

namespace genesis_nc {

enum class GoalStatus : std::uint8_t { found,partial,no_match,unknown,contradiction };
constexpr std::size_t goal_limit=16;

// The caller owns this fixed captured scope. Source ticks are local
// handles only, not learning/predicate features or proof of a world fact.
struct GoalScope {
    OwnerId owner{};
    std::array<Tick,goal_limit> tasks{},teaching{};
    std::size_t task_count{},teaching_count{};
    Tick horizon{};
    std::array<char,word_limit> word{};
    std::size_t word_size{};
    std::string_view token() const noexcept { return {word.data(),word_size}; }
};

struct GoalResult {
    GoalStatus status{GoalStatus::unknown};
    std::optional<Tick> selected{};
    std::size_t support{},deny{},unknown{},candidate_count{};
    bool scope_complete{},valid{};
};

namespace goal_detail {
inline bool contains(const std::array<Tick,goal_limit>& a,std::size_t n,Tick tick) noexcept {
    if (n>goal_limit) return false;
    for (std::size_t i=0;i<n;++i) if (a[i]==tick) return true;
    return false;
}
template<class Book>
inline bool marked(const Book& book,std::string_view word,Tick tick) noexcept {
    const auto* entry=book.find(word);
    if (!entry) return false;
    for (std::size_t i=0;i<entry->mark_count;++i)
        if (entry->marks[i].source_tick==tick) return true;
    return false;
}
inline bool ordered(const std::array<Tick,goal_limit>& a,std::size_t n,Tick horizon) noexcept {
    if (n>goal_limit) return false;
    for (std::size_t i=0;i<n;++i)
        if (a[i]>horizon || (i && a[i-1]>=a[i])) return false;
    return true;
}
inline bool well_formed(const GoalScope& s) noexcept {
    if (!s.owner || !s.word_size || s.word_size>word_limit ||
        !concept_detail::valid_token(s.token()) ||
        !ordered(s.tasks,s.task_count,s.horizon) ||
        !ordered(s.teaching,s.teaching_count,s.horizon)) return false;
    for (std::size_t i=0;i<s.task_count;++i)
        if (contains(s.teaching,s.teaching_count,s.tasks[i])) return false;
    return true;
}
} // namespace goal_detail

// A goal can start only on a currently arrived live bounded own view.
// The external caller supplies only the arrived intersection of its
// allowed teaching pool; unarrived/missing/duplicate handles fail closed.
// Already marked teacher handles may be listed but never become tasks.
template<class Book,class M>
inline std::optional<GoalScope> make_scope(const Book& book,const M& memory,
                                            std::string_view word,
                                            const std::array<Tick,goal_limit>& allowed_teach,
                                            std::size_t n) noexcept {
    if (!book.owner() || book.owner()!=memory.owner() || memory.closed() ||
        !memory.size() || memory.size()>goal_limit || n>goal_limit ||
        !concept_detail::valid_token(word)) return std::nullopt;
    GoalScope scope{};
    scope.owner=memory.owner();
    scope.horizon=memory.at(memory.size()-1).source_tick;
    scope.word_size=word.size();
    for (std::size_t i=0;i<word.size();++i) scope.word[i]=word[i];
    for (std::size_t i=0;i<n;++i) {
        const auto tick=allowed_teach[i];
        if (!concept_detail::retained(memory,tick) ||
            goal_detail::contains(scope.teaching,scope.teaching_count,tick)) return std::nullopt;
        scope.teaching[scope.teaching_count++]=tick;
    }
    std::sort(scope.teaching.begin(),scope.teaching.begin()+scope.teaching_count);
    for (std::size_t i=0;i<memory.size();++i) {
        const auto tick=memory.at(i).source_tick;
        if (i && memory.at(i-1).source_tick>=tick) return std::nullopt;
        if (!goal_detail::contains(scope.teaching,scope.teaching_count,tick) &&
            !goal_detail::marked(book,word,tick))
            scope.tasks[scope.task_count++]=tick;
    }
    if (!goal_detail::well_formed(scope)) return std::nullopt;
    return scope;
}

// Pure local task query; no task event is itself a teacher query. The
// fixed scope never grows, shrinks, recovers a discarded event or admits
// a newly marked answer. Missing future/captured facts remain unknown.
template<class Book,class M>
inline GoalResult goal_latest(const Book& book,const M& memory,
                              std::string_view word,const GoalScope& scope) noexcept {
    GoalResult result{};
    // Keep the declared task denominator on invalidation, never re-score
    // fewer tasks as an apparent gain. A malformed oversize count is not
    // a lawful scope and cannot be used as an array index or denominator.
    if (scope.task_count<=goal_limit) result.unknown=scope.task_count;
    if (!goal_detail::well_formed(scope) || book.owner()!=scope.owner ||
        memory.owner()!=scope.owner || word!=scope.token() ||
        !memory.size() || memory.at(memory.size()-1).source_tick<scope.horizon)
        return result;
    for (std::size_t i=0;i<scope.task_count;++i)
        if (goal_detail::marked(book,word,scope.tasks[i]))
            return result; // direct task teaching invalidates the frozen goal

    result.valid=true;
    result.scope_complete=scope.task_count!=0;
    const auto concepts=book.view(memory,word);
    result.candidate_count=concepts.count;
    for (std::size_t i=0;i<scope.task_count;++i)
        if (!concept_detail::retained(memory,scope.tasks[i])) result.scope_complete=false;
    if (concepts.status==ConceptStatus::contradiction) {
        result.status=GoalStatus::contradiction;
        return result;
    }

    result.unknown=0;
    std::optional<Tick> newest_unknown;
    for (std::size_t i=0;i<scope.task_count;++i) {
        const auto tick=scope.tasks[i];
        const auto classification=concept_detail::retained(memory,tick)
            ? book.ask(memory,word,tick):ConceptStatus::unknown;
        switch(classification) {
        case ConceptStatus::supported: ++result.support; result.selected=tick; break;
        case ConceptStatus::denied: ++result.deny; break;
        case ConceptStatus::unknown: ++result.unknown; newest_unknown=tick; break;
        case ConceptStatus::contradiction:
            result.status=GoalStatus::contradiction;
            result.selected.reset();
            result.support=result.deny=0;
            result.unknown=scope.task_count;
            return result;
        }
    }
    if (result.selected)
        result.status=newest_unknown && *newest_unknown>*result.selected
            ? GoalStatus::partial:GoalStatus::found;
    else if (result.scope_complete && result.deny==scope.task_count)
        result.status=GoalStatus::no_match;
    // No support with any ambiguity, or empty scope, remains UNKNOWN.
    // Completeness is only task-handle coverage within this local captured
    // scope; missing older tasks are counted unknown even when the newest
    // supported eligible task is independently determinate.
    return result;
}
} // namespace genesis_nc
