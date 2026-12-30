#pragma once
#include "../i1_native_recall/recall_types.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
namespace genesis_nc {
enum class Truth : std::uint8_t { no, yes, unknown };
enum class ConceptStatus : std::uint8_t { denied, supported, unknown, contradiction };
enum class Feature : std::uint8_t {
    actual_action, confirmed_direction, outcome, grant, maintenance,
    continuation, intent_action, intent_direction, intent_reason,
    direction_known, reason_known
};
struct Predicate { Feature feature{}; std::uint8_t value{}; bool negate{}; };
constexpr std::size_t concept_limit=8, mark_limit=16, word_limit=64, hypothesis_limit=128;
struct Mark {
    std::uint32_t id{};
    Tick source_tick{}; // local retained event reference only, not concept feature
    bool original_label{}, label{};
    bool corrected{};
};
struct ConceptView {
    std::array<Predicate,hypothesis_limit> candidates{};
    std::size_t count{};
    std::size_t effective_marks{};
    ConceptStatus status{ConceptStatus::unknown};
};
struct Inquiry {
    bool useful{};
    Tick source_tick{};
    std::size_t yes_remaining{}, no_remaining{};
    std::size_t worst_remaining{};
};
} // namespace genesis_nc
