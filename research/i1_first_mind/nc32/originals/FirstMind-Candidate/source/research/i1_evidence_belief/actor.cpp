#include "evidence.hpp"
#include <algorithm>
#include <iterator>
#include <map>
#include <set>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace nc15 {
namespace {
constexpr std::size_t claim_limit=8,ref_limit=32,byte_limit=16*1024;
using Records=std::vector<Evidence>;
using ScopeKey=std::pair<std::string,std::string>;

bool same_claim(const Evidence& a,const Evidence& b) {
    return a.effective_scope==b.effective_scope&&a.claim_key==b.claim_key;
}
bool same_ref(const Evidence& a,const Evidence& b) {
    return a.source_reference==b.source_reference&&a.source_revision==b.source_revision&&
           same_claim(a,b)&&a.evidence_location==b.evidence_location;
}
bool same_payload(const Evidence& a,const Evidence& b) {
    return same_ref(a,b)&&a.source_digest==b.source_digest&&a.claim_value==b.claim_value&&
           a.authority_basis==b.authority_basis&&a.version==b.version&&
           a.supersedes_version==b.supersedes_version&&a.original_line==b.original_line&&
           a.eligible==b.eligible;
}
bool hex(std::string_view s,std::size_t n) {
    return s.size()==n&&std::all_of(s.begin(),s.end(),[](char c){
        return (c>='0'&&c<='9')||(c>='a'&&c<='f');
    });
}
bool valid(const Evidence& e) {
    if(e.source_reference.empty()||!hex(e.source_revision,40)||!hex(e.source_digest,64)||
       e.effective_scope.empty()||e.claim_key.empty()||e.evidence_location.empty()||
       e.original_line.empty())return false;
    // acquire() is the trust boundary for actual document provenance,
    // eligibility and any explicitly verified formal supersession edge.
    // A qualified claim can have no supersedes edge (e.g. plan scope).
    if(e.eligible&&(e.claim_value.empty()||e.authority_basis.empty()||e.version.empty()||
                   e.version==e.supersedes_version))return false;
    return true;
}
std::size_t bytes(const Records& rs) {
    std::size_t n=sizeof(Actor); // includes B1 arrival indexes and input order
    for(const auto& r:rs){
        n+=sizeof(Evidence);
        for(const auto* p:{&r.source_reference,&r.source_revision,&r.source_digest,
                          &r.effective_scope,&r.claim_key,&r.claim_value,
                          &r.evidence_location,&r.authority_basis,&r.version,
                          &r.supersedes_version,&r.original_line}){
            if(p->size()>=byte_limit||n>=byte_limit||p->size()+1>byte_limit-n)
                return byte_limit+1;
            n+=p->size()+1;
        }
    }
    return n;
}
std::vector<ScopeKey> keys(const Records& rs) {
    std::vector<ScopeKey> out;
    for(const auto& r:rs){
        ScopeKey k{r.effective_scope,r.claim_key};
        if(std::find(out.begin(),out.end(),k)==out.end())out.push_back(std::move(k));
    }
    return out;
}
Records selected(const Records& rs,const std::string& scope,const std::string& key) {
    Records out;
    for(const auto& r:rs)
        if(r.eligible&&r.effective_scope==scope&&r.claim_key==key)out.push_back(r);
    return out;
}
BeliefView absent(const Records& rs,const std::string& scope,const std::string& key) {
    Records outside;
    for(const auto& r:rs)
        if(r.claim_key==key&&(r.effective_scope!=scope||!r.eligible))outside.push_back(r);
    if(!outside.empty())return {"out_of_scope","","observed evidence is outside the requested authority scope or ineligible",std::move(outside)};
    return {"unknown","","no eligible observed evidence for this scope and claim",{}};
}

// There is no numeric-version comparison, arrival heuristic or hidden
// lookup. Every hop must start from an actually observed eligible record
// in this exact scope/key. Disagreement about a version's parent blocks
// that edge. Missing bridge versions cannot confer transitive authority.
std::string predecessor(const Records& rs,const std::string& version) {
    bool seen=false;std::string p;
    for(const auto& r:rs)if(r.version==version){
        if(!seen){p=r.supersedes_version;seen=true;}
        else if(p!=r.supersedes_version)return {};
    }
    return p;
}
bool reaches(const Records& rs,const std::string& newer,const std::string& older) {
    if(newer==older||newer.empty()||older.empty())return false;
    std::set<std::string> seen;
    std::string at=newer;bool hit=false;
    while(!at.empty()){
        if(!seen.insert(at).second)return false; // never certify cyclic authority
        if(at==older)hit=true;
        at=predecessor(rs,at);
    }
    return hit;
}
std::string superseder(const Records& rs,const std::string& version) {
    for(const auto& r:rs)if(reaches(rs,r.version,version))return r.version;
    return {};
}
bool agrees(const Records& rs) {
    return !rs.empty()&&std::all_of(rs.begin(),rs.end(),[&](const Evidence& r){return r.claim_value==rs.front().claim_value;});
}
std::string version_list(const Records& rs) {
    std::set<std::string> unique;std::string out;
    for(const auto& r:rs)if(unique.insert(r.version).second){
        if(!out.empty())out+=", ";
        out+=r.version;
    }
    return out;
}
} // namespace

