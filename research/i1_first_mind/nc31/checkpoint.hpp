#pragma once
#include "controller.hpp"
#include <filesystem>
#include <string>

namespace nc31 {
inline constexpr std::size_t PAIR_CHECKPOINT_LIMIT=256u*1024u;
struct PairSnapshot {
    ActorSnapshot a,b;
    PoolState pool;
    bool reserved=false;
    int tie_priority=0;
};
void save_pair(const std::filesystem::path&,const PairSnapshot&,bool fail_after_partial=false);
PairSnapshot load_pair(const std::filesystem::path&);
void negative_copy(const std::filesystem::path& source,const std::filesystem::path& destination,const std::string& case_id);
}
