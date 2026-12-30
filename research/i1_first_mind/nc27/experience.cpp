#include "experience.hpp"
#include <cstddef>
#include <stdexcept>

namespace nc27 {
Feature feature(const Patch& p) noexcept {
    // Actual 16x16 RGB patch; disjoint 4x4 pixel blocks, row-major
    // block order then RGB channel. Integer floor mean of 16 bytes.
    Feature result{};
    for(unsigned by=0;by<4;++by)for(unsigned bx=0;bx<4;++bx){
        for(unsigned c=0;c<3;++c){
            unsigned sum=0;
            for(unsigned iy=0;iy<4;++iy)for(unsigned ix=0;ix<4;++ix){
                const auto at=((by*4+iy)*16+bx*4+ix)*3+c;
                sum+=p[at];
            }
            result[(by*4+bx)*3+c]=static_cast<std::uint8_t>(sum/16);
        }
    }
    return result;
}
unsigned distance(const Feature& a,const Feature& b) noexcept {
    unsigned result=0;
    for(std::size_t i=0;i<a.size();++i){
        const unsigned x=a[i],y=b[i];result+=x>y?x-y:y-x;
    }
    return result;
}
int grid_index(Position p) {
    if(p.x<0||p.x>=4||p.y<0||p.y>=4)throw std::invalid_argument("NC27 invalid local grid position");
    return p.y*4+p.x;
}
Position grid_pos(int i) {
    if(i<0||i>=16)throw std::invalid_argument("NC27 invalid local grid index");
    return {i%4,i/4};
}
void Acquisition::acquire(const Observation& obs) {
    if(count_>=16||obs.serial!=count_+1)throw std::invalid_argument("NC27 training observation count/order mismatch");
    const int y=static_cast<int>(count_/4),offset=static_cast<int>(count_%4);
    const Position expected{y%2?3-offset:offset,y};
    if(obs.pos!=expected)throw std::invalid_argument("NC27 training observation not fixed common local snake");
    // Only the actual received Observation bytes, never evaluator data.
    map_[static_cast<std::size_t>(grid_index(obs.pos))]=feature(obs.pixels);
    ++count_;
}
FeatureMap Acquisition::finish() const {
    if(!complete())throw std::runtime_error("NC27 incomplete training environment observation");
    return map_;
}
FeatureMap acquire_training(const std::vector<Observation>& observations) {
    if(observations.size()!=16)throw std::invalid_argument("NC27 exactly sixteen training observations required");
    Acquisition acquisition;
    for(const auto& obs:observations)acquisition.acquire(obs);
    return acquisition.finish();
}
} // namespace nc27