void Actor::learn(const Bundle& bundle) {
    if(bundle.id.empty()||bundle.records.empty()||bundle.records.size()>ref_limit)
        throw std::runtime_error("empty or oversized evidence bundle");
    const unsigned arrival=bundle.records.front().observed_order;
    if(!records_.empty()&&arrival<=order_)
        throw std::runtime_error("non-increasing evidence receipt order");
    // All-or-none admission; the transient candidate cannot modify the
    // actor if source custody, scope or bounded-capacity checks fail.
    Records next=records_;auto latest=latest_;auto claims=keys(next);
    for(const auto& e:bundle.records){
        if(!valid(e)||e.observed_order!=arrival)
            throw std::runtime_error("malformed or inconsistent acquired evidence");
        ScopeKey k{e.effective_scope,e.claim_key};
        auto ki=std::find(claims.begin(),claims.end(),k);
        if(ki==claims.end()){
            if(claims.size()>=claim_limit)throw std::runtime_error("claim capacity exceeded");
            claims.push_back(k);ki=std::prev(claims.end());
        }
        const auto slot=static_cast<std::size_t>(ki-claims.begin());
        auto ref=std::find_if(next.begin(),next.end(),[&](const Evidence& r){return same_ref(r,e);});
        std::size_t index=0;
        if(ref!=next.end()){
            if(!same_payload(*ref,e))throw std::runtime_error("immutable source reference changed");
            index=static_cast<std::size_t>(ref-next.begin());
            // This real reacquisition changes B1, but not original custody,
            // B0, majority votes, or formal authority.
        }else{
            if(next.size()>=ref_limit)throw std::runtime_error("source reference capacity exceeded");
            index=next.size();next.push_back(e);
        }
        if(e.eligible)latest[slot]=index+1;
        if(bytes(next)>byte_limit)throw std::runtime_error("private logical byte capacity exceeded");
    }
    records_=std::move(next);latest_=latest;order_=arrival;
}

BeliefView Actor::believe(const std::string& scope,const std::string& key) const {
    const auto rs=selected(records_,scope,key);
    if(rs.empty())return absent(records_,scope,key);
    Records active,old;
    for(const auto& r:rs){
        if(superseder(rs,r.version).empty())active.push_back(r);
        else old.push_back(r);
    }
    if(active.empty())return {"conflict","","no certifiable active observed authority",rs};
    if(!agrees(active))return {"conflict","","incomparable or same-version eligible observed claims disagree; active versions: "+version_list(active),std::move(active)};
    std::string reason="only observed eligible non-superseded claims in this scope agree; active versions: "+version_list(active);
    if(!old.empty())reason+="; observed formal lineage supersedes: "+version_list(old);
    reason+="; no assertion of unobserved global current authority";
    const auto value=active.front().claim_value;
    return {"supported",value,std::move(reason),std::move(active)};
}

BeliefView Actor::historical(const std::string& scope,const std::string& key,const std::string& version) const {
    const auto rs=selected(records_,scope,key);
    if(rs.empty())return absent(records_,scope,key);
    Records wanted;
    for(const auto& r:rs)if(r.version==version)wanted.push_back(r);
    if(wanted.empty())return {"unknown","","requested historical version has not been observed in this scope",{}};
    if(!agrees(wanted))return {"conflict","","observed historical records disagree at the requested version",std::move(wanted)};
    const auto value=wanted.front().claim_value;
    const auto successor=superseder(rs,version);
    if(!successor.empty())return {"superseded",value,"historical value retained; verified observed formal lineage from "+successor+" supersedes "+version,std::move(wanted)};
    return {"supported",value,"observed historical value; no verified observed superseding chain to this version",std::move(wanted)};
}

std::vector<Evidence> Actor::history(const std::string& scope,const std::string& key) const {
    Records out;
    for(const auto& r:records_)if(r.effective_scope==scope&&r.claim_key==key)out.push_back(r);
    return out; // immutable first-observation order, including any ineligible scoped records
}
std::vector<Evidence> Actor::inspected() const {return records_;}
std::vector<std::string> Actor::baselines(const std::string& scope,const std::string& key) const {
    std::vector<std::string> out(4);
    const auto rs=selected(records_,scope,key);
    if(rs.empty())return out;
    out[0]=rs.front().claim_value; // B0 first eligible receipt
    const auto claims=keys(records_);
    const auto ci=std::find(claims.begin(),claims.end(),ScopeKey{scope,key});
    if(ci!=claims.end()){
        const auto k=static_cast<std::size_t>(ci-claims.begin());
        if(latest_[k])out[1]=records_.at(latest_[k]-1).claim_value; // B1 last eligible arrival, duplicates included
    }
    // B2 one vote per distinct eligible scoped version+claim value.
    // Acquiring the same semantic clause again or in a new copy does not
    // create independent votes. Distinct contradictory values are not
    // collapsed. A tie returns empty (no majority answer).
    std::set<std::pair<std::string,std::string>> votes;
    std::map<std::string,std::size_t> counts;
    for(const auto& r:rs)if(votes.emplace(r.version,r.claim_value).second)++counts[r.claim_value];
    std::size_t maximum=0;bool tie=false;
    for(const auto& c:counts){
        if(c.second>maximum){maximum=c.second;out[2]=c.first;tie=false;}
        else if(c.second==maximum)tie=true;
    }
    if(tie)out[2].clear();
    const auto resolved=believe(scope,key);
    if(resolved.status=="supported")out[3]=resolved.value; // B3 authority semantics, no votes
    return out;
}
std::size_t Actor::logical_bytes() const {return bytes(records_);}
} // namespace nc15
