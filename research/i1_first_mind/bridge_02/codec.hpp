#pragma once
#include "experience.hpp"
#include <filesystem>
#include <string>
namespace bridge_02 {
inline constexpr std::size_t CHECKPOINT_LIMIT=256u*1024u;
struct Restored {
    nc32::Owner owner;
    compose_01::Learner learner;
    Ledger ledger;
    unsigned generation=0;
};
// Exactly one paused owner; native snapshot wrapped without changing its codec.
void save(const std::filesystem::path&,const nc32::Owner&,const compose_01::Learner&,const Ledger&,unsigned generation,bool fail_after_partial=false);
// Decode/validate the saved paused state, then rotate the actual native
// owner and ledger once to a genuinely new epoch; no work or paid replay.
Restored load(const std::filesystem::path&,const std::string& expected_owner,const std::string& fresh_epoch,nc32::LifetimeProfile expected_profile=nc32::LifetimeProfile::Legacy24);
// Isolated control only: preserve nested actual native bytes and all source
// evidence except a first demo work-ID reassigned to a prior unknown hole.
void negative_copy(const std::filesystem::path& src,const std::filesystem::path& dst);
// Lifetime-only semantic negative: nested native payload and both mask slices
// unchanged; change actual retired spend statistic and rehash both envelopes.
void negative_retired_copy(const std::filesystem::path& src,const std::filesystem::path& dst);
}
