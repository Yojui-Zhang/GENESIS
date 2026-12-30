#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace genesis_nc14 {

using DocId=std::uint16_t;
enum class Op:std::uint8_t { title,body,combined };
using Mode=Op;
struct Features { std::array<double,5> x{}; };

struct Hit {
    DocId id{};
    double score{};
    std::size_t line{}; // one-based original sanitized line number
    std::string snippet{};
    bool truncated{};
};
struct SearchResult {
    bool valid{};
    std::vector<Hit> hits{}; // at most three positive-score results
    std::size_t query_terms{},scored_docs{},term_lookups{};
    std::uint64_t cpu_ns{};
};
struct IndexCost {
    std::size_t documents{},source_bytes{},lines{},title_terms{},body_terms{},
                unique_terms{},term_entries{},estimate_bytes{};
};

namespace retrieval_detail {
constexpr std::size_t doc_limit=150,source_limit=8*1024*1024;
constexpr std::size_t query_limit=1024,snippet_limit=512,term_limit=250000;
using Counts=std::map<std::string,std::uint32_t>;
using DF=std::map<std::string,std::size_t>;
using Weights=std::map<std::string,double>;

// Strict UTF-8 scalars, independent of locale or filename.
inline bool scalar(std::string_view s,std::size_t& i,std::uint32_t& cp) noexcept {
    if(i>=s.size())return false;
    const auto b=static_cast<unsigned char>(s[i++]);
    unsigned n=0;std::uint32_t min=0;
    if(b<0x80)cp=b;
    else if(b>=0xc2&&b<=0xdf){cp=b&31;n=1;min=0x80;}
    else if(b>=0xe0&&b<=0xef){cp=b&15;n=2;min=0x800;}
    else if(b>=0xf0&&b<=0xf4){cp=b&7;n=3;min=0x10000;}
    else return false;
    if(n>s.size()-i)return false;
    for(unsigned j=0;j<n;++j){
        const auto x=static_cast<unsigned char>(s[i++]);
        if((x&0xc0)!=0x80)return false;
        cp=(cp<<6)|(x&63);
    }
    return cp>=min&&cp<=0x10ffff&&!(cp>=0xd800&&cp<=0xdfff);
}
inline bool letter(std::uint32_t c) noexcept {return (c>='A'&&c<='Z')||(c>='a'&&c<='z');}
inline bool digit(std::uint32_t c) noexcept {return c>='0'&&c<='9';}
inline bool cjk(std::uint32_t c) noexcept {
    return (c>=0x3400&&c<=0x4dbf)||(c>=0x4e00&&c<=0x9fff)||
           (c>=0xf900&&c<=0xfaff)||(c>=0x20000&&c<=0x2fa1f)||
           (c>=0x3040&&c<=0x30ff)||(c>=0x31f0&&c<=0x31ff)||
           (c>=0x1100&&c<=0x11ff)||(c>=0xac00&&c<=0xd7af);
}
struct Shape {std::size_t scalars{},cjk_count{},letters{},digits{};};
template<class Add>
bool tokens(std::string_view s,Add add,Shape* shape=nullptr) {
    std::string word,previous;
    bool long_word=false;
    auto flush=[&](){
        if(!word.empty()&&!long_word)add(word);
        word.clear();long_word=false;
    };
    for(std::size_t i=0;i<s.size();) {
        const auto start=i;std::uint32_t cp{};
        if(!scalar(s,i,cp))return false;
        if(shape){
            ++shape->scalars;shape->cjk_count+=cjk(cp);
            shape->letters+=letter(cp);shape->digits+=digit(cp);
        }
        if(letter(cp)||digit(cp)){
            previous.clear();
            if(word.size()>=128)long_word=true; // discard overlong atom, never truncate/merge
            else if(!long_word)word.push_back(static_cast<char>(cp>='A'&&cp<='Z'?cp+32:cp));
        }else{
            flush();
            if(cjk(cp)){
                const std::string current(s.substr(start,i-start));
                add(current);
                if(!previous.empty())add(previous+current);
                previous=current;
            }else previous.clear();
        }
    }
    flush();
    return true;
}
inline bool heading(std::string_view s) noexcept {
    std::size_t i=0;while(i<s.size()&&i<3&&s[i]==' ')++i;
    const auto start=i;
    while(i<s.size()&&s[i]=='#')++i;
    return i>start&&i-start<=6&&i<s.size()&&(s[i]==' '||s[i]=='\t');
}
inline double idf(std::size_t docs,std::size_t df) noexcept {
    return 1.0+std::log((static_cast<double>(docs)+1.0)/(static_cast<double>(df)+1.0));
}
inline double tf(std::uint32_t n) noexcept {return 1.0+std::log(static_cast<double>(n));}
inline double norm(const Counts& counts,const DF& df,std::size_t docs) {
    double sum=0;
    for(const auto& t:counts){const double w=tf(t.second)*idf(docs,df.at(t.first));sum+=w*w;}
    return std::sqrt(sum);
}
struct QueryVector {Weights weights{};double norm{};};
inline QueryVector query_vector(const Counts& counts,const DF& df,std::size_t docs) {
    QueryVector q{};double sum=0;
    for(const auto& t:counts){
        const auto d=df.find(t.first);if(d==df.end())continue;
        const double w=tf(t.second)*idf(docs,d->second);
        q.weights.emplace(t.first,w);sum+=w*w;
    }
    q.norm=std::sqrt(sum);return q;
}
inline double cosine(const Counts& doc,double dn,const DF& df,const QueryVector& q,
                     std::size_t docs,std::size_t& lookups) {
    if(!dn||!q.norm)return 0;
    double dot=0;
    for(const auto& t:q.weights){
        ++lookups;const auto f=doc.find(t.first);
        if(f!=doc.end())dot+=t.second*tf(f->second)*idf(docs,df.at(t.first));
    }
    return dot/(dn*q.norm);
}
inline std::string file_for(DocId id) {
    std::string s(3,'0');s[0]=static_cast<char>('0'+id/100);
    s[1]=static_cast<char>('0'+id/10%10);s[2]=static_cast<char>('0'+id%10);return s+".md";
}
inline bool number(std::string_view s,std::size_t& n) noexcept {
    if(s.empty())return false;
    n=0;
    for(char c:s){
        if(c<'0'||c>'9')return false;
        const unsigned d=static_cast<unsigned>(c-'0');
        if(n>(std::numeric_limits<std::size_t>::max()-d)/10)return false;
        n=n*10+d;
    }
    return true;
}
inline std::uint64_t elapsed(std::clock_t begin) noexcept {
    const auto end=std::clock();
    if(begin==static_cast<std::clock_t>(-1)||end==static_cast<std::clock_t>(-1)||end<begin)return 0;
    return static_cast<std::uint64_t>((static_cast<long double>(end)-static_cast<long double>(begin))*1000000000.0L/CLOCKS_PER_SEC);
}
} // namespace retrieval_detail

