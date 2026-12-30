#include "workspace.hpp"
#include "policy.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

namespace {
using namespace nc28;
namespace fs=std::filesystem;
constexpr std::size_t actor_cap=32768, intervention_cap=8, future_cap=32;
constexpr std::string_view base="892a4a1f1f98229acfd422ce8432944138fcebc6";
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string sha_text(std::string_view x){
    unsigned char digest[SHA256_DIGEST_LENGTH];
    require(SHA256(reinterpret_cast<const unsigned char*>(x.data()),x.size(),digest)!=nullptr,"SHA256 failed");
    const char* digits="0123456789abcdef";std::string s; s.reserve(64);
    for(unsigned char d:digest){s.push_back(digits[d>>4]);s.push_back(digits[d&15]);}return s;
}
bool hex_token(std::string_view s,std::size_t n){return s.size()==n&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});}
std::size_t number(std::string_view s){
    require(!s.empty()&&(s.size()==1||s[0]!='0'),"noncanonical integer");std::size_t n=0;
    for(char c:s){require(c>='0'&&c<='9'&&n<=(std::numeric_limits<std::size_t>::max()-static_cast<unsigned>(c-'0'))/10,"integer overflow or invalid");n=n*10+static_cast<unsigned>(c-'0');}return n;
}
std::vector<std::string> split(const std::string& s){
    std::vector<std::string> v;std::size_t p=0;
    for(;;){const auto q=s.find('\t',p);v.push_back(s.substr(p,q==std::string::npos?q:q-p));if(q==std::string::npos){break;}p=q+1;}return v;
}
std::vector<std::vector<std::string>> tsv(const fs::path& p,const char* header,std::size_t columns){
    std::ifstream in(p);require(bool(in),"missing qualified TSV");std::string line;require(bool(std::getline(in,line))&&line==header,"qualified TSV header mismatch");
    std::vector<std::vector<std::string>> v;
    while(std::getline(in,line)){
        require(!line.empty()&&line.size()<=8192&&line.find('\r')==std::string::npos,"invalid TSV line");auto fields=split(line);
        require(fields.size()==columns,"qualified TSV columns mismatch");v.push_back(std::move(fields));
    }
    require(in.eof()&&!v.empty(),"qualified TSV empty or read failed");return v;
}
std::string read_text(const fs::path& p,std::size_t cap){
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=cap,"expected bounded regular input file");
    std::ifstream in(p,std::ios::binary);require(bool(in),"cannot read input");std::string x(static_cast<std::size_t>(fs::file_size(p)),'\0');
    in.read(x.data(),static_cast<std::streamsize>(x.size()));require(bool(in)&&in.peek()==std::char_traits<char>::eof(),"input read mismatch");return x;
}
std::string json_string_field(const std::string& x,std::string_view key){
    // Narrow trusted, frozen A report gate; no other JSON is interpreted.
    const std::string needle="\""+std::string(key)+"\"";const auto at=x.find(needle);
    require(at!=std::string::npos&&x.find(needle,at+needle.size())==std::string::npos,"missing or duplicate admission field");
    auto i=at+needle.size();while(i<x.size()&&std::isspace(static_cast<unsigned char>(x[i])))++i;
    require(i<x.size()&&x[i++]==':',"invalid admission key delimiter");while(i<x.size()&&std::isspace(static_cast<unsigned char>(x[i])))++i;
    require(i<x.size()&&x[i++]=='\"',"invalid admission field value");const auto end=x.find('"',i);require(end!=std::string::npos,"invalid admission field value");return x.substr(i,end-i);
}
void quote(std::string_view v){
    static constexpr char h[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:v){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<32)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<",\""<<k<<"\":";quote(v);}
