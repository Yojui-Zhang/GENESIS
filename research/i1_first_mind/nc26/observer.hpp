#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace nc26 {
struct Position {int x=0,y=0;};
constexpr bool operator==(Position a,Position b) noexcept{return a.x==b.x&&a.y==b.y;}
constexpr bool operator!=(Position a,Position b) noexcept{return !(a==b);}
int manhattan(Position a,Position b) noexcept;
using Patch=std::array<std::uint8_t,768>;
struct Observation {Position pos;Patch pixels{};unsigned serial=0;};
enum class Action {UP,DOWN,LEFT,RIGHT,CONFIRM,STOP};
const char* name(Action) noexcept;
struct MoveReceipt {bool accepted=false;Position before,after;unsigned moves=0;std::string reason;};
struct ConfirmReceipt {bool accepted=false;Position at;std::string reason;};

// Evaluator only: owns the entire original decoded image. No policy gets
// an Image, observer reference, filename, source identity or target location.
class Image {
    unsigned width_=0,height_=0;
    std::vector<std::uint8_t> rgb_;
    Image(unsigned width,unsigned height,std::vector<std::uint8_t> rgb);
public:
    static Image load(const std::string& path);
    unsigned width() const noexcept{return width_;}
    unsigned height() const noexcept{return height_;}
    Patch patch(Position pos) const;
};

// Native actor-local transport: only actual fresh observation can confirm.
class Observer {
    const Image& image_;
    Position position_;
    unsigned moves_=0,observations_=0;
    Patch last_{};
    bool fresh_=false;
public:
    explicit Observer(const Image& image,Position start={0,0});
    MoveReceipt move(Action);
    Observation observe();
    ConfirmReceipt confirm(const Patch& target);
    Position position() const noexcept{return position_;}
    unsigned moves() const noexcept{return moves_;}
    unsigned observations() const noexcept{return observations_;}
};
} // namespace nc26
