#include "places.hpp"
#include <stdexcept>

namespace gnle17 {
namespace {
constexpr std::uint32_t Magic=0x37314c50u; // PL17, little endian
constexpr std::uint8_t Version=1;
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool inside(Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
bool before(Point a,Point b){return a.y<b.y||(a.y==b.y&&a.x<b.x);}
void need(bool b,const char* s){if(!b)throw std::invalid_argument(s);}
}
std::optional<Candidates> select_places(const std::vector<Point>& lawful,U draw0,U draw1,U owner,U world){
    need(owner&&world&&lawful.size()<=625,"invalid observed-pool source/size");
    // Frozen GNLE16 prepare(kind=1) returns a canonical y-major distinct
    // own-observed pool including known empty nonwall/nonstation and a known
    // approach. This function does not inspect world authority or plan a path.
    for(std::size_t k=0;k<lawful.size();++k)
        need(inside(lawful[k])&&(!k||before(lawful[k-1],lawful[k])),"noncanonical observed place pool");
    const std::size_t n=lawful.size();if(n<2)return {};
    const auto i=static_cast<std::size_t>(draw0%n);
    auto j=static_cast<std::size_t>(draw1%(n-1));if(j>=i)++j;
    return Candidates{{lawful[i],lawful[j]},owner,world};
}
Places::Places(U owner,U world):owner_(owner),world_(world){
    need(owner&&world,"place bindings require owner and world");
}
PlaceStatus Places::teach(U owner,U world,Symbol name,int candidate,const Candidates& pair,unsigned receipt){
    if(owner!=owner_||world!=world_||pair.owner!=owner_||pair.world!=world_)return PlaceStatus::Foreign;
    if(!name||candidate<0||candidate>1||!inside(pair.at[0])||!inside(pair.at[1])||
       same(pair.at[0],pair.at[1]))return PlaceStatus::Invalid;
    const auto pick=static_cast<unsigned>(candidate);const Point p=pair.at[pick];
    for(unsigned k=0;k<used_;++k){
        const auto& e=records_[k];
        if(e.name==name)
            return e.candidate==pick&&same(e.point,p)?PlaceStatus::Duplicate:PlaceStatus::Conflict;
        // Different names require distinct referents in the SAME displayed pair.
        if(e.candidate==pick||same(e.point,p)||!same(e.point,pair.at[e.candidate]))return PlaceStatus::Conflict;
    }
    if(used_>=Limit)return PlaceStatus::Full;
    if(receipt!=unsigned(used_)+1)return PlaceStatus::Invalid;
    records_[used_]={name,p,static_cast<std::uint8_t>(pick),static_cast<std::uint8_t>(receipt),true};
    ++used_;return PlaceStatus::Added;
}
int Places::find(U owner,U world,SymbolWork work) const {
    if(owner!=owner_||world!=world_||!work.authorized||(work.object!=1&&work.object!=2)||!work.name)return -1;
    for(unsigned i=0;i<used_;++i)if(records_[i].valid&&records_[i].name==work.name)return static_cast<int>(i);
    return -1;
}
std::optional<gnle16::FinalGoal> Places::resolve(U owner,U world,SymbolWork work) const {
    const int i=find(owner,world,work);if(i<0)return {};
    return gnle16::FinalGoal{work.object,records_[static_cast<unsigned>(i)].point};
}
std::optional<gnle16::FinalGoal> Places::latest(U owner,U world,SymbolWork work) const {
    if(find(owner,world,work)<0||!used_)return {};
    return gnle16::FinalGoal{work.object,records_[used_-1].point};
}
gnle7::Bytes Places::save() const {
    gnle7::Writer w;w.u32(Magic);w.u8(Version);w.u64(owner_);w.u64(world_);w.u8(used_);
    for(unsigned i=0;i<used_;++i){
        const auto& e=records_[i];w.u32(e.name);
        w.u8(static_cast<std::uint8_t>(e.point.x+12));w.u8(static_cast<std::uint8_t>(e.point.y+12));
        w.u8(e.candidate);w.u8(e.receipt);w.boolean(e.valid);
    }
    w.u64(gnle7::checksum(w.bytes));
    need(w.bytes.size()==30u+9u*used_&&w.bytes.size()<=WireCap,"invalid place record wire length");
    return w.bytes;
}
Places Places::restore(const gnle7::Bytes& b,U owner,U world){
    need(b.size()>=30&&b.size()<=WireCap,"invalid PL17 envelope size");
    gnle7::Reader r(b);
    need(r.u32()==Magic&&r.u8()==Version,"invalid PL17 wire kind/version");
    const U from_owner=r.u64();const U from_world=r.u64();
    need(from_owner==owner&&from_world==world,"foreign PL17 owner/world");
    Places out(owner,world);out.used_=r.u8();
    need(out.used_<=Limit&&b.size()==30u+9u*out.used_,"invalid PL17 record count");
    for(unsigned i=0;i<out.used_;++i){
        auto& e=out.records_[i];e.name=r.u32();e.point.x=int(r.u8())-12;e.point.y=int(r.u8())-12;
        e.candidate=r.u8();e.receipt=r.u8();e.valid=r.boolean();
        need(e.name&&inside(e.point)&&e.candidate<2&&e.receipt==i+1&&e.valid,"invalid PL17 record");
        if(i){const auto& first=out.records_[0];
            need(first.name!=e.name&&first.candidate!=e.candidate&&!same(first.point,e.point),
                 "non-bijective PL17 witnessed binding");}
    }
    const U stored=r.u64();r.end();
    need(gnle7::checksum(gnle7::Bytes(b.begin(),b.end()-8))==stored,"PL17 checksum mismatch");
    return out; // Direct read; no teaching, navigation, requests or world actions.
}
} // namespace gnle17
