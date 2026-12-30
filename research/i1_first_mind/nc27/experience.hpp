#pragma once
#include "../nc26/observer.hpp"
#include <array>
#include <cstdint>
#include <vector>

namespace nc27 {
using nc26::Position;
using nc26::Patch;
using nc26::Observation;
using nc26::Action;
using Feature=std::array<std::uint8_t,48>;
using FeatureMap=std::array<Feature,16>;
using Experience=std::vector<FeatureMap>;
Feature feature(const Patch&) noexcept;
unsigned distance(const Feature&,const Feature&) noexcept;
int grid_index(Position);
Position grid_pos(int);

// One independently observed training environment, no source/family/target
// field or evaluator pointer. Admission is exactly the fixed actual snake.
class Acquisition {
    FeatureMap map_{};
    unsigned count_=0;
public:
    void acquire(const Observation&);
    bool complete() const noexcept{return count_==16;}
    unsigned count() const noexcept{return count_;}
    FeatureMap finish() const;
};
FeatureMap acquire_training(const std::vector<Observation>&);
} // namespace nc27
