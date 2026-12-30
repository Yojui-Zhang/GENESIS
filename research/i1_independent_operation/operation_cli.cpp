// NC13 bounded native consumer. This external router reads only the
// coordinator-frozen numbered corpus. Learner receives Features and its
// selected actual Receipt; no filenames, source IDs, cache or oracle.
#include "operation.hpp"
#include "learner.hpp"
#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace genesis_nc13;
namespace fs=std::filesystem;
constexpr std::size_t maximum_inputs=60, maximum_input=262144, total_limit=8*1024*1024;
enum class Split : unsigned {train,same,cross};
enum class Stage {idle,ready,observed,chosen,acted,done,stopped,fault};
constexpr const char* stage_names[]{"idle","ready","observed","chosen","acted","done","stopped","fault"};
constexpr const char* split_names[]{"train","same","cross"};
constexpr const char* op_names[]{"RAW","FAST","DENSE"};
const char* boolean(bool b) noexcept {return b?"true":"false";}
unsigned code(Op op) noexcept {return static_cast<unsigned>(op);}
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
bool hex(std::string_view s,std::size_t length) noexcept {
    if(s.size()!=length)return false;
    for(char c:s) {
        if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
    }
    return true;
}
bool metadata(std::string_view s) noexcept {
    if(s.empty())return false;
    for(unsigned char c:s) {
        if(c<32||c==127)return false;
    }
    return true;
}
std::string numbered(unsigned id) {
    std::string s="000.bin";
    s[0]=char('0'+id/100);
    s[1]=char('0'+id/10%10);
    s[2]=char('0'+id%10);
    return s;
}
bool plain_file(const fs::path& path) {
    std::error_code ec;
    const auto s=fs::symlink_status(path,ec);
    return !ec&&fs::is_regular_file(s);
}
bool exact_size(const fs::path& path,std::uintmax_t expected) {
    if(!plain_file(path))return false;
    std::error_code ec;
    const auto length=fs::file_size(path,ec);
    return !ec&&length==expected;
}
struct Sample {
    unsigned id{};
    Split split{};
    std::uint32_t bytes{};
};
// Corpus metadata remains in the external router. No arbitrary path is
// accepted by any command; numbers are non-user-generated manifest rows.
class Corpus {
    fs::path dir_;
    std::array<Sample,maximum_inputs> samples_{};
    std::size_t count_{},train_{};
public:
    std::size_t size() const noexcept {return count_;}
    std::size_t train() const noexcept {return train_;}
    const Sample& at(std::size_t i) const noexcept {return samples_[i];}
    bool admit(const fs::path& supplied) {
        std::error_code ec;
        const auto d=fs::symlink_status(supplied,ec);
        if(ec||!fs::is_directory(d))return false;
        dir_=supplied;
        const auto manifest=dir_/"manifest.tsv";
        if(!plain_file(manifest))return false;
        const auto manifest_bytes=fs::file_size(manifest,ec);
        if(ec||!manifest_bytes||manifest_bytes>maximum_inputs*2048+64)return false;
        std::ifstream in(manifest,std::ios::binary);
        char line[2048];
        if(!in.getline(line,sizeof line))return false;
        const auto header_length=in.gcount()-(in.eof()?0:1);
        if(header_length<=0||std::memchr(line,0,static_cast<std::size_t>(header_length))||
           std::string_view(line,static_cast<std::size_t>(header_length))!="id\tsplit\tpath\tblob\tsha256\tsize\tfamily")return false;
        // Validation-only temporary metadata. SHA/family are not copied
        // into the Sample or learner state. The root externally pins the
        // actual raw content hashes; this router checks shape and sizes.
        std::array<std::string,maximum_inputs> digests{},families{};
        std::array<Split,maximum_inputs> splits{};
        std::array<bool,maximum_inputs> seen_ids{};
        std::array<std::size_t,3> split_count{};
        std::uintmax_t bytes=0;
        while(in.getline(line,sizeof line)) {
            const auto length=in.gcount()-(in.eof()?0:1);
            if(length<=0||std::memchr(line,0,static_cast<std::size_t>(length))||count_>=maximum_inputs)return false;
            const std::string_view row(line,static_cast<std::size_t>(length));
            std::array<std::string_view,7> columns{};
            std::size_t begin=0;
            for(std::size_t k=0;k<columns.size();++k) {
                const auto tab=row.find('\t',begin);
                if(k+1==columns.size()) {
                    if(tab!=std::string_view::npos)return false;
                    columns[k]=row.substr(begin);
                } else {
                    if(tab==std::string_view::npos)return false;
                    columns[k]=row.substr(begin,tab-begin);
                    begin=tab+1;
                }
            }
            std::uint32_t id=0,length_bytes=0;
            if(columns[0].size()!=3||!number(columns[0],id)||!id||id>maximum_inputs||seen_ids[id-1]||
               !number(columns[5],length_bytes)||!length_bytes||length_bytes>maximum_input||
               !metadata(columns[2])||!hex(columns[3],40)||!hex(columns[4],64)||!metadata(columns[6]))return false;
            Split split{};
            if(columns[1]=="train")split=Split::train;
            else if(columns[1]=="same")split=Split::same;
            else if(columns[1]=="cross")split=Split::cross;
            else return false;
            if(count_&&(split<samples_[count_-1].split||
                       (split==samples_[count_-1].split&&!(digests[count_-1]<columns[4]))))return false;
            seen_ids[id-1]=true;
            const auto split_index=static_cast<unsigned>(split);
            if(++split_count[split_index]>(split==Split::train?36u:12u))return false;
            bytes+=length_bytes;
            if(bytes>total_limit||!exact_size(dir_/numbered(id),length_bytes))return false;
            for(std::size_t j=0;j<count_;++j) {
                if(digests[j]==columns[4]||(families[j]==columns[6]&&splits[j]!=split))return false;
            }
            digests[count_]=columns[4];
            families[count_]=columns[6];
            splits[count_]=split;
            samples_[count_++]={id,split,length_bytes};
        }
        if(!in.eof()||in.bad()||in.gcount()!=0||!count_||!split_count[0])return false;
        // IDs are global digest ranks 1..N, independent of split. Manifest
        // rows themselves are train/same/cross in per-split SHA order.
        for(std::size_t i=0;i<count_;++i) {
            if(!seen_ids[i])return false;
            std::size_t rank=1;
            for(std::size_t j=0;j<count_;++j) {
                if(digests[j]<digests[i])++rank;
            }
            if(samples_[i].id!=rank)return false;
        }
        train_=split_count[0];
        return true;
    }
    bool load(const Sample& s,std::vector<std::uint8_t>& out) const {
        const auto path=dir_/numbered(s.id);
        if(!exact_size(path,s.bytes))return false;
        std::ifstream in(path,std::ios::binary);
        if(!in)return false;
        out.resize(s.bytes);
        in.read(reinterpret_cast<char*>(out.data()),static_cast<std::streamsize>(s.bytes));
        if(in.gcount()!=static_cast<std::streamsize>(s.bytes)||in.bad())return false;
        return in.peek()==std::char_traits<char>::eof()&&!in.bad();
    }
};
struct DecisionRecord {
    Features features{};
    PolicyChoice choice{};
    std::optional<Receipt> receipt{};
};
static_assert(sizeof(LinearPolicy)+2*sizeof(DecisionRecord)+sizeof(Features)<=16*1024,
              "NC13 bounded private learner and decision state");
