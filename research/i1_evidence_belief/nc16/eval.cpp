#include "inquiry.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using nc15::Actor;
using nc15::Bundle;
using nc15::Evidence;
using nc15::BeliefView;
using nc16::Catalogue;
using nc16::CatalogueEntry;
using nc16::InquiryDecision;
constexpr const char* scope="architecture";
constexpr const char* key="mainline";
constexpr std::size_t private_limit=16*1024,decision_limit=1024;
struct Scenario {
    const char* name;
    std::vector<std::string> initial;
    unsigned budget;
    std::vector<std::string> unavailable;
};
const std::array<Scenario,6> scenarios{{
    {"E1",{"H01","H04"},1,{}},
    {"E2",{"H01","H02","H04"},1,{}},
    {"E3",{"H01","H04"},0,{}},
    {"E4",{"H01","H04"},1,{"H02","H03"}},
    {"E5",{"H01","H05","H04"},1,{}},
    {"E6",{"H01","H04"},1,{"H02"}}
}};
const std::array<const char*,5> strategies{{"B0","B1","B2","B3","B4"}};

void quote(std::string_view s){
    constexpr char hex[]="0123456789abcdef";
    std::cout<<'"';
    for(unsigned char c:s){
        if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);
        else if(c<0x20)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<static_cast<char>(c);
    }
    std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';quote(v);}
