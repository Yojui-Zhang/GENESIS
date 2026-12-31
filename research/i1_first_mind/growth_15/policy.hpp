#pragma once
#include "activity.hpp"
#include <array>
#include <cstddef>

namespace gnle13 {
struct Decision {
    std::array<bool,5> continue_work{{true,false,false,false,false}};
    const char* status="UNKNOWN";
    int lower_bound=-1,witness_steps=-1,remaining=0;
    bool b4_merged=true;
    std::size_t additional_bytes=1024;
};
// actorpack is the existing settled Carry::actor_bytes() of THIS cut, never a
// joint/world archive. Only its own sight map is read; no owner/seed/oracle.
Decision decide(const Carry&,const gnle12::RecoveryView&,const Option&,const gnle7::Bytes& actorpack);
}
