#pragma once
#include "controller.hpp"
#include <filesystem>
#include <vector>
namespace nc32 {
inline constexpr std::size_t CANDIDATE_CHECKPOINT_LIMIT=256u*1024u;
struct CandidateSnapshot {std::vector<OwnerSnapshot> owners;std::size_t selected=0;};
void save_candidate(const std::filesystem::path&,const CandidateSnapshot&,bool fail_after_partial=false);
CandidateSnapshot load_candidate(const std::filesystem::path&);
// Explicit research-only typed profile. Same native FM17CP6 payload, one
// owner and canonical retired/current slices; legacy GMCAND1 stays strict.
inline constexpr std::size_t LIFETIME_METADATA_WIRE_BYTES=53;
void save_lifetime_candidate(const std::filesystem::path&,const CandidateSnapshot&,LifetimeProfile,bool fail_after_partial=false);
CandidateSnapshot load_lifetime_candidate(const std::filesystem::path&,LifetimeProfile expected);
void negative_lifetime_retired_copy(const std::filesystem::path& src,const std::filesystem::path& dst);
}
