#pragma once
#include "runtime.hpp"
#include <algorithm>
#include <cmath>
#include <random>
#include <stdexcept>

// Same 16-value MT19937/Box-Muller layout as the float CPU training sampler.
inline Field noise(size_t count,unsigned seed){
    if(count<16)throw std::invalid_argument("latent too small");
    std::mt19937 rng(seed);
    auto uniform=[&](){return (rng()&0xffffff)*0x1p-24f;};
    Field z(count);
    std::generate(z.begin(),z.end(),uniform);
    auto block=[&](size_t offset){
        for(int i=0;i<8;++i){
            float r=std::sqrt(-2.f*std::log(1.f-z[offset+i]));
            float a=6.283185307179586f*z[offset+i+8];
            z[offset+i]=r*std::cos(a);
            z[offset+i+8]=r*std::sin(a);
        }
    };
    for(size_t i=0;i+16<=count;i+=16) block(i);
    if(count%16){std::generate(z.end()-16,z.end(),uniform); block(count-16);}
    return z;
}
