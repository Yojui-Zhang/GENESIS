// NC14 local, source-grounded lexical retrieval. Fixed startup corpus and
// mode only; no task/answer/origin table, path commands, network, or model.
// The provenance display is external to scoring and only read for ranked IDs.
#include "retrieval.hpp"
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <string_view>

namespace {
using namespace genesis_nc14;
namespace fs=std::filesystem;
constexpr std::size_t max_docs=150,max_query=1024,max_snippet=512;
constexpr const char* modes[]{"TITLE","BODY","COMBINED"};
enum class Stage {idle,ready,asked,searched,stopped,fault};
constexpr const char* stages[]{"idle","ready","asked","searched","stopped","fault"};
const char* boolean(bool b) noexcept {return b?"true":"false";}
unsigned code(Op op) noexcept{return static_cast<unsigned>(op);}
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
bool number(std::string_view s,std::uint32_t& n) noexcept {
    if(s.empty())return false;
    n=0;
    for(char c:s) {
        if(c<'0'||c>'9')return false;
        const auto d=unsigned(c-'0');
        if(n>(std::numeric_limits<std::uint32_t>::max()-d)/10)return false;
        n=n*10+d;
    }
    return true;
}
bool hex(std::string_view s,std::size_t n) noexcept {
    if(s.size()!=n)return false;
    for(char c:s) {
        if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
    }
    return true;
}
bool metadata(std::string_view s) noexcept {
    if(s.empty())return false;
    for(unsigned char c:s)if(c<32||c==127)return false;
    return true;
}
struct Provenance {
    std::string path,blob,raw_sha,clean_sha;
    std::uint32_t lines{};
};
// Separately held display metadata. Index never gets these fields and the
// displayed path is never converted into a filesystem path.
class DisplayMap {
    std::array<std::optional<Provenance>,max_docs> entries_{};
    bool available_{};
public:
    bool available() const noexcept{return available_;}
    std::size_t estimate_bytes() const noexcept {
        std::size_t n=sizeof(DisplayMap);
        for(const auto& e:entries_) {
            if(e)n+=e->path.capacity()+e->blob.capacity()+e->raw_sha.capacity()+e->clean_sha.capacity()+4;
        }
        return n; // logical display estimate, not heap/RSS measurement
    }
    const Provenance* get(DocId id) const noexcept {
        if(!id||id>entries_.size()||!entries_[id-1])return nullptr;
        return &*entries_[id-1];
    }
    bool load(const fs::path& dir,std::size_t expected) {
        const auto p=dir/"provenance.tsv";
        std::error_code ec;
        const auto s=fs::symlink_status(p,ec);
        if(s.type()==fs::file_type::not_found)return true; // optional display only
        if(ec||!fs::is_regular_file(s))return false;
        const auto n=fs::file_size(p,ec);
        if(ec||!n||n>max_docs*2048+128)return false;
        std::ifstream in(p,std::ios::binary);
        char line[2048];
        if(!in.getline(line,sizeof line))return false;
        const auto header_length=in.gcount()-(in.eof()?0:1);
        if(header_length<=0||std::memchr(line,0,static_cast<std::size_t>(header_length))||
           std::string_view(line,static_cast<std::size_t>(header_length))!="id\tpath\tblob\tsha256\tclean_sha256\tlines")return false;
        std::size_t count=0;
        while(in.getline(line,sizeof line)) {
            const auto length=in.gcount()-(in.eof()?0:1);
            if(length<=0||std::memchr(line,0,static_cast<std::size_t>(length))||count>=expected||count>=max_docs)return false;
            std::string_view row(line,static_cast<std::size_t>(length));
            std::array<std::string_view,6> col{};
            std::size_t start=0;
            for(std::size_t i=0;i<col.size();++i) {
                const auto tab=row.find('\t',start);
                if(i+1==col.size()) {
                    if(tab!=std::string_view::npos)return false;
                    col[i]=row.substr(start);
                } else {
                    if(tab==std::string_view::npos)return false;
                    col[i]=row.substr(start,tab-start);
                    start=tab+1;
                }
            }
            std::uint32_t id=0,lines=0;
            if(col[0].size()!=3||!number(col[0],id)||!id||id>expected||id>max_docs||entries_[id-1]||
               !metadata(col[1])||!hex(col[2],40)||!hex(col[3],64)||!hex(col[4],64)||
               !number(col[5],lines)||!lines)return false;
            entries_[id-1]=Provenance{std::string(col[1]),std::string(col[2]),
                                     std::string(col[3]),std::string(col[4]),lines};
            ++count;
        }
        if(!in.eof()||in.bad()||in.gcount()!=0||count!=expected)return false;
        available_=true;
        return true;
    }
};
struct HitSnapshot {
    DocId id{};
    double score{};
    std::size_t line{},length{};
    bool truncated{},inspected{};
    std::array<char,max_snippet> snippet{};
    std::string_view evidence() const noexcept{return {snippet.data(),length};}
};
struct Request {
    std::array<char,max_query> query{};
    std::size_t length{},count{},inspections{};
    std::array<HitSnapshot,3> hits{};
    std::size_t query_terms{},scored_docs{},term_lookups{};
    std::uint64_t cpu_ns{};
    std::optional<bool> feedback{};
    std::string_view demand() const noexcept{return {query.data(),length};}
};
constexpr std::size_t private_bytes=sizeof(Request)+sizeof(Stage)+sizeof(Op)+4*sizeof(std::size_t);
static_assert(private_bytes<=16*1024,
              "NC14 bounded private current query and evidence state");
class Session {
    const fs::path corpus_;
    const Op mode_;
    Index index_;
    DisplayMap display_;
    Stage stage_{Stage::idle};
    Request current_{};
    std::size_t searches_{},total_inspections_{},feedbacks_{},unknown_{};
    void head(const char* kind,const char* status="accepted") const {
        std::cout<<"{\"kind\":\""<<kind<<"\",\"status\":\""<<status
                 <<"\",\"stage\":\""<<stages[static_cast<unsigned>(stage_)]
                 <<"\",\"mode\":\""<<modes[code(mode_)]<<"\",\"searches\":"<<searches_
                 <<",\"total_inspections\":"<<total_inspections_<<",\"feedbacks\":"<<feedbacks_
                 <<",\"unknown_searches\":"<<unknown_;
    }
    void reject(const char* kind,const char* reason) const {
        head(kind,"rejected");
        std::cout<<",\"reason\":\""<<reason<<"\"}\n";
    }
    bool fault(const char* kind,const char* reason) {
        stage_=Stage::fault;
        head(kind,"fault");
        std::cout<<",\"reason\":\""<<reason<<"\"}\n";
        return false;
    }
    void source(DocId id) const {
        std::cout<<",\"provenance\":";
        const auto* p=display_.get(id);
        if(!p){std::cout<<"null";return;}
        std::cout<<"{\"path\":";
        text(p->path);
        std::cout<<",\"blob\":";
        text(p->blob);
        std::cout<<",\"source_sha256\":";
        text(p->raw_sha);
        std::cout<<",\"clean_sha256\":";
        text(p->clean_sha);
        std::cout<<'}';
    }
    void hit(const HitSnapshot& h,std::size_t rank,bool with_evidence) const {
        std::cout<<"{\"rank\":"<<rank<<",\"id\":"<<h.id<<",\"score\":"<<h.score
                 <<",\"evidence_line\":"<<h.line;
        source(h.id); // after ranked candidate ID, never before scoring
        if(with_evidence) {
            std::cout<<",\"snippet\":";
            text(h.evidence());
            std::cout<<",\"truncated\":"<<boolean(h.truncated);
        }
        std::cout<<'}';
    }
    void ranked() const {
        std::cout<<",\"query\":";
        text(current_.demand());
        std::cout<<",\"retrieval_status\":\""<<(current_.count?"candidates":"unknown")
                 <<"\",\"score_is_probability\":false,\"truth_established\":false,\"hits\":[";
        for(std::size_t i=0;i<current_.count;++i) {
            if(i)std::cout<<',';
            hit(current_.hits[i],i+1,false);
        }
        std::cout<<"],\"cost\":{\"query_terms\":"<<current_.query_terms
                 <<",\"scored_docs\":"<<current_.scored_docs<<",\"term_lookups\":"<<current_.term_lookups
                 <<",\"cpu_ns\":"<<current_.cpu_ns<<'}';
    }
    void index_fields() const {
        const auto c=index_.cost();
        std::cout<<",\"private_bytes\":"<<private_bytes
                 <<",\"display_available\":"<<boolean(display_.available())
                 <<",\"display_estimate_bytes\":"<<display_.estimate_bytes()
                 <<",\"index\":{\"documents\":"<<c.documents<<",\"source_bytes\":"<<c.source_bytes
                 <<",\"lines\":"<<c.lines<<",\"title_terms\":"<<c.title_terms
                 <<",\"body_terms\":"<<c.body_terms<<",\"unique_terms\":"<<c.unique_terms
                 <<",\"term_entries\":"<<c.term_entries<<",\"estimate_bytes\":"<<c.estimate_bytes<<'}';
    }
public:
    Session(const fs::path& corpus,Op mode):corpus_(corpus),mode_(mode){}
    bool failed() const noexcept{return stage_==Stage::fault;}
    void syntax() const {reject("error","command_syntax");}
    bool open() {
        if(stage_!=Stage::idle){reject("open","already_open");return false;}
        std::error_code ec;
        if(!fs::is_directory(fs::symlink_status(corpus_,ec))||ec||
           !fs::is_regular_file(fs::symlink_status(corpus_/"docs.tsv",ec))||ec||
           !index_.load(corpus_)||index_.size()>max_docs||!index_.size()||
           !display_.load(corpus_,index_.size()))return fault("open","corpus_not_admitted");
        stage_=Stage::ready;
        head("open");
        index_fields();
        std::cout<<"}\n";
        return true;
    }
    bool ask(std::string_view q) {
        if(stage_!=Stage::ready){reject("ask","next_required");return false;}
        if(q.empty()||q.size()>max_query||!index_.valid_query(q)) {
            reject("ask","invalid_or_overlong_query");
            return false;
        }
        current_={};
        current_.length=q.size();
        for(std::size_t i=0;i<q.size();++i)current_.query[i]=q[i];
        stage_=Stage::asked;
        head("ask");
        std::cout<<",\"query\":";
        text(current_.demand());
        std::cout<<"}\n";
        return true;
    }
    bool search() {
        if(stage_!=Stage::asked){reject("search","ask_required");return false;}
        // The only search call: fixed startup mode, current human request,
        // empty evaluator-only exclusion list. No lookup of target answers.
        const auto r=index_.search(mode_,current_.demand());
        ++searches_;
        if(!r.valid||r.hits.size()>3)return fault("search","native_search_rejected");
        current_.query_terms=r.query_terms;
        current_.scored_docs=r.scored_docs;
        current_.term_lookups=r.term_lookups;
        current_.cpu_ns=r.cpu_ns;
        for(const auto& h:r.hits) {
            if(!h.id||h.id>index_.size()||!std::isfinite(h.score)||h.score<=0||
               !h.line||h.snippet.size()>max_snippet)return fault("search","invalid_candidate");
            const auto* p=display_.get(h.id);
            if(display_.available()&&(!p||h.line>p->lines))return fault("search","display_provenance_mismatch");
            if(current_.count) {
                const auto& prev=current_.hits[current_.count-1];
                if(h.score>prev.score||(h.score==prev.score&&h.id<prev.id))return fault("search","invalid_rank_order");
            }
            for(std::size_t j=0;j<current_.count;++j)if(current_.hits[j].id==h.id)return fault("search","duplicate_candidate");
            auto& out=current_.hits[current_.count++];
            out.id=h.id;
            out.score=h.score;
            out.line=h.line;
            out.length=h.snippet.size();
            out.truncated=h.truncated;
            for(std::size_t j=0;j<out.length;++j)out.snippet[j]=h.snippet[j];
        }
        if(!current_.count)++unknown_;
        stage_=Stage::searched;
        head("search");
        ranked();
        std::cout<<"}\n";
        return true;
    }
    bool inspect(std::uint32_t rank) {
        if(stage_!=Stage::searched||!rank||rank>current_.count||current_.inspections>=3) {
            reject("inspect","no_ranked_candidate");
            return false;
        }
        auto& h=current_.hits[rank-1];
        if(h.inspected){reject("inspect","already_inspected");return false;}
        h.inspected=true;
        ++current_.inspections;
        ++total_inspections_;
        head("inspect");
        std::cout<<",\"candidate\":";
        hit(h,rank,true);
        std::cout<<",\"query_inspections\":"<<current_.inspections<<",\"truth_established\":false}\n";
        return true;
    }
    void why() const {
        if(stage_!=Stage::searched){reject("why","search_required");return;}
        head("why");
        std::cout<<",\"selection_basis\":\"fixed_startup_lexical_mode\",\"uses_teacher_answers\":false";
        ranked();
        std::cout<<"}\n"; // no uninspected snippets, no reranking
    }
    bool feedback(bool value) {
        if(stage_!=Stage::searched||current_.feedback.has_value()){
            reject("feedback","one_explicit_feedback_per_search");
            return false;
        }
        current_.feedback=value;
        ++feedbacks_;
        head("feedback");
        std::cout<<",\"label\":"<<boolean(value)<<",\"label_source\":\"explicit_cli_input\""
                 <<",\"model_updated\":false,\"truth_established\":false}\n";
        return true;
    }
    bool next() {
        if(stage_!=Stage::searched){reject("next","search_required");return false;}
        current_={};
        stage_=Stage::ready;
        head("next");
        std::cout<<"}\n";
        return true;
    }
    bool auto_search() {
        if(!search())return false;
        for(std::size_t i=1;i<=current_.count;++i) {
            if(!inspect(static_cast<std::uint32_t>(i)))return false;
        }
        head("auto");
        std::cout<<",\"query_inspections\":"<<current_.inspections<<"}\n";
        return true;
    }
    void status() const {
        head("status");
        if(stage_!=Stage::idle)index_fields();
        std::cout<<",\"query_inspections\":"<<current_.inspections<<"}\n";
    }
    void stop() {
        current_={};
        if(stage_!=Stage::fault)stage_=Stage::stopped;
        head("stop");
        std::cout<<"}\n";
    }
};
std::optional<Op> startup_mode(std::string_view mode) noexcept {
    if(mode=="title")return Op::title;
    if(mode=="body")return Op::body;
    if(mode=="combined")return Op::combined;
    return std::nullopt;
}
int fail(const char* why){std::cerr<<"NC14_INVALID: "<<why<<'\n';return 1;}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2&&argc!=3)return fail("expected trusted corpus directory and optional lexical mode");
    const auto mode=startup_mode(argc==3?argv[2]:"combined");
    if(!mode)return fail("invalid startup mode");
    Session s(fs::path(argv[1]),*mode);
    std::cout<<std::setprecision(17);
    char line[max_query+16];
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
        if(length<0||std::memchr(line,0,static_cast<std::size_t>(length))) {
            s.syntax();
            continue;
        }
        std::string_view cmd(line,static_cast<std::size_t>(length));
        while(!cmd.empty()&&(cmd.back()=='\r'||cmd.back()==' '))cmd.remove_suffix(1);
        while(!cmd.empty()&&cmd.front()==' ')cmd.remove_prefix(1);
        if(cmd.empty())continue;
        std::uint32_t rank=0;
        if(cmd=="open")s.open();
        else if(cmd.size()>4&&cmd.substr(0,4)=="ask ")s.ask(cmd.substr(4));
        else if(cmd=="search")s.search();
        else if(cmd.size()>8&&cmd.substr(0,8)=="inspect "&&number(cmd.substr(8),rank))s.inspect(rank);
        else if(cmd=="why")s.why();
        else if(cmd=="feedback yes")s.feedback(true);
        else if(cmd=="feedback no")s.feedback(false);
        else if(cmd=="next")s.next();
        else if(cmd=="auto")s.auto_search();
        else if(cmd=="status")s.status();
        else if(cmd=="stop") {
            s.stop();
            break;
        } else s.syntax();
        if(s.failed())return fail("session fault");
        if(!std::cout)return fail("output error");
    }
    return std::cout?0:fail("output error");
}
