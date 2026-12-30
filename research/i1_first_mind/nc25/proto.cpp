#include "proto.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <set>
#include <stdexcept>
#include <utility>
namespace nc25 {
namespace {
using fm17::Op;
constexpr std::array<Op,3> classes{{Op::STATUS,Op::RECALL,Op::EXPLAIN}};
constexpr std::array<const char*,3> class_names{{"STATUS","RECALL","EXPLAIN"}};
constexpr std::size_t vector_bytes=DIM*4, record_bytes=2*vector_bytes, row_count=54;
constexpr std::uint32_t vocab_size=151936;
static_assert(std::numeric_limits<float>::is_iec559,"binary32 source required");
int cls(Op op){for(unsigned k=0;k<classes.size();++k)if(classes[k]==op)return static_cast<int>(k);return -1;}
void require(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
std::string sha(const unsigned char* data,std::size_t size){
    std::array<unsigned char,SHA256_DIGEST_LENGTH> out{};require(SHA256(data,size,out.data())!=nullptr,"SHA256 failed");
    constexpr char h[]="0123456789abcdef";std::string s;s.reserve(64);for(const auto v:out){s+=h[v>>4];s+=h[v&15];}return s;
}
void append4(unsigned char* out,std::uint32_t v){for(unsigned j=0;j<4;++j)out[j]=static_cast<unsigned char>(v>>(8*j));}
std::array<unsigned char,vector_bytes> encode(const Vector& v){
    std::array<unsigned char,vector_bytes> out{};
    for(std::size_t i=0;i<DIM;++i){std::uint32_t bits=0;std::memcpy(&bits,&v[i],4);append4(out.data()+4*i,bits);}
    return out;
}
Vector decode(const std::array<unsigned char,vector_bytes>& bytes){
    Vector v{};for(std::size_t i=0;i<DIM;++i){std::uint32_t n=0;for(unsigned j=0;j<4;++j)n|=std::uint32_t(bytes[4*i+j])<<(8*j);std::memcpy(&v[i],&n,4);}return v;
}
bool phrase_ok(std::string_view x){
    if(x.empty()||x.size()>256||x.find_first_not_of(' ')==x.npos)return false;
    for(std::size_t i=0;i<x.size();){
        const auto c=static_cast<unsigned char>(x[i++]);std::uint32_t cp=0,min=0;unsigned n=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&31;n=1;min=0x80;}
        else if(c>=0xe0&&c<=0xef){cp=c&15;n=2;min=0x800;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;n=3;min=0x10000;}
        else return false;
        if(n>x.size()-i)return false;
        for(unsigned j=0;j<n;++j){const auto v=static_cast<unsigned char>(x[i++]);if((v&0xc0)!=0x80)return false;cp=(cp<<6)|(v&63);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<0x20||(cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
std::string numbered(char p,unsigned i){return std::string(1,p)+(i<10?"0":"")+std::to_string(i);}
std::string row_id(std::size_t i){
    if(i<12)return numbered('D',static_cast<unsigned>(i+1));
    if(i<42)return numbered('H',static_cast<unsigned>(i-12+1));
    return numbered('P',static_cast<unsigned>((i-42)/2+1))+(i%2==0?"-T":"-Q");
}
std::vector<std::string> split(const std::string& s,char sep){
    std::vector<std::string> v;std::size_t a=0;
    for(;;){const auto b=s.find(sep,a);if(b==s.npos){v.push_back(s.substr(a));return v;}v.push_back(s.substr(a,b-a));a=b+1;}
}
std::size_t integer(const std::string& s,std::size_t maximum){
    require(!s.empty()&&s.size()<=10&&(s.size()==1||s[0]!='0'),"noncanonical integer");
    std::size_t value=0;for(char c:s){require(c>='0'&&c<='9',"invalid decimal");const auto digit=static_cast<unsigned>(c-'0');
        require(value<=maximum/10,"integer overflow/bound");value=value*10+digit;require(value<=maximum,"integer bound");}
    return value;
}
void regular(const std::filesystem::path& p,std::size_t limit){
    require(std::filesystem::is_regular_file(std::filesystem::symlink_status(p))&&std::filesystem::file_size(p)<=limit,"trusted bounded regular representation file required");
}
Prediction choose(const std::array<double,3>& scores,const std::array<bool,3>& eligible){
    Prediction p;p.scores=scores;int best=-1;
    for(unsigned k=0;k<3;++k)if(eligible[k]&&(best<0||scores[k]>scores[static_cast<unsigned>(best)]))best=static_cast<int>(k);
    if(best<0)return p;
    const auto b=static_cast<unsigned>(best);double second=0;bool has_other=false;
    for(unsigned k=0;k<3;++k)if(k!=b&&eligible[k]){if(!has_other||scores[k]>second)second=scores[k];has_other=true;}
    // A sole eligible class compares against the declared absent comparator0.
    // With two or more, preserve the actual best runner-up even if negative.
    p.raw_op=class_names[b];p.margin=scores[b]-second;
    if(scores[b]>=.15&&p.margin>=.05){p.candidate=p.raw_op;p.abstain=false;}
    return p;
}
}
bool valid_vector(const Vector& v) noexcept{
    double square=0;for(float f:v){if(!std::isfinite(f))return false;square+=static_cast<double>(f)*f;}
    return std::isfinite(square)&&std::abs(square-1.0)<=1e-4;
}
std::string text_sha(std::string_view s){return sha(reinterpret_cast<const unsigned char*>(s.data()),s.size());}
std::string vector_sha(const Vector& v){const auto bytes=encode(v);return sha(bytes.data(),bytes.size());}
bool validate_representation(const Representation& r,std::string_view expected_id,std::string_view expected_phrase,std::size_t ordinal) noexcept{
    try{
        if(ordinal>=row_count||expected_id!=row_id(ordinal)||r.id!=expected_id||r.phrase!=expected_phrase||!phrase_ok(r.phrase)||
           r.input_sha!=text_sha(r.phrase)||r.model_sha!=MODEL_SHA||r.dim!=DIM||
           !r.token_count||r.token_count>64||r.tokens.size()!=r.token_count||
           !std::all_of(r.tokens.begin(),r.tokens.end(),[](std::uint32_t t){return t<vocab_size;})||
           r.z0_offset!=record_bytes*ordinal||r.z1_offset!=record_bytes*ordinal+vector_bytes||
           !valid_vector(r.z0)||!valid_vector(r.z1))return false;
        return r.z0_sha==vector_sha(r.z0)&&r.z1_sha==vector_sha(r.z1);
    }catch(...){return false;}
}
RepresentationStore RepresentationStore::load(const std::string& directory,const std::string& phrases_tsv){
    namespace fs=std::filesystem;
    const fs::path dir(directory);
    require(fs::is_directory(fs::symlink_status(dir)),"representation directory must be a real directory");
    const auto table=dir/"representations.tsv", binary=dir/"vectors_f32le.bin";
    regular(phrases_tsv,128*1024);regular(table,256*1024);regular(binary,row_count*record_bytes);
    require(fs::file_size(binary)==row_count*record_bytes,"full fixed representation binary required");
    std::ifstream q(phrases_tsv,std::ios::binary),t(table,std::ios::binary),v(binary,std::ios::binary);std::string query,line;
    require(q&&t&&v&&std::getline(q,query)&&query=="id\tphrase"&&std::getline(t,line)&&
            line=="id\tphrase\tinput_sha\tmodel_sha\ttoken_count\ttokens\tdim\tz0_offset\tz0_sha\tz1_offset\tz1_sha","representation wire header mismatch");
    RepresentationStore out;out.records_.reserve(row_count);std::set<std::string> exact;
    for(std::size_t i=0;i<row_count;++i){
        require(bool(std::getline(q,query))&&bool(std::getline(t,line))&&query.size()<=512&&line.size()<=4096,"missing/bounded representation row");
        const auto p=split(query,'\t'),r=split(line,'\t');
        require(p.size()==2&&r.size()==11&&p[0]==row_id(i)&&p[0]==r[0]&&p[1]==r[1]&&phrase_ok(p[1])&&exact.insert(p[1]).second,"exact phrase-only representation order");
        Representation a;a.id=r[0];a.phrase=r[1];a.input_sha=r[2];a.model_sha=r[3];a.token_count=integer(r[4],64);a.dim=integer(r[6],DIM);
        const auto tokens=split(r[5],',');require(tokens.size()==a.token_count&&a.token_count>0,"token count mismatch");
        for(const auto& x:tokens)a.tokens.push_back(static_cast<std::uint32_t>(integer(x,vocab_size-1)));
        a.z0_offset=integer(r[7],row_count*record_bytes);a.z0_sha=r[8];a.z1_offset=integer(r[9],row_count*record_bytes);a.z1_sha=r[10];
        std::array<unsigned char,vector_bytes> z0{},z1{};
        require(bool(v.read(reinterpret_cast<char*>(z0.data()),static_cast<std::streamsize>(z0.size())))&&bool(v.read(reinterpret_cast<char*>(z1.data()),static_cast<std::streamsize>(z1.size()))),"short actual raw vector");
        require(sha(z0.data(),z0.size())==a.z0_sha&&sha(z1.data(),z1.size())==a.z1_sha,"actual vector byte digest mismatch");
        a.z0=decode(z0);a.z1=decode(z1);
        require(validate_representation(a,p[0],p[1],i),"invalid actual representation record");out.records_.push_back(std::move(a));
    }
    require(!std::getline(q,query)&&q.eof()&&!q.bad()&&!std::getline(t,line)&&t.eof()&&!t.bad()&&v.peek()==std::char_traits<char>::eof()&&!v.bad(),"extra/truncated representation data");
    return out;
}
const Representation* RepresentationStore::find_id(std::string_view id) const noexcept{
    const auto a=std::find_if(records_.begin(),records_.end(),[&](const Representation& r){return r.id==id;});return a==records_.end()?nullptr:&*a;
}
const Representation* RepresentationStore::find_phrase(std::string_view p) const noexcept{
    const auto a=std::find_if(records_.begin(),records_.end(),[&](const Representation& r){return r.phrase==p;});return a==records_.end()?nullptr:&*a;
}
void NativePrototype::clear() noexcept{sums_={};counts_={};}
bool NativePrototype::add(const Vector& v,Op op) noexcept{
    const int k=cls(op);if(k<0||!valid_vector(v)||counts_[0]+counts_[1]+counts_[2]>=fm17::MAX_BINDINGS)return false;
    const auto j=static_cast<unsigned>(k);
    for(std::size_t i=0;i<DIM;++i)sums_[j][i]+=v[i]; // actual bounded FP32 incremental sum
    ++counts_[j];return true;
}
bool NativePrototype::rebuild(const fm17::IndividualSession& s,const RepresentationStore& store,View view) noexcept{
    try {
        if((view!=View::Z0&&view!=View::Z1)||!fm17::valid_identity(s.identity)||s.pending||s.bindings.size()>fm17::MAX_BINDINGS||
           s.logical_bytes()>fm17::PRIVATE_LIMIT-bytes())return false;
        NativePrototype candidate;std::set<std::string> seen;
        for(const auto& b:s.bindings){
            if(!seen.insert(b.phrase).second)return false;
            if(cls(b.op)<0)continue; // no embedding learner authority for VERIFY/STOP
            const auto* r=store.find_phrase(b.phrase);
            if(!r||!candidate.add(r->vector(view),b.op))return false;
        }
        *this=candidate;return true;
    }catch(...){return false;}
}
Prediction NativePrototype::classify(const Vector& v) const{
    if(!valid_vector(v))return {};
    double query_square=0;for(float x:v)query_square+=static_cast<double>(x)*x;
    std::array<double,3> scores{};std::array<bool,3> eligible{};
    for(unsigned k=0;k<3;++k)if(counts_[k]){
        double dot=0,square=0;
        for(std::size_t i=0;i<DIM;++i){const double x=sums_[k][i];dot+=x*v[i];square+=x*x;}
        if(square>0&&std::isfinite(square)&&std::isfinite(dot)){
            scores[k]=std::clamp(dot/std::sqrt(square*query_square),-1.0,1.0);eligible[k]=true;
        }
    }
    return choose(scores,eligible);
}
std::string NativePrototype::fingerprint() const{
    // SHA over 3 actual FP32 sums, then 3 unsigned canonical LE32 counts.
    std::array<unsigned char,3*vector_bytes+12> raw{};
    for(unsigned k=0;k<3;++k){const auto v=encode(sums_[k]);std::copy(v.begin(),v.end(),raw.begin()+k*vector_bytes);append4(raw.data()+3*vector_bytes+4*k,counts_[k]);}
    return sha(raw.data(),raw.size());
}
}
