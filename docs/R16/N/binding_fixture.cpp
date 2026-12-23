// Isolated S2 engineering fixture. This TU is not linked into the world or the S1 CLI.
#include "../../../native/runtime/r16_clearance.hpp"
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace genesis_r16;
namespace {
struct Key {
    std::string object="fixture_a",mesh="m0",axis="line_x0_y0",scale="nm",
        coverage="full_sections_v1",cal="cal_a",reader="authorized_a";
};
struct Source {
    Key key;
    Nm from=10,through=20, radius=900,gap=100,step=100,e=10;
    bool full=true;
    std::vector<Nm> raw{1120,1100,1140};
    Bounds interval=enclose(raw,step,e);
};
struct Request {
    Key key;
    std::string view="front";
    Nm now=15, radius=900, gap=100;
    bool authorized=true;
};
struct Decision {
    std::string mode,why;
    bool seen;
    Verdict verdict;
};
Decision reject(const char* mode,const char* why){ return {mode,why,false,Verdict::unknown}; }
Decision consult(const Source& s,const Request& q){
    // The authenticated reader and calibration are fixtures, *not* authorities in a product.
    if (!q.authorized || q.key.reader!=s.key.reader) return reject("DENY","READER");
    if (q.key.object!=s.key.object) return reject("INVALIDATE","OBJECT");
    if (q.key.mesh!=s.key.mesh) return reject("INVALIDATE","MESH");
    if (q.key.axis!=s.key.axis) return reject("INVALIDATE","AXIS");
    if (q.key.scale!=s.key.scale) return reject("INVALIDATE","SCALE");
    if (!s.full || q.key.coverage!=s.key.coverage) return reject("INVALIDATE","COVERAGE");
    if (q.key.cal!=s.key.cal) return reject("INVALIDATE","CALIBRATION");
    if (q.now<s.from || q.now>s.through) return reject("INVALIDATE","VALIDITY");
    if (q.radius<=0 || q.radius>limit || q.gap<0 || q.gap>limit) return reject("INVALIDATE","GOAL");
    const bool changed=q.radius!=s.radius || q.gap!=s.gap;
    return {changed?"RECOMPUTE":"REUSE",changed?"NEW_TARGET":"MATCH",true,
            classify(s.interval,q.radius,q.gap)};
}
void row(const char* id,const char* expected,const Source& s,const Request& q){
    const auto d=consult(s,q);
    if(d.mode!=expected || (d.seen!=(d.mode=="REUSE" || d.mode=="RECOMPUTE")))
        throw std::runtime_error("unexpected reuse behavior");
    if(d.seen){
        if(d.verdict!=classify(enclose(s.raw,s.step,s.e),q.radius,q.gap))
            throw std::runtime_error("stale or incorrect classification");
        // A changed target in this controlled case must change the result, not just its label.
        if(d.verdict!=(d.mode=="RECOMPUTE"?Verdict::fail:Verdict::pass))
            throw std::runtime_error("target counterfactual did not change the action");
    }
    std::cout<<id<<'\t'<<expected<<'\t'<<d.mode<<'\t'<<int(d.seen)<<'\t'<<d.why<<'\n';
}
}
int main(int argc,char** argv){
    Source s;
    auto q=Request{};
    std::cout<<"case_id\texpected\tactual\treused\treason\n";
    if(argc==2 && std::string(argv[1])=="--extra"){
        q.key.object="fixture_b"; row("object","INVALIDATE",s,q);
        q=Request{}; q.now=9; row("before","INVALIDATE",s,q);
        q=Request{}; q.key.mesh="changed"; q.authorized=false; row("no_grant","DENY",s,q);
        q=Request{}; q.radius=0; row("invalid_target","INVALIDATE",s,q);
        q=Request{}; s.full=false; row("uncertified","INVALIDATE",s,q);
    }else if(argc==1){
        row("same","REUSE",s,q);
        q.view="side"; row("view","REUSE",s,q);
        q=Request{}; q.radius=1000; q.gap=120; row("goal","RECOMPUTE",s,q);
        q=Request{}; q.key.mesh="m1"; row("mesh","INVALIDATE",s,q);
        q=Request{}; q.key.axis="line_x1_y0"; row("axis","INVALIDATE",s,q);
        q=Request{}; q.key.scale="um"; row("scale","INVALIDATE",s,q);
        q=Request{}; q.key.coverage="partial"; row("coverage","INVALIDATE",s,q);
        q=Request{}; q.key.cal="cal_b"; row("calibration","INVALIDATE",s,q);
        q=Request{}; q.now=21; row("expired","INVALIDATE",s,q);
        q=Request{}; q.key.reader="other_reader"; row("reader","DENY",s,q);
    }else return 2;
    return std::cout?0:3;
}
