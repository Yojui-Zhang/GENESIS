// NC16 native active information-gap acquisition. Only public catalogue
// entries reach decide(). A flushed decision precedes the actual router.
#include "inquiry.hpp"
#include <array>
#include <cstring>
#include <exception>
#include <filesystem>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>

namespace {
using namespace nc15;
using namespace nc16;
namespace fs=std::filesystem;
constexpr unsigned max_manual_and_auto=8,max_auto=1;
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
bool source_id(std::string_view id) noexcept {
    constexpr std::array<std::string_view,5> ids{"AL12","AL13","AL13C","AL14","PLAN14"};
    for(auto known:ids)if(known==id)return true;
    return false;
}
bool token(std::string_view s) noexcept {
    if(s.empty()||s.size()>64)return false;
    for(char c:s) {
        if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;
    }
    return true;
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
void view(const BeliefView& b) {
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
    std::cout<<"}";
    field("action",d.action);
    field("handle",d.handle,true);
    field("reason",d.reason);
    std::cout<<'}';
}
struct GoalState {
    std::string scope,key,prior_status,prior_value;
    std::optional<InquiryDecision> committed;
    unsigned budget{},budget_before{},cost{};
    bool active{},auto_used{},acquired{};
    std::size_t logical_bytes() const noexcept {
        // Fixed object and exact logical strings; no capacity/RSS claim.
        std::size_t n=sizeof(GoalState)+scope.size()+key.size()+prior_status.size()+prior_value.size()+4;
        if(committed) {
            const auto& d=*committed;
            n+=d.need.status.size()+d.need.missing_version.size()+d.need.reason.size()+
               d.action.size()+d.handle.size()+d.reason.size()+6;
        }
        return n;
    }
};
static_assert(sizeof(GoalState)<=1024,"bounded native goal object");
class Session {
    const std::string directory_;
    const Catalogue menu_; // public external menu, not a private belief
    Actor actor_;
    GoalState goal_{};
    unsigned acquisitions_{},auto_acquisitions_{};
    bool opened_{},fault_{};
    std::size_t goal_bytes() const noexcept {
        return goal_.logical_bytes()+sizeof(acquisitions_)+sizeof(auto_acquisitions_)+sizeof(opened_)+sizeof(fault_);
    }
    bool within_budget() const {
        return goal_bytes()<=1024&&actor_.logical_bytes()+goal_bytes()<=16384;
    }
    void head(const char* kind,const char* status="accepted") const {
        const auto private_bytes=actor_.logical_bytes();
        const auto added=goal_bytes();
        std::cout<<"{\"kind\":\""<<kind<<"\",\"status\":\""<<status
                 <<"\",\"acquisitions\":"<<acquisitions_<<",\"auto_acquisitions\":"<<auto_acquisitions_
                 <<",\"distinct_refs\":"<<actor_.inspected().size()<<",\"actor_logical_bytes\":"<<private_bytes
                 <<",\"goal_logical_bytes\":"<<added<<",\"total_logical_bytes\":"<<private_bytes+added
                 <<",\"global_current_claim\":false";
    }
    void reject(const char* kind,const char* why) const {
        head(kind,"rejected");
        field("reason",why);
        std::cout<<"}\n";
    }
    void fail(const char* kind,const char* why) {
        fault_=true;
        head(kind,"fault");
        field("reason",why);
        std::cout<<",\"remaining_budget\":"<<goal_.budget<<"}\n";
    }
    void goal_fields() const {
        field("scope",goal_.scope,true);
        field("key",goal_.key,true);
        std::cout<<",\"active\":"<<boolean(goal_.active)<<",\"remaining_budget\":"<<goal_.budget
                 <<",\"auto_used\":"<<boolean(goal_.auto_used);
    }
    const CatalogueEntry* selected(const InquiryDecision& d) const noexcept {
        const CatalogueEntry* result=nullptr;
        for(const auto& e:menu_) {
            if(e.handle==d.handle) {
                if(result)return nullptr;
                result=&e;
            }
        }
        return result;
    }
    void auto_result(const Bundle* actual) {
        const auto after=actor_.believe(goal_.scope,goal_.key);
        const auto post=decide(actor_,goal_.scope,goal_.key,menu_,goal_.budget);
        head("auto_result");
        goal_fields();
        std::cout<<",\"acquisition_attempted\":"<<boolean(goal_.cost!=0)
                 <<",\"acquisition_succeeded\":"<<boolean(actual!=nullptr)<<",\"bundle\":";
        if(actual)text(actual->id);
        else std::cout<<"null";
        std::cout<<",\"acquired_records\":";
        if(actual)records(actual->records);
        else std::cout<<"[]";
        std::cout<<",\"post_belief\":";
        view(after);
        std::cout<<",\"post_decision\":";
        decision(post); // read-only evaluation; never routes a second query
        std::cout<<"}\n";
    }
public:
    explicit Session(const std::string& path):directory_(path),menu_(catalogue()){}
    bool failed() const noexcept{return fault_;}
    void syntax() const {reject("error","command_syntax");}
    void open() {
        if(opened_){reject("open","already_open");return;}
        opened_=true;
        head("open");
        std::cout<<",\"menu\":[";
        for(std::size_t i=0;i<menu_.size();++i) {
            if(i)std::cout<<',';
            const auto& e=menu_[i];
            std::cout<<"{\"handle\":";
            text(e.handle);
            field("document_scope",e.document_scope);
            field("declared_version",e.declared_version);
            std::cout<<",\"acquisition_cost\":"<<e.acquisition_cost<<",\"available\":"<<boolean(e.available)<<'}';
        }
        std::cout<<"]}\n"; // no file acquisition on open
    }
    void learn(const std::string& id) {
        if(!opened_||goal_.active||!source_id(id)||acquisitions_>=max_manual_and_auto) {
            reject("learn","manual_source_not_admitted");
            return;
        }
        try {
            const auto b=acquire(directory_,id,acquisitions_+1);
            if(b.id!=id||b.records.empty()){fail("learn","bundle_identity");return;}
            actor_.learn(b);
            ++acquisitions_;
            if(!within_budget()){fail("learn","logical_state_bound");return;}
            head("learn");
            field("bundle",id);
            std::cout<<",\"acquired_records\":";
            records(b.records);
            std::cout<<"}\n";
        } catch(const std::exception&) {fail("learn","source_or_actor_rejected");}
    }
    void ask(const std::string& scope,const std::string& key) const {
        if(!opened_){reject("ask","open_required");return;}
        head("ask");
        field("scope",scope);
        field("key",key);
        std::cout<<",\"belief\":";
        view(actor_.believe(scope,key));
        std::cout<<"}\n";
    }
    void goal(const std::string& scope,const std::string& key) {
        if(!opened_||goal_.active){reject("goal","open_or_stop_required");return;}
        goal_={};
        goal_.scope=scope;
        goal_.key=key;
        goal_.active=true;
        if(!within_budget()){fail("goal","logical_state_bound");return;}
        head("goal");
        goal_fields();
        std::cout<<"}\n";
    }
    void budget(unsigned n) {
        if(!goal_.active||goal_.auto_used||n>max_auto-auto_acquisitions_) {
            reject("budget","inactive_or_exceeds_one_acquisition");
            return;
        }
        goal_.budget=n;
        head("budget");
        goal_fields();
        std::cout<<"}\n";
    }
    void automatic() {
        if(!goal_.active||goal_.auto_used){reject("auto","goal_inactive_or_already_used");return;}
        const auto before=actor_.believe(goal_.scope,goal_.key);
        const auto d=decide(actor_,goal_.scope,goal_.key,menu_,goal_.budget);
        unsigned cost=0;
        if(d.action=="ACQUIRE") {
            const auto* e=selected(d);
            if(!e||!e->available||!e->acquisition_cost||e->acquisition_cost>goal_.budget||
               e->document_scope!=goal_.scope||e->declared_version!=d.need.missing_version||
               auto_acquisitions_>=max_auto||acquisitions_>=max_manual_and_auto) {
                fail("auto","decision_not_admitted");
                return;
            }
            cost=e->acquisition_cost;
        } else if(!d.handle.empty()||(d.action!="ANSWER"&&d.action!="ABSTAIN"&&d.action!="STOP")) {
            fail("auto","invalid_decision");
            return;
        }
        goal_.committed=d;
        goal_.prior_status=before.status;
        goal_.prior_value=before.value;
        goal_.auto_used=true;
        goal_.budget_before=goal_.budget;
        goal_.cost=cost;
        if(!within_budget()){fail("auto","logical_state_bound");return;}
        head("auto_decision");
        goal_fields();
        std::cout<<",\"budget_before\":"<<goal_.budget_before<<",\"planned_cost\":"<<cost
                 <<",\"decision\":";
        decision(d);
        std::cout<<",\"pre_belief\":";
        view(before);
        std::cout<<"}\n"<<std::flush; // immutable commitment before any route
        if(!std::cout){fail("auto","output_commit_failed");return;}
        if(!cost){auto_result(nullptr);return;}
        // Charge exactly one actual routed attempt; no hidden alternative,
        // automatic retry or fallback when source verification fails.
        goal_.budget-=cost;
        ++auto_acquisitions_;
        try {
            const auto b=acquire_handle(directory_,d.handle,acquisitions_+1);
            if(b.records.empty()){fail("auto_result","empty_bundle");return;}
            actor_.learn(b);
            ++acquisitions_;
            goal_.acquired=true;
            if(!within_budget()){fail("auto_result","logical_state_bound");return;}
            auto_result(&b);
        } catch(const std::exception&) {fail("auto_result","source_or_actor_rejected");}
    }
    void why() const {
        if(!opened_||goal_.scope.empty()){reject("why","goal_required");return;}
        head("why");
        goal_fields();
        std::cout<<",\"committed_decision\":";
        if(goal_.committed)decision(*goal_.committed);
        else std::cout<<"null";
        field("prior_status",goal_.prior_status,true);
        field("prior_value",goal_.prior_value,true);
        std::cout<<",\"budget_before\":"<<goal_.budget_before<<",\"planned_cost\":"<<goal_.cost
                 <<",\"acquisition_succeeded\":"<<boolean(goal_.acquired)<<",\"belief\":";
        view(actor_.believe(goal_.scope,goal_.key));
        std::cout<<"}\n";
    }
    void history(const std::string& scope,const std::string& key) const {
        if(!opened_){reject("history","open_required");return;}
        head("history");
        field("scope",scope);
        field("key",key);
        std::cout<<",\"records\":";
        records(actor_.history(scope,key));
        std::cout<<"}\n";
    }
    void status() const {
        head("status");
        goal_fields();
        std::cout<<"}\n";
    }
    void stop() {
        if(!goal_.active){reject("stop","no_active_goal");return;}
        goal_.active=false;
        goal_.budget=0;
        head("stop");
        goal_fields();
        std::cout<<"}\n";
    }
    void quit() {
        goal_.active=false;
        goal_.budget=0;
        head("quit");
        goal_fields();
        std::cout<<"}\n";
    }
};
int fail(const char* why){std::cerr<<"NC16_INVALID: "<<why<<'\n';return 1;}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2)return fail("expected coordinator-frozen source directory");
    std::error_code ec;
    if(!fs::is_directory(fs::symlink_status(fs::path(argv[1]),ec))||ec)return fail("source directory");
    Session s(argv[1]);
    char line[320];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof()&&std::cin.gcount()==0)break;
            std::cin.clear();
            std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            s.syntax();
            continue;
        }
        const auto length=std::cin.gcount()-(std::cin.eof()?0:1);
        if(length<0||std::memchr(line,0,static_cast<std::size_t>(length))) {s.syntax();continue;}
        std::istringstream in(line);
        std::array<std::string,4> args{};
        std::size_t n=0;
        while(n<args.size()&&in>>args[n])++n;
        if(!n)continue;
        const std::string_view cmd=args[0];
        if(n==1&&cmd=="open")s.open();
        else if(n==2&&cmd=="learn"&&token(args[1]))s.learn(args[1]);
        else if(n==3&&cmd=="ask"&&token(args[1])&&token(args[2]))s.ask(args[1],args[2]);
        else if(n==3&&cmd=="goal"&&token(args[1])&&token(args[2]))s.goal(args[1],args[2]);
        else if(n==2&&cmd=="budget"&&(args[1]=="0"||args[1]=="1"))s.budget(args[1]=="1"?1u:0u);
        else if(n==1&&cmd=="auto")s.automatic();
        else if(n==1&&cmd=="why")s.why();
        else if(n==3&&cmd=="history"&&token(args[1])&&token(args[2]))s.history(args[1],args[2]);
        else if(n==1&&cmd=="status")s.status();
        else if(n==1&&cmd=="stop")s.stop();
        else if(n==1&&cmd=="quit"){s.quit();break;}
        else s.syntax();
        if(s.failed())return fail("session fault; no retry");
        if(!std::cout)return fail("output failure");
    }
    return std::cout?0:fail("output failure");
}
