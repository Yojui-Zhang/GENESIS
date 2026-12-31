#ifndef GENESIS_GNLE2_MODEL_HPP
#define GENESIS_GNLE2_MODEL_HPP

#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle2 {

struct Context { int holding, known, wall, object; };
enum class Effect { Acquire=0, Place=1, NoChange=2, Unknown=3 };
struct Prediction { std::array<double,3> p; bool certain; };

// Returns Unknown for abstentions or tied maxima.
Effect predicted_effect(const Prediction&) noexcept;

class Model {
public:
    explicit Model(int arm);
    Prediction predict(Context, int handle) const;
    void update(Context, int handle, Effect);
    int choose(Context, Effect desired, int attempt) const;
    std::size_t private_bytes() const;
    std::uint64_t fingerprint() const;
    int records() const;

private:
    int arm_, records_ = 0, acquire_handle_ = -1;
    std::array<std::array<std::uint32_t,3>,32> counts_{};
    std::array<std::array<double,16>,3> weights_{};
};

static_assert(sizeof(Model) <= 8192, "private model state exceeds 8 KiB");
} // namespace gnle2
#endif