void num(const char* k,std::size_t v){std::cout<<",\""<<k<<"\":"<<v;}
void flag(const char* k,bool v){std::cout<<",\""<<k<<"\":"<<(v?"true":"false");}
void begin(const char* k){std::cout<<"{\"kind\":";quote(k);}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"raw output write failed");}
void ids(const std::vector<Id>& v){std::cout<<'[';for(std::size_t i=0;i<v.size();++i){if(i){std::cout<<',';}quote(id_hex(v[i]));}std::cout<<']';}
const char* choice(Choice c){switch(c){case Choice::HIT:return "HIT";case Choice::KEEP:return "KEEP";case Choice::REPLACE:return "REPLACE";case Choice::BYPASS:return "BYPASS";}throw std::runtime_error("invalid retention choice");}
std::string policy_name(Kind k){switch(k){case Kind::B0:return "B0";case Kind::B1:return "B1";case Kind::B2:return "B2";case Kind::B3:return "B3";case Kind::B4:return "B4";}throw std::runtime_error("invalid policy kind");}
constexpr std::array<Kind,5> kinds{{Kind::B0,Kind::B1,Kind::B2,Kind::B3,Kind::B4}};
struct Meta{std::size_t bytes{};std::string sha;};
struct Demand{std::size_t original{};std::string unit;Id id{};};
struct Inputs{std::map<Id,Meta> objects;std::vector<Demand> structured,shuffled;std::size_t units{};};
Inputs read_inputs(const fs::path& dir,const SourceStore& ss,const std::string& seed){
    Inputs out;
    for(const auto& r:tsv(dir/"objects.tsv","object_id\tpath\tsize\tsha\tblob",5)){
        require(hex_token(r[0],16)&&hex_token(r[3],64)&&!r[1].empty(),"invalid object metadata");
        const Id id=parse_id(r[0]);const auto n=number(r[2]);
        require(id_hex(id)==r[0]&&ss.contains(id)&&ss.size(id)==n&&ss.digest(id)==r[3]&&out.objects.emplace(id,Meta{n,r[3]}).second,"object metadata mismatch");
        begin("source_catalog");field("object_id",r[0]);num("size",n);field("sha",r[3]);end();
    }
    std::set<std::string> units;
    for(const auto& r:tsv(dir/"units.tsv","unit_id\tpath\tfamily",3))require(hex_token(r[0],16)&&units.insert(r[0]).second,"invalid/duplicate unit");
    out.units=units.size();std::map<std::string,std::vector<Demand>> by_unit;std::string prev;std::set<Id> requested;std::set<Id> within;
    for(const auto& r:tsv(dir/"requests.tsv","seq\tunit_id\tobject_id",3)){
        const auto seq=number(r[0]);require(seq==out.structured.size()+1&&units.count(r[1])&&hex_token(r[2],16),"invalid demand sequence");
        const auto id=parse_id(r[2]);require(out.objects.count(id),"unknown qualified demand ID");
        if(r[1]!=prev){require(!by_unit.count(r[1]),"noncontiguous translation unit");within.clear();prev=r[1];}
        require(within.insert(id).second,"duplicate within translation unit");requested.insert(id);Demand d{seq,r[1],id};out.structured.push_back(d);by_unit[r[1]].push_back(std::move(d));
    }
    require(by_unit.size()==units.size()&&requested.size()==out.objects.size(),"qualified input coverage mismatch");
    std::vector<std::pair<std::string,std::string>> order;
    for(const auto& u:units){std::string wire=seed;wire.push_back('\0');wire+=u;order.emplace_back(sha_text(wire),u);}
    std::sort(order.begin(),order.end());
    for(const auto& q:order){const auto& v=by_unit.at(q.second);out.shuffled.insert(out.shuffled.end(),v.begin(),v.end());}
    require(out.shuffled.size()==out.structured.size(),"shuffled denominator mismatch");return out;
}
void emit_state(const Workspace& w){
    const auto v=w.observe();const auto dig=w.digests();const auto order=w.lru_order();std::size_t sum=0;
    require(v.size()==w.count()&&v.size()==dig.size()&&v.size()==order.size()&&v.size()<=slot_cap&&w.bytes()<=byte_cap,"workspace capacity/shape mismatch");
    std::set<Id> a,b;std::cout<<"{\"slots\":[";
    for(std::size_t i=0;i<v.size();++i){
        const auto s=v[i];const auto it=std::find_if(dig.begin(),dig.end(),[&](const auto& x){return x.first==s.id;});
        require(it!=dig.end()&&hex_token(it->second,64)&&a.insert(s.id).second&&(!i||v[i-1].id<s.id),"workspace digest/slot mismatch");
        if(i)std::cout<<',';
        std::cout<<"{\"id\":";quote(id_hex(s.id));num("bytes",s.bytes);field("sha",it->second);std::cout<<'}';sum+=s.bytes;
    }
    for(Id id:order)require(b.insert(id).second&&a.count(id),"workspace recency mismatch");
    require(a==b&&sum==w.bytes(),"workspace resident bytes mismatch");
    std::cout<<"],\"lru\":";ids(order);num("bytes",w.bytes());num("count",w.count());std::cout<<'}';
}
void state(const Workspace& w){std::cout<<",\"state\":";emit_state(w);}
void actor(const Policy* p){
    if(!p){std::cout<<",\"private_bytes\":null,\"own_bytes\":null";return;}
    require(p->own_bytes()<=p->logical_bytes()&&p->logical_bytes()<=actor_cap,"private actor capacity");num("private_bytes",p->logical_bytes());num("own_bytes",p->own_bytes());
}
struct Context{
    std::string scope,order,policy,owner,context,intervention,side,phase;std::size_t seq{};Id id{};
};
void event(const char* kind,const Context& c){
    begin(kind);field("scope",c.scope);field("order",c.order);num("seq",c.seq);field("policy",c.policy);field("owner",c.owner);field("context",c.context);field("object_id",id_hex(c.id));
    if(!c.intervention.empty()){field("intervention_id",c.intervention);field("side",c.side);field("phase",c.phase);}
    if(c.scope=="control")field("control_id",c.context.rfind("C28-own-",0)==0?"C-isolation":c.context);
}
void receipt_fields(const ReadReceipt& r){flag("accepted",r.accepted);flag("hit",r.hit);num("bytes",r.bytes);num("reacquired",r.reacquired);field("sha",r.sha);field("reason",r.reason);}
void decision_fields(const Decision& d){field("choice",choice(d.choice));std::cout<<",\"victims\":";ids(d.victims);field("reason",d.reason);}
void apply_fields(const ApplyReceipt& r){flag("accepted",r.accepted);field("choice",choice(r.choice));std::cout<<",\"evicted\":";ids(r.evicted);num("written",r.written);field("reason",r.reason);}
ReadReceipt read_logged(Workspace& w,const Context& c,const Policy* p=nullptr){
    event("read_commit",c);state(w);flag("pending",w.pending());actor(p);end();
    const auto r=w.read(c.id);event("read_receipt",c);receipt_fields(r);flag("pending",w.pending());end();return r;
}
ApplyReceipt apply_logged(Workspace& w,const Context& c,const Decision& d){
    const auto r=w.apply(d);event("apply_receipt",c);apply_fields(r);flag("pending",w.pending());end();return r;
}
bool admitted(Choice c){return c==Choice::KEEP||c==Choice::REPLACE;}
std::set<Id> victim_set(const Decision& d){return {d.victims.begin(),d.victims.end()};}
Decision fixed_lru(const ReadReceipt& r,const Workspace& w){
    if(r.hit)return {Choice::HIT,{},"actual resident hit"};
    if(!r.bytes||r.bytes>byte_cap)return {Choice::BYPASS,{},"actual object not storable under fixed nonempty/byte cap"};
    auto n=w.count(),bytes=w.bytes();std::vector<Id> victims;const auto slots=w.observe();
    for(const auto id:w.lru_order()){
        if(n<slot_cap&&bytes<=byte_cap-r.bytes)break;
        const auto s=std::find_if(slots.begin(),slots.end(),[&](Slot x){return x.id==id;});require(s!=slots.end()&&n>0&&bytes>=s->bytes,"actual clone LRU invalid");
        victims.push_back(id);--n;bytes-=s->bytes;
    }
    require(n<slot_cap&&bytes<=byte_cap-r.bytes,"actual clone LRU cannot fit storable input");
    return {victims.empty()?Choice::KEEP:Choice::REPLACE,std::move(victims),"fixed LRU on actual clone state"};
}
struct Outcome{ReadReceipt read;Decision decision;std::size_t written{};};
enum class DecisionMode{policy,fixed,provided};
Outcome execute(Workspace& w,const Context& c,const Meta& meta,Policy* p,DecisionMode mode,const Decision* provided=nullptr){
    require(!w.pending()&&(!p||(p->identity()==c.owner&&p->context_matches(c.owner,c.context))),"invalid pre-read own state");
    const auto before=w.observe();const auto lru_before=w.lru_order();const auto digest_before=w.digests();
    const bool resident=std::any_of(before.begin(),before.end(),[&](Slot x){return x.id==c.id;});
    auto r=read_logged(w,c,p);
    require(r.accepted&&r.id==c.id&&r.bytes==meta.bytes&&r.sha==meta.sha&&r.hit==resident&&r.reacquired==(r.hit?0:r.bytes)&&w.pending()!=r.hit,"actual read receipt mismatch");
    require(w.observe().size()==before.size()&&w.digests()==digest_before,"read changed resident payload before decision");
    if(!r.hit)require(w.lru_order()==lru_before,"miss touched resident recency before decision");
    else{auto expect=lru_before;expect.erase(std::find(expect.begin(),expect.end(),c.id));expect.push_back(c.id);require(w.lru_order()==expect,"hit failed actual recency touch");}
    Decision d;
    if(mode==DecisionMode::policy){require(p!=nullptr,"missing actual actor");d=p->decide(r.id,r.bytes,r.hit,w.observe());}
    else if(mode==DecisionMode::fixed)d=fixed_lru(r,w);
    else{require(provided!=nullptr,"missing precommitted intervention decision");d=*provided;}
    event("decision_commit",c);decision_fields(d);end();
    std::size_t written=0;
    if(r.hit)require(d.choice==Choice::HIT&&d.victims.empty()&&!w.pending(),"hit may not apply retention action");
    else{
        require(d.choice!=Choice::HIT,"pending miss cannot HIT");const auto a=apply_logged(w,c,d);
        require(a.accepted&&a.choice==d.choice&&!w.pending()&&std::set<Id>(a.evicted.begin(),a.evicted.end())==victim_set(d)&&a.written==(admitted(d.choice)?r.bytes:0),"actual apply receipt mismatch");written=a.written;
        if(p)p->commit_result(d,a,w.observe());
        if(d.choice==Choice::BYPASS)require(w.digests()==digest_before&&w.lru_order()==lru_before,"bypass polluted actual previous state");
        else{
            auto expected=lru_before;for(const auto id:d.victims){const auto it=std::find(expected.begin(),expected.end(),id);require(it!=expected.end(),"victim absent in prior recency");expected.erase(it);}expected.push_back(c.id);require(w.lru_order()==expected,"actual install recency mismatch");
            const auto post=w.digests();const auto it=std::find_if(post.begin(),post.end(),[&](const auto& x){return x.first==c.id;});require(it!=post.end()&&it->second==r.sha,"actual new resident content mismatch");
            const auto killed=victim_set(d);for(const auto& x:digest_before)if(!killed.count(x.first))require(std::find(post.begin(),post.end(),x)!=post.end(),"nonvictim content changed");
        }
    }
    event("event_end",c);state(w);flag("hit",r.hit);num("reacquired",r.reacquired);num("written",written);field("choice",choice(d.choice));flag("pending",w.pending());actor(p);end();return {std::move(r),std::move(d),written};
}
struct Totals{
    std::size_t demands{},hits{},misses{},reacquired{},first_unique_bytes{},written{},private_peak{},own_peak{},workspace_peak{},slot_peak{};
    void add(const Outcome& r,bool first,const Workspace& w,const Policy& p){
        ++demands;hits+=r.read.hit;misses+=!r.read.hit;reacquired+=r.read.reacquired;written+=r.written;
        if(first){require(!r.read.hit,"first unique actual demand cannot be retained");first_unique_bytes+=r.read.reacquired;}
        private_peak=std::max(private_peak,p.logical_bytes());own_peak=std::max(own_peak,p.own_bytes());workspace_peak=std::max(workspace_peak,w.bytes());slot_peak=std::max(slot_peak,w.count());
    }
    void fields()const{num("demands",demands);num("hits",hits);num("misses",misses);num("reacquired",reacquired);num("first_unique_bytes",first_unique_bytes);num("repeated_bytes",reacquired-first_unique_bytes);num("written",written);num("private_peak",private_peak);num("own_peak",own_peak);num("workspace_peak",workspace_peak);num("slot_peak",slot_peak);}
};
struct InterventionStats{std::size_t a{},b{},nonzero{},positive{},negative{},zero{};};
std::string intervention_id(char cat,std::size_t n){return std::string("I")+cat+std::to_string(n);}
void nested_decision(const char* field_name,const Decision& d){
    std::cout<<",\""<<field_name<<"\":{\"choice\":";quote(choice(d.choice));std::cout<<",\"victims\":";ids(d.victims);field("reason",d.reason);std::cout<<'}';
}
void intervene(const std::string& order,const std::vector<Demand>& demand,std::size_t i,std::size_t a,std::size_t b,
               const Workspace& pre_a,const Workspace& pre_b,const Outcome& left,const Outcome& right,
               char category,InterventionStats& stats,const Inputs& input){
    require(pre_a.same_state(pre_b)&&!pre_a.pending()&&!pre_b.pending()&&!left.read.hit&&!right.read.hit,"invalid shared intervention prestate");
    const auto& q=demand.at(i);const auto id=intervention_id(category,category=='A'?++stats.a:++stats.b);const auto ka=policy_name(kinds[a]),kb=policy_name(kinds[b]);
    begin("intervention_start");field("scope","intervention");field("intervention_id",id);field("category",std::string(1,category));field("order",order);num("seq",i+1);field("object_id",id_hex(q.id));field("left_policy",ka);field("right_policy",kb);flag("same_prestate",true);state(pre_a);nested_decision("left_decision",left.decision);nested_decision("right_decision",right.decision);end();
    Workspace x=pre_a,y=pre_b;
    Context ca{"intervention",order,ka,"A",id+"-left",id,"left","current",i+1,q.id},cb{"intervention",order,kb,"A",id+"-right",id,"right","current",i+1,q.id};
    auto u=execute(x,ca,input.objects.at(q.id),nullptr,DecisionMode::provided,&left.decision);
    auto v=execute(y,cb,input.objects.at(q.id),nullptr,DecisionMode::provided,&right.decision);
    require(!u.read.hit&&!v.read.hit&&u.read.reacquired==v.read.reacquired&&u.read.sha==v.read.sha,"intervention actual current read mismatch");
    std::size_t m=0,cx=0,cy=0,hx=0,hy=0,wx=0,wy=0;
    while(!x.same_state(y)&&m<future_cap&&i+1+m<demand.size()){
        const auto j=i+1+m;const auto& t=demand[j];ca.policy="LRU";cb.policy="LRU";ca.phase="future";cb.phase="future";ca.seq=cb.seq=j+1;ca.id=cb.id=t.id;
        const auto z=execute(x,ca,input.objects.at(t.id),nullptr,DecisionMode::fixed);
        const auto zz=execute(y,cb,input.objects.at(t.id),nullptr,DecisionMode::fixed);
        cx+=z.read.reacquired;cy+=zz.read.reacquired;hx+=z.read.hit;hy+=zz.read.hit;wx+=z.written;wy+=zz.written;++m;
    }
    const bool converged=x.same_state(y);const char* why=converged?"converged":(m==future_cap?"horizon":"stream_end");
    require(cx<=static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max())&&cy<=static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max()),"paired cost overflow");
    const auto diff=static_cast<std::int64_t>(cy)-static_cast<std::int64_t>(cx);stats.nonzero+=diff!=0;stats.positive+=diff>0;stats.negative+=diff<0;stats.zero+=diff==0;
    begin("intervention_end");field("scope","intervention");field("intervention_id",id);field("category",std::string(1,category));field("order",order);num("seq",i+1);field("left_policy",ka);field("right_policy",kb);
    num("left_current_reacquired",u.read.reacquired);num("right_current_reacquired",v.read.reacquired);num("left_current_written",u.written);num("right_current_written",v.written);num("future_requests",m);num("left_future_reacquired",cx);num("right_future_reacquired",cy);num("left_future_hits",hx);num("right_future_hits",hy);num("left_future_written",wx);num("right_future_written",wy);std::cout<<",\"future_diff_right_minus_left\":"<<diff;field("stop",why);flag("converged",converged);std::cout<<",\"left_final_state\":";emit_state(x);std::cout<<",\"right_final_state\":";emit_state(y);end();
}
std::string opaque_context(const std::string& order,std::size_t j){return "N28C"+std::to_string((order=="structured"?0:5)+j+1);}
void run_order(const std::string& order,const std::vector<Demand>& ds,const Inputs& input,const SourceStore& store,InterventionStats& is,bool demo){
    std::vector<Workspace> spaces;spaces.reserve(5);std::vector<Policy> policies;policies.reserve(5);std::array<Totals,5> totals{};std::set<Id> seen;
    for(std::size_t j=0;j<kinds.size();++j){spaces.emplace_back(store);policies.emplace_back(kinds[j],"A",opaque_context(order,j));}
    begin("order_start");field("order",order);num("demands",ds.size());num("strategies",5);end();
    for(std::size_t i=0;i<ds.size();++i){
        const auto& d=ds[i];const bool first=seen.insert(d.id).second;begin("demand");field("order",order);num("seq",i+1);num("original_seq",d.original);field("unit_id",d.unit);field("object_id",id_hex(d.id));flag("first_unique",first);end();
        const bool compare=is.a<intervention_cap||is.b<intervention_cap;const auto pre=compare?std::vector<Workspace>(spaces):std::vector<Workspace>{};
        std::vector<Outcome> result;result.reserve(5);
        for(std::size_t j=0;j<kinds.size();++j){
            const auto name=policy_name(kinds[j]);const Context c{"formal",order,name,"A",opaque_context(order,j),"","","",i+1,d.id};
            auto r=execute(spaces[j],c,input.objects.at(d.id),&policies[j],DecisionMode::policy);totals[j].add(r,first,spaces[j],policies[j]);
            if(demo&&order=="structured"&&kinds[j]==Kind::B4&&i<8){std::cerr<<"[NC28 實際 B4 第 "<<i+1<<" 次需求] 物件 "<<id_hex(d.id)<<"，"<<(r.read.hit?"實際命中":"實際重新讀取")<<" "<<r.read.reacquired<<" bytes；選擇 "<<choice(r.decision.choice)<<"，寫入 "<<r.written<<" bytes，保留 "<<spaces[j].count()<<" 個物件／"<<spaces[j].bytes()<<" bytes。\n";}
            result.push_back(std::move(r));
        }
        if(compare){
            bool selected_a=false,selected_b=false;
            for(std::size_t left=0;left<5;++left)for(std::size_t right=left+1;right<5;++right){
                const auto& x=result[left];const auto& y=result[right];if(x.read.hit||y.read.hit||!pre[left].same_state(pre[right]))continue;
                const auto ac=x.decision.choice,bc=y.decision.choice;
                if(!selected_a&&is.a<intervention_cap&&admitted(ac)&&admitted(bc)&&victim_set(x.decision)!=victim_set(y.decision)){
                    selected_a=true;intervene(order,ds,i,left,right,pre[left],pre[right],x,y,'A',is,input);
                }
                if(!selected_b&&is.b<intervention_cap&&((admitted(ac)&&bc==Choice::BYPASS)||(admitted(bc)&&ac==Choice::BYPASS))){
                    selected_b=true;intervene(order,ds,i,left,right,pre[left],pre[right],x,y,'B',is,input);
                }
            }
        }
    }
    for(std::size_t j=0;j<kinds.size();++j){
        begin("policy_end");field("scope","formal");field("order",order);field("policy",policy_name(kinds[j]));field("owner","A");field("context",opaque_context(order,j));totals[j].fields();state(spaces[j]);end();
        if(demo&&order=="structured"&&kinds[j]==Kind::B4)std::cerr<<"[同次實際 B4 結果] "<<totals[j].demands<<" 次需求，命中 "<<totals[j].hits<<" 次，總重新讀取 "<<totals[j].reacquired<<" bytes（首次 "<<totals[j].first_unique_bytes<<"、重複 "<<totals[j].reacquired-totals[j].first_unique_bytes<<"），寫入 "<<totals[j].written<<" bytes。\n";
    }
    begin("order_end");field("order",order);num("demands",ds.size());num("unique",seen.size());num("policies",5);end();
}
struct Controls{
    std::size_t pass{},fail{},unknown{};
    void mark(const char* id,bool ok,const char* reason){begin("control_check");field("scope","control");field("control_id",id);field("status",ok?"PASS":"FAIL");field("reason",reason);end();if(ok)++pass;else ++fail;}
    void missing(const char* id,const char* reason){begin("control_check");field("scope","control");field("control_id",id);field("status","UNVERIFIED");field("reason",reason);end();++unknown;}
};
Context control(const char* id,Id object,std::size_t n=1){return {"control","control","none","A",id,"","","",n,object};}
ApplyReceipt ctl_apply(Workspace& w,const Context& c,const Decision& d){event("decision_commit",c);decision_fields(d);end();return apply_logged(w,c,d);}
void ctl_end(const Workspace& w,const Context& c){event("control_state",c);state(w);flag("pending",w.pending());end();}
Controls controls(const Inputs& in,const SourceStore& store){
    Controls c;std::vector<Id> eligible;std::optional<Id> oversize;for(const auto& x:in.objects){if(x.second.bytes>byte_cap){if(!oversize)oversize=x.first;}else if(x.second.bytes>0)eligible.push_back(x.first);}
    require(eligible.size()>=2,"qualified controls require actual distinct objects");const Id first=eligible[0],second=eligible[1];Id unknown=0;while(in.objects.count(unknown)){require(unknown!=std::numeric_limits<Id>::max(),"no unused opaque ID");++unknown;}
    Workspace w(store);Workspace empty(store);
    auto cx=control("C-unknown",unknown);auto ur=read_logged(w,cx);ctl_end(w,cx);c.mark("C-unknown",!ur.accepted&&!w.pending()&&w.same_state(empty),"unknown actual source ID rejected without resident/pending change");
    auto ins=control("C-hit",first);const auto r=execute(w,ins,in.objects.at(first),nullptr,DecisionMode::fixed);require(r.read.accepted&&r.written==r.read.bytes,"actual control initial install failed");
    auto hit=ins;hit.seq=2;const auto h=execute(w,hit,in.objects.at(first),nullptr,DecisionMode::fixed);c.mark("C-hit",h.read.hit&&h.read.reacquired==0&&h.read.sha==r.read.sha&&h.written==0&&w.count()==1,"real resident content hit matches actual acquired bytes with no new source acquisition");
    Workspace before=w;auto invalid=control("C-invalid-replace",second);const auto m=read_logged(w,invalid);require(m.accepted&&!m.hit&&w.pending(),"actual control pending miss failed");
    const auto rejected=ctl_apply(w,invalid,{Choice::REPLACE,{unknown},"deliberately invalid nonexistent victim"});ctl_end(w,invalid);
    const bool unchanged=!rejected.accepted&&w.pending()&&w.digests()==before.digests()&&w.lru_order()==before.lru_order()&&w.bytes()==before.bytes();
    c.mark("C-invalid-replace",unchanged,"invalid replacement rejected atomically; actual pending retained for legal resolution");
    auto bypass=control("C-bypass",second);const auto b=ctl_apply(w,bypass,{Choice::BYPASS,{},"explicit legal discard of existing actual pending miss"});ctl_end(w,bypass);
    c.mark("C-bypass",b.accepted&&b.written==0&&!w.pending()&&w.same_state(before),"real pending content discarded without resident mutation");
    if(oversize){Workspace z(store);auto q=control("C-oversize",*oversize);const auto rr=read_logged(z,q);require(rr.accepted&&!rr.hit&&rr.bytes>byte_cap&&z.pending(),"qualified oversize actual read mismatch");
        const auto no=ctl_apply(z,q,{Choice::KEEP,{},"actual object exceeds capacity"});ctl_end(z,q);const bool reject=!no.accepted&&z.pending()&&z.same_state(empty);const auto yes=ctl_apply(z,q,{Choice::BYPASS,{},"legal actual oversize bypass"});ctl_end(z,q);c.mark("C-oversize",reject&&yes.accepted&&!z.pending()&&z.same_state(empty),"actual oversized source cannot be retained; legal bypass preserves empty state");
    } else c.missing("C-oversize","no actual demanded source exceeds fixed 256KiB cap");
    Workspace wa(store),wb(store);Policy a(Kind::B1,"A","C28-own-A"),bb(Kind::B1,"B","C28-own-B");
    auto qa=control("C-isolation",first);qa.owner="A";qa.context="C28-own-A";qa.policy="B1";
    auto qb=control("C-isolation",second,2);qb.owner="B";qb.context="C28-own-B";qb.policy="B1";
    const auto aa=execute(wa,qa,in.objects.at(first),&a,DecisionMode::policy);const bool b_empty=wb.same_state(empty);
    const auto ab=execute(wb,qb,in.objects.at(second),&bb,DecisionMode::policy);const bool allowed=a.context_matches("A","C28-own-A")&&bb.context_matches("B","C28-own-B");const bool foreign=a.context_matches("B","C28-own-A")||bb.context_matches("A","C28-own-A")||a.context_matches("A","C28-own-B");
    begin("routing_control");field("scope","control");field("control_id","C-isolation");flag("own_contexts",allowed);flag("wrong_owner_or_context",foreign);flag("before_b_empty",b_empty);flag("routed_foreign_read",false);std::cout<<",\"left_state\":";emit_state(wa);std::cout<<",\"right_state\":";emit_state(wb);end();
    c.mark("C-isolation",aa.read.accepted&&ab.read.accepted&&allowed&&!foreign&&b_empty&&!wa.same_state(wb)&&wa.count()==1&&wb.count()==1,"actual local workspaces retain distinct own contents; no other owner receipt routed");return c;
}
} // namespace

