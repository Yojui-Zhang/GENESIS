#include "individual.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace fm17 {
namespace detail { void trim_autobiography(IndividualSession&,std::size_t); bool valid_memory_policy(MemoryPolicy) noexcept; bool valid_memory(const IndividualSession&) noexcept; }
namespace {
constexpr std::size_t phrase_limit=256,reason_limit=2048;
// Exact byte identity; validation only, never lowercase, trim, segment,
// infer synonyms, infer a function, or normalize Unicode.
bool text_ok(std::string_view s,std::size_t limit,bool empty_ok=false) {
    if((s.empty()&&!empty_ok)||s.size()>limit)return false;
    for(std::size_t i=0;i<s.size();){
        const auto c=static_cast<unsigned char>(s[i++]);
        std::uint32_t cp=0,min=0;unsigned more=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&0x1f;min=0x80;more=1;}
        else if(c>=0xe0&&c<=0xef){cp=c&0x0f;min=0x800;more=2;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;min=0x10000;more=3;}
        else return false;
        if(more>s.size()-i)return false;
        for(unsigned j=0;j<more;++j){
            const auto d=static_cast<unsigned char>(s[i++]);
            if((d&0xc0)!=0x80)return false;
            cp=(cp<<6)|(d&0x3f);
        }
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<0x20||
           (cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
bool valid_op(Op op){
    return op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN||op==Op::VERIFY||op==Op::STOP;
}
std::string safe_reason(const std::string& value,const char* fallback){
    return text_ok(value,reason_limit)?value:std::string(fallback);
}
// Existing qualified source transport metadata only, not claim values,
// predecessor edges, answer labels, source bytes or instruction phrases.
// Its sole purpose here is to reject duplicate acquisition before I/O;
// actual source authentication remains nc15::acquire / NC16 router.
struct Source {const char* id;const char* handle;const char* reference;const char* revision;};
constexpr std::array<Source,5> known_sources{{
    {"AL12","H01","docs/ARCHITECTURE_LOCK.md","85942a6b5da4277f279688750b3c57ec00accc86"},
    {"AL13","H02","docs/ARCHITECTURE_LOCK.md","5e5b5ce5a9ae1b7d5716578bbb256d53c4206320"},
    {"AL13C","H03","docs/ARCHITECTURE_LOCK.md","a1583544cc963d719d1c5c9cf467efc3ef05c8b7"},
    {"AL14","H04","docs/ARCHITECTURE_LOCK.md","84bdae1c01d192e359b5934386b651e1001d9bbe"},
    {"PLAN14","H05","PROJECT_PLAN.md","84bdae1c01d192e359b5934386b651e1001d9bbe"}
}};
const Source* source_id(const std::string& id){
    const auto i=std::find_if(known_sources.begin(),known_sources.end(),[&](const Source& s){return id==s.id;});
    return i==known_sources.end()?nullptr:&*i;
}
const Source* source_handle(const std::string& handle){
    const auto i=std::find_if(known_sources.begin(),known_sources.end(),[&](const Source& s){return handle==s.handle;});
    return i==known_sources.end()?nullptr:&*i;
}
bool known_ref(const IndividualSession& s,const Source& identity){
    const auto rows=s.belief.inspected();
    return std::any_of(rows.begin(),rows.end(),[&](const nc15::Evidence& r){
        return r.source_reference==identity.reference&&r.source_revision==identity.revision;
    });
}
bool admissible(const IndividualSession& s){
    return valid_identity(s.identity)&&!s.pending&&s.bindings.size()<=MAX_BINDINGS&&
           s.experiences.size()<=MAX_EXPERIENCES&&s.logical_bytes()<=PRIVATE_LIMIT&&
           s.goal.budget<=1&&detail::valid_memory(s);
}
bool passive(Op op){return op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN;}
std::size_t victim_index(const IndividualSession& s){
    if(s.bindings.size()!=MAX_BINDINGS||s.memory_policy==MemoryPolicy::K0)return s.bindings.size();
    std::size_t result=s.bindings.size();
    for(std::size_t i=0;i<s.bindings.size();++i){
        const auto& b=s.bindings[i];
        if(!passive(b.op)||b.protected_binding||
           (!s.curiosity.pending_id.empty()&&b.phrase==s.curiosity.pending_phrase))continue;
        if(result==s.bindings.size()||(s.memory_policy==MemoryPolicy::K2&&b.last_used<s.bindings[result].last_used))result=i;
    }
    return result; // K1 admission order; K2 zero=never used, stable admission ties
}
bool stage_new_binding(IndividualSession& candidate,const std::string& phrase,Op op){
    if(candidate.bindings.size()>=MAX_BINDINGS){
        // Automatic replacement is passive on both sides. An explicit
        // sensitive mapping can only enter free space or be corrected.
        if(!passive(op))return false;
        const auto index=victim_index(candidate);
        if(index==candidate.bindings.size())return false;
        candidate.bindings.erase(candidate.bindings.begin()+static_cast<std::ptrdiff_t>(index));
    }
    candidate.bindings.push_back({phrase,op});
    detail::trim_autobiography(candidate,0);
    return detail::valid_memory(candidate)&&candidate.logical_bytes()<=PRIVATE_LIMIT;
}
bool has_effect_room(const IndividualSession& s){
    return s.experiences.size()<MAX_EXPERIENCES&&s.sequence<std::numeric_limits<unsigned>::max();
}
void verify_bundle(const nc15::Bundle& b,const Source& source,unsigned order){
    if(b.id!=source.id||b.records.size()!=1||!b.records.front().eligible||
       b.records.front().source_reference!=source.reference||
       b.records.front().source_revision!=source.revision||
       b.records.front().observed_order!=order)
        throw std::runtime_error("qualified source identity or receipt mismatch");
}
Receipt receipt(std::string status,std::string operation,std::string detail,bool confirmed=false){
    Receipt r;r.status=std::move(status);r.operation=std::move(operation);r.detail=std::move(detail);r.confirmed=confirmed;return r;
}
void views(Receipt& r,const nc15::BeliefView& before,const nc15::BeliefView& after){
    r.before_status=before.status;r.before_value=before.value;r.after_status=after.status;r.after_value=after.value;
}
void goal_view(Receipt& r,const IndividualSession& s){
    if(!s.goal.scope.empty()&&!s.goal.key.empty()){
        const auto b=s.belief.believe(s.goal.scope,s.goal.key);views(r,b,b);
    }
}
std::string describe(const nc15::BeliefView& b){
    return b.status+(b.value.empty()?std::string{}:" ("+b.value+")");
}
std::string acquired_detail(const nc15::Evidence& e,const nc15::BeliefView& before,const nc15::BeliefView& after,const std::string& transport){
    return "verified source "+transport+" "+e.source_reference+"@"+e.source_revision+" SHA256="+e.source_digest+
           "; "+e.effective_scope+"/"+e.claim_key+" "+describe(before)+" -> "+describe(after);
}
void finish_reason(IndividualSession& candidate,const std::string& reason){
    candidate.last_reason=safe_reason(reason,"actual operation outcome; detailed reason outside private bound");
    detail::trim_autobiography(candidate,0);
    if(candidate.logical_bytes()>PRIVATE_LIMIT)throw std::runtime_error("private session capacity exceeded");
}
void remember_effect(IndividualSession& candidate,const std::string& name,const std::string& text){
    detail::trim_autobiography(candidate,sizeof(Experience)+name.size()+1+std::string("confirmed").size()+1+text.size()+1);
    remember(candidate,name,"confirmed",text);
}
// Failure after verified dispatch may consume budget, but never changes
// a belief or manufactures a successful own receipt. Keep bounded reason
// when possible; returned receipt always records the actual failure.
void preserve_failure(IndividualSession& s,const std::string& reason){
    auto bounded=safe_reason(reason,"actual acquisition failed; no verified effect retained");
    const auto previous=s.last_reason;
    s.last_reason=std::move(bounded);
    if(s.logical_bytes()>PRIVATE_LIMIT)s.last_reason=previous;
}
} // namespace

std::string op_name(Op op){
    switch(op){
        case Op::STATUS:return "STATUS";
        case Op::RECALL:return "RECALL";
        case Op::EXPLAIN:return "EXPLAIN";
        case Op::VERIFY:return "VERIFY";
        case Op::STOP:return "STOP";
    }
    return "UNKNOWN";
}
bool parse_op(const std::string& text,Op& result){
    for(const auto op:{Op::STATUS,Op::RECALL,Op::EXPLAIN,Op::VERIFY,Op::STOP})if(text==op_name(op)){
        result=op;return true;
    }
    return false;
}
std::string memory_policy_name(MemoryPolicy policy){
    switch(policy){case MemoryPolicy::K0:return "K0";case MemoryPolicy::K1:return "K1";case MemoryPolicy::K2:return "K2";}
    return "UNKNOWN";
}
std::string set_memory_policy(IndividualSession& s,MemoryPolicy policy){
    if(!admissible(s)||!detail::valid_memory_policy(policy))return "rejected";
    s.memory_policy=policy;return "accepted";
}
std::string set_memory_protection(IndividualSession& s,const std::string& phrase,bool protect){
    if(!admissible(s)||!text_ok(phrase,phrase_limit)||phrase.find_first_not_of(' ')==std::string::npos)return "rejected";
    const auto found=std::find_if(s.bindings.begin(),s.bindings.end(),[&](const Binding& b){return b.phrase==phrase;});
    if(found==s.bindings.end())return "rejected";
    found->protected_binding=protect;return "accepted";
}
std::string memory_victim(const IndividualSession& s){
    if(!admissible(s))return {};
    const auto index=victim_index(s);
    return index==s.bindings.size()?std::string{}:s.bindings[index].phrase;
}
bool memory_can_learn(const IndividualSession& s,const std::string& phrase){
    if(!admissible(s)||!text_ok(phrase,phrase_limit)||phrase.find_first_not_of(' ')==std::string::npos)return false;
    if(std::any_of(s.bindings.begin(),s.bindings.end(),[&](const Binding& b){return b.phrase==phrase;}))return false;
    // Forecast uses the same admission logic in an ephemeral copy. Op is
    // a possible passive answer, not a guessed label, new fact, or promise
    // that an incoming sensitive operation could replace a full binding.
    auto candidate=s;
    return stage_new_binding(candidate,phrase,Op::STATUS);
}
std::string teach(IndividualSession& s,const std::string& phrase,Op op,bool correction){
    if(!admissible(s)||!text_ok(phrase,phrase_limit)||phrase.find_first_not_of(' ')==std::string::npos||!valid_op(op))return "rejected";
    auto existing=std::find_if(s.bindings.begin(),s.bindings.end(),[&](const Binding& b){return b.phrase==phrase;});
    if(existing!=s.bindings.end()){
        if(existing->op==op)return "unchanged";
        if(!correction)return "conflict";
        // The exact correction is a learning summary, not a confirmed
        // source/world effect. New mapping has its own fresh use counters.
        auto next=s;const auto position=static_cast<std::size_t>(existing-s.bindings.begin());
        const auto old=next.bindings[position].op;
        next.bindings[position].op=op;
        next.bindings[position].uses=0;next.bindings[position].successes=0;next.bindings[position].unresolved=0;
        record_correction(next,phrase,old,op);
        detail::trim_autobiography(next,0);
        if(next.logical_bytes()>PRIVATE_LIMIT)return "rejected";
        s=std::move(next);return "accepted";
    }
    if(correction)return "rejected";
    auto candidate=s;
    if(!stage_new_binding(candidate,phrase,op))return "rejected";
    s=std::move(candidate);return "accepted";
}
bool lookup(const IndividualSession& s,const std::string& phrase,Op& op){
    if(!text_ok(phrase,phrase_limit)||phrase.find_first_not_of(' ')==std::string::npos)return false;
    const auto p=std::find_if(s.bindings.begin(),s.bindings.end(),[&](const Binding& b){return b.phrase==phrase;});
    if(p==s.bindings.end()||!valid_op(p->op))return false;
    op=p->op;return true;
}
Receipt learn_source(IndividualSession& s,const std::string& directory,const std::string& id){
    constexpr const char* name="LEARN_SOURCE";
    const auto* source=source_id(id);
    if(!admissible(s)||!source||!has_effect_room(s)||s.evidence_order==std::numeric_limits<unsigned>::max())
        return receipt("rejected",name,"invalid session, source not allowlisted, or private experience capacity reached");
    if(known_ref(s,*source))return receipt("rejected",name,"exact source reference already observed; no acquisition repeated");
    auto candidate=s;const auto order=s.evidence_order+1;
    s.pending=true;
    try{
        const auto b=nc15::acquire(directory,id,order);s.pending=false;
        verify_bundle(b,*source,order);
        const auto& e=b.records.front();
        const auto before=candidate.belief.believe(e.effective_scope,e.claim_key);
        candidate.belief.learn(b);candidate.evidence_order=order;
        const auto after=candidate.belief.believe(e.effective_scope,e.claim_key);
        const auto detail=acquired_detail(e,before,after,id);
        finish_reason(candidate,detail);
        remember_effect(candidate,name,detail);
        if(candidate.logical_bytes()>PRIVATE_LIMIT)throw std::runtime_error("private session capacity exceeded");
        auto r=receipt("accepted",name,detail,true);r.source_id=id;views(r,before,after);
        s=std::move(candidate);return r;
    }catch(const std::exception& ex){
        s.pending=false;
        const auto why=safe_reason(std::string("actual source operation failed: ")+ex.what(),"actual source operation failed; no verified effect retained");
        preserve_failure(s,why);
        auto r=receipt("failed",name,why);r.source_id=id;return r;
    }
}
Receipt execute(IndividualSession& s,Op op,const std::string& directory,const Commit& commit){
    const auto name=op_name(op);
    if(!admissible(s)||!valid_op(op))return receipt("rejected",name,"invalid or pending individual session");
    if(op==Op::STATUS){
        auto r=receipt("accepted",name,"identity="+s.identity+"; bindings="+std::to_string(s.bindings.size())+
            "; experiences="+std::to_string(s.experiences.size())+"; sequence="+std::to_string(s.sequence)+
            "; source_receipts="+std::to_string(s.evidence_order)+"; goal_active="+(s.goal.active?"true":"false")+
            "; goal_used="+(s.goal.used?"true":"false")+"; budget="+std::to_string(s.goal.budget)+
            "; private_bytes="+std::to_string(s.logical_bytes()));goal_view(r,s);return r;
    }
    if(op==Op::RECALL){
        const auto last=std::find_if(s.experiences.rbegin(),s.experiences.rend(),[](const Experience& e){return e.outcome=="confirmed";});
        if(last==s.experiences.rend()){
            const auto learning=recall_learning(s);
            if(learning.empty())return receipt("unknown",name,"no confirmed own experience or retained learning summary");
            return receipt("accepted",name,"actual own learning summary (not confirmed effect): "+learning);
        }
        return receipt("accepted",name,"sequence="+std::to_string(last->sequence)+"; operation="+last->operation+
                       "; outcome="+last->outcome+"; detail="+last->detail);
    }
    if(op==Op::EXPLAIN){
        const auto reason=s.last_reason.empty()?explain_learning(s):s.last_reason;
        if(reason.empty())return receipt("unknown",name,"no recorded own effect or learning reason");
        auto r=receipt("accepted",name,s.last_reason.empty()?"actual own learning reason (not confirmed effect): "+reason:reason);
        goal_view(r,s);return r;
    }
    if(op==Op::STOP){
        if(!s.goal.active||!has_effect_room(s))return receipt("rejected",name,"no active goal or private experience capacity reached");
        auto candidate=s;candidate.goal.active=false;
        const std::string detail="stopped active goal "+s.goal.scope+"/"+s.goal.key+"; no source operation";
        try{
            finish_reason(candidate,detail);remember_effect(candidate,name,detail);
            if(candidate.logical_bytes()>PRIVATE_LIMIT)throw std::runtime_error("private session capacity exceeded");
            auto r=receipt("accepted",name,detail,true);goal_view(r,candidate);s=std::move(candidate);return r;
        }catch(const std::exception&){return receipt("rejected",name,"stop effect not committed within private state bound");}
    }
    // VERIFY only: own currently active one-shot goal, not a new goal,
    // autonomous process, model, external lookup or replay on restore.
    const auto reject=[&](const char* reason){auto r=receipt("rejected",name,reason);goal_view(r,s);return r;};
    if(!s.goal.active||s.goal.scope.empty()||s.goal.key.empty())return reject("no active scoped goal");
    if(s.goal.used)return reject("goal already used; no repeated verification");
    if(s.goal.budget==0)return reject("goal budget exhausted; no verification");
    const auto before=s.belief.believe(s.goal.scope,s.goal.key);
    const auto menu=nc16::catalogue();const auto d=nc16::decide(s.belief,s.goal.scope,s.goal.key,menu,s.goal.budget);
    if(d.action!="ACQUIRE"){
        if(!d.handle.empty()||(d.action!="ANSWER"&&d.action!="ABSTAIN"&&d.action!="STOP"))return reject("invalid inquiry decision");
        auto candidate=s;candidate.goal.used=true;
        const auto detail=safe_reason(d.need.status+": "+d.reason,"bounded decision returned no acquisition");
        try{finish_reason(candidate,detail);}catch(const std::exception&){return reject("decision reason exceeds private state bound");}
        const auto status=d.action=="ANSWER"&&before.status=="supported"?"accepted":"abstained";
        auto r=receipt(status,name,detail);views(r,before,before);s=std::move(candidate);return r;
    }
    const auto entry=std::find_if(menu.begin(),menu.end(),[&](const nc16::CatalogueEntry& m){return m.handle==d.handle;});
    const auto* source=source_handle(d.handle);
    if(entry==menu.end()||!source||!entry->available||entry->document_scope!=s.goal.scope||
       !entry->acquisition_cost||entry->acquisition_cost>s.goal.budget||known_ref(s,*source)||
       !has_effect_room(s)||s.evidence_order==std::numeric_limits<unsigned>::max())return reject("selected source is not a lawful new bounded acquisition");
    const auto cost=entry->acquisition_cost;
    auto candidate=s;candidate.goal.used=true;candidate.goal.budget-=cost;
    const auto order=s.evidence_order+1;
    // The callback commits/flushes the actual prospective decision. No
    // selected source I/O occurs if this commitment is absent or fails.
    if(!commit)return reject("prospective operation commitment unavailable");
    try{if(!commit(d,before,s.goal.budget))return reject("prospective operation not committed");}
    catch(const std::exception&){return reject("prospective commitment failed; no acquisition");}
    s.pending=true;
    try{
        const auto b=nc16::acquire_handle(directory,d.handle,order);s.pending=false;
        verify_bundle(b,*source,order);
        const auto& e=b.records.front();
        if(e.effective_scope!=s.goal.scope||e.claim_key!=s.goal.key)throw std::runtime_error("acquired source returned different goal scope");
        candidate.belief.learn(b);candidate.evidence_order=order;
        const auto after=candidate.belief.believe(candidate.goal.scope,candidate.goal.key);
        const auto detail=acquired_detail(e,before,after,b.id);
        finish_reason(candidate,d.need.status+": "+d.reason+"; "+detail);
        remember_effect(candidate,name,detail);
        if(candidate.logical_bytes()>PRIVATE_LIMIT)throw std::runtime_error("private session capacity exceeded");
        auto r=receipt("accepted",name,detail,true);r.handle=d.handle;r.source_id=b.id;r.cost=cost;views(r,before,after);
        s=std::move(candidate);return r;
    }catch(const std::exception& ex){
        s.pending=false;s.goal.used=true;s.goal.budget-=cost;
        const auto why=safe_reason(std::string("committed acquisition failed: ")+ex.what(),"committed acquisition failed; no verified effect retained");
        preserve_failure(s,why);
        auto r=receipt("failed",name,why);r.handle=d.handle;r.cost=cost;views(r,before,before);return r;
    }
}
} // namespace fm17
