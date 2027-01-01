#include "life.hpp"
#include <stdexcept>
namespace gnle17 {
namespace {
void need(bool b,const char* reason){if(!b)throw std::runtime_error(reason);}
void check(WorkRecord w){
    need(w.phase>=1&&w.phase<=3,"GMDEV1 stage");
    if(w.phase<3){need(!w.request.authorized&&!w.request.object&&!w.request.name&&!w.resolution,"future work in early cut");}
    else need(w.request.authorized&&w.request.object>=1&&w.request.object<=2&&w.request.name&&w.resolution>=0&&w.resolution<=2,"invalid terminal work");
}
}
std::optional<gnle16::FinalGoal> personal_goal(const Places&p,U owner,U world,SymbolWork w){return p.resolve(owner,world,w);}
Bytes Image::encode()const{
    check(work);need(owner&&world,"GMDEV1 owner");
    gnle7::Writer w;for(char x:std::string("GMDEV1"))w.u8(std::uint8_t(x));
    w.u8(1);w.u64(owner);w.u64(world);w.u8(std::uint8_t(work.phase));
    w.u8(std::uint8_t(work.request.object));w.u32(work.request.name);w.boolean(work.request.authorized);w.u8(std::uint8_t(work.resolution));
    std::size_t n=w.bytes.size()+8;for(auto& b:part){n+=4+b.size();need(!b.empty()&&n<=16384,"GMDEV1 component exceeds joint file budget");w.u32(std::uint32_t(b.size()));w.blob(b);}
    w.u64(gnle7::checksum(w.bytes));return w.bytes;
}
Image Image::decode(const Bytes& raw,U o,U v,unsigned phase){
    need(raw.size()<=16384&&raw.size()>=58,"GMDEV1 length");gnle7::Reader r(raw);
    for(char x:std::string("GMDEV1"))need(r.u8()==std::uint8_t(x),"GMDEV1 type");
    need(r.u8()==1&&r.u64()==o&&r.u64()==v,"GMDEV1 ID/type/version");
    Image im{o,v,{}, {}};im.work.phase=r.u8();im.work.request.object=r.u8();im.work.request.name=r.u32();im.work.request.authorized=r.boolean();im.work.resolution=r.u8();
    need(im.work.phase==phase,"wrong GMDEV1 cut");check(im.work);
    for(auto& b:im.part){auto k=r.u32();need(k>0&&k<=16384,"bad joined component");b=r.blob(k);}
    auto h=r.u64();r.end();need(h==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),"GMDEV1 damaged");
    need(im.encode()==raw,"noncanonical GMDEV1");return im;
}
Image snapshot(const Individual& p,WorkRecord w){
    need(!p.body.pending(),"pending world in GMDEV1");return {p.body.owner(),p.body.world(),w,
        {p.body.world_bytes(),p.body.actor_bytes(),p.hand.save(),p.skill.save(),p.places.save()}};
}
Individual open(const Image& i){
    const auto&o=i.part;Individual p{gnle11::Carry::restore(o[0],o[1],i.owner,i.world),gnle15::Learner::restore(o[2],i.owner,i.world),
        gnle16::Skill::restore(o[3],i.owner,i.world),Places::restore(o[4],i.owner,i.world)};
    need(snapshot(p,i.work).part==o,"restored components differ");return p;
}
std::size_t integration_bytes(){return sizeof(Places)+sizeof(WorkRecord);}
std::size_t reserve_private(const Individual& p){return p.body.own_bytes()+16384+p.hand.private_bytes()+p.skill.private_bytes()+integration_bytes();}
static_assert(sizeof(Places)+sizeof(WorkRecord)<=2048,"added owner-private information exceeds 2KiB");
}
