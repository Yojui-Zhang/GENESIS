#include "observer.hpp"
#include <png.h>
#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <limits>
#include <memory>
#include <stdexcept>
#include <utility>

namespace nc26 {
namespace {
constexpr int side=4;
constexpr unsigned sample_side=16;
// Bound an evaluator-owned decode, independent of the actor's 32 KiB.
// Pinned original Studio images fit; malformed gigantic headers stop.
constexpr std::uint64_t rgb_limit=128ull*1024*1024;
bool inside(Position p) noexcept{return p.x>=0&&p.x<side&&p.y>=0&&p.y<side;}
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}

// Keep the read handles and storage in one heap object established before
// setjmp. libpng errors never longjmp over an automatic C++ owner or
// vector created after the jump point. Destruction closes all resources.
struct Decode {
    std::FILE* file=nullptr;
    png_structp png=nullptr;
    png_infop info=nullptr;
    std::vector<std::uint8_t> pixels;
    std::vector<png_bytep> rows;
    char message[256]{};
    ~Decode() noexcept {
        if(png)png_destroy_read_struct(&png,info?&info:nullptr,nullptr);
        if(file)(void)std::fclose(file);
    }
};
void png_fail(png_structp png,png_const_charp message) {
    auto* d=static_cast<Decode*>(png_get_error_ptr(png));
    if(d)std::snprintf(d->message,sizeof(d->message),"%s",message?message:"libpng error");
    png_longjmp(png,1);
}
}

int manhattan(Position a,Position b) noexcept {
    const auto dx=static_cast<long long>(a.x)-b.x;
    const auto dy=static_cast<long long>(a.y)-b.y;
    const auto n=(dx<0?-dx:dx)+(dy<0?-dy:dy);
    return n>std::numeric_limits<int>::max()?std::numeric_limits<int>::max():static_cast<int>(n);
}
const char* name(Action action) noexcept {
    switch(action){
    case Action::UP:return "UP";
    case Action::DOWN:return "DOWN";
    case Action::LEFT:return "LEFT";
    case Action::RIGHT:return "RIGHT";
    case Action::CONFIRM:return "CONFIRM";
    case Action::STOP:return "STOP";
    }
    return "INVALID";
}
Image::Image(unsigned width,unsigned height,std::vector<std::uint8_t> rgb)
    :width_(width),height_(height),rgb_(std::move(rgb)){}
