#include "policy.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <tuple>
#include <utility>

namespace nc28 {
namespace {
constexpr std::size_t count_cap=1024;
// Conservative fixed charge for bounded candidate/receipt/validation scratch,
// including the returned Decision (at most four IDs and a short reason).
constexpr std::size_t scratch_charge=1024;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool valid_context(std::string_view s) noexcept {
    if(s.empty()||s.size()>128)return false;
    for(char x:s)if(!((x>='a'&&x<='z')||(x>='A'&&x<='Z')||(x>='0'&&x<='9')||x=='_'||x=='.'||x==':'||x=='-'))return false;
    return true;
}
std::uint64_t add(std::uint64_t a,std::uint64_t b){
    require(b<=std::numeric_limits<std::uint64_t>::max()-a,"NC28 bounded counter exhausted");return a+b;
}
bool contains(const std::vector<Id>& v,Id id) noexcept{return std::find(v.begin(),v.end(),id)!=v.end();}
// These prefixes are at most five entries. Insertion sort avoids any
// large-array sort machinery or unbounded scratch.
template<class T,std::size_t N,class Less>
void sort_prefix(std::array<T,N>& v,std::size_t n,Less less){
    require(n<=N,"NC28 fixed rank capacity");
    for(std::size_t i=1;i<n;++i){
        const auto x=v[i];std::size_t j=i;
        while(j&&less(x,v[j-1])){v[j]=v[j-1];--j;}
        v[j]=x;
    }
}
}
Policy::Policy(Kind k,std::string owner,std::string opaque_context)
    :kind_(k),self_(fm17::create_individual(owner)),context_(std::move(opaque_context)){
    require(valid_context(context_),"invalid NC28 opaque context");
    switch(kind_){
        case Kind::B0:case Kind::B1:case Kind::B3:case Kind::B4:break;
        case Kind::B2:counts_.reserve(count_cap);break;
        default:throw std::invalid_argument("invalid NC28 strategy");
    }
    require(logical_bytes()<=fm17::PRIVATE_LIMIT,"NC28 private byte cap exceeded");
}
bool Policy::context_matches(std::string owner,std::string context) const{
    return owner==self_.identity&&context==context_; // caller routing guard only
}
std::size_t Policy::logical_bytes() const{
    return own_bytes()+sizeof(*this)-sizeof(self_)+context_.capacity()+1+
        counts_.capacity()*sizeof(DemandCount)+scratch_charge;
}
std::size_t Policy::find(Id id) const noexcept {
    for(std::size_t k=0;k<resident_count_;++k)if(resident_[k].id==id)return k;
    return resident_count_;
}
bool Policy::matches(const ActorView& view,const std::array<Resident,slot_cap>& expected,std::size_t n) const noexcept{
    if(view.size()!=n||n>slot_cap)return false;
    std::size_t total=0;
    for(std::size_t j=0;j<view.size();++j){
        const auto& v=view[j];
        if(!v.bytes||v.bytes>byte_cap-total||(j&&view[j-1].id>=v.id))return false;
        total+=v.bytes;
        bool found=false;
        for(std::size_t i=0;i<n;++i)if(expected[i].id==v.id&&expected[i].bytes==v.bytes){found=true;break;}
        if(!found)return false;
    }
    return true;
}
Policy::Counter Policy::frequency(Id id) const noexcept{
    if(kind_==Kind::B2){for(const auto& c:counts_)if(c.id==id)return c.count;return 0;}
    if(kind_==Kind::B4){Counter n=0;for(std::size_t i=0;i<window_count_;++i)if(window_[i]==id)++n;return n;}
    return 0;
}
void Policy::record_demand(Id id){
    const Counter next=add(ordinal_,1);
    // Frequency covers only actual reads, including misses and bypassed IDs.
    // Do not silently trim or invent unseen counts if the bounded ledger fills.
    if(kind_==Kind::B2){
        auto it=std::find_if(counts_.begin(),counts_.end(),[id](const auto& c){return c.id==id;});
        if(it==counts_.end()){
            require(counts_.size()<count_cap,"NC28 B2 observed-ID capacity exhausted");
            counts_.push_back({id,1});
        }else it->count=add(it->count,1);
    }else if(kind_==Kind::B4){
        window_[window_next_]=id;window_next_=(window_next_+1)%window_.size();
        if(window_count_<window_.size())++window_count_;
    }
    ordinal_=next;
}
Decision Policy::ordered(Id,std::size_t bytes) const{
    std::size_t total=0;for(std::size_t i=0;i<resident_count_;++i)total+=resident_[i].bytes;
    if(resident_count_<slot_cap&&bytes<=byte_cap-total)return {Choice::KEEP,{},"fits current own slot and byte caps"};
    std::array<std::size_t,slot_cap> rank{};
    for(std::size_t i=0;i<resident_count_;++i)rank[i]=i;
    const auto key=[this](std::size_t i){
        const auto& r=resident_[i];
        const Counter primary=kind_==Kind::B2?frequency(r.id):kind_==Kind::B3?r.priority:0;
        return std::make_tuple(primary,r.recent,r.id);
    };
    sort_prefix(rank,resident_count_,[&](std::size_t a,std::size_t b){return key(a)<key(b);});
    Decision d{Choice::REPLACE,{},kind_==Kind::B1?"LRU minimal ordered victims":kind_==Kind::B2?"long-frequency then LRU minimal ordered victims":"GDSF H then LRU minimal ordered victims"};
    std::size_t count=resident_count_;
    for(std::size_t i=0;count>=slot_cap||bytes>byte_cap-total;++i){
        require(i<resident_count_,"NC28 insufficient legal ordered victims");
        const auto& r=resident_[rank[i]];d.victims.push_back(r.id);--count;total-=r.bytes;
    }
    require(!d.victims.empty(),"NC28 empty replacement");return d;
}
Decision Policy::ranked(Id id,std::size_t bytes) const{
    struct Candidate { Id id{};std::size_t bytes{};Counter score{},recent{};bool incoming=false; };
    std::array<Candidate,slot_cap+1> all{};
    for(std::size_t i=0;i<resident_count_;++i){
        const auto& r=resident_[i];all[i]={r.id,r.bytes,frequency(r.id)*r.bytes,r.recent,false};
    }
    all[resident_count_]={id,bytes,frequency(id)*bytes,ordinal_,true};
    const auto n=resident_count_+1;
    sort_prefix(all,n,[](const auto& a,const auto& b){
        if(a.score!=b.score)return a.score>b.score;
        if(a.recent!=b.recent)return a.recent>b.recent;
        return a.id<b.id;
    });
    std::array<Id,slot_cap> chosen{};std::size_t count=0,total=0;bool admit=false;
    for(std::size_t i=0;i<n;++i){
        const auto& r=all[i];if(count==slot_cap||r.bytes>byte_cap-total)continue;
        chosen[count++]=r.id;total+=r.bytes;admit=admit||r.incoming;
    }
    if(!admit)return {Choice::BYPASS,{},"incoming excluded by last32 demand-bytes rank"};
    Decision d{Choice::KEEP,{},"incoming selected by last32 demand-bytes rank"};
    for(std::size_t i=0;i<resident_count_;++i){
        const auto id0=resident_[i].id;
        if(std::find(chosen.begin(),chosen.begin()+count,id0)==chosen.begin()+count)d.victims.push_back(id0);
    }
    std::sort(d.victims.begin(),d.victims.end());
    if(!d.victims.empty())d.choice=Choice::REPLACE;
    return d;
}
Decision Policy::candidate(Id id,std::size_t bytes) const{
    if(!bytes||bytes>byte_cap)return {Choice::BYPASS,{},"actual source size not storable"};
    if(kind_==Kind::B0)return {Choice::BYPASS,{},"no persistent retention"};
    return kind_==Kind::B4?ranked(id,bytes):ordered(id,bytes);
}
Decision Policy::decide(Id id,std::size_t bytes,bool hit,const ActorView& current){
    require(!pending_.active,"NC28 prior actual miss awaits apply receipt");
    require(matches(current,resident_,resident_count_),"NC28 own resident view mismatch");
    const auto i=find(id);require(hit==(i<resident_count_),"NC28 actual hit/own ledger mismatch");
    if(hit)require(resident_[i].bytes==bytes,"NC28 actual hit size mismatch");
    // Actual read already occurred. This is the sole demand-clock increment.
    // On a hit, the real Workspace has already touched LRU recency.
    record_demand(id);
    if(hit){
        auto& r=resident_[i];r.recent=ordinal_;
        if(kind_==Kind::B3){r.frequency=add(r.frequency,1);r.priority=add(inflation_,r.frequency);}
        return {Choice::HIT,{},"actual retained-content hit"};
    }
    auto d=candidate(id,bytes);
    require(d.victims.size()<=slot_cap,"NC28 prospective victim cap");
    pending_.active=true;pending_.id=id;pending_.bytes=bytes;pending_.choice=d.choice;
    pending_.victim_count=d.victims.size();std::copy(d.victims.begin(),d.victims.end(),pending_.victims.begin());
    return d;
}
void Policy::commit_result(const Decision& d,const ApplyReceipt& receipt,const ActorView& after){
    require(pending_.active&&d.choice==pending_.choice&&d.victims.size()==pending_.victim_count&&
            std::equal(d.victims.begin(),d.victims.end(),pending_.victims.begin()),"NC28 actual apply does not match pending decision");
    require(receipt.choice==d.choice,"NC28 actual apply choice mismatch");
    if(!receipt.accepted){
        require(receipt.evicted.empty()&&receipt.written==0&&matches(after,resident_,resident_count_),"NC28 rejected apply changed own data");
        return; // No retained-state mutation or second demand charge; pending remains.
    }
    require(d.choice!=Choice::HIT&&receipt.evicted.size()==d.victims.size(),"NC28 actual apply victim mismatch");
    for(const auto id:d.victims)require(std::count(receipt.evicted.begin(),receipt.evicted.end(),id)==1,"NC28 actual victim absent or duplicated");
    const bool admit=d.choice==Choice::KEEP||d.choice==Choice::REPLACE;
    require(receipt.written==(admit?pending_.bytes:0),"NC28 actual source-byte write mismatch");
    std::array<Resident,slot_cap> next{};std::size_t count=0;Counter inflation=inflation_;
    if(kind_==Kind::B3&&!d.victims.empty()){
        const auto last=find(d.victims.back());require(last<resident_count_,"NC28 GDSF last actual victim missing");
        inflation=resident_[last].priority; // L becomes the last chosen/actual victim's H, and only now.
    }
    for(std::size_t i=0;i<resident_count_;++i)if(!contains(receipt.evicted,resident_[i].id))next[count++]=resident_[i];
    if(admit){
        require(count<slot_cap&&pending_.bytes>0&&pending_.bytes<=byte_cap,"NC28 accepted admission outside legal slot or size");
        Resident r{pending_.id,pending_.bytes,ordinal_,0,0};
        if(kind_==Kind::B3){r.frequency=1;r.priority=add(inflation,1);}
        next[count++]=r;
    }
    require(matches(after,next,count),"NC28 actual applied own resident view mismatch");
    resident_=next;resident_count_=count;inflation_=inflation;pending_={};
}
}
