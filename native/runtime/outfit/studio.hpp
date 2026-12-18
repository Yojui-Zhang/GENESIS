#pragma once
#include "components.hpp"

namespace outfit {
struct Studio {
    int size=768,aa=2;
    double yaw=22,pitch=6,span=2.05,height=.89;
    double lightYaw=-38,lightPitch=53,exposure=1.;
    bool gray=false,dark=false,alpha=false;
};
void renderStudio(const fs::path& asset,const fs::path& target,const Studio& settings);
int renderCommand(int argc,char** argv);
} // namespace outfit
