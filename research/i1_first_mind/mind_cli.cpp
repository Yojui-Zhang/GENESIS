// NC18 same unified local individual CLI with bounded teaching requests.
// Exact learned phrases only; all
// actions invoke the shared in-session functional lane, with no old CLI
// chaining, external network/model, free path command or restore replay.
#include "individual.hpp"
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
void curiosity_json(const CuriosityState& c) {
    std::cout<<"{\"enabled\":"<<boolean(c.enabled)<<",\"remaining\":"<<c.remaining
             <<",\"spent\":"<<c.spent<<",\"observation\":"<<c.observation<<",\"serial\":"<<c.serial;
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
        std::cout<<",\"seen\":"<<n.seen<<",\"last_seen\":"<<n.last_seen<<'}';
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
void state_fields(const IndividualSession& s) {
    field("identity",s.identity);
    std::cout<<",\"sequence\":"<<s.sequence<<",\"evidence_order\":"<<s.evidence_order
             <<",\"logical_bytes\":"<<s.logical_bytes()<<",\"pending\":"<<boolean(s.pending)
             <<",\"bindings\":[";
    for(std::size_t i=0;i<s.bindings.size();++i) {
        if(i)std::cout<<',';
        const auto& b=s.bindings[i];
        std::cout<<"{\"phrase\":";
        text(b.phrase);
        field("op",op_name(b.op));
        std::cout<<'}';
    }
    std::cout<<"],\"experience_count\":"<<s.experiences.size()<<",\"experiences\":[";
    for(std::size_t i=0;i<s.experiences.size();++i) {
        if(i)std::cout<<',';
        const auto& e=s.experiences[i];
        std::cout<<"{\"sequence\":"<<e.sequence;
        field("operation",e.operation);
        field("outcome",e.outcome);
        field("detail",e.detail);
        std::cout<<'}';
    }
    std::cout<<"],\"goal\":";
    goal_json(s.goal);
    field("last_reason",s.last_reason,true);
    std::cout<<",\"known_sources\":";
    records(s.belief.inspected());
    std::cout<<",\"curiosity\":";
    curiosity_json(s.curiosity);
}
void closed_state(const IndividualSession& s) {
    std::cout<<",\"closed_state\":{\"open\":false";
    state_fields(s);
    std::cout<<'}';
}
class Console {
    const std::string sources_,checkpoints_;
    std::optional<IndividualSession> active_;
    void head(const char* kind,const std::string& status) const {
        std::cout<<"{\"kind\":";
        text(kind);
        field("status",status);
        std::cout<<",\"open\":"<<boolean(active_.has_value())<<",\"global_current_claim\":false";
        if(active_)state_fields(*active_);
        else std::cout<<",\"identity\":null,\"sequence\":null,\"evidence_order\":null,\"logical_bytes\":null";
    }
    void reject(const char* kind,const char* reason) const {
        head(kind,"rejected");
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
    void execute_op(const char* kind,Op op,std::string_view phrase={},const char* mode="direct",
                    const LearningDecision* learning=nullptr) {
        if(!require_active(kind))return;
        const auto r=execute(*active_,op,sources_,
            [&](const InquiryDecision& d,const BeliefView& b,unsigned budget) {
                return commit(kind,phrase,d,b,budget);
            });
        head(kind,r.status);
        field("input_mode",mode);
        field("phrase",phrase,true);
        std::cout<<",\"dispatched\":true,\"receipt\":";
        receipt_json(r);
        if(learning) {
            std::cout<<",\"learning_decision\":";
            learning_json(*learning);
        }
        std::cout<<"}\n";
    }
public:
    Console(const std::string& sources,const std::string& checkpoints):sources_(sources),checkpoints_(checkpoints){}
    void syntax() const {reject("error","command_syntax");}
    void create(const std::string& id) {
        if(active_||!identity(id)||!valid_identity(id)){reject("create","close_or_valid_identity_required");return;}
        std::error_code ec;
        const auto path=fs::path(checkpoints_)/(id+".fm17");
        const auto old=fs::symlink_status(path,ec);
        // A corrupt, symlink, directory or valid existing checkpoint is
        // never overwritten by create in the dedicated single-session dir.
        if(old.type()!=fs::file_type::not_found){reject("create","checkpoint_exists_or_unavailable");return;}
        try {
            auto blank=create_individual(id);
            start_curiosity_session(blank,fresh_epoch());
            save_checkpoint(checkpoints_,blank);
            active_=std::move(blank);
            head("create","accepted");
            field("requested_identity",id);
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
        const auto result=fm17::teach(*active_,phrase,op,correction);
        head(kind,result);
        field("phrase",phrase);
        field("op",op_name(op));
        std::cout<<",\"correction\":"<<boolean(correction)<<"}\n";
    }
    void learned(const std::string& phrase,const char* mode) {
        if(!require_active("ask"))return;
        const auto d=encounter(*active_,phrase,LearningPolicy::RESERVE);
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
            head("ask","unknown");
        } else {
            head("ask","rejected");
            field("reason","invalid_learning_action");
        }
        field("input_mode",mode);
        field("phrase",phrase);
        std::cout<<",\"dispatched\":false,\"receipt\":null,\"learning_decision\":";
        learning_json(d);
        std::cout<<"}\n";
    }
    void curiosity_toggle(bool on) {
        if(!require_active("curiosity"))return;
        const auto result=curiosity_enable(*active_,on);
        head("curiosity",result);
        field("command",on?"on":"off");
        std::cout<<"}\n";
    }
    void curiosity_set_budget(unsigned n) {
        if(!require_active("curiosity"))return;
        const auto result=curiosity_budget(*active_,n);
        head("curiosity",result);
        field("command","budget");
        std::cout<<",\"requested_budget\":"<<n<<"}\n";
    }
    void pending_question() const {
        if(!require_active("pending"))return;
        head("pending","accepted");
        field("active_question_id",active_->curiosity.pending_id,true);
        std::cout<<"}\n";
    }
    void respond_question(const std::string& id,const std::string& action,Op op=Op::STATUS) {
        if(!require_active(action.c_str()))return;
        const auto result=respond(*active_,id,action,op);
        head(action.c_str(),result);
        field("question_id",id);
        field("op",action=="answer"?op_name(op):std::string{},true);
        // A response can update only the binding/question state. It must
        // not dispatch the phrase, execute the operation, or fake a receipt.
        std::cout<<",\"dispatched\":false,\"receipt\":null}\n";
    }
    void ask(const std::string& scope,const std::string& key) {
        if(!require_active("ask"))return;
        const auto b=active_->belief.believe(scope,key);
        head("ask",b.status);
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
        std::cout<<"}\n";
    }
    void goal(const std::string& scope,const std::string& key) {
        if(!require_active("goal"))return;
        if(active_->pending||active_->goal.active){reject("goal","active_or_pending_goal");return;}
        auto candidate=*active_;
        candidate.goal={scope,key,0,true,false};
        if(candidate.logical_bytes()>PRIVATE_LIMIT){reject("goal","private_state_bound");return;}
        active_=std::move(candidate);
        head("goal","accepted");
        std::cout<<"}\n";
    }
    void budget(unsigned n) {
        if(!require_active("budget"))return;
        if(!active_->goal.active||active_->goal.used||active_->pending||n>1) {
            reject("budget","goal_inactive_used_or_budget_exceeds_one");
            return;
        }
        active_->goal.budget=n;
        head("budget","accepted");
        std::cout<<"}\n";
    }
    void automatic(){execute_op("auto",Op::VERIFY);}
    void stop(){execute_op("stop",Op::STOP);}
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
        std::cout<<",\"commands\":[\"create A|B\",\"open A|B\",\"status\","
                   "\"teach \\\"<phrase>\\\" OP\",\"correct \\\"<phrase>\\\" OP\","
                   "\"ask \\\"<phrase>\\\"\",\"ask <scope> <key>\",\"<exact raw phrase>\","
                   "\"recall\",\"why\",\"learn <source-id>\",\"goal <scope> <key>\","
                   "\"budget 0|1\",\"auto\",\"stop\",\"curiosity budget 0..4\",\"curiosity on\","
                   "\"curiosity off\",\"pending\",\"answer <question-id> OP\",\"decline <question-id>\","
                   "\"cancel <question-id>\",\"save\",\"close\",\"help\",\"quit\"],"
                   "\"operations\":[\"STATUS\",\"RECALL\",\"EXPLAIN\",\"VERIFY\",\"STOP\"]}\n";
    }
};
bool directory(const char* path) {
    std::error_code ec;
    return fs::is_directory(fs::symlink_status(fs::path(path),ec))&&!ec;
}
int fail(const char* what){std::cerr<<"NC18_INVALID: "<<what<<'\n';return 1;}
} // namespace
int main(int argc,char** argv) {
    if(argc!=3||!directory(argv[1])||!directory(argv[2]))return fail("expected trusted sources and dedicated checkpoint directories");
    // Live operator receives every complete JSONL response without
    // waiting for a pipe to fill, including dynamically created IDs.
    std::cout<<std::unitbuf;
    Console c(argv[1],argv[2]);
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
        } else if(keyword=="create"||keyword=="open"||keyword=="learn"||keyword=="budget") {
            if(keyword=="budget") {
                if(tail=="0"||tail=="1")c.budget(tail=="1"?1u:0u);
                else c.syntax();
            } else if(!token(tail))c.syntax();
            else if(keyword=="create")c.create(std::string(tail));
            else if(keyword=="open")c.open(std::string(tail));
            else c.learn(std::string(tail));
        } else if(keyword=="goal") {
            std::istringstream in{std::string(tail)};
            std::string scope,key,extra;
            if(!(in>>scope>>key)||in>>extra||!token(scope)||!token(key))c.syntax();
            else c.goal(scope,key);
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
        } else if(keyword=="pending") {
            if(!tail.empty())c.syntax();
            else c.pending_question();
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
