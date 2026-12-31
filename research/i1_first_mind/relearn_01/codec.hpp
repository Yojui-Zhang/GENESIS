#pragma once
#include "experience.hpp"
#include <filesystem>
#include <string>
namespace relearn_01 {
inline constexpr std::size_t CHECKPOINT_LIMIT=256u*1024u;
struct Restored {
    nc32::Owner owner;
    compose_01::Learner learner;
    Ledger ledger;
    unsigned generation=0;
};
// Exactly one paused owner; native snapshot wrapped without changing its codec.
void save(const std::filesystem::path&,const nc32::Owner&,const compose_01::Learner&,const Ledger&,unsigned generation,bool fail_after_partial=false);
Restored load(const std::filesystem::path&,const std::string& expected_owner);
}
