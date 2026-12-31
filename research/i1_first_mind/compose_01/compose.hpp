#pragma once
#include "../individual.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>

namespace compose_01 {
struct Pair {std::uint8_t first=0,second=0;};
using OpSeq=std::array<fm17::Op,2>;
enum class Status : std::uint8_t {KNOWN,UNKNOWN,CONTRADICTION,REJECTED};
const char* status_name(Status) noexcept;
struct Prediction {
    Status status=Status::UNKNOWN;
    std::optional<OpSeq> sequence;
    unsigned candidates=0;
};

// Fixed finite hypothesis family. Token spellings identify opaque slots
// only; no actual token→operation map or direction is provided at creation.
// One Learner belongs to one independent research-local native owner; the
// caller/actual adapter must admit only complete same-owner actual receipts.
// The learner neither executes, teaches a native binding, parses a program,
// nor accesses any teacher file, target label, world, or persistent codec.
class Learner {
public:
    static constexpr std::size_t token_limit=32;
    static constexpr unsigned demo_limit=12; // two actual work attempts per demo, owner horizon24
    explicit Learner(const std::array<std::string_view,3>& names);
    std::optional<std::uint8_t> token_id(std::string_view name) const noexcept;
    std::string_view token_name(std::uint8_t id) const noexcept;
    // False (no mutation) for incomplete, invalid token or operation,
    // or exhausted admission. True for a complete negative demonstration
    // too: no surviving hypothesis is a sticky CONTRADICTION, never reset.
    bool add_demo(Pair,const OpSeq& actual,bool complete=true) noexcept;
    Prediction prediction(Pair) const noexcept; // B3, same finite family as independent evaluator B2
    Prediction exact(Pair) const noexcept;      // B0, memorized complete tuple only; never reads hypothesis mask
    unsigned candidate_count() const noexcept;
    std::uint16_t candidate_mask() const noexcept{return mask_;}
    bool contradiction() const noexcept{return mask_==0;}
    unsigned demonstration_count() const noexcept{return demos_;}
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
private:
    struct Token {std::array<char,token_limit> bytes{};std::uint8_t size=0;};
    struct Entry {Status status=Status::UNKNOWN;OpSeq sequence{};};
    std::array<Token,3> names_{};
    std::array<Entry,9> exact_{}; // ordered pairs, including identical-token pairs
    std::uint16_t mask_=0x0fff;
    unsigned demos_=0;
};
static_assert(sizeof(Learner)<=2048,"COMPOSE-01 learner exceeds fixed additional private bound");
}