Image Image::load(const std::string& path) {
    // Driver supplies the explicit pinned local path, never an actor string.
    require(!path.empty()&&path.find('\0')==std::string::npos,"invalid source PNG path");
    auto d=std::make_unique<Decode>();
    d->file=std::fopen(path.c_str(),"rb");
    require(d->file!=nullptr,"cannot open actual source PNG");
    d->png=png_create_read_struct(PNG_LIBPNG_VER_STRING,nullptr,nullptr,nullptr);
    require(d->png!=nullptr,"libpng reader unavailable");
    if(setjmp(png_jmpbuf(d->png)))
        throw std::runtime_error(d->message[0]?d->message:"libpng actual decode failed");
    png_set_error_fn(d->png,d.get(),png_fail,nullptr);
    d->info=png_create_info_struct(d->png);
    require(d->info!=nullptr,"libpng info unavailable");
    png_init_io(d->png,d->file);
    png_set_crc_action(d->png,PNG_CRC_ERROR_QUIT,PNG_CRC_ERROR_QUIT);
    png_read_info(d->png,d->info);
    const auto width=png_get_image_width(d->png,d->info);
    const auto height=png_get_image_height(d->png,d->info);
    const auto type=png_get_color_type(d->png,d->info);
    const auto depth=png_get_bit_depth(d->png,d->info);
    require(width>=static_cast<unsigned>(side)*sample_side&&height>=static_cast<unsigned>(side)*sample_side,
            "PNG too small for 4x4 cells with 16 distinct sample indices");
    require(depth==8&&(type==PNG_COLOR_TYPE_RGB||type==PNG_COLOR_TYPE_RGBA),
            "pinned actual PNG must be RGB8 or RGBA8");
    const auto pixel_count=static_cast<std::uint64_t>(width)*height;
    require(pixel_count<=rgb_limit/3&&pixel_count<=std::numeric_limits<std::size_t>::max()/3,
            "actual PNG decoded RGB storage bound exceeded");
    // Original RGB channels: strip only RGBA alpha, no compositing,
    // background, gamma transfer, channel scaling, interpolation or resize.
    // No transform for original RGB8. Handle PNG interlace if present.
    if(type==PNG_COLOR_TYPE_RGBA)png_set_strip_alpha(d->png);
    (void)png_set_interlace_handling(d->png);
    png_read_update_info(d->png,d->info);
    const auto row_bytes=static_cast<std::size_t>(width)*3;
    require(png_get_bit_depth(d->png,d->info)==8&&png_get_channels(d->png,d->info)==3&&
            png_get_rowbytes(d->png,d->info)==row_bytes,"unexpected native RGB8 row layout");
    d->pixels.resize(static_cast<std::size_t>(pixel_count)*3);
    d->rows.resize(height);
    for(std::size_t y=0;y<height;++y)d->rows[y]=d->pixels.data()+y*row_bytes;
    png_read_image(d->png,d->rows.data());
    png_read_end(d->png,d->info);
    return Image(width,height,std::move(d->pixels));
}
Patch Image::patch(Position pos) const {
    require(inside(pos),"invalid local cell");
    const auto x0=static_cast<std::uint64_t>(pos.x)*width_/side;
    const auto x1=static_cast<std::uint64_t>(pos.x+1)*width_/side;
    const auto y0=static_cast<std::uint64_t>(pos.y)*height_/side;
    const auto y1=static_cast<std::uint64_t>(pos.y+1)*height_/side;
    Patch out{};
    for(unsigned iy=0;iy<sample_side;++iy){
        const auto y=y0+(2*iy+1)*(y1-y0)/(2*sample_side);
        for(unsigned ix=0;ix<sample_side;++ix){
            const auto x=x0+(2*ix+1)*(x1-x0)/(2*sample_side);
            const auto source=static_cast<std::size_t>((y*width_+x)*3);
            const auto dest=static_cast<std::size_t>((iy*sample_side+ix)*3);
            std::copy_n(rgb_.data()+source,3,out.data()+dest);
        }
    }
    return out;
}
Observer::Observer(const Image& image,Position start):image_(image),position_(start) {
    require(inside(start),"invalid observer start");
}
MoveReceipt Observer::move(Action a) {
    Position next=position_;
    switch(a){
    case Action::UP:--next.y;break;
    case Action::DOWN:++next.y;break;
    case Action::LEFT:--next.x;break;
    case Action::RIGHT:++next.x;break;
    default:return {false,position_,position_,moves_,"not a movement action"};
    }
    if(!inside(next))return {false,position_,position_,moves_,"outside 4x4 cell grid"};
    if(moves_==std::numeric_limits<unsigned>::max())return {false,position_,position_,moves_,"move counter exhausted"};
    const auto before=position_;
    position_=next;++moves_;fresh_=false;
    return {true,before,position_,moves_,"legal local four-neighbor movement"};
}
Observation Observer::observe() {
    require(observations_<std::numeric_limits<unsigned>::max(),"observation counter exhausted");
    const auto actual=image_.patch(position_);
    last_=actual;fresh_=true;++observations_;
    return {position_,actual,observations_};
}
ConfirmReceipt Observer::confirm(const Patch& target) {
    if(!fresh_)return {false,position_,"no fresh local observation after latest move or attempt"};
    // Only the already observed current exact bytes, never remote geometry,
    // source name/hash or a new hidden look. One attempt consumes freshness.
    fresh_=false;
    const bool match=last_==target;
    return {match,position_,match?"exact current observed RGB bytes":"current observed RGB bytes differ"};
}
} // namespace nc26
