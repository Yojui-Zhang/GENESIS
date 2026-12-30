// NC15 explicit local, versioned evidence acquisition and inspection.
// No retrieval learner or natural-language inference. Only five pinned
// source bundles may be read on demand; the actor starts without evidence.
#include "evidence.hpp"
#include <array>
#include <cstdint>
#include <cstring>
#include <exception>
#include <filesystem>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <string_view>

namespace {
using namespace nc15;
namespace fs=std::filesystem;
constexpr unsigned max_acquisitions=8; // bounded frozen CLI session
const char* boolean(bool b) noexcept {return b?"true":"false";}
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
bool allowed_id(std::string_view id) noexcept {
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
void records(const std::vector<Evidence>& entries) {
    std::cout<<'[';
    for(std::size_t i=0;i<entries.size();++i) {
        if(i)std::cout<<',';
        evidence(entries[i]);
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
void baselines(const std::vector<std::string>& v) {
    std::cout<<'{';
    for(std::size_t i=0;i<v.size();++i) {
        if(i)std::cout<<',';
        std::cout<<"\"B"<<i<<"\":";
        nullable(v[i]);
    }
    std::cout<<'}';
}
class Session {
    const std::string directory_;
    Actor actor_;
    unsigned order_{};
    bool fault_{};
    void head(const char* kind,const char* status="accepted") const {
        std::cout<<"{\"kind\":\""<<kind<<"\",\"status\":\""<<status
                 <<"\",\"acquisitions\":"<<order_<<",\"private_logical_bytes\":"<<actor_.logical_bytes()
                 <<",\"inference_scope\":\"acquired_formal_source_only\",\"global_current_claim\":false";
    }
    void reject(const char* kind,const char* reason) const {
        head(kind,"rejected");
        field("reason",reason);
        std::cout<<"}\n";
    }
    void fatal(const char* kind,const char* reason) {
        fault_=true;
        head(kind,"fault");
        field("reason",reason);
        std::cout<<"}\n";
    }
public:
    explicit Session(const std::string& directory):directory_(directory){}
    bool failed() const noexcept{return fault_;}
    void syntax() const {reject("error","command_syntax");}
    void learn(const std::string& id) {
        if(!allowed_id(id)){reject("learn","source_not_allowlisted");return;}
        if(order_>=max_acquisitions){reject("learn","acquisition_budget");return;}
        const auto before=actor_.inspected().size();
        try {
            // Exactly one source acquisition per explicit allowlisted learn.
            // Nothing from future sources is inspected by this call.
            const auto b=acquire(directory_,id,order_+1);
            if(b.id!=id||b.records.empty()){
                fatal("learn","bundle_identity_mismatch");
                return;
            }
            actor_.learn(b);
            ++order_;
            const auto after=actor_.inspected().size();
            if(after<before||after>32||actor_.logical_bytes()>16*1024) {
                fatal("learn","actor_state_bound");
                return;
            }
            head("learn");
            field("bundle",id);
            std::cout<<",\"observed_order\":"<<order_<<",\"distinct_before\":"<<before
                     <<",\"distinct_after\":"<<after<<",\"added\":"<<after-before<<",\"acquired_records\":";
            records(b.records);
            std::cout<<"}\n";
        } catch(const std::exception&) {
            // Malformed/failed source verification stops this frozen session
            // without guessing, refreshing external sources or retrying.
            fatal("learn","source_or_actor_rejected");
        }
    }
    void current(const char* kind,const std::string& scope,const std::string& key) {
        const auto b=actor_.believe(scope,key);
        const auto base=actor_.baselines(scope,key);
        if(base.size()!=4){fatal(kind,"baseline_shape");return;}
        head(kind);
        field("scope",scope);
        field("key",key);
        std::cout<<",\"belief\":";
        view(b);
        std::cout<<",\"baselines\":";
        baselines(base);
        std::cout<<"}\n";
    }
    void review(const std::string& scope,const std::string& key,const std::string& version) const {
        const auto b=actor_.historical(scope,key,version);
        head("review");
        field("scope",scope);
        field("key",key);
        field("version",version);
        std::cout<<",\"belief\":";
        view(b);
        std::cout<<"}\n";
    }
    void history(const std::string& scope,const std::string& key) const {
        head("history");
        field("scope",scope);
        field("key",key);
        std::cout<<",\"records\":";
        records(actor_.history(scope,key));
        std::cout<<"}\n";
    }
    void inspect() const {
        head("inspect");
        std::cout<<",\"records\":";
        records(actor_.inspected());
        std::cout<<"}\n";
    }
    void status() const {
        head("status");
        std::cout<<",\"distinct_refs\":"<<actor_.inspected().size()
                 <<",\"source_budget\":"<<max_acquisitions<<"}\n";
    }
    void quit() const {
        head("quit");
        std::cout<<",\"distinct_refs\":"<<actor_.inspected().size()<<"}\n";
    }
};
int fail(const char* why){std::cerr<<"NC15_INVALID: "<<why<<'\n';return 1;}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2)return fail("expected coordinator-frozen corpus directory");
    std::error_code ec;
    if(!fs::is_directory(fs::symlink_status(fs::path(argv[1]),ec))||ec)return fail("corpus directory");
    Session session(argv[1]);
    char line[320];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof()&&std::cin.gcount()==0)break;
            std::cin.clear();
            std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            session.syntax();
            continue;
        }
        const auto length=std::cin.gcount()-(std::cin.eof()?0:1);
        if(length<0||std::memchr(line,0,static_cast<std::size_t>(length))) {
            session.syntax();
            continue;
        }
        std::istringstream in(line);
        std::array<std::string,5> args{};
        std::size_t n=0;
        while(n<args.size()&&in>>args[n])++n;
        if(!n)continue;
        const std::string_view cmd=args[0];
        if(n==2&&cmd=="learn"&&token(args[1]))session.learn(args[1]);
        else if(n==3&&(cmd=="ask"||cmd=="believe"||cmd=="why")&&token(args[1])&&token(args[2]))
            session.current(args[0].c_str(),args[1],args[2]);
        else if(n==4&&cmd=="review"&&token(args[1])&&token(args[2])&&token(args[3]))
            session.review(args[1],args[2],args[3]);
        else if(n==3&&cmd=="history"&&token(args[1])&&token(args[2]))session.history(args[1],args[2]);
        else if(n==1&&cmd=="inspect")session.inspect();
        else if(n==1&&cmd=="status")session.status();
        else if(n==1&&cmd=="quit") {
            session.quit();
            break;
        } else session.syntax();
        if(session.failed())return fail("session fault; no retry");
        if(!std::cout)return fail("output error");
    }
    return std::cout?0:fail("output error");
}
