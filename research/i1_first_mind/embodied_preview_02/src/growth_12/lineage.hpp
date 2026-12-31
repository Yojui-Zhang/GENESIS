#pragma once
#include "../growth_09/codec.hpp"
#include "../growth_10/meaning.hpp"
#include <array>
#include <cstdint>
#include <string>
namespace gnle10 {
// Fixed four historical records for a single research owner, not a live-process image.
struct LineRecord {
    std::uint8_t phase=0, word=0, native_owner=0, public_id=0;
    std::uint32_t world=0, native_world=0, map=0;
    gnle8::Symbol symbol=0;
    std::uint32_t cue_line=0,fork_line=0,reply_line=0,commit_line=0,receipt_line=0,teach_line=0;
    std::uint32_t steps=0,expense=0;
    std::uint64_t cue_hash=0,before_hash=0,after_hash=0;
    gnle8::OwnScene scene{};
    std::array<std::uint8_t,5> cue_ob{}; // dir, initial_dir, holding, remaining, reference
    std::array<std::uint8_t,25> cue_local{}; // original occluded own view, packed cells
    std::uint8_t point=0, actual=0, matched=0, confirmed=0, before=63, after=63;
    std::uint8_t action=255,charge=0,front_before=0,hand_before=0,front_after=0,hand_after=0;
    std::uint64_t history_fp=0;
    std::array<std::uint8_t,32> witness_sha{}; // ordered original row IDs and byte-exact content
};
struct Lineage {
    std::uint64_t owner=0; // native 1..4; source owner index is owner-1
    std::array<gnle8::Symbol,2> words{};
    std::array<LineRecord,4> records{};
    std::uint8_t count=0;
    gnle8::Meaning rebuild() const;
};
inline constexpr std::size_t LineageBytesLimit=1024;
static_assert(sizeof(Lineage)<=1024,"bounded historical evidence");
gnle7::Bytes encode_lineage(const Lineage&);
Lineage decode_lineage(const gnle7::Bytes&,std::uint64_t expected_native_owner);
Lineage load_source(const std::string& extracted_dir,std::uint64_t expected_native_owner);
}
