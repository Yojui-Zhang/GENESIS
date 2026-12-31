#include "lineage.hpp"
#include "../growth_10/adapter.hpp"
#include <algorithm>
#include <fstream>
#include <stdexcept>
#include <utility>
namespace gnle10 {
namespace {
using U=std::uint64_t; using W=gnle7::Writer; using R=gnle7::Reader; using Bytes=gnle7::Bytes;
constexpr std::array<unsigned char,8> magic={'G','N','L','N','1','0',1,10};
constexpr std::array<unsigned char,32> rawsha={
  0xa1,0x89,0xa9,0x10,0x77,0x79,0x94,0xde,0x58,0xc5,0x8f,0xfc,0x80,0x16,0xe1,0x51,
  0x3d,0xa7,0x41,0xf6,0x45,0x84,0xf2,0xba,0x94,0xce,0x92,0xe8,0x52,0xb1,0x0c,0x14};
// Immutable GNLE09 B3 withdrawal fingerprints (not truth, scores, masks or inputs to teach).
constexpr std::array<U,4> historical={9238966548985802261ULL,14688799393736171147ULL,
                                     17292120562703984107ULL,1731964848779236952ULL};
constexpr std::array<std::array<std::uint32_t,4>,4> record_lines={{{709,711,3041,3089},{719,727,3170,3230},
                                                                   {735,746,3317,3356},{763,786,3398,3476}}};
void ck(bool ok,const char* m){if(!ok)throw std::runtime_error(m);}
void wp(W& w,gnle8::Point p){w.i32(p.x);w.i32(p.y);}
gnle8::Point rp(R& r){return {r.i32(),r.i32()};}
bool legal(gnle8::Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
void record_write(W& w,const LineRecord& x){
    w.u8(x.phase);w.u8(x.word);w.u8(x.native_owner);w.u8(x.public_id);
    w.u32(x.world);w.u32(x.native_world);w.u32(x.map);w.u64(x.symbol);
    for(auto v:{x.cue_line,x.fork_line,x.reply_line,x.commit_line,x.receipt_line,x.teach_line,x.steps,x.expense})w.u32(v);
    w.u64(x.cue_hash);w.u64(x.before_hash);w.u64(x.after_hash);
    for(auto p:x.scene.object)wp(w,p);
    wp(w,x.scene.station);wp(w,x.scene.body);
    w.u8(static_cast<std::uint8_t>(x.scene.heading));w.boolean(x.scene.object_seen[0]);w.boolean(x.scene.object_seen[1]);
    w.boolean(x.scene.station_seen);w.u8(static_cast<std::uint8_t>(x.scene.reference_station));
    for(auto b:x.cue_ob)w.u8(b);
    for(auto b:x.cue_local)w.u8(b);
    for(auto b:{x.point,x.actual,x.matched,x.confirmed,x.before,x.after,x.action,x.charge,
                x.front_before,x.hand_before,x.front_after,x.hand_after})w.u8(b);
    w.u64(x.history_fp);for(auto b:x.witness_sha)w.u8(b);
}
LineRecord record_read(R& r){
    LineRecord x;x.phase=r.u8();x.word=r.u8();x.native_owner=r.u8();x.public_id=r.u8();
    x.world=r.u32();x.native_world=r.u32();x.map=r.u32();x.symbol=r.u64();
    for(auto p:{&x.cue_line,&x.fork_line,&x.reply_line,&x.commit_line,&x.receipt_line,&x.teach_line,&x.steps,&x.expense})*p=r.u32();
    x.cue_hash=r.u64();x.before_hash=r.u64();x.after_hash=r.u64();
    for(auto& p:x.scene.object)p=rp(r);
    x.scene.station=rp(r);x.scene.body=rp(r);x.scene.heading=r.u8();
    x.scene.object_seen={r.boolean(),r.boolean()};x.scene.station_seen=r.boolean();x.scene.reference_station=r.u8();
    for(auto& b:x.cue_ob)b=r.u8();
    for(auto& b:x.cue_local)b=r.u8();
    for(auto p:{&x.point,&x.actual,&x.matched,&x.confirmed,&x.before,&x.after,&x.action,&x.charge,
                &x.front_before,&x.hand_before,&x.front_after,&x.hand_after})*p=r.u8();
    x.history_fp=r.u64();for(auto& b:x.witness_sha)b=r.u8();return x;
}
}
gnle8::Meaning Lineage::rebuild() const{
    ck(owner>=1&&owner<=4&&count==4&&words[0]&&words[1]&&words[0]!=words[1],"historical owner or lexicon");
    gnle8::Meaning m;
    for(unsigned j=0;j<count;j++){
        const auto& x=records[j];auto& s=x.scene;
        ck(x.phase==1+j/2&&x.word==j%2&&x.native_owner==owner&&x.symbol==words[x.word],
           "historical phase/word/owner mismatch");
        ck(x.cue_line>0&&x.reply_line>x.cue_line&&x.teach_line>x.reply_line&&
           (!j||x.teach_line>records[j-1].teach_line)&&x.teach_line==record_lines[owner-1][j]&&x.teach_line<3522&&
           x.steps>0&&x.steps<=128&&x.expense>=x.steps&&x.expense<=6*x.steps&&x.cue_hash,
           "historical order or cost");
        if(x.phase==1)ck(!x.fork_line&&x.world==x.native_world&&x.map==1+(owner-1)*2+x.word&&x.world==x.map,
                       "shared initial history mismatch");
        else ck(x.fork_line>x.cue_line&&x.reply_line>x.fork_line&&x.world>x.native_world&&x.native_world&&
                x.map>=9+(owner-1)*12+x.word*6&&x.map<15+(owner-1)*12+x.word*6,
                "not the requesting owner's selected branch");
        ck(gnle8::complete(s)&&legal(s.object[0])&&legal(s.object[1])&&legal(s.station)&&legal(s.body)&&
           std::any_of(x.witness_sha.begin(),x.witness_sha.end(),[](auto v){return v!=0;}),"invalid historical scene");
        gnle8::PublicObs obs{};
        obs.dir=x.cue_ob[0];obs.initial_dir=x.cue_ob[1];obs.holding=x.cue_ob[2];obs.remaining=x.cue_ob[3];obs.reference=x.cue_ob[4];
        ck(obs.dir==s.heading&&obs.initial_dir<4&&!obs.holding&&obs.remaining>0&&obs.remaining<=128&&obs.reference==s.reference_station,
           "unsettled historical observation");
        for(unsigned i=0;i<25;++i){auto b=x.cue_local[i];auto& c=obs.cells[i];
            c.wall=(b&3)-1;c.station=(b>>2)&3;c.object=(b>>4)&3;obs.surface[i]=int((b>>6)&3)-1;
            ck(c.wall<=1&&c.station<=2&&c.object<=2&&!(c.station&&c.object)&&
               (c.wall==0?obs.surface[i]>=0:(!c.station&&!c.object&&obs.surface[i]==-1)),
               "invalid occluded historical cell");}
        ck(gnle8::public_hash(obs)==x.cue_hash,"historical view not bound to cue");
        bool censored=x.phase==1&&owner==1&&x.word==1;
        if(censored)ck(gnle8::distance_tie(s)&&!x.point&&!x.actual&&!x.matched&&!x.confirmed&&!x.public_id&&
                       !x.commit_line&&!x.receipt_line&&x.action==255&&!x.charge&&!x.before_hash&&!x.after_hash&&
                       !x.front_before&&!x.hand_before&&!x.front_after&&!x.hand_after,"natural censor not preserved");
        else ck(!gnle8::distance_tie(s)&&x.public_id>0&&x.public_id<=25&&x.point>=1&&x.point<=2&&
                x.actual==x.point&&x.matched==1&&x.confirmed==1&&x.action==3&&x.charge==1&&
                x.front_before==x.actual&&x.hand_before==0&&x.front_after==0&&x.hand_after==x.actual&&
                x.before_hash&&x.after_hash&&x.reply_line<x.commit_line&&
                x.commit_line+2==x.receipt_line&&x.receipt_line<x.teach_line,"own first transfer not attested");
        ck(m.mask(x.symbol)==x.before,"before mask not derived from evidence");
        bool confirmed=m.teach(x.symbol,s,x.point,x.actual,x.matched!=0);
        ck(confirmed==bool(x.confirmed)&&m.mask(x.symbol)==x.after&&m.fingerprint()==x.history_fp,
           "historical evidence disagreement (mask/fingerprint)");
    }
    ck(m.fingerprint()==historical[owner-1],"not the archived source owner's cognition");
    return m;
}
gnle7::Bytes encode_lineage(const Lineage& l){
    (void)l.rebuild();W w;w.bytes.reserve(LineageBytesLimit);
    for(auto c:magic)w.u8(c);
    w.u8(static_cast<std::uint8_t>(l.owner));
    for(auto t:l.words)w.u64(t);
    for(auto c:rawsha)w.u8(c);
    w.u8(l.count);
    for(unsigned i=0;i<l.count;i++)record_write(w,l.records[i]);
    ck(w.bytes.size()<=LineageBytesLimit,"lineage size");return std::move(w.bytes);
}
Lineage decode_lineage(const gnle7::Bytes& b,U expected){
    ck(b.size()<=LineageBytesLimit,"oversize lineage");R r(b);for(auto c:magic)ck(r.u8()==c,"lineage header");
    Lineage l;l.owner=r.u8();ck(expected==l.owner&&expected>=1&&expected<=4,"unexpected historical owner");
    for(auto& t:l.words)t=r.u64();
    for(auto c:rawsha)ck(r.u8()==c,"wrong historical source");
    l.count=r.u8();ck(l.count==4,"missing or surplus historical evidence");
    for(auto& x:l.records)x=record_read(r);
    r.end();(void)l.rebuild();return l;
}
Lineage load_source(const std::string& dir,U owner){
    ck(owner>=1&&owner<=4,"unsupported historical owner");
    std::ifstream f(dir+"/owner"+std::to_string(owner)+".lin",std::ios::binary|std::ios::ate);
    ck(bool(f),"missing historical input");auto n=f.tellg();
    ck(n>0 && n<=static_cast<std::streamoff>(LineageBytesLimit),"historical input size");
    f.seekg(0);Bytes b(static_cast<std::size_t>(n));
    f.read(reinterpret_cast<char*>(b.data()),static_cast<std::streamsize>(b.size()));ck(bool(f),"truncated lineage");
    return decode_lineage(b,owner);
}
}
