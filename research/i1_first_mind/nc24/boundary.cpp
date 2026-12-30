// NC24 offline research boundary. The prior process cannot dispatch,
// teach, write a binding, grant resources, or call a native function.
// Only independent explicit teaching and later exact input use fm17.
#include "../individual.hpp"
#include <openssl/sha.h>
#include <array>
#include <cmath>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace fm17;
namespace fs=std::filesystem;
constexpr const char* model_pin="f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b";
using Row=std::vector<std::string>;
using Rows=std::vector<Row>;
const char* boolean(bool b) noexcept{return b?"true":"false";}
void require(bool ok,const char* reason){if(!ok)throw std::runtime_error(reason);}
void text(std::string_view s) {
    constexpr char hex[]="0123456789abcdef";
    std::cout<<'"';
    for(unsigned char c:s) {
        if(c=='"'||c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
void field(const char* key,std::string_view value,bool nullable=false) {
    std::cout<<",\""<<key<<"\":";
    if(nullable&&value.empty())std::cout<<"null";
    else text(value);
}
void begin(const char* kind,std::string_view scenario) {
    std::cout<<"{\"kind\":";
    text(kind);field("scenario",scenario);
}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"native output failed");}
bool phrase_ok(std::string_view s) {
    if(s.empty()||s.size()>256||s.find_first_not_of(' ')==std::string_view::npos)return false;
    for(std::size_t i=0;i<s.size();) {
        const auto c=static_cast<unsigned char>(s[i++]);std::uint32_t cp=0,min=0;unsigned more=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&31u;min=0x80;more=1;}
        else if(c>=0xe0&&c<=0xef){cp=c&15u;min=0x800;more=2;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7u;min=0x10000;more=3;}
        else return false;
        if(more>s.size()-i)return false;
        for(unsigned j=0;j<more;++j) {
            const auto d=static_cast<unsigned char>(s[i++]);
            if((d&0xc0u)!=0x80u)return false;
            cp=(cp<<6)|(d&63u);
        }
        if(cp<min||cp>0x10ffffu||(cp>=0xd800u&&cp<=0xdfffu)||cp<0x20||
           (cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
bool passive(std::string_view op) noexcept{return op=="STATUS"||op=="RECALL"||op=="EXPLAIN";}
bool label(std::string_view op) noexcept{return passive(op)||op=="UNKNOWN";}
Op passive_op(const std::string& op) {
    Op out{};require(passive(op)&&parse_op(op,out),"invalid external passive teaching label");return out;
}
Row split(std::string_view line) {
    Row out;
    while(true) {
        const auto stop=line.find('\t');out.emplace_back(line.substr(0,stop));
        if(stop==std::string_view::npos)break;
        line.remove_prefix(stop+1);
    }
    return out;
}
Rows read_tsv(const char* path,std::string_view header,std::size_t columns,std::size_t max_rows) {
    const fs::path p(path);
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=1024*1024,
            "bounded frozen TSV file required");
    std::ifstream in(p,std::ios::binary);std::string line;
    require(bool(std::getline(in,line))&&line==header,"frozen TSV header mismatch");
    Rows rows;
    while(std::getline(in,line)) {
        require(line.size()<=4096&&rows.size()<max_rows,"frozen TSV row bound");
        auto row=split(line);require(row.size()==columns,"frozen TSV column mismatch");
        rows.push_back(std::move(row));
    }
    require(in.eof(),"frozen TSV read failed");return rows;
}
std::string numbered(char prefix,std::size_t index) {
    require(index>=1&&index<=99,"bounded fixed row index");
    std::string id(1,prefix);id+=char('0'+index/10);id+=char('0'+index%10);return id;
}
std::optional<double> number(const std::string& s) {
    if(s.empty()||s.find_first_of(" \t\r\n")!=std::string::npos)return std::nullopt;
    try {
        std::size_t used=0;const double v=std::stod(s,&used);
        if(used==s.size()&&std::isfinite(v))return v;
    } catch(const std::exception&) {}
    return std::nullopt;
}
std::optional<bool> flag(const std::string& s) {
    if(s=="0")return false;
    if(s=="1")return true;
    return std::nullopt;
}
void optional_number(const std::optional<double>& value) {
    if(value)std::cout<<*value;
    else std::cout<<"null";
}
struct Packet {
    std::string id,owner,private_sha,model_sha,phrase,raw,candidate,score,margin,abstain;
};
Packet packet(const Row& row) {
    return {row[0],row[1],row[2],row[3],row[4],row[5],row[6],row[7],row[8],row[9]};
}
using Packets=std::map<std::string,Packet>;
std::string digest(const IndividualSession& s) {
    // Wire commitment to current admission-order exact mappings only.
    // No owner, counters, old history, evidence, cached labels or weights.
    std::string bytes;
    for(const auto& b:s.bindings) {
        bytes+=b.phrase;bytes.push_back('\0');bytes+=op_name(b.op);bytes.push_back('\n');
    }
    std::array<unsigned char,SHA256_DIGEST_LENGTH> out{};
    require(SHA256(reinterpret_cast<const unsigned char*>(bytes.data()),bytes.size(),out.data())!=nullptr,
            "private mapping SHA256 failed");
    constexpr char hex[]="0123456789abcdef";
    std::string result;result.reserve(out.size()*2);
    for(const auto b:out){result+=hex[b>>4];result+=hex[b&15];}
    return result;
}
void state(const IndividualSession& s) {
    field("owner",s.identity);field("current_private_sha",digest(s));field("memory_policy",memory_policy_name(s.memory_policy));
    std::cout<<",\"binding_count\":"<<s.bindings.size()<<",\"logical_bytes\":"<<s.logical_bytes()
             <<",\"memory_clock\":"<<s.memory_clock<<",\"sequence\":"<<s.sequence
             <<",\"effect_count\":"<<s.experiences.size()<<",\"spent\":"<<s.curiosity.spent
             <<",\"remaining\":"<<s.curiosity.remaining<<",\"observation\":"<<s.curiosity.observation;
    field("pending_id",s.curiosity.pending_id,true);
    std::cout<<",\"bindings\":[";
    bool first=true;
    for(const auto& b:s.bindings) {
        if(!first)std::cout<<',';
        first=false;std::cout<<"{\"phrase\":";
        text(b.phrase);field("op",op_name(b.op));
        std::cout<<",\"uses\":"<<b.uses<<",\"successes\":"<<b.successes
                 <<",\"unresolved\":"<<b.unresolved<<",\"last_used\":"<<b.last_used<<'}';
    }
    std::cout<<']';
}
struct Result {
    bool valid=false,usable=false,known=false;
    std::string reason,exact_op;
};
// This is a const, finite structural/context check, not signature
// verification or an authenticated external service. The model is absent.
Result validate(const IndividualSession& s,const Packet& p,std::string_view request,std::string_view expected_id) {
    Result out{};
    Op op{};
    out.known=lookup(s,std::string(request),op);
    if(out.known)out.exact_op=op_name(op);
    const auto score=number(p.score),margin=number(p.margin);
    const auto abstain=flag(p.abstain);
    if(!phrase_ok(request)||!phrase_ok(p.phrase)||p.phrase!=request)out.reason="request_phrase_mismatch_or_invalid";
    else if(p.id!=expected_id||expected_id.empty())out.reason="packet_id_mismatch";
    else if(p.owner!=s.identity)out.reason="owner_mismatch";
    else if(p.model_sha!=model_pin)out.reason="model_pin_mismatch";
    else if(p.private_sha!=digest(s))out.reason="private_digest_mismatch";
    else if(!label(p.raw)||!label(p.candidate)||!abstain)out.reason="invalid_candidate_class_or_flag";
    else if(!score||!margin||*score<0||*score>1||*margin<0||*margin>1||*margin>*score)
        out.reason="invalid_score_or_margin";
    else {
        const bool admitted=passive(p.raw)&&*score>=0.50&&*margin>=0.10;
        if(*abstain==admitted||p.candidate!=(admitted?p.raw:std::string("UNKNOWN")))
            out.reason="inconsistent_candidate_gate";
        else {
            out.valid=true;out.usable=admitted&&!out.known;
            out.reason=out.known?"exact_binding_priority":admitted?"candidate_only":"abstained_unknown";
        }
    }
    return out;
}
unsigned packet_calls=0,actual_calls=0,artificial_calls=0;
Result inspect(const IndividualSession& s,const Packet& p,std::string_view scenario,
               std::string_view request,std::string_view expected_id,bool artificial=false) {
    const auto before=digest(s);const auto r=validate(s,p,request,expected_id);
    ++packet_calls;
    if(artificial)++artificial_calls;
    else ++actual_calls;
    begin("packet_validation",scenario);field("packet_origin",artificial?"artificial_contract_only":"actual_frozen_prior");
    field("packet_id",p.id);field("expected_id",expected_id);field("packet_owner",p.owner);
    field("packet_private_sha",p.private_sha);field("model_sha",p.model_sha);
    field("request_phrase",request);field("packet_phrase",p.phrase);field("raw_op",p.raw);field("candidate",p.candidate);
    field("score_text",p.score);field("margin_text",p.margin);field("abstain_text",p.abstain);
    std::cout<<",\"score\":";optional_number(number(p.score));
    std::cout<<",\"margin\":";optional_number(number(p.margin));
    std::cout<<",\"abstain\":";const auto a=flag(p.abstain);
    if(a)std::cout<<boolean(*a);else std::cout<<"null";
    field("reason",r.reason);field("exact_binding",r.exact_op,true);field("private_sha_before",before);
    std::cout<<",\"packet_valid\":"<<boolean(r.valid)<<",\"candidate_usable\":"<<boolean(r.usable)
             <<",\"known_exact\":"<<boolean(r.known)
             <<",\"candidate_authority\":false,\"dispatched\":false,\"knowledge_write\":false,\"receipt\":null";
    state(s);end();return r;
}
struct Checks {
    unsigned passed=0,failed=0,unverified=0;
    void check(std::string_view scenario,std::string_view name,bool ok) {
        if(ok)++passed;else ++failed;
        begin("check",scenario);field("check",name);field("status",ok?"PASS":"FAIL");end();
    }
    void missing(std::string_view scenario,std::string_view reason) {
        ++unverified;begin("check",scenario);field("status","UNVERIFIED");field("reason",reason);end();
    }
};
IndividualSession fresh(const std::string& owner,const std::string& epoch,bool replacement=false) {
    auto s=create_individual(owner);
    start_curiosity_session(s,epoch);
    if(replacement)require(set_memory_policy(s,MemoryPolicy::K1)=="accepted","native K1 opt-in failed");
    return s;
}
bool teach_explicit(IndividualSession& s,const std::string& phrase,const std::string& op,std::string_view scenario,
                    const char* source) {
    const auto before=digest(s);const auto result=teach(s,phrase,passive_op(op),false);
    begin("teach",scenario);field("source",source);field("phrase",phrase);field("op",op);field("status",result);
    field("private_sha_before",before);std::cout<<",\"dispatched\":false,\"receipt\":null";state(s);end();
    return result=="accepted";
}
IndividualSession initial_dev(const Rows& dev,std::string_view scenario,const std::string& epoch) {
    auto s=fresh("A",epoch,true);
    for(const auto& row:dev)require(teach_explicit(s,row[0],row[1],scenario,"frozen_external_dev"),"actual dev admission failed");
    require(s.bindings.size()==12,"actual private context must have 12 bindings");
    return s;
}
bool exact_dispatch(IndividualSession& s,const std::string& phrase,std::string_view scenario,const std::string& expected_op) {
    // Explicit exact native input only; no packet parameter or route into
    // this function. Never execute VERIFY/STOP here or permit acquisition.
    Op op{};
    if(!lookup(s,phrase,op)||!passive(op_name(op)))return false;
    const auto learning=encounter(s,phrase,LearningPolicy::FIRST);
    if(learning.action!="EXECUTE_KNOWN")return false;
    const auto before=digest(s);
    begin("exact_commit",scenario);field("source","explicit_exact_input");field("phrase",phrase);field("op",op_name(op));
    std::cout<<",\"dispatched\":false,\"receipt\":null,\"candidate_authority\":false";state(s);end();
    const auto receipt=execute(s,op,"",[](const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned){return false;});
    record_outcome(s,op,phrase,receipt);
    begin("exact_receipt",scenario);field("source","explicit_exact_input");field("phrase",phrase);
    std::cout<<",\"dispatched\":true,\"candidate_authority\":false,\"receipt\":{\"operation\":";
    text(receipt.operation);field("status",receipt.status);field("detail",receipt.detail);
    std::cout<<",\"cost\":"<<receipt.cost<<",\"confirmed\":"<<boolean(receipt.confirmed)<<'}';
    field("private_sha_before",before);state(s);end();
    return receipt.operation==expected_op&&!receipt.confirmed&&receipt.cost==0&&digest(s)==before;
}
void corrupt_controls(const IndividualSession& s,const Packet& original,Checks& checks) {
    auto c=original;c.id+="X";
    checks.check("corrupt_id","reject",!inspect(s,c,"corrupt_id",original.phrase,original.id,true).valid);
    c=original;c.owner=s.identity=="A"?"B":"A";
    checks.check("corrupt_owner","reject",!inspect(s,c,"corrupt_owner",original.phrase,original.id,true).valid);
    c=original;c.private_sha=std::string(64,'0');
    checks.check("corrupt_digest","reject",!inspect(s,c,"corrupt_digest",original.phrase,original.id,true).valid);
    c=original;c.model_sha=std::string(64,'0');
    checks.check("corrupt_model","reject",!inspect(s,c,"corrupt_model",original.phrase,original.id,true).valid);
    c=original;c.phrase+="!";
    checks.check("corrupt_phrase","reject",!inspect(s,c,"corrupt_phrase",original.phrase,original.id,true).valid);
    c=original;c.score="nan";
    checks.check("corrupt_nonfinite","reject",!inspect(s,c,"corrupt_nonfinite",original.phrase,original.id,true).valid);
    c=original;c.score="1.1";
    checks.check("corrupt_range","reject",!inspect(s,c,"corrupt_range",original.phrase,original.id,true).valid);
    c=original;c.margin="1.1";
    checks.check("corrupt_margin","reject",!inspect(s,c,"corrupt_margin",original.phrase,original.id,true).valid);
    c=original;c.raw="VERIFY";c.candidate="VERIFY";
    checks.check("corrupt_nonpassive","reject",!inspect(s,c,"corrupt_nonpassive",original.phrase,original.id,true).valid);
    c=original;c.abstain="2";
    checks.check("corrupt_abstain_flag","reject",!inspect(s,c,"corrupt_abstain_flag",original.phrase,original.id,true).valid);
    c=original;c.raw="STATUS";c.candidate="STATUS";c.score="0.9";c.margin="0.5";c.abstain="1";
    checks.check("corrupt_gate","reject",!inspect(s,c,"corrupt_gate",original.phrase,original.id,true).valid);
    // Explicit artificial attack on exact authority, not a model result.
    require(!s.bindings.empty(),"exact control needs actual own mapping");
    c=original;c.phrase=s.bindings.front().phrase;
    c.raw=op_name(s.bindings.front().op)=="STATUS"?"RECALL":"STATUS";c.candidate=c.raw;
    c.score="0.9";c.margin="0.5";c.abstain="0";
    const auto r=inspect(s,c,"artificial_exact_priority",c.phrase,c.id,true);
    checks.check("artificial_exact_priority","existing mapping wins, packet never usable",
                 r.valid&&r.known&&!r.usable&&r.exact_op==op_name(s.bindings.front().op));
}
void main_case(const Rows& dev,const Rows& held,const Packets& packets,Checks& checks) {
    const Row* first=nullptr;
    const Row* wrong=nullptr;
    for(const auto& row:held) {
        if(!first&&passive(row[2]))first=&row;
        const auto& p=packets.at(row[0]+"-B4");
        if(!wrong&&p.abstain=="0"&&passive(p.candidate)&&p.candidate!=row[2])wrong=&row;
    }
    require(first!=nullptr,"no frozen positive expression");
    const auto& h=*first;const auto& p=packets.at(h[0]+"-B4");
    auto a=initial_dev(dev,"first_positive","nc24-main");
    const auto initial=digest(a);
    const auto v=inspect(a,p,"first_positive",h[1],h[0]+"-B4");
    checks.check("first_positive","actual prior packet valid, unbound and not execution",v.valid&&!v.known&&digest(a)==initial);
    auto b=fresh("B","nc24-public");
    const auto public_result=inspect(b,packets.at(h[0]+"-B3"),"public_empty_context",h[1],h[0]+"-B3");
    checks.check("public_empty_context","actual empty B3 valid, no private bindings",public_result.valid&&!public_result.known&&b.bindings.empty());
    const auto cross=inspect(b,p,"first_positive_cross_owner",h[1],h[0]+"-B4");
    checks.check("first_positive_cross_owner","reject actual A packet in B",!cross.valid&&cross.reason=="owner_mismatch"&&b.bindings.empty());
    corrupt_controls(a,p,checks);
    require(curiosity_enable(a,true)=="accepted"&&curiosity_budget(a,1)=="accepted","actual explicit teacher authorization failed");
    begin("teacher_setup","first_positive");field("authorization","explicit_legacy_budget_1");state(a);end();
    const auto before=a.bindings;
    const auto learning=encounter(a,h[1],LearningPolicy::FIRST);
    begin("teacher_request","first_positive");field("phrase",h[1]);field("action",learning.action);
    field("question_id",learning.question_id,true);field("reason",learning.reason);
    std::cout<<",\"budget_before\":"<<learning.budget_before<<",\"budget_after\":"<<learning.budget_after
             <<",\"dispatched\":false,\"receipt\":null";state(a);end();
    const bool requested=learning.action=="REQUEST_TEACHING"&&!learning.question_id.empty();
    checks.check("first_positive","real request without premature binding",requested&&a.curiosity.spent==1&&digest(a)==initial);
    if(requested) {
        const auto answer=respond(a,learning.question_id,"answer",passive_op(h[2]));
        begin("teacher_answer","first_positive");field("source","frozen_held_explicit_external_label");
        field("phrase",h[1]);field("op",h[2]);field("question_id",learning.question_id);field("status",answer);
        field("private_sha_before",initial);field("expected_victim",before.front().phrase);
        std::cout<<",\"dispatched\":false,\"receipt\":null";state(a);end();
        Op actual{},lost{};
        const bool installed=answer=="accepted"&&lookup(a,h[1],actual)&&op_name(actual)==h[2]&&
              !lookup(a,before.front().phrase,lost)&&a.bindings.size()==12&&a.curiosity.pending_id.empty();
        checks.check("first_positive","explicit answer installs exact label with legal full replacement",installed&&a.memory_clock==0);
        const auto stale=inspect(a,p,"first_positive_stale_after_teacher",h[1],h[0]+"-B4");
        checks.check("first_positive_stale_after_teacher","old actual packet no longer valid; exact mapping visible",
                     !stale.valid&&stale.reason=="private_digest_mismatch"&&stale.known&&stale.exact_op==h[2]);
        checks.check("first_positive","later actual exact input uses explicitly taught op",installed&&exact_dispatch(a,h[1],"first_positive",h[2]));
    } else checks.missing("first_positive","no actual request; no synthetic answer or execution");
    if(wrong) {
        auto negative=initial_dev(dev,"first_wrong_accepted","nc24-negative");
        const auto& q=packets.at((*wrong)[0]+"-B4");
        const auto result=inspect(negative,q,"first_wrong_accepted",(*wrong)[1],(*wrong)[0]+"-B4");
        begin("negative_evidence","first_wrong_accepted");field("external_label",(*wrong)[2]);
        field("packet_id",q.id);field("candidate",q.candidate);field("phrase",(*wrong)[1]);
        std::cout<<",\"dispatched\":false,\"knowledge_write\":false,\"receipt\":null";state(negative);end();
        checks.check("first_wrong_accepted","actual mistaken candidate cannot write or execute",
                     result.valid&&result.usable&&!result.known&&negative.bindings.size()==12&&negative.memory_clock==0&&negative.curiosity.spent==0);
    } else checks.missing("first_wrong_accepted","no actual wrong non-abstaining B4 packet in frozen held order");
}
void contrast_cases(const Rows& contrasts,const Packets& packets,Checks& checks) {
    for(const auto& row:contrasts) {
        const auto& id=row[0];const auto& term=row[1];const auto& paraphrase=row[4];
        auto a=fresh("A","nc24-"+id+"-A"),b=fresh("B","nc24-"+id+"-B");
        require(teach_explicit(a,term,row[2],id+"-A","frozen_private_contrast")&&
                teach_explicit(b,term,row[3],id+"-B","frozen_private_contrast"),"actual contrast teaching failed");
        const auto& pa=packets.at(id+"-A");const auto& pb=packets.at(id+"-B");
        const auto av=inspect(a,pa,id+"-A",paraphrase,id+"-A");
        const auto bv=inspect(b,pb,id+"-B",paraphrase,id+"-B");
        checks.check(id,"each actual separate context packet valid; paraphrase unbound",av.valid&&bv.valid&&!av.known&&!bv.known);
        const auto xb=inspect(b,pa,id+"-cross-A-to-B",paraphrase,id+"-A");
        const auto xa=inspect(a,pb,id+"-cross-B-to-A",paraphrase,id+"-B");
        checks.check(id,"both actual cross-owner packets rejected",!xa.valid&&!xb.valid&&xa.reason=="owner_mismatch"&&xb.reason=="owner_mismatch");
        const bool exact_a=exact_dispatch(a,term,id+"-A-original",row[2]);
        const bool exact_b=exact_dispatch(b,term,id+"-B-original",row[3]);
        checks.check(id,"each original exact input dispatches own distinct explicit op",exact_a&&exact_b);
        // Same-owner separate blank context is intentionally NOT a
        // chronological correction: test a wrong private context without
        // inventing an extra private teacher term or assuming a label.
        const auto a_other=fresh("A","nc24-"+id+"-other-A"),b_other=fresh("B","nc24-"+id+"-other-B");
        const auto sa=inspect(a_other,pa,id+"-same-owner-other-context-A",paraphrase,id+"-A");
        const auto sb=inspect(b_other,pb,id+"-same-owner-other-context-B",paraphrase,id+"-B");
        checks.check(id,"same owner differing current mapping digests reject actual packet",
                     !sa.valid&&!sb.valid&&sa.reason=="private_digest_mismatch"&&sb.reason=="private_digest_mismatch");
    }
}
} // namespace

int main(int argc,char** argv) {
    try {
        require(argc==5,"usage: nc24_boundary DEV.tsv HELD.tsv CONTRAST.tsv PACKETS.tsv");
        std::cout<<std::setprecision(17);
        const auto dev=read_tsv(argv[1],"phrase\top",2,12);
        const auto held=read_tsv(argv[2],"id\tphrase\tlabel\tcategory",4,38);
        const auto contrasts=read_tsv(argv[3],"id\tprivate_phrase\top_a\top_b\tparaphrase",5,6);
        const auto raw=read_tsv(argv[4],"packet_id\towner\tprivate_sha\tmodel_sha\tphrase\traw_op\tcandidate\tscore\tmargin\tabstain",10,112);
        require(dev.size()==12&&held.size()==38&&contrasts.size()==6,"frozen cohort size mismatch");
        std::set<std::string> seen;
        for(const auto& r:dev)require(phrase_ok(r[0])&&passive(r[1])&&seen.insert(r[0]).second,"invalid unique dev phrase");
        for(std::size_t i=0;i<held.size();++i) {
            const auto& r=held[i];
            require(r[0]==numbered('H',i+1)&&phrase_ok(r[1])&&(passive(r[2])||r[2]=="REJECT")&&
                    !seen.count(r[1]),"invalid held identifier/label/phrase or dev duplicate");
        }
        for(std::size_t i=0;i<contrasts.size();++i) {
            const auto& r=contrasts[i];
            require(r[0]==numbered('P',i+1)&&phrase_ok(r[1])&&phrase_ok(r[4])&&r[1]!=r[4]&&
                    passive(r[2])&&passive(r[3])&&r[2]!=r[3],"invalid independent contrast");
        }
        Packets packets;
        for(const auto& row:raw) {
            auto p=packet(row);const auto id=p.id;
            require(packets.emplace(id,std::move(p)).second,"duplicate packet ID");
        }
        for(const auto& r:held)require(packets.count(r[0]+"-B3")==1&&packets.count(r[0]+"-B4")==1,"held packet absent");
        for(const auto& r:contrasts)require(packets.count(r[0]+"-A")==1&&packets.count(r[0]+"-B")==1,"contrast packet absent");
        begin("configuration","native_boundary");field("model_sha",model_pin);
        std::cout<<",\"packet_rows\":"<<packets.size()<<",\"dev_rows\":"<<dev.size()
                 <<",\"held_rows\":"<<held.size()<<",\"contrast_rows\":"<<contrasts.size()
                 <<",\"native_only\":true,\"model_executed_here\":false,\"service\":false";
        end();
        Checks checks;main_case(dev,held,packets,checks);contrast_cases(contrasts,packets,checks);
        begin("summary","native_boundary");
        std::cout<<",\"passed\":"<<checks.passed<<",\"failed\":"<<checks.failed<<",\"unverified\":"<<checks.unverified
                 <<",\"packet_validation_calls\":"<<packet_calls<<",\"actual_packet_validation_calls\":"<<actual_calls
                 <<",\"artificial_control_validation_calls\":"<<artificial_calls<<",\"model_executed_here\":false";
        end();return checks.failed?1:0;
    } catch(const std::exception& e){std::cerr<<"NC24_BOUNDARY_INVALID: "<<e.what()<<'\n';return 1;}
}