// Shared lexical index only. The sole loader reads opaque sanitized
// docs.tsv + numeric markdown files. No task, target, provenance path,
// answer label or raw Markdown destination is supplied to search.
class Index {
    using Counts=retrieval_detail::Counts;
    using DF=retrieval_detail::DF;
    struct Doc {
        DocId id{};
        std::vector<std::string> lines{};
        Counts title{},body{};
        double title_norm{},body_norm{};
    };
    std::vector<Doc> docs_{};
    DF title_df_{},body_df_{};
    IndexCost cost_{};

    bool read(const std::filesystem::path& dir) {
        using namespace retrieval_detail;
        std::ifstream manifest(dir/"docs.tsv",std::ios::binary);
        std::string line;
        if(!manifest||!std::getline(manifest,line)||line!="id\tfile\tlines")return false;
        std::array<bool,doc_limit+1> seen{};
        while(std::getline(manifest,line)){
            if(docs_.size()>=doc_limit||line.size()>128)return false;
            std::array<std::string,3> fields{};std::istringstream r(line);
            for(auto& x:fields)if(!std::getline(r,x,'\t'))return false;
            if(r.peek()!=std::char_traits<char>::eof())return false;
            std::size_t id=0,lines=0;
            if(fields[0].size()!=3||!number(fields[0],id)||!id||id>doc_limit||seen[id]||
               fields[1]!=file_for(static_cast<DocId>(id))||!number(fields[2],lines))return false;
            const auto path=dir/fields[1];
            if(std::filesystem::is_symlink(path)||!std::filesystem::is_regular_file(path))return false;
            const auto bytes=std::filesystem::file_size(path);
            if(!bytes||bytes>source_limit-cost_.source_bytes)return false;
            std::ifstream in(path,std::ios::binary);
            if(!in)return false;
            Doc doc{};doc.id=static_cast<DocId>(id);
            std::string text;
            while(std::getline(in,text)){
                auto& counts=heading(text)?doc.title:doc.body;
                const bool valid=tokens(text,[&](const std::string& token){++counts[token];});
                if(!valid||doc.title.size()+doc.body.size()>term_limit-cost_.term_entries)return false;
                doc.lines.push_back(text);
            }
            if(!in.eof()||in.bad()||doc.lines.size()!=lines)return false;
            cost_.source_bytes+=static_cast<std::size_t>(bytes);
            cost_.lines+=doc.lines.size();
            cost_.title_terms+=doc.title.size();cost_.body_terms+=doc.body.size();
            cost_.term_entries+=doc.title.size()+doc.body.size();
            for(const auto& t:doc.title)++title_df_[t.first];
            for(const auto& t:doc.body)++body_df_[t.first];
            seen[id]=true;docs_.push_back(std::move(doc));
        }
        if(!manifest.eof()||manifest.bad()||docs_.empty())return false;
        std::sort(docs_.begin(),docs_.end(),[](const Doc& a,const Doc& b){return a.id<b.id;});
        cost_.documents=docs_.size();
        cost_.unique_terms=title_df_.size();
        for(const auto& t:body_df_)if(!title_df_.count(t.first))++cost_.unique_terms;
        // Explicit logical estimate (node payload + three tree pointers,
        // string bytes, vector/string objects); not allocator RSS or exact heap.
        cost_.estimate_bytes=sizeof(Index)+docs_.capacity()*sizeof(Doc);
        for(auto& d:docs_){
            d.title_norm=norm(d.title,title_df_,docs_.size());
            d.body_norm=norm(d.body,body_df_,docs_.size());
            cost_.estimate_bytes+=d.lines.capacity()*sizeof(std::string);
            for(const auto& l:d.lines)cost_.estimate_bytes+=l.capacity()+1;
            for(const auto* field:{&d.title,&d.body})
                for(const auto& t:*field)cost_.estimate_bytes+=sizeof(Counts::value_type)+3*sizeof(void*)+t.first.capacity()+1;
        }
        for(const auto* field:{&title_df_,&body_df_})
            for(const auto& t:*field)cost_.estimate_bytes+=sizeof(DF::value_type)+3*sizeof(void*)+t.first.capacity()+1;
        return true;
    }

