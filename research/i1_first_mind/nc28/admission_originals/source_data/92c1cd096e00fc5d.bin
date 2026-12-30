#pragma once
#include <stdexcept>

namespace sandbox {
// Constant vertical acceleration, no drag or contact. Absolute segment time
// keeps playback independent of display sampling and request batching.
struct GravitySample {
    int tick=0;
    double z=2,v=0,g=-9.81;
    GravitySample at(int next) const {
        if(next<tick || next>10000000)throw std::runtime_error("tick outside segment budget");
        const double dt=(next-tick)/60.;
        return {next,z+dt*(v+.5*g*dt),v+g*dt,g};
    }
};
}
