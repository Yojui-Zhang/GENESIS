#pragma once
#include "../i1_native_individual/types.hpp"
#include <cstdint>
#include <optional>
namespace genesis_nc {
enum class RecallOutcome : std::uint8_t { unknown,pending,rejected,confirmed };
struct OwnEvent {
    Tick source_tick{},receipt_tick{};
    Action actual{Action::init};
    std::optional<Direction> confirmed_direction{};
    std::optional<Reason> confirmed_reason{};
    Choice intent{};
    RecallOutcome outcome{RecallOutcome::unknown};
    Maintenance maintenance{Maintenance::none};
    Grant grant{Grant::none};
    Continuation continuation{Continuation::none};
    bool alive{};
};
struct CurrentOwn {
    OwnerId owner{};
    Tick tick{};
    bool alive{};
    Action previous{Action::init};
    Maintenance maintenance{Maintenance::none};
    Grant grant{Grant::none};
    Continuation continuation{Continuation::none};
};
enum class RecallQuery : std::uint8_t {
    last_action,last_successful_collection,collection_directions,collection_count,
    last_maintenance,last_consent,query_intent,confirmed_query_success
};
enum class RecallStatus : std::uint8_t { known,partial,unknown };
enum class EvidenceKind : std::uint8_t { none,actual_action,own_receipt,retained_aggregate,intent,current_own };
struct RecallAnswer {
    RecallStatus status{RecallStatus::unknown};
    std::optional<std::uint32_t> value{};
    EvidenceKind evidence_kind{EvidenceKind::none};
    std::uint8_t retained_scope{};
    bool complete{}; // for queried scope, never claim unobserved future history
};
} // namespace genesis_nc
