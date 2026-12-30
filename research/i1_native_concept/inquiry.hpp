#pragma once
#include "concept.hpp"
#include <string_view>

namespace genesis_nc {

// Propose one locally informative question; do not label it or perform
// any action. UNKNOWN remains compatible with both possible answers.
template<class Book,class M>
inline Inquiry clarify(const Book& book,const M& memory,
                       std::string_view word) noexcept {
    if (book.owner()==0 || book.owner()!=memory.owner() || memory.closed()) return {};
    const auto* entry=book.find(word);
    if (!entry || entry->mark_count>=mark_limit) return {};
    const auto current=book.view(memory,word);
    if (current.count<2) return {};

    Inquiry best{};
    std::size_t best_worst=current.count;
    // Oldest-first iteration makes ties deterministic. Source tick is
    // only the local handle returned to the teacher, not a feature.
    for (std::size_t i=0;i<memory.size();++i) {
        const auto& event=memory.at(i);
        bool marked=false;
        for (std::size_t j=0;j<entry->mark_count;++j) {
            if (entry->marks[j].source_tick==event.source_tick) {
                marked=true;
                break;
            }
        }
        if (marked) continue;
        std::size_t yes=0,no=0;
        for (std::size_t j=0;j<current.count;++j) {
            const auto truth=evaluate(current.candidates[j],event);
            if (truth!=Truth::no) ++yes;
            if (truth!=Truth::yes) ++no;
        }
        const auto worst=yes>no?yes:no;
        if (worst<best_worst) {
            best={true,event.source_tick,yes,no,worst};
            best_worst=worst;
        }
    }
    return best;
}

// A teacher explicitly corrects an existing local mark at most once in
// this bounded protocol. No additional mark, evidence or ID is created.
// The original label and source provenance can never be rewritten.
template<class M>
bool ConceptBook::correct(const M& memory,std::uint32_t id,bool new_label) noexcept {
    if (owner_==0 || memory.owner()!=owner_ || memory.closed() || id==0) return false;
    for (std::size_t i=0;i<entry_count_;++i) {
        auto& entry=entries_[i];
        for (std::size_t j=0;j<entry.mark_count;++j) {
            auto& mark=entry.marks[j];
            if (mark.id!=id) continue;
            if (mark.corrected || mark.label==new_label ||
                !concept_detail::retained(memory,mark.source_tick)) return false;
            mark.label=new_label;
            mark.corrected=true;
            return true;
        }
    }
    return false;
}

} // namespace genesis_nc
