// NC25 isolated native representation boundary. Only this temporary
// research harness owns private prototypes; the existing core is intact.
// Shared vectors are read-only, not a private model, label, or authority.
#include "proto.hpp"
#include <array>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace fm17;
using nc25::Representation;
using nc25::RepresentationStore;
using nc25::NativePrototype;
using nc25::View;
namespace fs=std::filesystem;
using Row=std::vector<std::string>;
using Rows=std::vector<Row>;
constexpr View selected_view=View::Z1;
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
void begin(const char* kind,std::string_view scenario,bool synthetic=false) {
    std::cout<<"{\"kind\":";
    text(kind);field("scenario",scenario);field("origin",synthetic?"CONTRACT_ONLY":"actual_frozen_representation");
}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"native output failed");}
bool passive(std::string_view op) noexcept{return op=="STATUS"||op=="RECALL"||op=="EXPLAIN";}
Op passive_op(const std::string& op) {
    Op out{};require(passive(op)&&parse_op(op,out),"invalid external passive label");return out;
}
std::string next_label(const std::string& op) {
    require(passive(op),"invalid correction source");
    if(op=="STATUS")return "RECALL";
    if(op=="RECALL")return "EXPLAIN";
    return "STATUS";
}
std::size_t class_index(Op op) {
    switch(op){case Op::STATUS:return 0;case Op::RECALL:return 1;case Op::EXPLAIN:return 2;default:break;}
    throw std::runtime_error("nonpassive prototype label");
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
Rows read_tsv(const char* path,std::string_view header,std::size_t columns,std::size_t count) {
    const fs::path p(path);
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=1024*1024,"bounded frozen TSV required");
    std::ifstream in(p,std::ios::binary);std::string line;
    require(bool(std::getline(in,line))&&line==header,"frozen TSV header mismatch");
    Rows rows;
    while(std::getline(in,line)) {
        require(line.size()<=4096&&rows.size()<count,"frozen TSV row bound");
        auto row=split(line);require(row.size()==columns,"frozen TSV column mismatch");
        for(const auto& item:row)require(!item.empty(),"empty frozen TSV field");
        rows.push_back(std::move(row));
    }
    require(in.eof()&&rows.size()==count,"frozen TSV denominator/read mismatch");return rows;
}
std::string numbered(char prefix,std::size_t index) {
    require(index>=1&&index<=99,"bounded fixed row index");
    std::string id(1,prefix);id+=char('0'+index/10);id+=char('0'+index%10);return id;
}
std::string private_digest(const IndividualSession& s) {
    std::string bytes;
    for(const auto& b:s.bindings) {
        bytes+=b.phrase;bytes.push_back('\0');bytes+=op_name(b.op);bytes.push_back('\n');
    }
    return nc25::text_sha(bytes);
}
struct Private {
    std::string owner,binding_sha;
    NativePrototype prototype;
    explicit Private(const IndividualSession& s):owner(s.identity),binding_sha(private_digest(s)){}
    std::size_t metadata_bytes() const {
        return sizeof(owner)+sizeof(binding_sha)+owner.size()+1+binding_sha.size()+1;
    }
    std::size_t total_bytes(const IndividualSession& s) const {
        return s.logical_bytes()+NativePrototype::bytes()+metadata_bytes();
    }
    bool matches(const IndividualSession& s) const {
        // Check owner FIRST. No sum or private vector is accessed for a
        // wrong owner or mismatched current binding digest.
        return owner==s.identity&&binding_sha==private_digest(s)&&total_bytes(s)<=PRIVATE_LIMIT;
    }
    bool incremental(const IndividualSession& s,const Representation& r,Op op) {
        if(owner!=s.identity||total_bytes(s)>PRIVATE_LIMIT)return false;
        Op actual{};
        if(!lookup(s,r.phrase,actual)||actual!=op||!prototype.add(r.vector(selected_view),op))return false;
        binding_sha=private_digest(s);return matches(s);
    }
    bool rebuild(const IndividualSession& s,const RepresentationStore& store) {
        if(owner!=s.identity||total_bytes(s)>PRIVATE_LIMIT)return false;
        if(!prototype.rebuild(s,store,selected_view))return false;
        binding_sha=private_digest(s);return matches(s);
    }
};
void counts_json(const std::array<unsigned,3>& counts) {
    std::cout<<'['<<counts[0]<<','<<counts[1]<<','<<counts[2]<<']';
}
void state(const IndividualSession& s,const Private& p) {
    const bool match=p.matches(s);
    field("owner",s.identity);field("current_private_sha",private_digest(s));
    field("prototype_owner",p.owner);
    field("prototype_private_sha",p.owner==s.identity?p.binding_sha:std::string{},true);
    field("memory_policy",memory_policy_name(s.memory_policy));field("view","Z1");
    std::cout<<",\"binding_count\":"<<s.bindings.size()<<",\"logical_bytes\":"<<s.logical_bytes()
             <<",\"prototype_bytes\":"<<NativePrototype::bytes()
             <<",\"state_plus_prototype_bytes\":"<<s.logical_bytes()+NativePrototype::bytes()
             <<",\"prototype_metadata_bytes\":"<<p.metadata_bytes()<<",\"bound_total_bytes\":"<<p.total_bytes(s)
             <<",\"private_context_valid\":"<<boolean(match)<<",\"persisted_prototype\":false";
    // Do not expose another owner's (or a stale context's) private sums,
    // scores, counts or fingerprint in the rejected request.
    field("prototype_fingerprint",match?p.prototype.fingerprint():std::string{},true);
    std::cout<<",\"prototype_counts\":";
    if(match)counts_json(p.prototype.counts());
    else std::cout<<"null";
    std::cout<<",\"memory_clock\":"<<s.memory_clock<<",\"sequence\":"<<s.sequence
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
                 <<",\"unresolved\":"<<b.unresolved<<",\"last_used\":"<<b.last_used
                 <<",\"protected_binding\":"<<boolean(b.protected_binding)<<'}';
    }
    std::cout<<']';
}
void representation_fields(const Representation& r) {
    field("representation_id",r.id);field("representation_phrase",r.phrase);
    field("input_sha",r.input_sha);field("model_sha",r.model_sha);
    field("z0_sha",r.z0_sha);field("z1_sha",r.z1_sha);
    std::cout<<",\"dim\":"<<r.dim<<",\"token_count\":"<<r.token_count
             <<",\"z0_offset\":"<<r.z0_offset<<",\"z1_offset\":"<<r.z1_offset<<",\"tokens\":[";
    for(std::size_t i=0;i<r.tokens.size();++i) {
        if(i)std::cout<<',';
        std::cout<<r.tokens[i];
    }
    std::cout<<']';
}
struct Check {
    unsigned passed=0,failed=0,unverified=0;
    bool synthetic=false;
    explicit Check(bool contract=false):synthetic(contract){}
    void test(std::string_view scenario,std::string_view name,bool ok) {
        if(ok)++passed;else ++failed;
        begin("check",scenario,synthetic);field("check",name);field("status",ok?"PASS":"FAIL");end();
    }
    void missing(std::string_view scenario,std::string_view reason) {
        ++unverified;begin("check",scenario,synthetic);field("status","UNVERIFIED");field("reason",reason);end();
    }
    int finish() const {
        begin("summary","native_boundary",synthetic);
        std::cout<<",\"passed\":"<<passed<<",\"failed\":"<<failed<<",\"unverified\":"<<unverified
                 <<",\"model_executed_here\":false,\"semantic_credit\":false,\"prototype_persisted\":false";
        end();return failed?1:0;
    }
};
const Representation& actual_view(const RepresentationStore& store,std::size_t ordinal,
                                  std::string_view id,std::string_view phrase) {
    const auto& r=store.at(ordinal);
    require(nc25::validate_representation(r,id,phrase,ordinal),"actual frozen representation invalid");
    return r;
}
struct Diagnosis {
    bool view_valid=false,context_valid=false,known=false;
    std::string reason,exact_op;
    std::optional<nc25::Prediction> candidate;
};
Diagnosis inspect(const IndividualSession& s,const Private& p,const Representation& r,std::size_t ordinal,
                  std::string_view expected_id,std::string_view phrase,std::string_view scenario,bool synthetic=false) {
    Diagnosis d{};
    d.view_valid=nc25::validate_representation(r,expected_id,phrase,ordinal);
    d.context_valid=p.matches(s);
    Op op{};
    d.known=lookup(s,std::string(phrase),op);
    if(d.known)d.exact_op=op_name(op);
    if(!d.view_valid)d.reason="invalid_representation_view";
    else if(!d.context_valid)d.reason=p.owner!=s.identity?"owner_mismatch":"private_digest_or_bound_mismatch";
    else if(d.known)d.reason="exact_binding_priority";
    else {
        // No authority. The sole shared vector is the explicitly requested
        // immutable authorized query. No other actor's prototype is used.
        d.candidate=p.prototype.classify(r.vector(selected_view));
        d.reason=d.candidate->abstain?"abstained_unknown":"candidate_only";
    }
    begin("view_validation",scenario,synthetic);
    field("expected_id",expected_id);field("request_phrase",phrase);representation_fields(r);
    field("reason",d.reason);field("exact_binding",d.exact_op,true);
    std::cout<<",\"view_valid\":"<<boolean(d.view_valid)<<",\"context_valid\":"<<boolean(d.context_valid)
             <<",\"known_exact\":"<<boolean(d.known)
             <<",\"candidate_usable\":"<<boolean(d.candidate&&!d.candidate->abstain)
             <<",\"candidate_authority\":false,\"dispatched\":false,\"knowledge_write\":false,\"receipt\":null"
             <<",\"prediction\":";
    if(!d.candidate)std::cout<<"null";
    else {
        const auto& q=*d.candidate;
        std::cout<<"{\"raw_op\":";
        text(q.raw_op);field("candidate",q.candidate);
        field("score_semantics","uncalibrated_cosine_scores");
        std::cout<<",\"score_order\":[\"STATUS\",\"RECALL\",\"EXPLAIN\"],\"scores\":["
                 <<q.scores[0]<<','<<q.scores[1]<<','<<q.scores[2]<<"],\"margin\":"<<q.margin
                 <<",\"abstain\":"<<boolean(q.abstain)<<'}';
    }
    state(s,p);end();return d;
}
IndividualSession fresh(const std::string& owner,const std::string& epoch,bool replacement=false) {
    auto s=create_individual(owner);
    start_curiosity_session(s,epoch);
    if(replacement)require(set_memory_policy(s,MemoryPolicy::K1)=="accepted","native explicit K1 opt-in failed");
    return s;
}
bool teach_increment(IndividualSession& s,Private& p,const Representation& r,std::size_t ordinal,
                     const std::string& op,std::string_view scenario,const char* source,bool synthetic=false) {
    require(p.matches(s)&&nc25::validate_representation(r,r.id,r.phrase,ordinal),"invalid initial own view or prototype");
    const auto before=p.prototype.fingerprint();const auto prior=private_digest(s);
    const auto counts=p.prototype.counts();
    // Increment only after actual one new explicit teaching; never after
    // replacement/correction (those require current-state rebuild).
    const auto previous=s.bindings.size();
    const auto result=teach(s,r.phrase,passive_op(op),false);
    const bool admitted=result=="accepted"&&s.bindings.size()==previous+1&&p.incremental(s,r,passive_op(op));
    begin("teach_increment",scenario,synthetic);field("source",source);field("op",op);field("status",result);
    field("private_sha_before",prior);field("prototype_fingerprint_before",before);representation_fields(r);
    std::cout<<",\"prototype_counts_before\":";counts_json(counts);
    std::cout<<",\"incremented\":"<<boolean(admitted)<<",\"dispatched\":false,\"receipt\":null";
    state(s,p);end();
    return admitted;
}
bool counts_match(const IndividualSession& s,const Private& p) {
    if(!p.matches(s))return false;
    std::array<unsigned,3> expected{};
    for(const auto& b:s.bindings) {
        if(!passive(op_name(b.op)))return false;
        ++expected[class_index(b.op)];
    }
    return expected==p.prototype.counts();
}
bool log_rebuild(IndividualSession& s,Private& p,const RepresentationStore& store,std::string_view scenario) {
    // Only the bounded current exact binding list is used by rebuild.
    // A stale prototype has no classification authority. Its old digest
    // and fingerprint are retained here only as immediate audit metadata.
    const auto previous=p.binding_sha;const auto before=p.prototype.fingerprint();
    const auto counts=p.prototype.counts();
    const bool ok=p.rebuild(s,store);
    begin("prototype_rebuild",scenario);field("old_private_sha",previous);field("old_prototype_fingerprint",before);
    std::cout<<",\"old_counts\":";counts_json(counts);
    std::cout<<",\"rebuilt\":"<<boolean(ok)<<",\"current_only\":true,\"contributors\":[";
    bool first=true;
    for(const auto& b:s.bindings) {
        const auto* r=store.find_phrase(b.phrase);
        require(r!=nullptr,"actual current binding lacks frozen representation");
        if(!first)std::cout<<',';
        first=false;std::cout<<"{\"phrase\":";
        text(b.phrase);field("op",op_name(b.op));field("representation_id",r->id);field("z1_sha",r->z1_sha);
        std::cout<<'}';
    }
    std::cout<<"],\"dispatched\":false,\"receipt\":null";
    state(s,p);end();return ok&&counts_match(s,p);
}
bool exact_dispatch(IndividualSession& s,const Private& p,const std::string& phrase,
                    std::string_view scenario,const std::string& expected_op) {
    // Explicit exact native input only; no predicted op parameter or
    // route into execute. An external expected op is for checking receipt.
    Op op{};
    if(!lookup(s,phrase,op)||!passive(op_name(op)))return false;
    const auto learning=encounter(s,phrase,LearningPolicy::FIRST);
    if(learning.action!="EXECUTE_KNOWN")return false;
    const auto before=private_digest(s);
    // Prototype validity is diagnostic only; it cannot gate an existing
    // lawful exact mapping. Never inspect stale/other owner's private sums.
    const bool context_before=p.matches(s);
    const auto fingerprint=context_before?p.prototype.fingerprint():std::string{};
    begin("exact_commit",scenario);field("source","explicit_exact_input");field("phrase",phrase);field("op",op_name(op));
    std::cout<<",\"dispatched\":false,\"receipt\":null,\"candidate_authority\":false";state(s,p);end();
    const auto receipt=execute(s,op,"",[](const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned){return false;});
    record_outcome(s,op,phrase,receipt);
    begin("exact_receipt",scenario);field("source","explicit_exact_input");field("phrase",phrase);
    std::cout<<",\"dispatched\":true,\"candidate_authority\":false,\"receipt\":{\"operation\":";
    text(receipt.operation);field("status",receipt.status);field("detail",receipt.detail);
    std::cout<<",\"cost\":"<<receipt.cost<<",\"confirmed\":"<<boolean(receipt.confirmed)<<'}';
    state(s,p);end();
    const bool context_after=p.matches(s);
    return receipt.operation==expected_op&&!receipt.confirmed&&receipt.cost==0&&private_digest(s)==before&&
           context_before==context_after&&(!context_before||p.prototype.fingerprint()==fingerprint);
}
void main_case(const Rows& dev,const Rows& held,const RepresentationStore& store,Check& check) {
    auto a=fresh("A","nc25-main",true);Private p(a);
    for(std::size_t i=0;i<dev.size();++i) {
        const auto& r=actual_view(store,i,numbered('D',i+1),dev[i][0]);
        require(teach_increment(a,p,r,i,dev[i][1],"first_positive","frozen_external_dev"),"explicit dev teaching/prototype add failed");
    }
    check.test("first_positive","12 actual private mappings and incremental Z1 counts",a.bindings.size()==12&&counts_match(a,p));
    std::size_t first=held.size();
    for(std::size_t i=0;i<held.size();++i)if(passive(held[i][2])){first=i;break;}
    require(first<held.size(),"no frozen positive expression");
    const auto& h=held[first];const auto ordinal=12+first;
    const auto& r=actual_view(store,ordinal,h[0],h[1]);
    const auto old_sha=private_digest(a);
    const auto d=inspect(a,p,r,ordinal,h[0],h[1],"first_positive");
    check.test("first_positive","actual unknown representation produces candidate/abstention only",
               d.view_valid&&d.context_valid&&!d.known&&d.candidate.has_value()&&a.curiosity.spent==0&&private_digest(a)==old_sha);
    require(curiosity_enable(a,true)=="accepted"&&curiosity_budget(a,1)=="accepted","explicit actual teacher budget failed");
    begin("teacher_setup","first_positive");field("authorization","explicit_legacy_budget_1");state(a,p);end();
    const auto question=encounter(a,h[1],LearningPolicy::FIRST);
    begin("teacher_request","first_positive");field("phrase",h[1]);field("action",question.action);
    field("question_id",question.question_id,true);
    std::cout<<",\"budget_before\":"<<question.budget_before<<",\"budget_after\":"<<question.budget_after
             <<",\"dispatched\":false,\"receipt\":null";state(a,p);end();
    const bool requested=question.action=="REQUEST_TEACHING"&&!question.question_id.empty();
    check.test("first_positive","real request spends once without new binding",requested&&a.curiosity.spent==1&&private_digest(a)==old_sha);
    if(!requested) {
        check.missing("first_positive","no actual question, no manufactured response or operation");
        return;
    }
    const auto answer=respond(a,question.question_id,"answer",passive_op(h[2]));
    begin("teacher_answer","first_positive");field("source","frozen_held_explicit_external_label");field("phrase",h[1]);field("op",h[2]);
    field("question_id",question.question_id);field("status",answer);field("expected_victim",dev[0][0]);
    std::cout<<",\"dispatched\":false,\"receipt\":null";state(a,p);end();
    Op current{},lost{};
    const bool installed=answer=="accepted"&&lookup(a,h[1],current)&&op_name(current)==h[2]&&
          !lookup(a,dev[0][0],lost)&&a.bindings.size()==12&&a.curiosity.pending_id.empty()&&a.memory_clock==0;
    check.test("first_positive","actual response installs own explicit label, D01 evicted, no execution",installed);
    if(!installed)return;
    const auto stale=inspect(a,p,r,ordinal,h[0],h[1],"stale_prototype_after_teacher");
    check.test("stale_prototype_after_teacher","old prototype rejected; known exact op remains visible",
               stale.view_valid&&!stale.context_valid&&stale.known&&!stale.candidate&&stale.exact_op==h[2]);
    check.test("rebuild_after_eviction","actual rebuild includes exactly current bindings",log_rebuild(a,p,store,"rebuild_after_eviction"));
    const auto known=inspect(a,p,r,ordinal,h[0],h[1],"exact_priority_after_teacher");
    check.test("exact_priority_after_teacher","known binding not classified or executed by view",
               known.view_valid&&known.context_valid&&known.known&&!known.candidate&&known.exact_op==h[2]);
    check.test("first_positive","later exact input uses explicitly taught operation",exact_dispatch(a,p,h[1],"first_positive",h[2]));
    // Fixed D02 explicit engineering correction, not model inference or
    // new semantic evaluation data. Original D01 remains absent.
    const auto& d2=dev[1];const auto redirected=next_label(d2[1]);
    Op old{};
    require(lookup(a,d2[0],old)&&op_name(old)==d2[1],"fixed retained D02 unexpectedly absent");
    const auto correction=teach(a,d2[0],passive_op(redirected),true);
    begin("explicit_correction","correct_D02");field("source","explicit_fixed_engineering_correction");
    field("phrase",d2[0]);field("old_op",d2[1]);field("new_op",redirected);field("status",correction);
    std::cout<<",\"dispatched\":false,\"receipt\":null";state(a,p);end();
    Op updated{};
    check.test("correct_D02","explicit correction changes current label and invalidates previous prototype",
               correction=="accepted"&&lookup(a,d2[0],updated)&&op_name(updated)==redirected&&!p.matches(a));
    check.test("correct_D02","actual rebuild only current vectors and corrected label",
               log_rebuild(a,p,store,"correct_D02")&&!lookup(a,dev[0][0],lost));
}
void contrasts_case(const Rows& contrasts,const RepresentationStore& store,Check& check) {
    for(std::size_t i=0;i<contrasts.size();++i) {
        const auto& h=contrasts[i];const auto& id=h[0];const auto& phrase=h[1];const auto& query=h[4];
        const auto tord=42+2*i;const auto qord=tord+1;
        const auto& term=actual_view(store,tord,id+"-T",phrase);
        const auto& q=actual_view(store,qord,id+"-Q",query);
        auto a=fresh("A","nc25-"+id+"-A"),b=fresh("B","nc25-"+id+"-B");Private pa(a),pb(b);
        const auto ba=inspect(a,pa,q,qord,id+"-Q",query,id+"-A-before");
        const auto bb=inspect(b,pb,q,qord,id+"-Q",query,id+"-B-before");
        check.test(id,"both blank private contexts abstain",ba.candidate&&ba.candidate->abstain&&bb.candidate&&bb.candidate->abstain);
        const bool a_added=teach_increment(a,pa,term,tord,h[2],id+"-A","frozen_private_contrast");
        const bool b_added=teach_increment(b,pb,term,tord,h[3],id+"-B","frozen_private_contrast");
        check.test(id,"same authorized term vector, separate actual explicit labels and additions",
                   a_added&&b_added&&counts_match(a,pa)&&counts_match(b,pb)&&private_digest(a)!=private_digest(b));
        const auto av=inspect(a,pa,q,qord,id+"-Q",query,id+"-A-after");
        const auto bv=inspect(b,pb,q,qord,id+"-Q",query,id+"-B-after");
        check.test(id,"actual paraphrase candidates no execution, no requirement to agree with teacher",
                   av.view_valid&&av.context_valid&&!av.known&&av.candidate&&bv.view_valid&&bv.context_valid&&!bv.known&&bv.candidate);
        const auto xb=inspect(b,pa,q,qord,id+"-Q",query,id+"-cross-A-to-B");
        const auto xa=inspect(a,pb,q,qord,id+"-Q",query,id+"-cross-B-to-A");
        check.test(id,"cross-owner prototype denied before classification",
                   xb.view_valid&&!xb.context_valid&&!xb.candidate&&xb.reason=="owner_mismatch"&&
                   xa.view_valid&&!xa.context_valid&&!xa.candidate&&xa.reason=="owner_mismatch");
        const auto a_other=fresh("A","nc25-"+id+"-other-A"),b_other=fresh("B","nc25-"+id+"-other-B");
        const auto sa=inspect(a_other,pa,q,qord,id+"-Q",query,id+"-same-owner-other-A");
        const auto sb=inspect(b_other,pb,q,qord,id+"-Q",query,id+"-same-owner-other-B");
        check.test(id,"same-owner different binding context denied",
                   sa.view_valid&&!sa.context_valid&&!sa.candidate&&sb.view_valid&&!sb.context_valid&&!sb.candidate);
        const auto ka=inspect(a,pa,term,tord,id+"-T",phrase,id+"-A-exact-priority");
        const auto kb=inspect(b,pb,term,tord,id+"-T",phrase,id+"-B-exact-priority");
        check.test(id,"same actual shared term view, distinct exact private authority",
                   ka.known&&ka.exact_op==h[2]&&!ka.candidate&&kb.known&&kb.exact_op==h[3]&&!kb.candidate);
        const bool actual_a=exact_dispatch(a,pa,phrase,id+"-A-original",h[2]);
        const bool actual_b=exact_dispatch(b,pb,phrase,id+"-B-original",h[3]);
        check.test(id,"each later original exact input executes its own explicit passive function",actual_a&&actual_b);
    }
}
Representation fixture(std::string id,std::string phrase,std::size_t ordinal) {
    // CONTRACT_ONLY arithmetic fixture, explicitly NOT emitted by Qwen.
    Representation r{};
    r.id=std::move(id);r.phrase=std::move(phrase);r.input_sha=nc25::text_sha(r.phrase);
    r.model_sha=nc25::MODEL_SHA;r.tokens={32};r.token_count=1;r.dim=nc25::DIM;
    r.z0_offset=ordinal*8192;r.z1_offset=r.z0_offset+4096;
    r.z0[0]=1.0f;r.z1[0]=1.0f;
    r.z0_sha=nc25::vector_sha(r.z0);r.z1_sha=nc25::vector_sha(r.z1);return r;
}
int contract_only() {
    Check c(true);
    const auto term=fixture("D01","contract fixture term",0);
    const auto query=fixture("D02","contract fixture query",1);
    auto a=fresh("A","nc25-contract-A"),b=fresh("B","nc25-contract-B");Private pa(a),pb(b);
    c.test("view_contract","synthetic consistent finite view format",nc25::validate_representation(term,term.id,term.phrase,0));
    auto bad=term;bad.dim=nc25::DIM-1;
    c.test("view_contract","reject wrong dim",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.model_sha=std::string(64,'0');
    c.test("view_contract","reject wrong model pin",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.input_sha=std::string(64,'0');
    c.test("view_contract","reject wrong input hash",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.z1_sha=std::string(64,'0');
    c.test("view_contract","reject wrong raw view hash",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.token_count=2;
    c.test("view_contract","reject token count mismatch",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.z1_offset=8192;
    c.test("view_contract","reject offset mismatch",!nc25::validate_representation(bad,term.id,term.phrase,0));
    bad=term;bad.z1[0]=std::numeric_limits<float>::infinity();
    c.test("view_contract","reject nonfinite view",!nc25::valid_vector(bad.z1)&&!nc25::validate_representation(bad,term.id,term.phrase,0));
    c.test("view_contract","reject wrong expected phrase",!nc25::validate_representation(term,term.id,query.phrase,0));
    const auto blank=inspect(a,pa,query,1,query.id,query.phrase,"contract_blank",true);
    c.test("prototype_contract","blank arithmetic prototype abstains",blank.candidate&&blank.candidate->abstain);
    const auto before=pa.prototype.fingerprint();
    c.test("prototype_contract","invalid vector cannot mutate private sums",!pa.prototype.add(bad.z1,Op::STATUS)&&pa.prototype.fingerprint()==before);
    c.test("prototype_contract","one actual explicit fixture teach/add",teach_increment(a,pa,term,0,"STATUS","contract_teach","synthetic_arithmetic_fixture",true)&&counts_match(a,pa));
    const auto after=inspect(a,pa,query,1,query.id,query.phrase,"contract_candidate",true);
    c.test("prototype_contract","arithmetic candidate only, no authority",after.candidate&&after.candidate->candidate=="STATUS"&&!after.known&&a.memory_clock==0);
    const auto wrong=inspect(b,pa,query,1,query.id,query.phrase,"contract_cross_owner",true);
    c.test("prototype_contract","reject cross-owner before private sums",!wrong.context_valid&&!wrong.candidate&&wrong.reason=="owner_mismatch");
    const auto other=fresh("A","nc25-other-A");
    const auto stale=inspect(other,pa,query,1,query.id,query.phrase,"contract_cross_digest",true);
    c.test("prototype_contract","reject different current private digest",!stale.context_valid&&!stale.candidate);
    const auto exact=inspect(a,pa,term,0,term.id,term.phrase,"contract_exact_priority",true);
    c.test("prototype_contract","exact priority without candidate execution",exact.known&&exact.exact_op=="STATUS"&&!exact.candidate&&a.memory_clock==0);
    c.test("prototype_contract","bounded own prototype state and B blank",pa.matches(a)&&pb.matches(b)&&b.bindings.empty()&&NativePrototype::bytes()==12300);
    return c.finish();
}
} // namespace

int main(int argc,char** argv) {
    try {
        std::cout<<std::setprecision(17);
        if(argc==2&&std::string_view(argv[1])=="--contract")return contract_only();
        require(argc==6,"usage: nc25_boundary DEV.tsv HELD.tsv CONTRAST.tsv PHRASES.tsv REPRESENTATION_DIR");
        const auto dev=read_tsv(argv[1],"phrase\top",2,12);
        const auto held=read_tsv(argv[2],"id\tphrase\tlabel\tcategory",4,30);
        const auto contrasts=read_tsv(argv[3],"id\tprivate_phrase\top_a\top_b\tparaphrase",5,6);
        const auto store=RepresentationStore::load(argv[5],argv[4]);
        require(store.size()==54,"all frozen actual vectors required; no substitute");
        std::set<std::string> seen;
        for(std::size_t i=0;i<dev.size();++i) {
            const auto& d=dev[i];require(passive(d[1])&&seen.insert(d[0]).second,"invalid dev label/duplicate");
            (void)actual_view(store,i,numbered('D',i+1),d[0]);
        }
        for(std::size_t i=0;i<held.size();++i) {
            const auto& h=held[i];
            require(h[0]==numbered('H',i+1)&&(passive(h[2])||h[2]=="REJECT")&&seen.insert(h[1]).second,"invalid held row");
            (void)actual_view(store,12+i,h[0],h[1]);
        }
        for(std::size_t i=0;i<contrasts.size();++i) {
            const auto& h=contrasts[i];
            require(h[0]==numbered('P',i+1)&&passive(h[2])&&passive(h[3])&&h[2]!=h[3]&&
                    seen.insert(h[1]).second&&seen.insert(h[4]).second,"invalid private contrast");
            (void)actual_view(store,42+2*i,h[0]+"-T",h[1]);
            (void)actual_view(store,43+2*i,h[0]+"-Q",h[4]);
        }
        begin("configuration","native_boundary");field("model_sha",nc25::MODEL_SHA);field("view","Z1");
        std::cout<<",\"representation_rows\":"<<store.size()<<",\"prototype_bytes\":"<<NativePrototype::bytes()
                 <<",\"model_executed_here\":false,\"read_only_shared_vectors\":true,\"private_prototype_persisted\":false";
        end();
        Check c;main_case(dev,held,store,c);contrasts_case(contrasts,store,c);return c.finish();
    } catch(const std::exception& e){std::cerr<<"NC25_BOUNDARY_INVALID: "<<e.what()<<'\n';return 1;}
}