int main(int argc,char** argv){
    try{
        require((argc==5||argc==6)&&std::string_view(argv[1])=="--run","usage: genesis_mind --run admission_originals seed.txt originals/ [--demo-zh]");
        const bool demo=argc==6;require(!demo||std::string_view(argv[5])=="--demo-zh","invalid display flag");
        const fs::path dir(argv[2]),out(argv[4]);require(fs::is_directory(fs::symlink_status(dir))&&fs::is_directory(fs::symlink_status(out)),"dedicated qualified input/output directories required");
        const auto a=read_text(dir/"ADMISSION.json",4*1024*1024);require(json_string_field(a,"status")=="PASS"&&json_string_field(a,"base")==base,"NC28-A admission not exact PASS from pinned base");
        auto seed=read_text(argv[3],65);require(seed.size()==65&&seed.back()=='\n',"invalid frozen seed length/newline");seed.pop_back();require(hex_token(seed,64),"invalid frozen seed encoding");
        begin("configuration");field("base",base);field("admission_status","PASS");field("admission_sha",sha_text(a));field("seed",seed);field("seed_sha",sha_text(seed));field("shuffle_rule","SHA256(seed ASCII+NUL+unit_id), ascending digest then unit_id; within TU original order");num("slot_cap",slot_cap);num("byte_cap",byte_cap);num("actor_cap",actor_cap);num("intervention_category_cap",intervention_cap);num("intervention_future_cap",future_cap);field("future_diff_sign","right minus left actual future reacquired bytes");end();
        const SourceStore store(dir/"objects.tsv",dir/"source_data");const auto inputs=read_inputs(dir,store,seed);
        begin("qualified_input");num("objects",inputs.objects.size());num("units",inputs.units);num("requests",inputs.structured.size());end();
        InterventionStats stats;run_order("structured",inputs.structured,inputs,store,stats,demo);run_order("shuffle",inputs.shuffled,inputs,store,stats,demo);
        const auto c=controls(inputs,store);begin("summary");num("orders",2);num("policies_per_order",5);num("formal_demands",10*inputs.structured.size());num("admitted_unique_objects",inputs.objects.size());num("admitted_units",inputs.units);num("intervention_a",stats.a);num("intervention_b",stats.b);num("intervention_nonzero",stats.nonzero);num("intervention_positive",stats.positive);num("intervention_negative",stats.negative);num("intervention_zero",stats.zero);num("control_passed",c.pass);num("control_failed",c.fail);num("control_unverified",c.unknown);flag("simulated_byte_receipts",false);flag("model_received_source_payload_or_trace",false);end();return c.fail?1:0;
    } catch(const std::exception& e){std::cerr<<"NC28_DRIVER_STOP: "<<e.what()<<'\n';return 1;}
}
