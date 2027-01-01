#include "control_authority.hpp"
#include <sstream>
#include <stdexcept>
namespace gnle18 {
namespace {
using A=gnle::Action;
void need(bool b,const char*m){if(!b)throw std::logic_error(m);}
bool same(const Audit&x,const Audit&y){
    return x.r==y.r&&x.s==y.s&&x.d==y.d&&x.step==y.step&&x.cost==y.cost&&x.x==y.x&&x.y==y.y&&
      x.dir==y.dir&&x.holding==y.holding&&x.draws==y.draws&&x.terminal==y.terminal;
}
unsigned u32(const Bytes&b,size_t at){need(at+4<=b.size(),"u32 read");unsigned x=0;
    for(unsigned j=0;j<4;++j)x|=unsigned(b[at+j])<<(8*j);
    return x;
}
void word(Bytes&b,size_t at,unsigned x){need(at+4<=b.size(),"u32 write");
    for(unsigned j=0;j<4;++j)b[at+j]=std::uint8_t(x>>(8*j));}
void reseal(Bytes&b){auto v=gnle7::checksum(Bytes(b.begin(),b.end()-8));
    for(unsigned j=0;j<8;++j)b[b.size()-8+j]=std::uint8_t(v>>(j*8));}
std::uint64_t fingerprint(const Bytes&b){return gnle7::checksum(b);}
std::string summary(const Audit&a){
    std::ostringstream s;s<<"["<<a.r<<","<<a.s<<","<<a.d<<","<<a.step<<","<<a.cost<<","<<a.x<<","<<a.y
      <<","<<a.dir<<","<<a.holding<<","<<a.draws<<","<<a.terminal<<"]";return s.str();
}
}
struct AuthorityControls18 {
    // Explicit 7x7 ordinary birth. Center and its northern neighbor are both
    // traversable surface 2 (real unheld fee 6 in law(0)); no PRNG, no seeds,
    // hand/cost setters, synthetic bank balance, clock write, or fake receipts.
    static Body fixture(int i){
        gnle3::TerrainLayout t;auto& g=t.base;g.n=7;g.start={3,3};g.dir=0;
        g.task=gnle::Task::Carry;g.target_object=g.target_station=1;
        g.cells.resize(49);t.surface.resize(49);
        for(int y=0;y<7;++y)for(int x=0;x<7;++x){int z=y*7+x;
            const bool wall=!x||!y||x==6||y==6;g.cells[z].wall=wall?1:0;t.surface[z]=wall?-1:2;}
        g.cells[8].object=1;g.cells[12].object=2;g.cells[36].station=1;g.cells[40].station=2;
        // Non-cohort namespace, identity bound once in native constructor.
        return Body(gnle11::Carry::fixture_birth18(std::move(t),gnle3::law(0),
            910000U+unsigned(i),920000U+unsigned(i)));
    }
    static std::uint64_t physical(const Body&b){
        return fingerprint(b.physical_bytes_for_recorder());
    }
    static Result execute(Body&b,ControlRow&row,const Commit& c){
        const auto before=b.audit();const auto p0=physical(b),b0=fingerprint(b.save());
        const auto reply=b.apply(c);const auto after=b.audit();
        row.trace.push_back({before,after,c,reply,p0,physical(b),b0,fingerprint(b.save())});
        if(reply.accepted){++row.paid;row.charge+=reply.cost;}
        return reply;
    }
    static Result go(Body&b,ControlRow&row,A a){return execute(b,row,b.commit(a));}
    static void paid(Body&b,ControlRow&row,A a){
        const auto out=go(b,row,a);need(out.accepted&&out.code==Code::Paid,"fixture lawful paid move failed");
    }
    static void roundtrip(Body&b,ControlRow&row){
        int spent=b.cost(),step=b.step();
        for(auto a:{A::Forward,A::Right,A::Right,A::Forward,A::Right,A::Right})paid(b,row,a);
        need(b.at_source()&&b.view().dir==0&&b.cost()-spent==16&&b.step()-step==6,"fixture roundtrip law changed");
    }
    static bool unchanged(const ControlRow&row){
        const auto& z=row.trace.back();return !z.result.accepted&&z.result.cost==0&&z.result.q==0&&
          z.physical_before==z.physical_after&&same(z.before,z.after);
    }
    static bool rejects(const Bytes&bad,const Body& good){
        try{(void)Body::restore(bad,good.owner(),good.world());}
        catch(const std::invalid_argument&){return true;}
        return false;
    }
    static ControlRow run(int i){
        static constexpr const char* names[]={"FULL_NO_NET","AWAY_SOURCE","DEPLETED_SOURCE","NO_DRAW_FEE",
          "UNAFFORDABLE_ORDINARY","STALE_REPEAT","FORGED_CONSERVATION","INERT_READS","REOPEN_NO_GAIN"};
        Body b=fixture(i);ControlRow row;row.name=names[i];row.detail="ENGINEERING_NATIVE_7X7";
        const auto first=b.save();std::ostringstream fields;
        if(i==0){
            auto r=go(b,row,Draw);
            row.pass=b.reserve()==128&&r.code==Code::Illegal&&unchanged(row);
        }else if(i==1){
            paid(b,row,A::Forward);auto r=go(b,row,Draw);
            row.pass=!b.at_source()&&!b.positive_draw_available()&&r.code==Code::Illegal&&unchanged(row);
        }else if(i==2){
            for(int k=0;k<2;++k)roundtrip(b,row);
            auto r1=go(b,row,Draw);
            for(int k=0;k<2;++k)roundtrip(b,row);
            auto r2=go(b,row,Draw);auto deny=go(b,row,Draw);
            row.pass=r1.accepted&&r1.q==32&&r2.accepted&&r2.q==32&&b.audit().s==0&&
                b.reserve()<128&&deny.code==Code::Illegal&&unchanged(row);
        }else if(i==3){
            for(int k=0;k<8;++k)roundtrip(b,row);
            const auto a=b.audit();auto r=go(b,row,Draw);
            row.pass=a.r==0&&a.s==64&&a.step==48&&b.at_source()&&!b.done()&&
                r.code==Code::Resource&&unchanged(row);
        }else if(i==4){
            for(int k=0;k<7;++k)roundtrip(b,row);
            for(int k=0;k<12;++k)paid(b,row,A::Right);
            const auto a=b.audit();auto deny=go(b,row,A::Forward);
            bool first_unchanged=unchanged(row);const auto guarded=b.save();
            Body resumed=Body::restore(guarded,b.owner(),b.world());
            row.artifacts.emplace_back("guarded",guarded);
            auto retry=go(resumed,row,A::Left);
            row.artifacts.emplace_back("guarded-reopened-after-block",resumed.save());
            row.pass=a.r==4&&a.s==64&&a.dir==0&&deny.code==Code::Resource&&first_unchanged&&
                retry.code==Code::Blocked&&unchanged(row)&&resumed.save()==guarded;
            fields<<",\"denied_pin\":"<<fingerprint(guarded)<<",\"reopened_guard\":"<<(resumed.save()==guarded);
        }else if(i==5){
            roundtrip(b,row);auto old=b.commit(Draw);auto pay=execute(b,row,old);
            const auto after=b.save();auto repeat=execute(b,row,old);
            row.pass=pay.accepted&&pay.q==17&&pay.cost==1&&b.audit().draws==1&&
                 repeat.code==Code::Stale&&unchanged(row)&&after==b.save();
        }else if(i==6){
            // Each forgery has the correct fresh outer checksum. One violates
            // aggregate conservation, one preserves sum but invents withdrawal
            // without a native DRAW, and one disagrees with the original spent counter.
            roundtrip(b,row);
            const auto genuine=b.save(); Bytes one=genuine,two=genuine,three=genuine;
            const auto n=u32(genuine,26);const size_t end=30+size_t(n);
            need(n>=16&&end+4<genuine.size(),"native section bounds");
            need(u32(genuine,end-16)==112&&u32(genuine,end-12)==64&&u32(genuine,end-8)==16&&u32(genuine,end-4)==0,
                 "resource tail not canonical");
            word(one,end-16,111);reseal(one);
            word(two,end-16,113);word(two,end-12,63);reseal(two);
            word(three,end-16,111);word(three,end-8,17);reseal(three);
            row.artifacts={{"genuine",genuine},{"forged-sum",one},{"forged-phantom",two},{"forged-spent",three}};
            bool a=rejects(one,b),c=rejects(two,b),d=rejects(three,b);
            row.pass=a&&c&&d&&b.save()==genuine;
            fields<<",\"forgery_world_end\":"<<end<<",\"mutation1\":[111,64,16,0],\"mutation2\":[113,63,16,0],"
                  "\"mutation3\":[111,64,17,0],\"forged_pins\":["<<fingerprint(one)<<","<<fingerprint(two)<<","
                  <<fingerprint(three)<<"],\"rehashed_rejected\":["<<a<<","<<c<<","<<d<<"]";
        }else if(i==7){
            std::uint64_t seen=0;bool known=true;
            for(int k=0;k<8;++k){const auto v=b.view();const auto s=b.scene();known=known&&b.at_source()&&
                 !b.positive_draw_available()&&b.reserve()==128;seen+=std::uint64_t(v.remaining+s.body.x+s.body.y);}
            row.pass=known&&seen==8*128&&b.save()==first&&b.step()==0&&b.cost()==0;
            fields<<",\"reads\":8,\"same_bytes\":"<<(b.save()==first);
        }else{
            roundtrip(b,row);const auto r=go(b,row,Draw);
            const auto snap=b.save();auto a=b.audit();auto resumed=Body::restore(snap,b.owner(),b.world());
            bool same_state=same(a,resumed.audit()),same_bytes=snap==resumed.save();
            row.artifacts={{"paid-draw",snap},{"paid-draw-reopened",resumed.save()}};
            auto bad=go(resumed,row,Draw);
            row.pass=r.accepted&&a.draws==1&&a.s==47&&same_state&&same_bytes&&
                bad.code==Code::Illegal&&unchanged(row);
            fields<<",\"paid_saved_pin\":"<<fingerprint(snap)<<",\"restored_same_bytes\":"<<same_bytes
                  <<",\"restored_state\":"<<summary(resumed.audit());
        }
        auto last=b.save();
        std::ostringstream detail;detail<<"{\"engineering_noncohort\":1,\"owner\":"<<b.owner()
            <<",\"world\":"<<b.world()<<",\"initial_pin\":"<<fingerprint(first)
            <<",\"final_pin\":"<<fingerprint(last)<<",\"final_state\":"<<summary(b.audit())
            <<fields.str()<<"}";row.detail_raw=detail.str();
        return row;
    }
};
ControlRow authority_control_row(int i){
    if(i<0||i>=9)throw std::out_of_range("control slot");
    return AuthorityControls18::run(i);
}
std::vector<ControlRow> authority_control_rows(){
    std::vector<ControlRow> v;for(int i=0;i<9;++i)v.push_back(authority_control_row(i));return v;
}
std::vector<std::pair<std::string,bool>> authority_controls(){
    std::vector<std::pair<std::string,bool>> v;
    for(const auto&r:authority_control_rows())v.emplace_back(r.name,r.pass);
    return v;
}
} // namespace gnle18