    static Hit evidence(const Doc& d,double score,const Counts& query,Op op) {
        using namespace retrieval_detail;
        std::size_t best=0,best_hits=0;
        for(std::size_t i=0;i<d.lines.size();++i){
            const auto& l=d.lines[i];const bool title=heading(l);
            if((op==Op::title&&!title)||(op==Op::body&&title))continue;
            std::size_t hits=0;
            tokens(l,[&](const std::string& t){hits+=query.count(t)!=0;});
            if(hits>best_hits){best_hits=hits;best=i;}
        }
        // Positive document score implies a matching field line.
        if(!best_hits)return {d.id,score,0,"",false};
        const auto& l=d.lines[best];
        auto end=std::min(l.size(),snippet_limit);
        while(end<l.size()&&(static_cast<unsigned char>(l[end])&0xc0)==0x80)--end;
        return {d.id,score,best+1,l.substr(0,end),end<l.size()};
    }

public:
    bool load(const std::filesystem::path& dir) {
        Index candidate;
        if(!candidate.read(dir))return false;
        *this=std::move(candidate);
        return true;
    }
    std::size_t size() const noexcept {return docs_.size();}
    const IndexCost& cost() const noexcept {return cost_;}

    bool valid_query(std::string_view query) const noexcept {
        if(query.empty()||query.size()>retrieval_detail::query_limit)return false;
        for(std::size_t i=0;i<query.size();){
            std::uint32_t cp{};
            if(!retrieval_detail::scalar(query,i,cp)||cp==0)return false;
        }
        return true;
    }
    Features features(std::string_view query) const {
        using namespace retrieval_detail;
        Features f{};
        if(!valid_query(query))return f;
        Counts q{};Shape shape{};
        if(!tokens(query,[&](const std::string& t){++q[t];},&shape)||!shape.scalars)return f;
        std::size_t covered=0;
        for(const auto& t:q)covered+=title_df_.count(t.first)||body_df_.count(t.first);
        const double n=static_cast<double>(shape.scalars);
        f.x={static_cast<double>(query.size())/query_limit,
             static_cast<double>(shape.cjk_count)/n,static_cast<double>(shape.letters)/n,
             static_cast<double>(shape.digits)/n,q.empty()?0.0:static_cast<double>(covered)/q.size()};
        return f;
    }

    SearchResult search(Op op,std::string_view query,const std::vector<DocId>& excluded={}) const {
        using namespace retrieval_detail;
        SearchResult out{};const auto started=std::clock();
        if(docs_.empty()||!valid_query(query)||op>Op::combined||excluded.size()>doc_limit)return out;
        Counts q{};
        if(!tokens(query,[&](const std::string& t){++q[t];}))return out;
        out.valid=true;out.query_terms=q.size();
        const auto qt=query_vector(q,title_df_,docs_.size()),qb=query_vector(q,body_df_,docs_.size());
        struct Ranked {const Doc* doc;double score;};
        std::vector<Ranked> ranked;ranked.reserve(docs_.size());
        for(const auto& d:docs_){
            if(std::find(excluded.begin(),excluded.end(),d.id)!=excluded.end())continue;
            ++out.scored_docs;
            double score=0;
            if(op!=Op::body)score+=cosine(d.title,d.title_norm,title_df_,qt,docs_.size(),out.term_lookups);
            if(op!=Op::title)score+=cosine(d.body,d.body_norm,body_df_,qb,docs_.size(),out.term_lookups);
            if(score>0)ranked.push_back({&d,score});
        }
        std::sort(ranked.begin(),ranked.end(),[](const Ranked& a,const Ranked& b){
            return a.score!=b.score?a.score>b.score:a.doc->id<b.doc->id;
        });
        for(std::size_t i=0;i<std::min<std::size_t>(3,ranked.size());++i)
            out.hits.push_back(evidence(*ranked[i].doc,ranked[i].score,q,op));
        out.cpu_ns=elapsed(started);
        return out;
    }
    SearchResult search(std::string_view query,Op op,const std::vector<DocId>& excluded={}) const {
        return search(op,query,excluded);
    }
};

} // namespace genesis_nc14