void vector5(const Features& f) {
    std::cout<<'[';
    for(std::size_t i=0;i<f.x.size();++i) {
        if(i)std::cout<<',';
        std::cout<<f.x[i];
    }
    std::cout<<']';
}
void vector3(const std::array<double,3>& a) {
    std::cout<<'[';
    for(std::size_t i=0;i<a.size();++i) {
        if(i)std::cout<<',';
        std::cout<<a[i];
    }
    std::cout<<']';
}
void receipt_fields(const Receipt& r) {
    std::cout<<"{\"op\":\""<<(code(r.op)<3?op_names[code(r.op)]:"INVALID")<<"\",\"input_bytes\":"<<r.input_bytes
             <<",\"output_bytes\":"<<r.output_bytes<<",\"ok\":"<<boolean(r.ok)
             <<",\"roundtrip_verified\":"<<boolean(r.roundtrip_verified)<<",\"cpu_ns\":"<<r.cpu_ns
             <<",\"workspace_peak_bytes\":"<<r.workspace_peak_bytes<<",\"zlib_peak_bytes\":"<<r.zlib_peak_bytes
             <<",\"reward\":";
    if(r.ok&&r.roundtrip_verified&&r.input_bytes) {
        std::cout<<(1.0-double(r.output_bytes)/double(r.input_bytes));
    } else std::cout<<"null";
    std::cout<<'}';
}
void decision_fields(const DecisionRecord& d) {
    std::cout<<"{\"features\":";
    vector5(d.features);
    std::cout<<",\"predictions\":";
    vector3(d.choice.predictions);
    std::cout<<",\"selected\":\""<<op_names[code(d.choice.op)]
             <<"\",\"exploration\":"<<boolean(d.choice.exploration)
             <<",\"selection_basis\":\""<<(d.choice.exploration?"fixed_training_exploration":"max_own_predicted_reward")
             <<"\",\"receipt\":";
    if(d.receipt)receipt_fields(*d.receipt);
    else std::cout<<"null";
    std::cout<<'}';
}
class Session {
    Corpus& corpus_;
    Stage stage_{Stage::idle};
    std::size_t cursor_{},actual_{};
    // External router buffer, kept separate from learner and its private
    // record; it is freed before advancing, never retained across samples.
    std::vector<std::uint8_t> input_;
    LinearPolicy policy_;
    Features features_{};
    std::optional<DecisionRecord> pending_,last_;
    bool training() const noexcept {return corpus_.at(cursor_).split==Split::train;}
    void head(const char* kind,const char* status="accepted") const {
        std::cout<<"{\"kind\":\""<<kind<<"\",\"status\":\""<<status
                 <<"\",\"stage\":\""<<stage_names[static_cast<unsigned>(stage_)]
                 <<"\",\"actual_actions\":"<<actual_<<",\"choices\":"<<policy_.choices()
                 <<",\"updates\":"<<policy_.updates()<<",\"training_choices\":"<<policy_.training_choices()
                 <<",\"receipts\":"<<policy_.receipts();
    }
    void sample_fields() const {
        const auto& s=corpus_.at(cursor_);
        // Audit-only number/split; not part of any policy call.
        std::cout<<",\"sample_id\":"<<s.id<<",\"split\":\""<<split_names[static_cast<unsigned>(s.split)]<<"\"";
    }
    void reject(const char* kind,const char* reason) const {
        head(kind,"rejected");
        std::cout<<",\"reason\":\""<<reason<<"\"}\n";
    }
    bool bad(const char* kind,const char* reason) {
        stage_=Stage::fault;
        head(kind,"fault");
        std::cout<<",\"reason\":\""<<reason<<"\"}\n";
        return false;
    }
public:
    explicit Session(Corpus& corpus):corpus_(corpus){}
    bool failed() const noexcept {return stage_==Stage::fault;}
    void syntax() const {reject("error","command_syntax");}
    void start() {
        if(stage_!=Stage::idle){reject("start","already_started");return;}
        stage_=Stage::ready;
        head("start");
        std::cout<<",\"model\":\"B5_linear\",\"samples\":"<<corpus_.size()
                 <<",\"train_samples\":"<<corpus_.train()<<",\"actor_bytes\":"
                 <<sizeof(LinearPolicy)+2*sizeof(DecisionRecord)+sizeof(Features)<<"}\n";
    }
    bool observe() {
        if(stage_!=Stage::ready){reject("observe","not_ready");return false;}
        if(cursor_>=corpus_.size()||!corpus_.load(corpus_.at(cursor_),input_))return bad("observe","input_unavailable");
        features_=genesis_nc13::observe(input_);
        for(double x:features_.x)if(!std::isfinite(x))return bad("observe","nonfinite_feature");
        stage_=Stage::observed;
        head("observe");
        sample_fields();
        std::cout<<",\"features\":";
        vector5(features_);
        std::cout<<"}\n";
        return true;
    }
    bool predict() const {
        if(stage_!=Stage::observed){reject("predict","no_uncommitted_observation");return false;}
        const auto predictions=policy_.predict(features_);
        head("predict");
        sample_fields();
        std::cout<<",\"predictions\":";
        vector3(predictions);
        std::cout<<"}\n";
        return true;
    }
    bool choose() {
        if(stage_!=Stage::observed){reject("choose","no_uncommitted_observation");return false;}
        const auto p=policy_.choose(features_,training());
        if(!p.accepted||code(p.op)>2)return bad("choose","policy_choice_rejected");
        for(double x:p.predictions)if(!std::isfinite(x))return bad("choose","nonfinite_prediction");
        pending_=DecisionRecord{features_,p,std::nullopt};
        stage_=Stage::chosen;
        head("choose");
        sample_fields();
        std::cout<<",\"decision\":";
        decision_fields(*pending_);
        std::cout<<"}\n"<<std::flush; // record before selected operation
        if(!std::cout)return bad("choose","output_failure");
        return true;
    }
    bool act() {
        if(stage_!=Stage::chosen||!pending_||pending_->receipt){reject("act","no_pending_choice");return false;}
        const auto before=policy_.updates();
        const auto before_model=policy_.model();
        const auto r=execute(pending_->choice.op,input_); // one selected real operation only
        ++actual_;
        pending_->receipt=r;
        const bool valid=r.op==pending_->choice.op&&r.input_bytes==input_.size()&&r.ok&&r.roundtrip_verified;
        const bool consumed=valid&&policy_.learn(pending_->features,r,training());
        last_=*pending_;
        const bool update_ok=training()?policy_.updates()==before+1:
            policy_.updates()==before&&policy_.model()==before_model;
        stage_=consumed&&update_ok?Stage::acted:Stage::fault;
        head("act",stage_==Stage::acted?"accepted":"fault");
        sample_fields();
        std::cout<<",\"decision\":";
        decision_fields(*last_);
        std::cout<<",\"learned\":"<<boolean(policy_.updates()==before+1)
                 <<",\"receipt_consumed\":"<<boolean(consumed)<<"}\n";
        return stage_==Stage::acted;
    }
    bool next() {
        if(stage_!=Stage::acted){reject("next","selected_action_not_completed");return false;}
        pending_.reset();
        features_={};
        std::vector<std::uint8_t>().swap(input_);
        ++cursor_;
        stage_=cursor_==corpus_.size()?Stage::done:Stage::ready;
        head("next");
        std::cout<<"}\n";
        return true;
    }
    bool auto_train(std::uint32_t n) {
        if(stage_!=Stage::ready||!n||n>12||cursor_>=corpus_.train()||n>corpus_.train()-cursor_) {
            reject("auto","requires_1_to_12_ready_training_samples");
            return false;
        }
        const auto start_count=actual_;
        for(std::uint32_t i=0;i<n;++i) {
            if(!observe()||!choose()||!act()||!next())return false;
        }
        head("auto");
        std::cout<<",\"requested\":"<<n<<",\"completed\":"<<actual_-start_count<<"}\n";
        return true;
    }
    void status() const {
        head("status");
        std::cout<<",\"cursor\":"<<cursor_<<",\"samples\":"<<corpus_.size()
                 <<",\"train_samples\":"<<corpus_.train()<<",\"actor_bytes\":"
                 <<sizeof(LinearPolicy)+2*sizeof(DecisionRecord)+sizeof(Features)<<"}\n";
    }
    void why() const {
        head("why");
        std::cout<<",\"pending\":";
        if(pending_&&!pending_->receipt)decision_fields(*pending_);
        else std::cout<<"null";
        std::cout<<",\"last\":";
        if(last_)decision_fields(*last_);
        else std::cout<<"null";
        std::cout<<"}\n";
    }
    void stop() {
        if(stage_!=Stage::fault)stage_=Stage::stopped;
        // No execution on stop, including a possible unconsumed choice.
        pending_.reset();
        features_={};
        std::vector<std::uint8_t>().swap(input_);
        head("stop");
        std::cout<<"}\n";
    }
};
int fail(const char* what){std::cerr<<"NC13_INVALID: "<<what<<'\n';return 1;}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2)return fail("expected coordinator-frozen corpus directory");
    Corpus corpus;
    if(!corpus.admit(fs::path(argv[1])))return fail("corpus manifest not admitted");
    std::cout<<std::setprecision(17);
    Session s(corpus);
    char line[128];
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
        std::array<std::string,3> args{};
        std::istringstream in(line);
        std::size_t n=0;
        while(n<args.size()&&in>>args[n])++n;
        if(!n)continue;
        std::uint32_t count=0;
        if(n==1&&args[0]=="start")s.start();
        else if(n==1&&args[0]=="observe")s.observe();
        else if(n==1&&args[0]=="predict")s.predict();
        else if(n==1&&args[0]=="choose")s.choose();
        else if(n==1&&args[0]=="act")s.act();
        else if(n==1&&args[0]=="next")s.next();
        else if(n==2&&args[0]=="auto"&&number(args[1],count))s.auto_train(count);
        else if(n==1&&args[0]=="status")s.status();
        else if(n==1&&args[0]=="why")s.why();
        else if(n==1&&args[0]=="stop") {
            s.stop();
            break;
        } else s.syntax();
        if(s.failed())return fail("session fault; no retry");
        if(!std::cout)return fail("output error");
    }
    return std::cout?0:fail("output error");
}
