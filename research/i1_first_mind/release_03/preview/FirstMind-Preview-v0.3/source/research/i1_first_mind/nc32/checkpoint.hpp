#pragma once
#include "controller.hpp"
#include <filesystem>
#include <vector>
namespace nc32 {
inline constexpr std::size_t CANDIDATE_CHECKPOINT_LIMIT=256u*1024u;
struct CandidateSnapshot {std::vector<OwnerSnapshot> owners;std::size_t selected=0;};
void save_candidate(const std::filesystem::path&,const CandidateSnapshot&,bool fail_after_partial=false);
CandidateSnapshot load_candidate(const std::filesystem::path&);
}
