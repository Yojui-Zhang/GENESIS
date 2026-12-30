#pragma once
#include "../individual.hpp"
#include <array>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>
namespace nc25 {
constexpr std::size_t DIM=1024;
constexpr const char* MODEL_SHA="f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b";
using Vector=std::array<float,DIM>;
enum class View { Z0,Z1 };
struct Representation {
    std::string id,phrase,input_sha,model_sha,z0_sha,z1_sha;
    std::vector<std::uint32_t> tokens;
    std::size_t token_count{},dim{},z0_offset{},z1_offset{};
    Vector z0{},z1{};
    const Vector& vector(View v) const noexcept {return v==View::Z0?z0:z1;}
};
bool valid_vector(const Vector&) noexcept;
std::string text_sha(std::string_view);
std::string vector_sha(const Vector&);
bool validate_representation(const Representation&,std::string_view expected_id,std::string_view expected_phrase,std::size_t ordinal) noexcept;
class RepresentationStore {
    std::vector<Representation> records_;
public:
    static RepresentationStore load(const std::string& directory,const std::string& phrases_tsv);
    std::size_t size() const noexcept{return records_.size();}
    const Representation& at(std::size_t i) const{return records_.at(i);}
    const Representation* find_id(std::string_view) const noexcept;
    const Representation* find_phrase(std::string_view) const noexcept;
};
struct Prediction {
    std::string raw_op="UNKNOWN",candidate="UNKNOWN";
    std::array<double,3> scores{};
    double margin{};
    bool abstain=true;
};
class NativePrototype {
    std::array<Vector,3> sums_{};
    std::array<unsigned,3> counts_{};
public:
    void clear() noexcept;
    bool add(const Vector&,fm17::Op) noexcept;
    // Transactional reconstruction from ONLY retained current passive mappings.
    // An invalid/missing required vector or bound violation leaves prior state.
    bool rebuild(const fm17::IndividualSession&,const RepresentationStore&,View) noexcept;
    Prediction classify(const Vector&) const;
    const std::array<unsigned,3>& counts() const noexcept{return counts_;}
    std::string fingerprint() const;
    static constexpr std::size_t bytes() noexcept{return 3*DIM*sizeof(float)+3*sizeof(unsigned);}
};
static_assert(sizeof(float)==4&&sizeof(unsigned)==4&&sizeof(NativePrototype)==12300,"bounded FP32 sums and counts");
}
