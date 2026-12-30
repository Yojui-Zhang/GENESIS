#pragma once
#include <array>
#include <cstdint>

namespace fl {
using Byte = std::uint8_t;
using Handle = Byte;
using Values = std::array<std::int16_t,4>;

struct Receipt {
    Values before, after;
    Handle handle;
    Byte serial, cost;
};
struct Prediction { bool known; Values value; };
struct Plan { bool known; Byte length, matches; std::array<Handle,2> handles; };
} // namespace fl