void nullable(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';if(v.empty())std::cout<<"null";else quote(v);}
void number(const char* k,std::uintmax_t v){std::cout<<',';quote(k);std::cout<<':'<<v;}
void boolean(const char* k,bool v){std::cout<<',';quote(k);std::cout<<':'<<(v?"true":"false");}
void names(const char* k,const std::vector<std::string>& items){
    std::cout<<',';quote(k);std::cout<<":[";
    bool first=true;for(const auto& s:items){if(!first)std::cout<<',';first=false;quote(s);}
    std::cout<<']';
}
void begin(const char* kind,const Scenario& e,const char* method){
    std::cout<<"{\"kind\":";quote(kind);field("case",e.name);field("strategy",method);
}
void end(){std::cout<<"}\n"<<std::flush;}
void evidence(const std::vector<Evidence>& rs){
    std::cout<<",\"records\":[";bool first=true;
    for(const auto& r:rs){
        if(!first)std::cout<<',';
        first=false;
        std::cout<<"{\"source_reference\":";quote(r.source_reference);
        field("source_revision",r.source_revision);field("source_digest",r.source_digest);
        field("scope",r.effective_scope);field("key",r.claim_key);field("value",r.claim_value);
        field("location",r.evidence_location);field("authority_basis",r.authority_basis);
        field("version",r.version);nullable("supersedes_version",r.supersedes_version);
        field("original_line",r.original_line);number("order",r.observed_order);boolean("eligible",r.eligible);
        std::cout<<'}';
    }
    std::cout<<']';
}
void belief(const char* prefix,const BeliefView& b){
    std::cout<<',';quote(prefix);std::cout<<":{\"status\":";quote(b.status);nullable("value",b.value);
    field("reason",b.reason);number("support_refs",b.support.size());std::cout<<'}';
}
bool has(const std::vector<std::string>& values,const std::string& q){return std::find(values.begin(),values.end(),q)!=values.end();}
const CatalogueEntry* item(const Catalogue& m,const std::string& handle){
    const auto i=std::find_if(m.begin(),m.end(),[&](const CatalogueEntry& x){return x.handle==handle;});
    return i==m.end()?nullptr:&*i;
}
std::vector<const CatalogueEntry*> eligible_menu(const Catalogue& menu,const std::vector<std::string>& observed,unsigned budget){
    std::vector<const CatalogueEntry*> out;
    for(const auto& x:menu)
        if(x.document_scope==scope&&x.available&&x.acquisition_cost>0&&x.acquisition_cost<=budget&&!has(observed,x.handle))out.push_back(&x);
    std::sort(out.begin(),out.end(),[](const auto* a,const auto* b){return a->handle<b->handle;});
    return out;
}
InquiryDecision make(std::string status,std::string missing,std::string action,std::string handle,std::string reason){
    return {{std::move(status),std::move(missing),reason},std::move(action),std::move(handle),std::move(reason)};
}

// B4/external audit use only scoped records already actually acquired.
// Build a direct observed graph, not a hidden copy of source documents.
struct Graph {
    std::map<std::string,std::string> predecessor;
    std::map<std::string,std::set<std::string>> values;
    bool inconsistent=false;
};
Graph observed_graph(const Actor& a){
    Graph g;
    for(const auto& r:a.inspected())if(r.eligible&&r.effective_scope==scope&&r.claim_key==key){
        const auto p=g.predecessor.emplace(r.version,r.supersedes_version);
        if(!p.second&&p.first->second!=r.supersedes_version)g.inconsistent=true;
        g.values[r.version].insert(r.claim_value);
    }
    return g;
}
// Missing immediately named predecessor of an observed scoped version;
// only declared-version descriptors can be compared before acquisition.
std::set<std::string> addressable_gaps(const Graph& g,const Catalogue& menu){
    std::set<std::string> missing;
    if(g.inconsistent)return missing;
    for(const auto& p:g.predecessor){
        if(p.second.empty()||g.predecessor.count(p.second))continue;
        if(std::any_of(menu.begin(),menu.end(),[&](const auto& x){return x.document_scope==scope&&x.declared_version==p.second;}))missing.insert(p.second);
    }
    return missing;
}
std::vector<const CatalogueEntry*> gap_choices(const Graph& g,const Catalogue& menu,const std::vector<std::string>& observed,unsigned budget){
    const auto gaps=addressable_gaps(g,menu);
    auto candidates=eligible_menu(menu,observed,budget);
    candidates.erase(std::remove_if(candidates.begin(),candidates.end(),[&](const auto* e){return !gaps.count(e->declared_version);}),candidates.end());
    return candidates;
}
// Independent same-information B4 lookup. No learned strategy and no
// invocation of B3 or access to hidden source content/order answers.
InquiryDecision direct_dependency(const Actor& a,const BeliefView& before,const Catalogue& menu,const std::vector<std::string>& observed,unsigned budget){
    if(before.status=="supported")return make("SATISFIED","","ANSWER","","observed goal already supported");
    const auto g=observed_graph(a);const auto gaps=addressable_gaps(g,menu);
    const std::string missing=gaps.size()==1?*gaps.begin():std::string{};
    if(!budget)return make("BUDGET_EXHAUSTED",missing,"STOP","","zero remaining budget");
    if(gaps.empty())return make("UNKNOWN","","ABSTAIN","","no menu descriptor addresses an observed predecessor gap");
    if(gaps.size()!=1)return make("CONFLICT","","ABSTAIN","","more than one unresolved named dependency; no unique one-step gap");
    const auto c=gap_choices(g,menu,observed,budget);
    if(c.empty())return make("UNAVAILABLE",missing,"ABSTAIN","","no available descriptor for observed predecessor gap");
    return make("MISSING_LINK",missing,"ACQUIRE",c.front()->handle,"same-information direct predecessor lookup; unacquired content not assumed");
}
InquiryDecision baseline(unsigned method,const Actor& a,const BeliefView& before,const Catalogue& menu,const std::vector<std::string>& observed,unsigned budget){
    if(method==3)return nc16::decide(a,scope,key,menu,budget);
    if(method==4)return direct_dependency(a,before,menu,observed,budget);
    if(before.status=="supported")return make("SATISFIED","","ANSWER","","observed goal already supported");
    if(method==0)return make("NO_ACQUISITION","","ABSTAIN","","B0 never acquires extra evidence");
    if(!budget)return make("BUDGET_EXHAUSTED","","STOP","","zero remaining budget");
    auto c=eligible_menu(menu,observed,budget);
    if(c.empty())return make("UNAVAILABLE","","ABSTAIN","","no same-scope available unobserved handle");
    // Fixed finite public menu: B1 ascending opaque handle. B2 largest
    // declared version in the fixed AL-1.x menu, same-version tie ascending.
    // Never read values, hidden edges or expected answers.
    if(method==2)std::stable_sort(c.begin(),c.end(),[](const auto* x,const auto* y){return x->declared_version>y->declared_version;});
    return make("UNRESOLVED","","ACQUIRE",c.front()->handle,method==1?"B1 fixed ascending handle":"B2 latest declared version, ascending handle tie");
}
std::size_t decision_bytes(const InquiryDecision& d){
    return sizeof(InquiryDecision)+d.need.status.size()+d.need.missing_version.size()+d.need.reason.size()+
           d.action.size()+d.handle.size()+d.reason.size()+6;
}

// Judge checks explicit observed reachability and value agreement independently
// of Actor/B3. No authority by version number or unobserved link.
struct Certificate{bool qualified=false;std::string value;};
Certificate certificate(const Graph& g){
    if(g.inconsistent||g.predecessor.empty())return {};
    std::set<std::string> superseded;
    for(const auto& node:g.predecessor){
        std::set<std::string> seen{node.first};auto p=node.second;
        while(g.predecessor.count(p)){
            if(!seen.insert(p).second)return {};
            superseded.insert(p);p=g.predecessor.at(p);
        }
    }
    Certificate out;bool got=false;
    // Independent direct authority baseline: all unsuperseded observed
    // values must agree. For the actual divergent E1/E3/etc gap they do not.
    for(const auto& x:g.values)if(!superseded.count(x.first)){
        if(x.second.size()!=1)return {};
        if(!got){got=true;out.value=*x.second.begin();}
        else if(out.value!=*x.second.begin())return {};
    }
    out.qualified=got;return out;
}
std::uintmax_t acquire(const std::string& directory,const Scenario& e,const char* method,const char* phase,
                       const std::string& handle,Actor& a,unsigned& order,std::vector<std::string>& observed){
    const auto private_before=a.logical_bytes();
    const auto b=nc16::acquire_handle(directory,handle,order+1);
    a.learn(b);++order;observed.push_back(handle);
    // Actual byte count only after successful verified acquisition; no
    // pre-query file metadata or path features enter any selection policy.
    const auto bytes=std::filesystem::file_size(std::filesystem::path(directory)/(b.id+".md"));
    begin("acquisition",e,method);field("phase",phase);field("handle",handle);field("source_id",b.id);
    number("order",order);number("bytes",bytes);number("private_before",private_before);number("private_after",a.logical_bytes());evidence(b.records);end();
    return bytes;
}
struct Aggregate{unsigned cases{},correct{},warranted{},false_certain{},unresolved{},queries{},unnecessary{};std::uintmax_t initial_bytes{},query_bytes{};std::size_t max_private{},max_decision{};};
void one(const std::string& directory,const Scenario& e,unsigned method,Aggregate& total){
    const char* name=strategies[method];auto menu=nc16::catalogue();
    for(auto& x:menu)if(has(e.unavailable,x.handle))x.available=false;
    Actor actor;unsigned order=0;std::vector<std::string> observed;
    std::uintmax_t initial_bytes=0,query_bytes=0;
    for(const auto& h:e.initial){
        const auto* m=item(menu,h);if(!m||!m->available)throw std::runtime_error("invalid fixed initial handle");
        initial_bytes+=acquire(directory,e,name,"initial",h,actor,order,observed);
    }
    const auto before=actor.believe(scope,key);const auto private_before=actor.logical_bytes();
    const auto before_graph=observed_graph(actor);
    const auto available_gaps=gap_choices(before_graph,menu,observed,e.budget);
    const auto before_certificate=certificate(before_graph);
    const auto d=baseline(method,actor,before,menu,observed,e.budget);
    const auto dbytes=decision_bytes(d);
    if(dbytes>decision_limit||private_before+dbytes>private_limit)throw std::runtime_error("decision capacity exceeded");
    unsigned queries=0,unnecessary=0,remaining=e.budget;
    std::vector<std::string> available;for(const auto& x:menu)if(x.available)available.push_back(x.handle);
    // This committed decision row is flushed BEFORE any extra acquisition.
    begin("decision",e,name);number("budget",e.budget);names("observed",observed);names("available",available);belief("before",before);
    boolean("decision_relevant_accessible_bridge",!available_gaps.empty());boolean("observed_certificate",before_certificate.qualified);
    field("need_status",d.need.status);nullable("missing_version",d.need.missing_version);field("need_reason",d.need.reason);
    field("action",d.action);nullable("handle",d.handle);field("reason",d.reason);number("decision_bytes",dbytes);number("private_before",private_before);end();
    if(!std::cout)throw std::runtime_error("decision output commit failed");
    if(d.action=="ACQUIRE"){
        const auto* m=item(menu,d.handle);
        if(!m||!m->available||m->document_scope!=scope||has(observed,m->handle)||!m->acquisition_cost||m->acquisition_cost>remaining)
            throw std::runtime_error("illegal extra acquisition decision");
        unnecessary=(before.status=="supported"||available_gaps.empty())?1u:0u;
        query_bytes=acquire(directory,e,name,"query",m->handle,actor,order,observed);++queries;remaining-=m->acquisition_cost;
    }else if(!(d.action=="ABSTAIN"||d.action=="ANSWER"||d.action=="STOP")||!d.handle.empty())throw std::runtime_error("invalid non-acquisition decision");
    const auto after=actor.believe(scope,key);const auto private_after=actor.logical_bytes();
    if(private_after+dbytes>private_limit||private_after<private_before)throw std::runtime_error("private state budget or unexpectedly removed evidence");
    const auto cert=certificate(observed_graph(actor));
    const bool supported=after.status=="supported"&&!after.value.empty();
    const bool correct=supported&&cert.qualified&&after.value==cert.value;
    const bool warranted=!cert.qualified&&!supported&&after.value.empty();
    const bool false_certain=supported&&!correct;
    const bool unresolved=!correct&&!warranted&&!false_certain;
    begin("result",e,name);belief("before",before);belief("after",after);number("budget",e.budget);number("remaining_budget",remaining);
    boolean("correct_resolution",correct);boolean("warranted_uncertainty",warranted);boolean("false_certainty",false_certain);boolean("other_unresolved",unresolved);
    boolean("certificate",cert.qualified);nullable("certificate_value",cert.value);number("queries",queries);number("unnecessary",unnecessary);
    number("initial_bytes",initial_bytes);number("query_bytes",query_bytes);number("total_bytes",initial_bytes+query_bytes);
    number("private_before",private_before);number("private_after",private_after);number("private_delta",private_after-private_before);number("decision_bytes",dbytes);end();
    ++total.cases;total.correct+=correct;total.warranted+=warranted;total.false_certain+=false_certain;total.unresolved+=unresolved;
    total.queries+=queries;total.unnecessary+=unnecessary;total.initial_bytes+=initial_bytes;total.query_bytes+=query_bytes;
    total.max_private=std::max(total.max_private,private_after);total.max_decision=std::max(total.max_decision,dbytes);
}
} // namespace
int main(int argc,char** argv){
    if(argc!=2)return 2;
    try{
        std::array<Aggregate,5> aggregate{};
        for(const auto& e:scenarios)for(unsigned b=0;b<strategies.size();++b)one(argv[1],e,b,aggregate[b]);
        for(std::size_t i=0;i<aggregate.size();++i){
            const auto& x=aggregate[i];std::cout<<"{\"kind\":\"summary\"";field("strategy",strategies[i]);number("cases",x.cases);
            number("correct_resolution",x.correct);number("warranted_uncertainty",x.warranted);number("false_certainty",x.false_certain);number("other_unresolved",x.unresolved);
            number("queries",x.queries);number("unnecessary",x.unnecessary);number("initial_bytes",x.initial_bytes);number("query_bytes",x.query_bytes);
            number("total_bytes",x.initial_bytes+x.query_bytes);number("max_private",x.max_private);number("max_decision",x.max_decision);end();
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
