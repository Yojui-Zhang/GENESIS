#pragma once
#include <array>
#include <cstdint>

namespace fl02 {
using Byte=std::uint8_t;
using Token=Byte;
using TeachVec=std::array<Token,4>;
using Triplet=std::array<Token,3>;
using Menu=std::array<Triplet,2>;
struct TeachingReceipt { TeachVec before,after; Byte cost,serial; };
struct ProbeReceipt { Triplet before,after; Byte selected,cost,serial; };
struct Choice { bool known; Byte action; std::array<int,3> weighted_quarter_values; };
struct Prediction { bool known; Token first; };
} // namespace fl02
