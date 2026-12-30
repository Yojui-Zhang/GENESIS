// NC23 same unified local individual CLI: explicit bounded renewable
// teaching resource, legacy mode default; no implicit grants or refund.
// NC22: explicit, bounded memory policy
// and actual functional-forgetting disclosure; legacy rejection by default.
// NC21: tentative learned lexical transfer,
// exact bindings remain the sole authority for phrase dispatch.
// NC20: bounded event-driven autonomous
// activity, teaching, autobiographical
// summaries, prospective capability predictions, actual outcome counters.
// Exact learned phrases only; all
// actions invoke the shared in-session functional lane, with no old CLI
// chaining, external network/model, free path command or restore replay.
#include "individual.hpp"
#include "nc21/model.hpp"
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <exception>
#include <filesystem>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <unistd.h>

namespace {
using namespace fm17;
using nc15::BeliefView;
using nc15::Evidence;
using nc16::InquiryDecision;
namespace fs=std::filesystem;
const char* boolean(bool b) noexcept{return b?"true":"false";}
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
void nullable(std::string_view s) {
    if(s.empty())std::cout<<"null";
    else text(s);
}
void field(const char* name,std::string_view value,bool optional=false) {
    std::cout<<",\""<<name<<"\":";
    if(optional)nullable(value);
    else text(value);
}
bool token(std::string_view s) noexcept {
    if(s.empty()||s.size()>64)return false;
    for(char c:s) {
        if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;
    }
    return true;
}
bool utf8(std::string_view s) noexcept {
    for(std::size_t i=0;i<s.size();) {
        const auto b=static_cast<unsigned char>(s[i++]);
        std::uint32_t value=0,min=0;
        unsigned n=0;
        if(b<0x80)value=b;
        else if(b>=0xc2&&b<=0xdf){value=b&31u;n=1;min=0x80;}
        else if(b>=0xe0&&b<=0xef){value=b&15u;n=2;min=0x800;}
        else if(b>=0xf0&&b<=0xf4){value=b&7u;n=3;min=0x10000;}
        else return false;
        if(n>s.size()-i)return false;
        for(unsigned j=0;j<n;++j) {
            const auto c=static_cast<unsigned char>(s[i++]);
            if((c&0xc0u)!=0x80u)return false;
            value=(value<<6)|(c&63u);
        }
        if(!value||value<min||value>0x10ffffu||(value>=0xd800u&&value<=0xdfffu))return false;
    }
    return true;
}
// Match the existing teaching lane's bounded UTF-8, control-free exact
// phrase admission before considering a lexical candidate. Punctuation
// and spaces inside a lawful phrase remain untouched for lookup.
bool model_phrase(std::string_view phrase) noexcept {
    if(phrase.empty()||phrase.size()>256||!utf8(phrase)||
       phrase.find_first_not_of(' ')==std::string_view::npos)return false;
    for(std::size_t i=0;i<phrase.size();++i) {
        const auto c=static_cast<unsigned char>(phrase[i]);
        if(c<0x20||c==0x7f)return false;
        if(c==0xc2&&i+1<phrase.size()) {
            const auto next=static_cast<unsigned char>(phrase[i+1]);
            if(next>=0x80&&next<=0x9f)return false;
        }
    }
    return true;
}
bool identity(std::string_view id) noexcept {return id=="A"||id=="B";}
bool question_token(std::string_view s) noexcept {
    if(s.empty()||s.size()>128)return false;
    for(char c:s) {
        if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||
             c=='_'||c=='-'||c=='.'||c==':'))return false;
    }
    return true;
}
std::string fresh_epoch() {
    // Per-open token, distinct across the tested fresh processes and
    // repeated opens. This is not a cryptographic identity claim.
    static unsigned long long serial=0;
    const auto ticks=std::chrono::steady_clock::now().time_since_epoch().count();
    return "p"+std::to_string(static_cast<long long>(::getpid()))+
           ".t"+std::to_string(ticks)+".s"+std::to_string(++serial);
}
std::string_view trim(std::string_view s) noexcept {
    while(!s.empty()&&(s.front()==' '||s.front()=='\t'))s.remove_prefix(1);
    while(!s.empty()&&(s.back()==' '||s.back()=='\t'))s.remove_suffix(1);
    return s;
}
bool quoted(std::string_view input,std::string& phrase,std::string_view& rest) {
    input=trim(input);
    if(input.empty()||input.front()!='"')return false;
    const auto end=input.find('"',1);
    if(end==std::string_view::npos)return false;
    phrase=std::string(input.substr(1,end-1)); // exact interior bytes
    rest=trim(input.substr(end+1));
    return !phrase.empty()&&phrase.size()<=256&&utf8(phrase);
}
void evidence(const Evidence& e) {
    std::cout<<"{\"source_reference\":";
    text(e.source_reference);
    field("source_revision",e.source_revision);
    field("source_digest",e.source_digest);
    field("effective_scope",e.effective_scope);
    field("claim_key",e.claim_key);
    field("claim_value",e.claim_value);
    field("evidence_location",e.evidence_location);
    field("authority_basis",e.authority_basis);
    field("version",e.version);
    field("supersedes_version",e.supersedes_version,true);
    field("original_line",e.original_line);
    std::cout<<",\"observed_order\":"<<e.observed_order<<",\"eligible\":"<<boolean(e.eligible)<<'}';
}
void records(const std::vector<Evidence>& rs) {
    std::cout<<'[';
    for(std::size_t i=0;i<rs.size();++i) {
        if(i)std::cout<<',';
        evidence(rs[i]);
    }
    std::cout<<']';
}
void belief(const BeliefView& b) {
    std::cout<<"{\"status\":";
    text(b.status);
    field("value",b.value,true);
    field("reason",b.reason);
    std::cout<<",\"support\":";
    records(b.support);
    std::cout<<'}';
}
void decision(const InquiryDecision& d) {
    std::cout<<"{\"need\":{\"status\":";
    text(d.need.status);
    field("missing_version",d.need.missing_version,true);
    field("reason",d.need.reason);
    std::cout<<'}';
    field("action",d.action);
    field("handle",d.handle,true);
    field("reason",d.reason);
    std::cout<<'}';
}
void goal_json(const Goal& g) {
    std::cout<<"{\"scope\":";
    nullable(g.scope);
    field("key",g.key,true);
    std::cout<<",\"budget\":"<<g.budget<<",\"active\":"<<boolean(g.active)
             <<",\"used\":"<<boolean(g.used)<<'}';
}
void receipt_json(const Receipt& r) {
    std::cout<<"{\"status\":";
    text(r.status);
    field("operation",r.operation);
    field("detail",r.detail);
    field("before_status",r.before_status,true);
    field("before_value",r.before_value,true);
    field("after_status",r.after_status,true);
    field("after_value",r.after_value,true);
    field("handle",r.handle,true);
    field("source_id",r.source_id,true);
    std::cout<<",\"cost\":"<<r.cost<<",\"confirmed\":"<<boolean(r.confirmed)<<'}';
}
struct ResourceSnapshot {
    bool renewable=false;
    unsigned granted=0,spent=0,remaining=0,serial=0;
};
ResourceSnapshot resource_snapshot(const CuriosityState& c) noexcept {
    return {c.renewable,c.total_granted,c.spent,c.remaining,c.serial};
}
void resource_json(const ResourceSnapshot& r) {
    std::cout<<"{\"mode\":";
    text(r.renewable?"renewable":"legacy");
    std::cout<<",\"G\":";
    if(r.renewable)std::cout<<r.granted;
    else std::cout<<"null"; // legacy has no cumulative grant ledger
    std::cout<<",\"S\":"<<r.spent<<",\"A\":"<<r.remaining<<",\"D\":";
    if(r.renewable)std::cout<<0;
    else std::cout<<"null";
    std::cout<<",\"serial\":"<<r.serial<<",\"remaining_cap\":4,\"single_grant_cap\":";
    if(r.renewable)std::cout<<4;
    else std::cout<<"null";
    std::cout<<",\"total_grant_cap\":";
    if(r.renewable)std::cout<<16;
    else std::cout<<"null";
    std::cout<<",\"lifetime_cap\":"<<(r.renewable?16:4)<<",\"conservation\":";
    if(r.renewable)std::cout<<boolean(static_cast<std::uint64_t>(r.granted)==
                                    static_cast<std::uint64_t>(r.spent)+r.remaining);
    else std::cout<<"null";
    std::cout<<",\"serial_matches_spent\":"<<boolean(r.serial==r.spent)
             <<",\"metadata_field_bytes\":"<<sizeof(bool)+sizeof(unsigned)<<'}';
}
std::string resource_description(const ResourceSnapshot& r) {
    return std::string(r.renewable?"可明確補充模式":"舊式固定終身上限模式")+
        (r.renewable?"｜累計授權 G="+std::to_string(r.granted):std::string{})+
        "｜已支付 S="+std::to_string(r.spent)+"，餘額 A="+std::to_string(r.remaining)+
        "，教學序號 "+std::to_string(r.serial);
}
void resource_transition(const ResourceSnapshot& before,const ResourceSnapshot& after) {
    std::cout<<",\"resource_before\":";
    resource_json(before);
    std::cout<<",\"resource_after\":";
    resource_json(after);
}
void curiosity_json(const CuriosityState& c) {
    std::cout<<"{\"enabled\":"<<boolean(c.enabled)<<",\"remaining\":"<<c.remaining
             <<",\"spent\":"<<c.spent<<",\"observation\":"<<c.observation<<",\"serial\":"<<c.serial
             <<",\"renewable\":"<<boolean(c.renewable)<<",\"total_granted\":";
    if(c.renewable)std::cout<<c.total_granted;
    else std::cout<<"null";
    field("epoch",c.epoch,true);
    field("pending_id",c.pending_id,true);
    field("pending_phrase",c.pending_phrase,true);
    std::cout<<",\"logical_bytes\":"<<c.logical_bytes()<<",\"need_count\":"<<c.needs.size()<<",\"needs\":[";
    for(std::size_t i=0;i<c.needs.size();++i) {
        if(i)std::cout<<',';
        const auto& n=c.needs[i];
        std::cout<<"{\"phrase\":";
        text(n.phrase);
        field("state",n.state);
        std::cout<<",\"seen\":"<<n.seen<<",\"last_seen\":"<<n.last_seen
                 <<",\"first_seen\":"<<n.first_seen<<'}';
    }
    std::cout<<"]}";
}
void learning_json(const LearningDecision& d) {
    std::cout<<"{\"action\":";
    text(d.action);
    field("reason",d.reason);
    field("phrase",d.phrase);
    field("question_id",d.question_id,true);
    std::cout<<",\"seen\":"<<d.seen<<",\"budget_before\":"<<d.budget_before
             <<",\"budget_after\":"<<d.budget_after<<'}';
}
constexpr std::array<Op,5> all_ops{Op::STATUS,Op::RECALL,Op::EXPLAIN,Op::VERIFY,Op::STOP};
void summary_json(const LearningSummary& x) {
    std::cout<<"{\"serial\":"<<x.serial<<",\"cost\":"<<x.cost;
    field("phrase",x.phrase);
    field("question_id",x.question_id,true);
    field("action",x.action);
    field("response",x.response,true);
    field("old_op",x.old_op,true);
    field("new_op",x.new_op,true);
    field("reason",x.reason);
    std::cout<<'}';
}
void function_json(Op op,const FunctionHistory& h) {
    std::cout<<"{\"op\":";
    text(op_name(op));
    std::cout<<",\"attempts\":"<<h.attempts<<",\"successes\":"<<h.successes
             <<",\"unresolved\":"<<h.unresolved<<",\"rejected\":"<<h.rejected;
    field("last",h.last,true);
    std::cout<<'}';
}
void autobiography_json(const Autobiography& a) {
    std::cout<<"{\"serial\":"<<a.serial<<",\"dropped\":"<<a.dropped
             <<",\"logical_bytes\":"<<a.logical_bytes()<<",\"summary_count\":"<<a.summaries.size()
             <<",\"summaries\":[";
    for(std::size_t i=0;i<a.summaries.size();++i) {
        if(i)std::cout<<',';
        summary_json(a.summaries[i]);
    }
    std::cout<<"],\"functions\":[";
    for(std::size_t i=0;i<all_ops.size();++i) {
        if(i)std::cout<<',';
        function_json(all_ops[i],a.functions[i]);
    }
    std::cout<<"]}";
}
void capability_json(const Capability& c) {
    std::cout<<"{\"known\":"<<boolean(c.known)<<",\"previously_succeeded\":"<<boolean(c.previously_succeeded)
             <<",\"previously_unresolved\":"<<boolean(c.previously_unresolved);
    field("prerequisite",c.prerequisite);
    field("history",c.history);
    field("reason",c.reason);
    std::cout<<",\"predictions\":{";
    for(std::size_t i=0;i<c.predictions.size();++i) {
        if(i)std::cout<<',';
        std::cout<<"\"B"<<i<<"\":";
        text(c.predictions[i]);
    }
    std::cout<<"}}";
}
static_assert(sizeof(nc21::Model)<=8*1024,"NC21 model exceeds frozen limit");
struct FeatureCounts {
    unsigned tokens=0,distinct=0,nonzero=0,collisions=0;
};
FeatureCounts counts(const nc21::Feature& f) noexcept {
    return {f.unigram_bigram_tokens,f.distinct,f.nonzero,f.collisions};
}
void feature_fields(const FeatureCounts& f) {
    std::cout<<",\"unigram_bigram_tokens\":"<<f.tokens<<",\"distinct\":"<<f.distinct
             <<",\"nonzero\":"<<f.nonzero<<",\"collisions\":"<<f.collisions;
}
void model_json(const IndividualSession& s,const std::vector<nc21::Sample>& samples,
                const nc21::Fit* fit,const std::array<FeatureCounts,MAX_BINDINGS>& features) {
    const auto private_bytes=s.logical_bytes();
    const auto combined=private_bytes+sizeof(nc21::Model);
    std::cout<<"{\"available\":"<<boolean(fit!=nullptr);
    field("source","current_own_accepted_bindings");
    field("method","B4");
    std::cout<<",\"feature_dim\":"<<nc21::DIM<<",\"parameters\":"<<nc21::PARAMETERS
             <<",\"model_bytes\":"<<sizeof(nc21::Model)<<",\"sample_count\":";
    if(fit)std::cout<<samples.size();
    else std::cout<<"null";
    std::cout<<",\"state_plus_model_bytes\":"<<combined<<",\"private_limit\":"<<PRIVATE_LIMIT
             <<",\"within_private_limit\":"<<boolean(combined<=PRIVATE_LIMIT)
             <<",\"persisted\":false";
    // Logical model bytes above are not the fit's temporary working set.
    // These ABI object sizes are separate, not peak allocation measurements.
    std::cout<<",\"fit_object_bytes\":"<<sizeof(nc21::Fit)
             <<",\"feature_object_bytes\":"<<sizeof(nc21::Feature);
    field("before_sha",fit?fit->before_sha:std::string{},true);
    field("after_sha",fit?fit->after_sha:std::string{},true);
    std::cout<<",\"initial_loss\":";
    if(fit)std::cout<<fit->initial_loss;
    else std::cout<<"null";
    std::cout<<",\"final_loss\":";
    if(fit)std::cout<<fit->final_loss;
    else std::cout<<"null";
    std::cout<<",\"updates\":";
    if(fit)std::cout<<fit->updates;
    else std::cout<<"null";
    std::cout<<",\"nonzero_weights\":";
    if(fit)std::cout<<fit->nonzero_weights;
    else std::cout<<"null";
    std::cout<<",\"training_features\":";
    if(fit) {
        std::cout<<'[';
        for(std::size_t i=0;i<samples.size();++i) {
            if(i)std::cout<<',';
            std::cout<<"{\"phrase\":";
            text(samples[i].phrase);
            field("op",op_name(samples[i].op));
            feature_fields(features.at(i));
            std::cout<<'}';
        }
        std::cout<<']';
    } else std::cout<<"null";
    std::cout<<'}';
}
void model_prediction_json(const nc21::Prediction& p,const FeatureCounts& f,double lexical) {
    std::cout<<"{\"raw_op\":";
    nullable(p.raw_op);
    field("candidate",p.candidate,true);
    field("score_semantics","uncalibrated_softmax_scores");
    std::cout<<",\"score_order\":[\"STATUS\",\"RECALL\",\"EXPLAIN\"],\"scores\":[";
    for(std::size_t i=0;i<p.scores.size();++i) {
        if(i)std::cout<<',';
        std::cout<<p.scores[i];
    }
    std::cout<<"],\"margin\":"<<p.margin<<",\"overlap\":"<<p.overlap
             <<",\"lexical_overlap\":"<<lexical<<",\"abstain\":"<<boolean(p.abstain)
             <<",\"features\":{\"kind\":\"query\"";
    feature_fields(f);
    std::cout<<"}}";
}
void experience_json(const Experience& e) {
    std::cout<<"{\"sequence\":"<<e.sequence;
    field("operation",e.operation);
    field("outcome",e.outcome);
    field("detail",e.detail);
    std::cout<<'}';
}
const char* activity_policy_name(ActivityPolicy p) noexcept {
    switch(p) {
        case ActivityPolicy::FIFO:return "FIFO";
        case ActivityPolicy::FREQUENCY:return "FREQUENCY";
        case ActivityPolicy::FAIR:return "FAIR";
    }
    return "INVALID";
}
void activity_decision_json(const ActivityDecision& d) {
    std::cout<<"{\"action\":";
    text(d.action);
    field("phrase",d.phrase,true);
    field("reason",d.reason);
    field("policy",activity_policy_name(d.policy));
    const auto logical=sizeof(ActivityState)+sizeof(ActivityDecision)+d.action.size()+1+
                       d.phrase.size()+1+d.reason.size()+1;
    std::cout<<",\"observation\":"<<d.observation<<",\"spent\":"<<d.spent
             <<",\"operations\":"<<d.operations<<",\"logical_bytes\":"<<logical<<'}';
}
void activity_json(const ActivityState& s) {
    std::cout<<"{\"enabled\":"<<boolean(s.enabled)<<",\"operations\":"<<s.operations
             <<",\"logical_bytes\":"<<sizeof(ActivityState)<<'}';
}
void binding_json(const Binding& b,std::size_t admission_index) {
    std::cout<<"{\"phrase\":";
    text(b.phrase);
    field("op",op_name(b.op));
    std::cout<<",\"uses\":"<<b.uses<<",\"successes\":"<<b.successes
             <<",\"unresolved\":"<<b.unresolved<<",\"admission_index\":"<<admission_index
             <<",\"protected_binding\":"<<boolean(b.protected_binding)
             <<",\"last_used\":"<<b.last_used<<'}';
}
void memory_json(const IndividualSession& s) {
    std::cout<<"{\"policy\":";
    text(memory_policy_name(s.memory_policy));
    std::cout<<",\"clock\":"<<s.memory_clock<<",\"count\":"<<s.bindings.size()
             <<",\"capacity\":"<<MAX_BINDINGS<<",\"full\":"<<boolean(s.bindings.size()>=MAX_BINDINGS);
    field("eligible_victim",memory_victim(s),true);
    // Exact added field sizes, not an ABI or allocation peak estimate.
    std::cout<<",\"metadata_field_bytes\":"<<sizeof(s.memory_policy)+sizeof(s.memory_clock)+
                                      s.bindings.size()*(sizeof(bool)+sizeof(unsigned))
             <<",\"functional_forgetting_only\":true,\"historical_records_may_retain\":true}";
}
const Binding* find_binding(const std::vector<Binding>& items,std::string_view phrase) noexcept {
    for(const auto& b:items)if(b.phrase==phrase)return &b;
    return nullptr;
}
// This comparison is limited to the bounded actual before/after binding
// vectors of one command. No forgotten mapping is cached for use later.
struct MemoryDelta {
    const Binding* admitted=nullptr;
    const Binding* evicted=nullptr;
    std::size_t admitted_index=0,evicted_index=0,admitted_count=0,evicted_count=0;
};
MemoryDelta memory_delta(const std::vector<Binding>& before,const std::vector<Binding>& after) noexcept {
    MemoryDelta d{};
    for(std::size_t i=0;i<before.size();++i) {
        if(!find_binding(after,before[i].phrase)) {
            ++d.evicted_count;
            d.evicted=&before[i];
            d.evicted_index=i+1;
        }
    }
    for(std::size_t i=0;i<after.size();++i) {
        if(!find_binding(before,after[i].phrase)) {
            ++d.admitted_count;
            d.admitted=&after[i];
            d.admitted_index=i+1;
        }
    }
    return d;
}
void memory_change_json(const MemoryDelta& d,std::size_t prior_count,std::size_t after_count,
                        const std::string& victim_before,const std::optional<bool>& possible_before,
                        std::string_view requested_phrase) {
    std::cout<<",\"memory_change\":{\"prior_count\":"<<prior_count<<",\"after_count\":"<<after_count
             <<",\"capacity_full_before\":"<<boolean(prior_count>=MAX_BINDINGS)
             <<",\"full_without_eligible_before\":"<<boolean(prior_count>=MAX_BINDINGS&&victim_before.empty());
    field("eligible_victim_before",victim_before,true);
    field("requested_phrase",requested_phrase,true);
    std::cout<<",\"admission_possible_before\":";
    if(possible_before)std::cout<<boolean(*possible_before);
    else std::cout<<"null";
    std::cout<<",\"admitted_count\":"<<d.admitted_count<<",\"evicted_count\":"<<d.evicted_count
             <<",\"admitted\":";
    if(d.admitted_count==1)binding_json(*d.admitted,d.admitted_index);
    else std::cout<<"null";
    std::cout<<",\"evicted\":";
    if(d.evicted_count==1)binding_json(*d.evicted,d.evicted_index);
    else std::cout<<"null";
    std::cout<<",\"functional_forgetting_only\":true}";
}
std::string memory_change_description(const MemoryDelta& d,const std::string& fallback) {
    if(d.evicted_count==1&&d.admitted_count==1)
        return fallback+"；功能綁定已移除："+d.evicted->phrase+"，新綁定："+d.admitted->phrase+
               "。不是歷史紀錄完全刪除";
    return fallback;
}
void state_fields(const IndividualSession& s) {
    field("identity",s.identity);
    std::cout<<",\"sequence\":"<<s.sequence<<",\"evidence_order\":"<<s.evidence_order
             <<",\"logical_bytes\":"<<s.logical_bytes()<<",\"pending\":"<<boolean(s.pending)
             <<",\"bindings\":[";
    for(std::size_t i=0;i<s.bindings.size();++i) {
        if(i)std::cout<<',';
        binding_json(s.bindings[i],i+1);
    }
    std::cout<<"],\"memory\":";
    memory_json(s);
    std::cout<<",\"experience_count\":"<<s.experiences.size()<<",\"experiences\":[";
    for(std::size_t i=0;i<s.experiences.size();++i) {
        if(i)std::cout<<',';
        experience_json(s.experiences[i]);
    }
    std::cout<<"],\"goal\":";
    goal_json(s.goal);
    field("last_reason",s.last_reason,true);
    std::cout<<",\"known_sources\":";
    records(s.belief.inspected());
    std::cout<<",\"curiosity\":";
    curiosity_json(s.curiosity);
    std::cout<<",\"resource\":";
    resource_json(resource_snapshot(s.curiosity));
    std::cout<<",\"self_logical_bytes\":"<<s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size()
             <<",\"autobiography\":";
    autobiography_json(s.autobiography);
    std::cout<<",\"activity\":";
    activity_json(s.activity);
}
void closed_state(const IndividualSession& s) {
    std::cout<<",\"closed_state\":{\"open\":false";
    state_fields(s);
    std::cout<<'}';
}
const char* op_zh(Op op) noexcept {
    switch(op) {
        case Op::STATUS:return "狀態";
        case Op::RECALL:return "回憶";
        case Op::EXPLAIN:return "解釋";
        case Op::VERIFY:return "查證";
        case Op::STOP:return "停止目標";
    }
    return "未知功能";
}
const char* status_zh(std::string_view s) noexcept {
    if(s=="accepted")return "已接受";
    if(s=="unknown"||s=="UNKNOWN")return "未知";
    if(s=="rejected")return "拒絕";
    if(s=="failed")return "失敗";
    if(s=="abstained")return "保留不確定";
    if(s=="conflict")return "衝突";
    if(s=="supported")return "有依據";
    if(s=="out_of_scope")return "範圍不符";
    if(s=="unchanged")return "未變更";
    if(s=="SUCCESS")return "預計可用";
    if(s=="UNAVAILABLE")return "前提不足";
    return "未確認";
}
const char* kind_zh(std::string_view s) noexcept {
    if(s=="create")return "建立個體";
    if(s=="open")return "開啟個體";
    if(s=="close")return "關閉個體";
    if(s=="quit")return "結束";
    if(s=="save")return "保存";
    if(s=="prediction")return "執行前預測";
    if(s=="ask")return "輸入語句";
    if(s=="teach"||s=="correct")return "語句教導";
    if(s=="answer")return "回答教學";
    if(s=="decline"||s=="cancel")return "拒答／取消";
    if(s=="experience")return "自傳紀錄";
    if(s=="learned")return "已學綁定";
    if(s=="capability"||s=="predict")return "能力查閱";
    if(s=="curiosity"||s=="pending")return "主動教學";
    if(s=="commit")return "取得前提交";
    if(s=="recall")return "回憶";
    if(s=="why")return "解釋";
    if(s=="status")return "狀態";
    if(s=="goal"||s=="budget")return "目標設定";
    if(s=="learn")return "來源取得";
    if(s=="auto")return "自主查證";
    if(s=="stop")return "停止目標";
    if(s=="activity")return "有限自主管理";
    if(s=="activity_decision")return "自主管理決策";
    if(s=="activity_receipt")return "自主管理實際回執";
    if(s=="activity_end")return "本次喚醒結束";
    if(s=="needs")return "已觀測未知需求";
    if(s=="model_candidate")return "未綁定語句候選";
    if(s=="model")return "語句模型查閱";
    if(s=="memory")return "有限功能記憶管理";
    if(s=="resource")return "教學資源授權";
    if(s=="help")return "操作說明";
    return "操作";
}
std::string prediction_description(Op op,const Capability& c) {
    std::string out=op_zh(op);
    for(std::size_t i=0;i<c.predictions.size();++i) {
        out+=" B"+std::to_string(i)+":"+status_zh(c.predictions[i]);
    }
    return out;
}
class Console {
    const std::string sources_,checkpoints_;
    const bool human_;
    std::optional<IndividualSession> active_;
    void human_line(const char* kind,const std::string& status,std::string_view detail) const {
        if(!human_)return;
        std::cerr<<"["<<(active_?active_->identity:"未開啟")<<"] "<<kind_zh(kind)<<"："<<status_zh(status);
        if(!detail.empty())std::cerr<<"｜"<<detail;
        if(active_)std::cerr<<"（綁定 "<<active_->bindings.size()<<"、已確認經驗 "<<active_->experiences.size()
                            <<"、教學餘額 "<<active_->curiosity.remaining<<"）";
        std::cerr<<'\n'<<std::flush;
    }
    void head(const char* kind,const std::string& status,std::string_view detail={}) const {
        human_line(kind,status,detail);
        std::cout<<"{\"kind\":";
        text(kind);
        field("status",status);
        std::cout<<",\"open\":"<<boolean(active_.has_value())<<",\"global_current_claim\":false";
        if(active_)state_fields(*active_);
        else std::cout<<",\"identity\":null,\"sequence\":null,\"evidence_order\":null,\"logical_bytes\":null";
    }
    void reject(const char* kind,const char* reason) const {
        head(kind,"rejected",reason);
        field("reason",reason);
        std::cout<<"}\n";
    }
    bool require_active(const char* kind) const {
        if(active_)return true;
        reject(kind,"individual_not_open");
        return false;
    }
    bool commit(const char* trigger,std::string_view phrase,const InquiryDecision& d,
                const BeliefView& before,unsigned budget) const {
        // This record precedes any acquisition. A bad output stream must
        // not be interpreted as an acknowledged pre-action commitment.
        head("commit","accepted");
        field("trigger",trigger);
        field("phrase",phrase,true);
        std::cout<<",\"budget_before\":"<<budget<<",\"decision\":";
        decision(d);
        std::cout<<",\"before_belief\":";
        belief(before);
        std::cout<<"}\n"<<std::flush;
        return static_cast<bool>(std::cout);
    }
    void model_report(const char* kind,const std::string* phrase,const char* command,
                      const char* input_mode=nullptr) const {
        if(!require_active(kind))return;
        const auto prefix=[&](const std::string& status,std::string_view detail) {
            head(kind,status,detail);
            field("command",command);
            if(phrase)field("phrase",*phrase);
            if(input_mode)field("input_mode",input_mode);
            std::cout<<",\"candidate_authority\":false,\"dispatched\":false,\"receipt\":null"
                     <<",\"activity_wake\":false";
        };
        const auto unavailable=[&](const char* reason,std::string_view error={}) {
            prefix("abstained","無可靠候選；不執行");
            field("reason",reason);
            if(!error.empty()&&error.size()<=256&&utf8(error))field("model_error",error);
            std::cout<<",\"model\":";
            model_json(*active_,{},nullptr,{});
            std::cout<<",\"exact_binding\":null,\"prediction\":null}\n"<<std::flush;
        };
        if(phrase&&!model_phrase(*phrase)) {
            unavailable("invalid_phrase");
            return;
        }
        if(active_->logical_bytes()>PRIVATE_LIMIT-sizeof(nc21::Model)) {
            unavailable("private_state_plus_model_limit");
            return;
        }
        // No cache, previous checkpoint weights or external teacher logs.
        // Rebuild from this individual's present accepted bindings only.
        try {
            const auto samples=nc21::effective_samples(*active_);
            if(samples.size()>MAX_BINDINGS) {
                unavailable("model_sample_bound");
                return;
            }
            std::array<FeatureCounts,MAX_BINDINGS> diagnostics{};
            for(std::size_t i=0;i<samples.size();++i)diagnostics[i]=counts(nc21::encode(samples[i].phrase));
            const auto fit=nc21::train(samples);
            nc21::Prediction prediction{};
            FeatureCounts features{};
            double lexical=0;
            if(phrase) {
                prediction=nc21::classify(4,samples,fit.model,*phrase);
                features=counts(nc21::encode(*phrase));
                lexical=nc21::lexical_overlap(*phrase,samples);
            }
            std::string detail="本個體目前有 "+std::to_string(samples.size())+" 筆有效教學；模型未保存";
            if(phrase) {
                detail=prediction.abstain?"保留未知、未執行":
                    "字面模型候選 "+prediction.candidate+"；仍需教學確認，不執行";
                if(!prediction.raw_op.empty())detail+="｜原始最高類別 "+prediction.raw_op+
                    "，分數差 "+std::to_string(prediction.margin)+"（未校準）";
            }
            prefix(phrase&&prediction.abstain?"abstained":"accepted",detail);
            field("reason",phrase?"lexical_candidate_only":"rebuilt_from_current_accepted_bindings");
            if(std::string_view(command)=="explain")
                field("method_note","Unicode unigram/bigram hashed features; fixed softmax fit and abstention thresholds; scores uncalibrated; exact binding alone authorizes dispatch");
            std::cout<<",\"exact_binding\":null,\"model\":";
            const auto precision=std::cout.precision(17);
            model_json(*active_,samples,&fit,diagnostics);
            std::cout<<",\"prediction\":";
            if(phrase)model_prediction_json(prediction,features,lexical);
            else std::cout<<"null";
            std::cout.precision(precision);
            std::cout<<"}\n"<<std::flush;
        } catch(const std::exception& e) {
            unavailable("model_rebuild_unavailable",e.what());
        }
    }
    void activity_end(const char* trigger,unsigned applied,const std::string& reason) const {
        head("activity_end","accepted",reason);
        field("trigger",trigger);
        field("reason",reason);
        std::cout<<",\"applied\":"<<applied<<"}\n"<<std::flush;
    }
    void wake(const char* trigger,unsigned limit=8) {
        if(!active_||!limit||limit>8)return;
        unsigned applied=0;
        while(applied<limit) {
            const auto d=decide_next(*active_,ActivityPolicy::FIFO);
            head("activity_decision","accepted",d.action+"："+d.reason);
            field("trigger",trigger);
            std::cout<<",\"applied\":"<<applied<<",\"decision\":";
            activity_decision_json(d);
            const bool verify=d.action=="VERIFY_GOAL";
            const bool query=d.action=="REQUEST_TEACHING";
            std::cout<<",\"capability\":";
            if(verify)capability_json(fm17::predict(*active_,Op::VERIFY,true));
            else std::cout<<"null";
            std::cout<<"}\n"<<std::flush;
            if(!std::cout)return; // no effect without a committed prospective decision
            if(!verify&&!query) {
                if(d.action=="WAIT_RESPONSE"||d.action=="WAIT_RESOURCE"||
                   d.action=="QUIESCENT"||d.action=="STOPPED")
                    activity_end(trigger,applied,d.action);
                else activity_end(trigger,applied,"INVALID_DECISION");
                return; // waits/stops never apply, execute or spend
            }
            // apply_activity owns the one real operation and, for VERIFY,
            // the confirmed receipt's self-model accounting. No duplicate
            // execute/record_outcome or original phrase replay here.
            const auto r=apply_activity(*active_,d,sources_,
                [&](const InquiryDecision& q,const BeliefView& before,unsigned budget) {
                    return commit("activity",{},q,before,budget);
                });
            ++applied;
            const auto detail=!r.learning.question_id.empty()?
                std::string("需要教學，請回覆 answer ")+r.learning.question_id+" OP，或 decline。":
                !r.functional.operation.empty()?r.functional.detail:r.reason;
            head("activity_receipt",r.status,detail);
            field("trigger",trigger);
            field("action",d.action);
            field("reason",r.reason);
            std::cout<<",\"applied\":"<<applied<<",\"progressed\":"<<boolean(r.progressed)<<",\"learning\":";
            if(r.learning.action.empty())std::cout<<"null";
            else learning_json(r.learning);
            std::cout<<",\"functional\":";
            if(r.functional.operation.empty())std::cout<<"null";
            else receipt_json(r.functional);
            std::cout<<"}\n"<<std::flush;
            if(!std::cout)return;
            if(!r.progressed) {
                activity_end(trigger,applied,"NO_PROGRESS");
                return;
            }
        }
        activity_end(trigger,applied,"STEP_LIMIT");
    }
    void finish_event(const char* trigger,bool changed) {
        const bool triggered=changed&&active_&&active_->activity.enabled;
        std::cout<<",\"activity_wake\":"<<boolean(triggered)<<"}\n"<<std::flush;
        if(triggered&&std::cout)wake(trigger);
    }
    void execute_op(const char* kind,Op op,std::string_view phrase={},const char* mode="direct",
                    const LearningDecision* learning=nullptr) {
        if(!require_active(kind))return;
        // The explicit named function is known; this is not a prediction
        // for an unbound phrase. Commit ALL four prospective predictions
        // with the current own state before the single actual dispatch.
        const auto prospective=fm17::predict(*active_,op,true);
        head("prediction","accepted",prediction_description(op,prospective));
        field("trigger",kind);
        field("input_mode",mode);
        field("phrase",phrase,true);
        field("op",op_name(op));
        std::cout<<",\"capability\":";
        capability_json(prospective);
        std::cout<<",\"dispatched\":false,\"receipt\":null}\n"<<std::flush;
        if(!std::cout)return; // no execution without a committed prediction
        const auto prior_goal=active_->goal;
        const auto r=execute(*active_,op,sources_,
            [&](const InquiryDecision& d,const BeliefView& b,unsigned budget) {
                return commit(kind,phrase,d,b,budget);
            });
        // Exactly one actual receipt updates the self-model; never call
        // execute again to obtain a prediction, history or explanation.
        record_outcome(*active_,op,std::string(phrase),r);
        head(kind,r.status,std::string(op_zh(op))+"："+r.detail);
        field("input_mode",mode);
        field("phrase",phrase,true);
        std::cout<<",\"dispatched\":true,\"receipt\":";
        receipt_json(r);
        if(learning) {
            std::cout<<",\"learning_decision\":";
            learning_json(*learning);
        }
        // Passive actual functional reads increment existing use counters
        // but are explicitly not autonomous wake events.
        const bool changed=r.confirmed||prior_goal.active!=active_->goal.active||
                           prior_goal.used!=active_->goal.used||prior_goal.budget!=active_->goal.budget;
        finish_event("functional_receipt",changed);
    }
public:
    Console(const std::string& sources,const std::string& checkpoints,bool human):
        sources_(sources),checkpoints_(checkpoints),human_(human){}
    void syntax() const {reject("error","command_syntax");}
    void create(const std::string& id,bool renewable=false) {
        if(active_||!identity(id)||!valid_identity(id)){reject("create","close_or_valid_identity_required");return;}
        std::error_code ec;
        const auto path=fs::path(checkpoints_)/(id+".fm23");
        const auto old=fs::symlink_status(path,ec);
        // A corrupt, symlink, directory or valid existing checkpoint is
        // never overwritten by create in the dedicated single-session dir.
        if(old.type()!=fs::file_type::not_found){reject("create","checkpoint_exists_or_unavailable");return;}
        try {
            auto blank=create_individual(id,renewable);
            start_curiosity_session(blank,fresh_epoch());
            save_checkpoint(checkpoints_,blank);
            active_=std::move(blank);
            head("create","accepted",resource_description(resource_snapshot(active_->curiosity)));
            field("requested_identity",id);
            field("requested_mode",renewable?"renewable":"legacy");
            std::cout<<"}\n";
        } catch(const std::exception&) {reject("create","checkpoint_create_failed");}
    }
    void open(const std::string& id) {
        if(active_||!identity(id)||!valid_identity(id)){reject("open","close_or_valid_identity_required");return;}
        try {
            auto restored=load_checkpoint(checkpoints_,id);
            if(restored.identity!=id||restored.pending){reject("open","checkpoint_identity_or_pending");return;}
            start_curiosity_session(restored,fresh_epoch());
            active_=std::move(restored);
            head("open","accepted");
            field("requested_identity",id);
            std::cout<<"}\n";
        } catch(const std::exception& e) {
            head("open","rejected");
            field("requested_identity",id);
            field("reason","checkpoint_invalid_or_unavailable");
            const std::string_view actual=e.what();
            field("checkpoint_error",actual.size()<=256&&utf8(actual)?actual:std::string_view("checkpoint validation failed"));
            std::cout<<"}\n";
        }
    }
    void status() {
        if(!active_) {
            head("status","accepted");
            std::cout<<"}\n";
            return;
        }
        execute_op("status",Op::STATUS);
    }
    void teach(const std::string& phrase,Op op,bool correction) {
        const char* kind=correction?"correct":"teach";
        if(!require_active(kind))return;
        const auto before=active_->bindings;
        const auto victim=memory_victim(*active_);
        const std::optional<bool> possible=correction?std::nullopt:
            std::optional<bool>{memory_can_learn(*active_,phrase)};
        const auto result=fm17::teach(*active_,phrase,op,correction);
        const auto change=memory_delta(before,active_->bindings);
        head(kind,result,memory_change_description(change,correction?"精確綁定更正":"明確教學"));
        field("phrase",phrase);
        field("op",op_name(op));
        std::cout<<",\"correction\":"<<boolean(correction);
        memory_change_json(change,before.size(),active_->bindings.size(),victim,possible,phrase);
        finish_event(kind,result=="accepted");
    }
    void learned(const std::string& phrase,const char* mode) {
        if(!require_active("ask"))return;
        Op bound{};
        if(!lookup(*active_,phrase,bound)) {
            // Prospective lexical candidate only. Flush it BEFORE the
            // unchanged FIRST curiosity action; never pass a predicted op
            // into execution, teaching, goal, or activity decisions.
            model_report("model_candidate",&phrase,"classify",mode);
            if(!std::cout)return;
        }
        const auto prior_observation=active_->curiosity.observation;
        const auto d=encounter(*active_,phrase,LearningPolicy::FIRST);
        if(d.action=="EXECUTE_KNOWN") {
            Op op{};
            if(lookup(*active_,phrase,op)) {
                execute_op("ask",op,phrase,mode,&d);
                return;
            }
            head("ask","rejected");
            field("reason","known_binding_mismatch");
        } else if(d.action=="REQUEST_TEACHING"||d.action=="DEFER"||
                  d.action=="RETAIN_UNKNOWN"||d.action=="STOP") {
            const auto detail=d.action=="REQUEST_TEACHING"?
                std::string("需要教學，請回覆 answer ")+d.question_id+" OP，或 decline。":
                std::string("未執行功能：")+d.reason;
            head("ask","unknown",detail);
        } else {
            head("ask","rejected");
            field("reason","invalid_learning_action");
        }
        field("input_mode",mode);
        field("phrase",phrase);
        std::cout<<",\"dispatched\":false,\"receipt\":null,\"learning_decision\":";
        learning_json(d);
        finish_event("unknown_demand",active_->curiosity.observation!=prior_observation);
    }
    void curiosity_toggle(bool on) {
        if(!require_active("curiosity"))return;
        const auto previous=active_->curiosity.enabled;
        const auto result=curiosity_enable(*active_,on);
        head("curiosity",result);
        field("command",on?"on":"off");
        finish_event("curiosity_toggle",result=="accepted"&&previous!=active_->curiosity.enabled);
    }
    void curiosity_set_budget(unsigned n) {
        if(!require_active("curiosity"))return;
        const auto before=resource_snapshot(active_->curiosity);
        const auto result=curiosity_budget(*active_,n);
        const auto after=resource_snapshot(active_->curiosity);
        head("curiosity",result,before.renewable?
             "補充模式不接受舊式餘額重設指令":resource_description(after));
        field("command","budget");
        std::cout<<",\"requested_budget\":"<<n;
        resource_transition(before,after);
        finish_event("curiosity_budget",result=="accepted"&&before.remaining!=after.remaining);
    }
    void resource_status() const {
        if(!require_active("resource"))return;
        head("resource","accepted",resource_description(resource_snapshot(active_->curiosity)));
        field("command","status");
        std::cout<<",\"dispatched\":false,\"receipt\":null,\"activity_wake\":false}\n";
    }
    void resource_grant(std::string_view raw_amount) {
        if(!require_active("resource"))return;
        const auto before=resource_snapshot(active_->curiosity);
        // Only canonical one-byte decimal 1..4. No parsing overflow,
        // negative/leading-zero/plus/other forms or partial admission.
        const bool valid=raw_amount.size()==1&&raw_amount[0]>='1'&&raw_amount[0]<='4';
        const unsigned amount=valid?static_cast<unsigned>(raw_amount[0]-'0'):0;
        // The active exact identity is the sole recipient of an explicit
        // operator grant. No route through Op, learned binding or model.
        const auto expected_identity=active_->identity;
        const auto result=valid?grant_curiosity(*active_,expected_identity,amount):std::string("rejected");
        const auto after=resource_snapshot(active_->curiosity);
        head("resource",result,resource_description(after)+(result=="accepted"?
             "｜本次明確授權 "+std::to_string(amount):"｜未新增授權"));
        field("command","grant");
        field("requested_identity",expected_identity);
        field("requested_amount_text",raw_amount);
        std::cout<<",\"requested_amount\":";
        if(valid)std::cout<<amount;
        else std::cout<<"null";
        field("reason",!valid?"invalid_grant_amount":result=="accepted"?
              "explicit_operator_grant":"grant_rejected_by_resource_rules");
        resource_transition(before,after);
        std::cout<<",\"dispatched\":false,\"receipt\":null";
        // Grant itself cannot choose a demand or execute any function.
        // The existing real bounded wake acts only after the accepted
        // operator resource event has been emitted and flushed.
        finish_event("resource_grant",result=="accepted");
    }
    void memory_status() const {
        if(!require_active("memory"))return;
        const auto victim=memory_victim(*active_);
        std::string detail="目前策略 "+memory_policy_name(active_->memory_policy)+"，"+
            std::to_string(active_->bindings.size())+"/"+std::to_string(MAX_BINDINGS)+" 筆功能綁定";
        if(!victim.empty())detail+="；若合法新教學需要替換，候選："+victim;
        else if(active_->bindings.size()>=MAX_BINDINGS)detail+="；已滿且無合法替換候選";
        head("memory","accepted",detail);
        field("command","status");
        std::cout<<",\"dispatched\":false,\"receipt\":null,\"activity_wake\":false}\n";
    }
    void memory_policy(MemoryPolicy policy) {
        if(!require_active("memory"))return;
        const auto result=set_memory_policy(*active_,policy);
        head("memory",result,"明確選擇功能記憶策略；不執行或自動替換");
        field("command","policy");
        field("requested_policy",memory_policy_name(policy));
        std::cout<<",\"dispatched\":false,\"receipt\":null,\"activity_wake\":false}\n";
    }
    void memory_protection(const std::string& phrase,bool protect) {
        if(!require_active("memory"))return;
        const auto result=set_memory_protection(*active_,phrase,protect);
        head("memory",result,protect?"明確保護既有功能綁定":"明確解除既有功能綁定的手動保護");
        field("command",protect?"protect":"unprotect");
        field("phrase",phrase);
        std::cout<<",\"protect\":"<<boolean(protect)
                 <<",\"dispatched\":false,\"receipt\":null,\"activity_wake\":false}\n";
    }
    void pending_question() const {
        if(!require_active("pending"))return;
        head("pending","accepted");
        field("active_question_id",active_->curiosity.pending_id,true);
        std::cout<<"}\n";
    }
    void respond_question(const std::string& id,const std::string& action,Op op=Op::STATUS) {
        if(!require_active(action.c_str()))return;
        const auto before=active_->bindings;
        const auto victim=memory_victim(*active_);
        const auto phrase=id==active_->curiosity.pending_id?active_->curiosity.pending_phrase:std::string{};
        const std::optional<bool> possible=action=="answer"&&!phrase.empty()?
            std::optional<bool>{memory_can_learn(*active_,phrase)}:std::nullopt;
        const auto result=respond(*active_,id,action,op);
        const auto change=memory_delta(before,active_->bindings);
        head(action.c_str(),result,memory_change_description(change,result=="accepted"&&action=="answer"?
             "已建立精確綁定，未回頭執行功能":"未執行原語句"));
        field("question_id",id);
        field("op",action=="answer"?op_name(op):std::string{},true);
        // A response can update only the binding/question state. It must
        // not dispatch the phrase, execute the operation, or fake a receipt.
        std::cout<<",\"dispatched\":false,\"receipt\":null";
        memory_change_json(change,before.size(),active_->bindings.size(),victim,possible,phrase);
        finish_event(action.c_str(),result=="accepted");
    }
    void experience_report(bool last) const {
        if(!require_active("experience"))return;
        const auto latest=recall_learning(*active_);
        const auto explanation=explain_learning(*active_);
        head("experience","accepted",latest.empty()?"尚無教學摘要":latest);
        field("selection",last?"last":"all");
        field("learning_recall",latest,true);
        field("learning_explain",explanation,true);
        std::cout<<",\"last_learning\":";
        if(active_->autobiography.summaries.empty())std::cout<<"null";
        else summary_json(active_->autobiography.summaries.back());
        std::cout<<",\"last_confirmed_effect\":";
        if(active_->experiences.empty())std::cout<<"null";
        else experience_json(active_->experiences.back());
        std::cout<<",\"dispatched\":false,\"receipt\":null}\n";
    }
    void learned_list() const {
        if(!require_active("learned"))return;
        head("learned","accepted","精確語句對應與實際使用次數");
        std::cout<<",\"binding_count\":"<<active_->bindings.size()
                 <<",\"dispatched\":false,\"receipt\":null}\n";
    }
    bool has_binding(Op op) const {
        for(const auto& b:active_->bindings)if(b.op==op)return true;
        return false;
    }
    void capability_report(std::optional<Op> only) const {
        if(!require_active("capability"))return;
        head("capability","accepted",only?op_zh(*only):"五項既有功能的目前前提與自身回執");
        std::cout<<",\"capabilities\":[";
        bool first=true;
        for(const auto op:all_ops) {
            if(only&&op!=*only)continue;
            const auto c=fm17::predict(*active_,op,true);
            if(!first)std::cout<<',';
            first=false;
            std::cout<<"{\"op\":";
            text(op_name(op));
            std::cout<<",\"has_binding\":"<<boolean(has_binding(op))<<",\"capability\":";
            capability_json(c);
            std::cout<<'}';
        }
        std::cout<<"],\"dispatched\":false,\"receipt\":null}\n";
    }
    void predict_only(Op op) const {
        if(!require_active("predict"))return;
        const auto c=fm17::predict(*active_,op,true);
        head("predict","accepted",prediction_description(op,c));
        field("op",op_name(op));
        std::cout<<",\"has_binding\":"<<boolean(has_binding(op))<<",\"capability\":";
        capability_json(c);
        std::cout<<",\"dispatched\":false,\"receipt\":null}\n";
    }
    void predict_phrase(const std::string& phrase) const {
        if(!require_active("predict"))return;
        Op bound{};
        if(lookup(*active_,phrase,bound)) {
            head("predict","accepted",std::string("已有精確綁定：")+op_zh(bound)+"，唯讀查閱");
            field("command","phrase");
            field("phrase",phrase);
            field("exact_binding",op_name(bound));
            std::cout<<",\"model\":null,\"prediction\":null,\"candidate_authority\":false"
                     <<",\"dispatched\":false,\"receipt\":null,\"activity_wake\":false}\n";
            return;
        }
        model_report("predict",&phrase,"phrase");
    }
    void model_status(bool explain) const {
        model_report("model",nullptr,explain?"explain":"status");
    }
    void ask(const std::string& scope,const std::string& key) {
        if(!require_active("ask"))return;
        const auto b=active_->belief.believe(scope,key);
        head("ask",b.status,b.value.empty()?b.reason:b.value);
        field("input_mode","direct");
        field("scope",scope);
        field("key",key);
        std::cout<<",\"dispatched\":false,\"belief\":";
        belief(b);
        std::cout<<"}\n";
    }
    void recall(){execute_op("recall",Op::RECALL);}
    void why(){execute_op("why",Op::EXPLAIN);}
    void learn(const std::string& id) {
        if(!require_active("learn"))return;
        const auto r=learn_source(*active_,sources_,id);
        head("learn",r.status);
        field("requested_source",id);
        std::cout<<",\"receipt\":";
        receipt_json(r);
        finish_event("manual_source",r.confirmed);
    }
    void goal(const std::string& scope,const std::string& key) {
        if(!require_active("goal"))return;
        if(active_->pending||active_->goal.active){reject("goal","active_or_pending_goal");return;}
        auto candidate=*active_;
        candidate.goal={scope,key,0,true,false};
        if(candidate.logical_bytes()>PRIVATE_LIMIT){reject("goal","private_state_bound");return;}
        active_=std::move(candidate);
        head("goal","accepted");
        finish_event("goal",true);
    }
    void budget(unsigned n) {
        if(!require_active("budget"))return;
        if(!active_->goal.active||active_->goal.used||active_->pending||n>1) {
            reject("budget","goal_inactive_used_or_budget_exceeds_one");
            return;
        }
        const auto previous=active_->goal.budget;
        active_->goal.budget=n;
        head("budget","accepted");
        finish_event("goal_budget",previous!=n);
    }
    void automatic(){execute_op("auto",Op::VERIFY);}
    void stop(){execute_op("stop",Op::STOP);}
    void activity_toggle(bool on) {
        if(!require_active("activity"))return;
        const auto r=set_activity(*active_,on);
        head("activity",r,on?"啟用有限事件喚醒":"暫停自主管理");
        field("command",on?"on":"off");
        const bool run=on&&r=="accepted"&&active_->activity.enabled;
        std::cout<<",\"activity_wake\":"<<boolean(run)<<"}\n"<<std::flush;
        if(run&&std::cout)wake("activity_on");
    }
    void activity_status() const {
        if(!require_active("activity"))return;
        const auto next=decide_next(*active_,ActivityPolicy::FIFO);
        head("activity","accepted","唯讀目前活動狀態；不執行");
        field("command","status");
        std::cout<<",\"preview_only\":true,\"next_preview\":";
        activity_decision_json(next);
        std::cout<<",\"activity_wake\":false}\n";
    }
    void activity_run(unsigned n,bool step) {
        if(!require_active("activity"))return;
        head("activity","accepted","明確有界喚醒");
        field("command",step?"step":"run");
        std::cout<<",\"limit\":"<<n<<",\"activity_wake\":true}\n"<<std::flush;
        if(std::cout)wake(step?"activity_step":"activity_run",n);
    }
    void needs_report() const {
        if(!require_active("needs"))return;
        head("needs","accepted","唯讀已觀測未知需求");
        std::cout<<",\"need_count\":"<<active_->curiosity.needs.size()<<",\"activity_wake\":false}\n";
    }
    void save() {
        if(!require_active("save"))return;
        if(active_->pending){reject("save","pending_action");return;}
        try {
            save_checkpoint(checkpoints_,*active_);
            head("save","accepted");
            std::cout<<"}\n";
        } catch(const std::exception&) {reject("save","checkpoint_save_failed");}
    }
    void close(const char* kind="close") {
        if(!active_) {
            if(std::string_view(kind)=="quit") {
                head(kind,"accepted");
                std::cout<<"}\n";
            } else reject(kind,"individual_not_open");
            return;
        }
        if(active_->pending){reject(kind,"pending_action");return;}
        auto prior=std::move(*active_);
        active_.reset(); // no implicit save or any replay
        head(kind,"accepted");
        closed_state(prior);
        std::cout<<"}\n";
    }
    void help() const {
        head("help","accepted");
        std::cout<<",\"commands\":[\"create A|B [legacy|renewable]\",\"open A|B\",\"status\","
                   "\"teach \\\"<phrase>\\\" OP\",\"correct \\\"<phrase>\\\" OP\","
                   "\"ask \\\"<phrase>\\\"\",\"ask <scope> <key>\",\"<exact raw phrase>\","
                   "\"recall\",\"why\",\"learn <source-id>\",\"goal <scope> <key>\","
                   "\"budget 0|1\",\"auto\",\"stop\",\"curiosity budget 0..4\",\"curiosity on\","
                   "\"resource status\",\"resource grant 1..4\","
                   "\"curiosity off\",\"pending\",\"answer <question-id> OP\",\"decline <question-id>\","
                   "\"cancel <question-id>\",\"experience [last]\",\"learned\",\"capability [OP]\","
                   "\"predict OP\",\"predict \\\"<phrase>\\\"\",\"model status\",\"model explain\","
                   "\"memory status\",\"memory policy K0|K1|K2\",\"memory protect \\\"<phrase>\\\"\",\"memory unprotect \\\"<phrase>\\\"\","
                   "\"activity on\",\"activity off\",\"activity status\",\"activity step\","
                   "\"activity run 1..8\",\"needs\",\"save\",\"close\",\"help\",\"quit\"],"
                   "\"operations\":[\"STATUS\",\"RECALL\",\"EXPLAIN\",\"VERIFY\",\"STOP\"]}\n";
    }
};
bool directory(const char* path) {
    std::error_code ec;
    return fs::is_directory(fs::symlink_status(fs::path(path),ec))&&!ec;
}
int fail(const char* what){std::cerr<<"NC23_INVALID: "<<what<<'\n';return 1;}
} // namespace
int main(int argc,char** argv) {
    const char* sources=nullptr;
    const char* checkpoints=nullptr;
    bool human=false;
    if(argc==3) {
        sources=argv[1];checkpoints=argv[2];
    } else if(argc==4) {
        const std::string_view first=argv[1],last=argv[3];
        if(first=="--human"||first=="--json") {
            human=first=="--human";sources=argv[2];checkpoints=argv[3];
        } else if(last=="--human"||last=="--json") {
            human=last=="--human";sources=argv[1];checkpoints=argv[2];
        }
    }
    if(!sources||!checkpoints||!directory(sources)||!directory(checkpoints))
        return fail("expected trusted sources and dedicated checkpoint directories [--human|--json]");
    // The structured stream is identical in both modes; only human mode
    // adds concise Traditional Chinese diagnostics on stderr.
    std::cout<<std::unitbuf;
    Console c(sources,checkpoints,human);
    char line[1024];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof()&&std::cin.gcount()==0)break;
            std::cin.clear();
            std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            c.syntax();
            continue;
        }
        const auto length=std::cin.gcount()-(std::cin.eof()?0:1);
        if(length<0||std::memchr(line,0,static_cast<std::size_t>(length))) {c.syntax();continue;}
        const std::string raw(line,static_cast<std::size_t>(length));
        if(raw.empty())continue;
        if(!utf8(raw)){c.syntax();continue;}
        const auto command=trim(raw);
        if(command.empty()) {
            c.learned(raw,"raw");
            if(!std::cout)return fail("output failure");
            continue;
        }
        const auto p=command.find_first_of(" \t");
        const auto keyword=command.substr(0,p);
        const auto tail=p==std::string_view::npos?std::string_view{}:trim(command.substr(p+1));
        // Quoted commands preserve every interior byte. Raw fallback below
        // uses the entire untrimmed line; reserved command names win.
        if(keyword=="teach"||keyword=="correct") {
            std::string phrase;
            std::string_view rest;
            Op op{};
            if(!quoted(tail,phrase,rest)||rest.empty()||!parse_op(std::string(rest),op))c.syntax();
            else c.teach(phrase,op,keyword=="correct");
        } else if(keyword=="ask") {
            if(!tail.empty()&&tail.front()=='"') {
                std::string phrase;
                std::string_view rest;
                if(!quoted(tail,phrase,rest)||!rest.empty())c.syntax();
                else c.learned(phrase,"quoted");
            } else {
                std::istringstream in{std::string(tail)};
                std::string scope,key,extra;
                if(!(in>>scope>>key)||in>>extra||!token(scope)||!token(key))c.syntax();
                else c.ask(scope,key);
            }
        } else if(keyword=="create") {
            const auto boundary=tail.find_first_of(" \t");
            const auto id=tail.substr(0,boundary);
            const auto mode=boundary==std::string_view::npos?std::string_view{}:trim(tail.substr(boundary+1));
            if(!token(id)||(!mode.empty()&&mode!="legacy"&&mode!="renewable"))c.syntax();
            else c.create(std::string(id),mode=="renewable");
        } else if(keyword=="open"||keyword=="learn"||keyword=="budget") {
            if(keyword=="budget") {
                if(tail=="0"||tail=="1")c.budget(tail=="1"?1u:0u);
                else c.syntax();
            } else if(!token(tail))c.syntax();
            else if(keyword=="open")c.open(std::string(tail));
            else c.learn(std::string(tail));
        } else if(keyword=="goal") {
            std::istringstream in{std::string(tail)};
            std::string scope,key,extra;
            if(!(in>>scope>>key)||in>>extra||!token(scope)||!token(key))c.syntax();
            else c.goal(scope,key);
        } else if(keyword=="resource") {
            if(tail=="status")c.resource_status();
            else {
                const auto boundary=tail.find_first_of(" \t");
                const auto command=tail.substr(0,boundary);
                const auto arg=boundary==std::string_view::npos?std::string_view{}:trim(tail.substr(boundary+1));
                if(command=="grant")c.resource_grant(arg);
                else c.syntax();
            }
        } else if(keyword=="curiosity") {
            if(tail=="on"||tail=="off")c.curiosity_toggle(tail=="on");
            else {
                std::istringstream in{std::string(tail)};
                std::string name,n,extra;
                if(!(in>>name>>n)||in>>extra||name!="budget"||n.size()!=1||n[0]<'0'||n[0]>'4')c.syntax();
                else c.curiosity_set_budget(static_cast<unsigned>(n[0]-'0'));
            }
        } else if(keyword=="answer"||keyword=="decline"||keyword=="cancel") {
            if(keyword=="answer") {
                std::istringstream in{std::string(tail)};
                std::string id,operation,extra;
                Op op{};
                if(!(in>>id>>operation)||in>>extra||!question_token(id)||!parse_op(operation,op))c.syntax();
                else c.respond_question(id,"answer",op);
            } else if(!question_token(tail))c.syntax();
            else c.respond_question(std::string(tail),std::string(keyword));
        } else if(keyword=="activity") {
            if(tail=="on"||tail=="off")c.activity_toggle(tail=="on");
            else if(tail=="status")c.activity_status();
            else if(tail=="step")c.activity_run(1,true);
            else {
                std::istringstream in{std::string(tail)};
                std::string verb,n,extra;
                if(!(in>>verb>>n)||in>>extra||verb!="run"||n.size()!=1||n[0]<'1'||n[0]>'8')c.syntax();
                else c.activity_run(static_cast<unsigned>(n[0]-'0'),false);
            }
        } else if(keyword=="needs") {
            if(tail.empty())c.needs_report();
            else c.syntax();
        } else if(keyword=="pending") {
            if(!tail.empty())c.syntax();
            else c.pending_question();
        } else if(keyword=="experience") {
            if(tail.empty()||tail=="last")c.experience_report(tail=="last");
            else c.syntax();
        } else if(keyword=="learned") {
            if(tail.empty())c.learned_list();
            else c.syntax();
        } else if(keyword=="capability") {
            if(tail.empty())c.capability_report(std::nullopt);
            else {
                Op op{};
                if(parse_op(std::string(tail),op))c.capability_report(op);
                else c.syntax();
            }
        } else if(keyword=="predict") {
            if(!tail.empty()&&tail.front()=='"') {
                std::string phrase;
                std::string_view rest;
                if(!quoted(tail,phrase,rest)||!rest.empty())c.syntax();
                else c.predict_phrase(phrase);
            } else {
                Op op{};
                if(parse_op(std::string(tail),op))c.predict_only(op);
                else c.syntax();
            }
        } else if(keyword=="model") {
            if(tail=="status"||tail=="explain")c.model_status(tail=="explain");
            else c.syntax();
        } else if(keyword=="memory") {
            if(tail=="status")c.memory_status();
            else {
                const auto boundary=tail.find_first_of(" \t");
                const auto command=tail.substr(0,boundary);
                const auto arg=boundary==std::string_view::npos?std::string_view{}:trim(tail.substr(boundary+1));
                if(command=="policy") {
                    if(arg=="K0")c.memory_policy(MemoryPolicy::K0);
                    else if(arg=="K1")c.memory_policy(MemoryPolicy::K1);
                    else if(arg=="K2")c.memory_policy(MemoryPolicy::K2);
                    else c.syntax();
                } else if(command=="protect"||command=="unprotect") {
                    std::string phrase;
                    std::string_view rest;
                    if(!quoted(arg,phrase,rest)||!rest.empty())c.syntax();
                    else c.memory_protection(phrase,command=="protect");
                } else c.syntax();
            }
        } else if(keyword=="status"||keyword=="recall"||keyword=="why"||keyword=="auto"||
                  keyword=="stop"||keyword=="save"||keyword=="close"||keyword=="help"||keyword=="quit") {
            if(!tail.empty())c.syntax();
            else if(keyword=="status")c.status();
            else if(keyword=="recall")c.recall();
            else if(keyword=="why")c.why();
            else if(keyword=="auto")c.automatic();
            else if(keyword=="stop")c.stop();
            else if(keyword=="save")c.save();
            else if(keyword=="close")c.close();
            else if(keyword=="help")c.help();
            else {c.close("quit");break;}
        } else {
            c.learned(raw,"raw");
        }
        if(!std::cout)return fail("output failure");
    }
    return std::cout?0:fail("output failure");
}
