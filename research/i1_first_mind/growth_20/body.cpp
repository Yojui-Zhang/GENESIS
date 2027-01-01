#include "body.hpp"
#include <algorithm>
#include <stdexcept>
namespace gnle18 {
namespace {
void need(bool b,const char*m){if(!b)throw std::invalid_argument(m);}
constexpr std::uint32_t Magic=0x384f4247; // "GBO8", format 1, GNLE18 research only
bool valid_action(int i){return i>=0&&i<=int(Draw);}
}
static_assert(int(Draw)==6,"new distinct native action, never an old receipt");
bool Body::at_source()const{const auto p=scene().body;return p.x==0&&p.y==0;}
bool Body::positive_draw_available()const{
    // The source marker is the individual's own observed birth floor. An
    // off-source reader receives no current stock, tariff or remote hint.
    if(!at_source()||done()||view().remaining<=0||view().holding||barred_)return false;
    const auto local=carry_.ledger18(); // local contact observation, own reserve
    return local.r>=1&&std::min(32,std::min(local.s,128-(local.r-1)))>1;
}
std::optional<gnle::Action> Body::scout()const{
    const auto s=scene();if(s.object_seen[0]&&s.object_seen[1])return {};
    return carry_.scout();
}
Body Body::birth(std::uint64_t seed,int ref,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world){
    Body b(gnle11::Carry::birth(seed,ref,swap,law,owner,world));
    const auto a=b.audit();
    need(a.r==128&&a.s==64&&a.d==0&&a.step==0&&a.cost==0&&!a.terminal&&
         b.at_source()&&!b.view().holding,"invalid paid-life birth");return b;
}
std::uint64_t Body::observation()const{
    gnle7::Writer w;w.u32(Magic);w.u64(owner());w.u64(world());w.u64(gnle8::public_hash(view()));
    w.i32(reserve());const bool local=at_source();w.boolean(local);
    if(local)w.i32(carry_.ledger18().s);
    return gnle7::checksum(w.bytes);
}
Commit Body::commit(gnle::Action a)const{return {owner(),world(),step(),observation(),a};}
Result Body::apply(const Commit& c){
    Result out{};
    if(c.owner!=owner()||c.world!=world())return out;
    out.total=cost();out.halted=done();
    if(c.step!=step()||c.observation!=observation())return out;
    if(!valid_action(int(c.action))){out.code=Code::Illegal;return out;}
    if(barred_==1||(barred_==2&&c.action==Draw)){out.code=Code::Blocked;return out;}
    const auto gate=carry_.admission18(c.action);
    if(gate!=gnle3::Admit18::Paid){
        out.code=gate==gnle3::Admit18::Resource?Code::Resource:Code::Illegal;
        if(out.code==Code::Resource){barred_=1;barred_action_=c.action;}
        else if(c.action==Draw&&!done()){barred_=2;barred_action_=Draw;}
        return out;
    }
    const auto before=carry_.ledger18();
    const auto pre=carry_.begin(c.action);
    need(pre.owner==c.owner&&pre.world==c.world&&pre.step==c.step&&pre.action==c.action,
         "admitted public/native identity mismatch");
    const auto e=carry_.finish();
    const auto after=carry_.ledger18();const int q=before.s-after.s;
    need(after.d==e.total&&after.d==before.d+e.cost&&after.r==before.r-e.cost+q&&
         after.r+after.s+after.d==192&&step()==c.step+1&&
         (c.action==Draw?(q>1&&e.cost==1&&after.draws==before.draws+1):
          (q==0&&after.draws==before.draws)),"settled native resource conservation");
    barred_=0;barred_action_=gnle::Action::Stop;
    out.code=Code::Paid;out.accepted=true;out.moved=e.moved;out.picked=e.picked;out.dropped=e.dropped;
    out.picked_id=e.picked_id;out.dropped_id=e.dropped_id;out.halted=e.halted;
    out.cost=e.cost;out.total=e.total;out.q=q;return out;
}
Audit Body::audit()const{
    auto a=carry_.ledger18();auto w=carry_.audit_state();
    return {a.r,a.s,a.d,w.steps,carry_.cost(),w.pos.x,w.pos.y,w.dir,w.holding,a.draws,w.terminal};
}
Bytes Body::physical_bytes_for_recorder()const{
    auto w=carry_.world_bytes(),a=carry_.actor_bytes();gnle7::Writer out;
    out.u32(std::uint32_t(w.size()));out.blob(w);out.u32(std::uint32_t(a.size()));out.blob(a);
    return std::move(out.bytes);
}
Bytes Body::save()const{
    auto w=carry_.world_bytes(),a=carry_.actor_bytes();
    gnle7::Writer out;out.u32(Magic);out.u32(1);out.u64(owner());out.u64(world());
    out.u8(std::uint8_t(barred_));out.u8(std::uint8_t(barred_action_));
    out.u32(std::uint32_t(w.size()));out.blob(w);out.u32(std::uint32_t(a.size()));out.blob(a);
    out.u64(gnle7::checksum(out.bytes));need(out.bytes.size()<=SaveLimit,"bounded body save");return std::move(out.bytes);
}
Body Body::restore(const Bytes& packed,std::uint64_t owner,std::uint64_t world){
    need(owner&&world&&packed.size()<=SaveLimit&&packed.size()>=42,"bad body size/identity");
    gnle7::Reader in(packed);
    need(in.u32()==Magic&&in.u32()==1&&in.u64()==owner&&in.u64()==world,"wrong body domain/identity");
    int barred=in.u8(),act=in.u8();need(barred<=2&&valid_action(act),"invalid guard encoding");
    auto n=in.u32();need(n<=gnle11::Carry::WorldWireLimit,"world budget");auto wb=in.blob(n);
    auto k=in.u32();need(k<=gnle11::Carry::ActorWireLimit,"actor budget");auto ab=in.blob(k);
    const auto checksum=in.u64();in.end();
    need(checksum==gnle7::checksum(Bytes(packed.begin(),packed.end()-8)),"body checksum");
    Body out(gnle11::Carry::restore(wb,ab,owner,world));
    auto op=static_cast<gnle::Action>(act);
    need((barred==0&&op==gnle::Action::Stop)||
         (barred==1&&out.carry_.admission18(op)==gnle3::Admit18::Resource)||
         (barred==2&&op==Draw&&!out.done()&&out.carry_.admission18(op)==gnle3::Admit18::Illegal),
         "denial guard inconsistent with settled native state");
    out.barred_=barred;out.barred_action_=op;
    need(out.save()==packed,"noncanonical accepted checkpoint");return out;
}
} // namespace gnle18
