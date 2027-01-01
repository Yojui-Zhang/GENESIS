// GENESIS Guided Life Preview v0.1, Traditional Chinese normal interface.
// One synchronous command at a time. No background thread, ticker, hidden
// test command, shell interpolation, native action setter or reserve setter.
#include "session.hpp"
#include "../guided_preview_01/slot_store.hpp"
#include "../guided_preview_01/valid_label.hpp"
#include <array>
#include <algorithm>
#include <charconv>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <unistd.h>

namespace {
using S=guided_life_preview::Session;using Text=std::string;using U=std::uint64_t;
constexpr std::size_t MaxLine=256;
struct Reject{const char* code;};
void expect(bool v,const char*c){if(!v)throw Reject{c};}
const char* bit(bool b){return b?"true":"false";}
Text js(const Text& s){
    std::ostringstream o;o<<'"';
    static constexpr char hex[]="0123456789abcdef";
    for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<"\\u00"<<hex[c>>4]<<hex[c&15];else o<<char(c);}
    o<<'"';return o.str();
}
void row(const std::ostringstream& s){std::cout<<'@'<<s.str()<<'\n';}
void result(const Text& cmd,bool ok,const Text& status){
    std::cout<<"@{\"type\":\"result\",\"cmd\":"<<js(cmd)<<",\"ok\":"<<bit(ok)<<",\"status\":"<<js(status)<<"}"<<std::endl;
}
U number(const Text& s,U max=std::numeric_limits<U>::max()){
    U n{};auto t=std::from_chars(s.data(),s.data()+s.size(),n,10);
    expect(!s.empty()&&t.ec==std::errc{}&&t.ptr==s.data()+s.size()&&n<=max,"BAD_NUMBER");return n;
}
Text pop(Text& s){
    auto at=s.find(' ');if(at==Text::npos){Text v=std::move(s);s.clear();return v;}
    Text v=s.substr(0,at);s.erase(0,at+1);return v;
}
void noargs(const Text& s){expect(s.empty(),"WRONG_ARGUMENT_COUNT");}
void name_ok(const Text&s,bool owner=false){expect(guided01::label_ok(s)&&(!owner||s.find(' ')==Text::npos),"INVALID_NAME");}
int item(const Text& s){auto n=number(s,2);expect(n==1||n==2,"BAD_OBJECT");return int(n);}
const char* heading(int d){static constexpr const char* h[]={"北","東","南","西"};return d>=0&&d<4?h[d]:"未知";}
const char* code(gnle18::Code c){
    switch(c){case gnle18::Code::Paid:return "PAID";case gnle18::Code::Resource:return "RESOURCE";
    case gnle18::Code::Illegal:return "ILLEGAL";case gnle18::Code::Stale:return "STALE";case gnle18::Code::Blocked:return "BLOCKED";}
    throw std::logic_error("unknown receipt code");
}
const char* help=
    "建立：new 姓名 [off|auto] [世界碼]（預設 off；auto 選定後不可改）\n"
    "查看：status、map、skills、memory、why、help\n"
    "學習：explore、guide 1 或 2、teach P1 地名、teach P2 地名\n"
    "工作：work 另一物件編號 已教地名（只接受已教過的兩個精確名稱）\n"
    "生命：pause、resume；save、exit；新程序 open 姓名 後 resume\n"
    "本版只有一次首次引導、兩個地名、一次後續具名工作。原生上限 128 步；"
    "有限資源不再生。auto 僅在兩個名稱都學會後考慮一次維持，可能增加成本，未必提高成功率。\n"
    "受阻生命可檢視、在支援的穩定切點保存並退出；不能免費恢復、改名或重設。"
    "指令與名稱均不交給 shell；未知位置維持未知。";
std::uint64_t pin(const gnle7::Bytes& b){return gnle7::checksum(b);}
Text bound(int n){return n<0?"未知":std::to_string(n);}
void maintenance(const S& s){
    const auto& w=s.paid().window();
    if(!w.opened&&!w.finished)return;
    const int fee=w.paid_cost(),net=w.net();
    std::cout<<"維持窗口（"<<(s.automatic()?"auto":"off")<<"）："<<w.status()
        <<"；出發資源 R="<<s.maintenance_pre_r()<<"、來源 S="<<s.maintenance_pre_s()
        <<"；結束 R="<<s.maintenance_post_r()<<"、S="<<s.maintenance_post_s()
        <<"；真實回程 "<<w.return_steps<<" 步／"<<w.return_cost<<" 費用，取得 "<<w.q
        <<"，本窗口總費 "<<fee<<"，淨變化 "<<net<<"。\n";
    const auto& est=s.decision_estimate();const auto reason=Text(s.decision_reason());
    std::cout<<"窗口開始時的決策依據："<<reason<<"（不是事後重算）；當時剩餘 "<<bound(s.decision_remaining())<<" 步。";
    if(reason=="MODE_OFF")std::cout<<"選擇 off，不發起維持。";
    else{
        std::cout<<" R<=64 才考慮維持；本人證據支持的回程費用 ["<<bound(est.lower)<<","<<bound(est.upper)
          <<"]、回程步數 ["<<bound(est.steps_lo)<<","<<bound(est.steps_hi)<<"]、可能取得量 ["<<bound(est.q_lo)<<","<<bound(est.q_hi)<<"]。";
        if(reason.find("UNRESOLVED")!=Text::npos)std::cout<<"證據不足，沒有把未知當成可行。";
    }
    std::cout<<'\n';
    if(w.q)std::cout<<"這次補充屬於"<<(w.local?"原地合法補充":"付費返回後補充")
        <<"，是否有助後續工作仍須看實際結果。\n";
    std::ostringstream o;o<<"{\"type\":\"maintenance\",\"requested\":"<<bit(s.maintenance_requested())
      <<",\"started\":"<<bit(w.started)<<",\"local\":"<<bit(w.local)<<",\"reached\":"<<bit(w.reached)
      <<",\"finished\":"<<bit(w.finished)<<",\"pre_r\":"<<s.maintenance_pre_r()<<",\"post_r\":"<<s.maintenance_post_r()
      <<",\"pre_s\":"<<s.maintenance_pre_s()<<",\"post_s\":"<<s.maintenance_post_s()
      <<",\"return_steps\":"<<w.return_steps<<",\"return_cost\":"<<w.return_cost<<",\"q\":"<<w.q
      <<",\"fee\":"<<fee<<",\"net\":"<<net<<",\"status\":"<<js(w.status())
      <<",\"decision_reason\":"<<js(reason)<<",\"decision_remaining\":"<<s.decision_remaining()
      <<",\"lower\":"<<est.lower<<",\"upper\":"<<est.upper<<",\"steps_lo\":"<<est.steps_lo<<",\"steps_hi\":"<<est.steps_hi
      <<",\"q_lo\":"<<est.q_lo<<",\"q_hi\":"<<est.q_hi<<",\"stock_lo\":"<<est.stock_lo<<",\"stock_hi\":"<<est.stock_hi
      <<",\"route\":"<<bit(est.route)<<",\"source\":"<<bit(est.source)<<",\"exact_path\":"<<bit(est.exact_path)<<"}";row(o);
}
void places(const S&s){
    auto p=s.candidates();
    if(p){
        std::cout<<"可教導的兩個本人已見地點（出生相對座標）：\n";
        for(int j=0;j<2;++j){
            const auto at=p->at[j];std::cout<<"  P"<<j+1<<" ("<<at.x<<","<<at.y<<")\n";
            std::ostringstream o;o<<"{\"type\":\"place\",\"slot\":"<<(j+1)<<",\"x\":"<<at.x<<",\"y\":"<<at.y<<"}";row(o);
        }
    }else std::cout<<"尚沒有一對可合法命名的本人已見地點。\n";
    const auto raw=s.place_bytes();gnle7::Reader r(raw);
    if(r.u32()!=0x37314c50u||r.u8()!=1||r.u64()!=s.body().owner()||r.u64()!=s.body().world())
        throw std::logic_error("invalid visible private name record");
    auto n=r.u8();if(n!=s.place_count()||n>2)throw std::logic_error("name count contradiction");
    const auto& names=s.labels();
    for(unsigned k=0;k<n;++k){
        auto sym=r.u32();int x=int(r.u8())-12,y=int(r.u8())-12,slot=r.u8(),receipt=r.u8();
        auto valid=r.boolean();if(sym!=unsigned(slot)+1||slot<0||slot>1||receipt!=int(k+1)||!valid||
          !guided01::label_ok(names[slot])||!p||x!=p->at[slot].x||y!=p->at[slot].y)
            throw std::logic_error("unbound visible label");
        std::cout<<"  地名「"<<names[slot]<<"」→ P"<<slot+1<<" ("<<x<<","<<y<<")\n";
        std::ostringstream o;o<<"{\"type\":\"binding\",\"slot\":"<<slot+1<<",\"symbol\":"<<sym
          <<",\"name\":"<<js(names[slot])<<",\"x\":"<<x<<",\"y\":"<<y<<"}";row(o);
    }
    auto stored=r.u64();r.end();if(stored!=pin(gnle7::Bytes(raw.begin(),raw.end()-8)))throw std::logic_error("invalid private label checksum");
}
void state(const S&s,bool details=true){
    const auto& b=s.body();const auto v=b.view();const auto sc=b.scene();const auto& w=s.paid().window();
    // Operator-facing source balance follows conservation of this sole finite
    // pool. No hidden geometry or unobserved path is shown or fed to policy.
    const int r=b.reserve(),d=b.cost(),stock=192-r-d;
    std::cout<<"個體「"<<s.name()<<"」｜模式 "<<(s.automatic()?"auto":"off")<<"｜階段 "<<s.stage()
        <<"；"<<(s.paused()?"已暫停":"接受合法指令")<<(s.stranded()?"（資源受阻，只能檢視保存）":"")
        <<"。\n身體朝"<<heading(v.dir)<<"，"<<(v.holding?"手持物件 "+std::to_string(v.holding):"空手")
        <<"；已用 "<<b.step()<<"/128 步，R="<<r<<"，S="<<stock<<"，D="<<d<<"（總量 192）。\n";
    std::ostringstream o;
    o<<"{\"type\":\"state\",\"pid\":"<<::getpid()<<",\"owner\":"<<b.owner()<<",\"world\":"<<b.world()
     <<",\"name\":"<<js(s.name())<<",\"mode\":"<<js(s.automatic()?"auto":"off")<<",\"stage\":"<<js(s.stage())
     <<",\"paused\":"<<bit(s.paused())<<",\"stranded\":"<<bit(s.stranded())<<",\"step\":"<<b.step()
     <<",\"remaining\":"<<v.remaining<<",\"r\":"<<r<<",\"s\":"<<stock<<",\"d\":"<<d<<",\"cost\":"<<d
     <<",\"x\":"<<sc.body.x<<",\"y\":"<<sc.body.y<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"terminal\":"<<bit(b.done())
     <<",\"guided\":"<<bit(s.guided())<<",\"guide_object\":"<<s.guided_object()<<",\"hand_records\":"<<s.hand_count()
     <<",\"skill_steps\":"<<s.skill_count()<<",\"nodes\":"<<s.nodes()<<",\"taught\":"<<s.place_count()
     <<",\"job_issued\":"<<bit(s.job_issued())<<",\"work_success\":"<<bit(s.work_success())
     <<",\"attempts\":"<<s.attempts()<<",\"resource_denials\":"<<s.resource_denials()<<",\"blocked_denials\":"<<s.blocked_denials()
     <<",\"other_denials\":"<<s.other_denials()<<",\"private_bytes\":"<<s.private_bytes()<<",\"extra_bytes\":"<<s.extra_bytes()
     <<",\"window_opened\":"<<bit(w.opened)<<",\"window_finished\":"<<bit(w.finished)
     <<",\"window_requested\":"<<bit(s.maintenance_requested())<<",\"window_started\":"<<bit(w.started)
     <<",\"window_local\":"<<bit(w.local)<<",\"window_q\":"<<w.q<<",\"window_cost\":"<<w.paid_cost()<<",\"window_net\":"<<w.net()
     <<",\"decision_reason\":"<<js(s.decision_reason())<<",\"decision_remaining\":"<<s.decision_remaining()
     <<",\"decision_lower\":"<<s.decision_estimate().lower<<",\"decision_upper\":"<<s.decision_estimate().upper
     <<",\"decision_q_lo\":"<<s.decision_estimate().q_lo<<",\"decision_q_hi\":"<<s.decision_estimate().q_hi
     <<",\"body_pin\":"<<pin(s.paid().save())<<",\"hand_pin\":"<<pin(s.hand_bytes())<<",\"skill_pin\":"<<pin(s.skill_bytes())
     <<",\"place_pin\":"<<pin(s.place_bytes())<<"}";row(o);
    if(details){places(s);maintenance(s);}
}
char glyph(int wall,int station,int object,int t){
    if(wall<0)return '?';if(wall==1)return '#';if(object)return object==1?'1':'2';
    if(station)return station==1?'A':'B';return t==1?':':t==2?'~':'.';
}
void map(const S&s){
    const auto&b=s.body();const auto&v=b.view();auto scene=b.scene();const auto me=scene.body;
    std::cout<<"本人此刻 5×5 視野（上方為身體前方；@ 本人、? 未知、# 牆、1/2 物件、A/B 站、. : ~ 地面）：\n";
    std::array<Text,5> local{};
    for(int f=2;f>=-2;--f){for(int r=-2;r<=2;++r){int k=(f+2)*5+r+2;auto c=v.cells[k];
        local[2-f]+=(!f&&!r?'@':glyph(c.wall,c.station,c.object,v.surface[k]));}std::cout<<local[2-f]<<'\n';}
    std::ostringstream l;l<<"{\"type\":\"local_map\",\"rows\":[";
    for(std::size_t j=0;j<local.size();++j)l<<(j?",":"")<<js(local[j]);l<<"]}";row(l);
    // Reuse the already paid, packed observed-floor memory and the two
    // actually observed station markers. No native world/recorder bytes.
    const auto&e=s.paid().evidence();const auto&w=s.paid().work_evidence();
    using namespace gnle19::policy_detail;
    auto cell=[&](int x,int y){
        int i=index(x,y),c=e.cell(i);if(!c)return '?';if(c==1)return '#';
        int obj=0;for(int k=0;k<2;++k)if(scene.object_seen[k]&&scene.object[k].x==x&&scene.object[k].y==y)obj=k+1;
        return glyph(0,w.station_id(i),obj,c-2);
    };
    int x0=me.x,x1=me.x,y0=me.y,y1=me.y;
    for(int y=-12;y<=12;++y)for(int x=-12;x<=12;++x)if(cell(x,y)!='?'){
        x0=std::min(x0,x);x1=std::max(x1,x);y0=std::min(y0,y);y1=std::max(y1,y);}
    std::cout<<"本人實際記憶範圍（不是完整世界、未知仍為 ?），左上相對出生 ("<<x0<<","<<y0<<")：\n";
    std::ostringstream o;o<<"{\"type\":\"map\",\"origin_x\":"<<x0<<",\"origin_y\":"<<y0<<",\"rows\":[";
    for(int y=y0;y<=y1;++y){Text t;for(int x=x0;x<=x1;++x)t+=(x==me.x&&y==me.y?'@':cell(x,y));std::cout<<t<<'\n';o<<(y==y0?"":",")<<js(t);}
    o<<"]}";row(o);
}
void skills(const S&s,bool detailed){
    const auto raw=s.hand_bytes();const auto sk=s.skill_bytes();const bool available=s.guided()&&s.nodes()>0;
    std::cout<<"本人保留 "<<s.skill_count()<<" 筆首次經驗與 "<<s.hand_count()<<" 筆真實手部操作；";
    if(available)std::cout<<"已形成 "<<s.nodes()<<" 個已驗證搬運技能節點。";
    else std::cout<<"尚沒有可用的搬運技能；不完整經驗沒有被宣告成技能。";
    std::cout<<'\n';
    std::ostringstream o;o<<"{\"type\":\"skill\",\"available\":"<<bit(available)<<",\"hand_records\":"<<s.hand_count()
      <<",\"prefix_records\":"<<s.skill_count()<<",\"nodes\":"<<s.nodes()<<",\"hand_pin\":"<<pin(raw)<<",\"skill_pin\":"<<pin(sk)<<"}";row(o);
    if(!detailed)return;
    // Original GL15 receipt records, not predictions or an engine action hint.
    const unsigned n=s.hand_count();
    if(raw.size()!=118u+16u*n||n>4||raw[22]!=n)throw std::logic_error("invalid visible hand history");
    for(unsigned k=0;k<n;++k){
        auto p=23u+16u*k;int a=raw[p+6],before=raw[p],after=raw[p+7],fee=raw[p+13];
        std::cout<<"  經驗 "<<k+1<<": 實付操作碼 "<<a<<"，費用 "<<fee<<"，手部 "<<before<<"→"<<after
            <<"，前方物件 "<<unsigned(raw[p+1])<<"→"<<unsigned(raw[p+8])<<"。\n";
        std::ostringstream h;h<<"{\"type\":\"hand_memory\",\"ordinal\":"<<k+1<<",\"action\":"<<a<<",\"fee\":"<<fee
         <<",\"pre_hand\":"<<before<<",\"hand\":"<<after<<",\"pre_front\":"<<unsigned(raw[p+1])<<",\"front\":"<<unsigned(raw[p+8])<<"}";row(h);
    }
}
guided_life_preview::ReceiptSink recorder(){
    return [](const gnle21::Paid& p,const gnle21::PaidBody& b,const char* context){
        const auto&r=p.result;const auto& v=b.body().view();const auto sc=b.body().scene();
        const int reserve=b.body().reserve(),d=b.body().cost(),stock=192-reserve-d;
        std::ostringstream o;o<<"{\"type\":\"receipt\",\"context\":"<<js(context)<<",\"owner\":"<<p.commit.owner
         <<",\"world\":"<<p.commit.world<<",\"action\":"<<int(p.commit.action)<<",\"accepted\":"<<bit(r.accepted)<<",\"code\":"<<js(code(r.code))
         <<",\"fee\":"<<r.cost<<",\"q\":"<<r.q<<",\"moved\":"<<bit(r.moved)<<",\"pick\":"<<r.picked_id<<",\"drop\":"<<r.dropped_id
         <<",\"pre_step\":"<<p.commit.step<<",\"step\":"<<p.post_step<<",\"pre_r\":"<<reserve+r.cost-r.q<<",\"r\":"<<reserve
         <<",\"pre_s\":"<<stock+r.q<<",\"s\":"<<stock<<",\"pre_d\":"<<d-r.cost<<",\"d\":"<<d
         <<",\"pre_hand\":"<<p.pre.hand<<",\"hand\":"<<p.post.hand<<",\"pre_front\":"<<p.pre.front<<",\"front\":"<<p.post.front
         <<",\"pre_wall\":"<<p.pre.wall<<",\"wall\":"<<p.post.wall<<",\"pre_fx\":"<<p.pre.x<<",\"pre_fy\":"<<p.pre.y
         <<",\"fx\":"<<p.post.x<<",\"fy\":"<<p.post.y<<",\"x\":"<<sc.body.x<<",\"y\":"<<sc.body.y<<",\"dir\":"<<v.dir
         <<",\"terminal\":"<<bit(b.body().done())<<"}";row(o);
        if(!r.accepted)std::cout<<"真實支付權威拒絕操作，原因 "<<code(r.code)<<"；沒有因此增加學習、消耗或位移。\n";
    };
}
bool positive(const Text& v){return v=="EXPLORED"||v=="GUIDED"||v=="TAUGHT"||v=="COMPLETE"||v=="PAUSED"||v=="RESUMED";}
const char* explain(const Text& v){
    if(v=="EXPLORED")return "已實際探索並看到所需的物件，未額外要求返回。";
    if(v=="GUIDED")return "首次真實搬運已完成；以實際回條建立有限搬運技能。";
    if(v=="TAUGHT")return "地名已精確綁定本人見過的位置。";
    if(v=="COMPLETE")return "後續指定物件已實際放在名稱對應的位置，本人空手。";
    if(v=="PAUSED")return "已暫停，沒有背景活動。";
    if(v=="RESUMED")return "允許合法後續事件；恢復本身不消耗步數或補充。";
    if(v=="UNKNOWN_NAME")return "本人不認識這個名稱，不會猜位置或執行物理活動。";
    if(v=="RESOURCE"||v=="RESTORED_PAUSED_OR_STRANDED")return "資源受阻，保留當前身體與真實經驗；不會免費補滿或清除拒絕保護。";
    if(v=="BLOCKED")return "原有支付拒絕保護仍有效，沒有重試成功。";
    return "依本次狀態、why 與真實回條為準；這不是成功完成工作的宣告。";
}
class App {
    gslot::Store store_;
    std::optional<S> session_;
    bool first_=false,dirty_=false;
    const guided_life_preview::ReceiptSink sink_=recorder();
    S& life(){expect(bool(session_),"NO_CURRENT_INDIVIDUAL");return *session_;}
public:
    explicit App(Text path):store_(std::move(path),false){}
    bool command(Text op,Text rest){
        if(op=="help"){noargs(rest);std::cout<<help<<'\n';result(op,true,"HELP");return true;}
        if(op=="exit"||op=="quit"){noargs(rest);if(dirty_)std::cout<<"尚有未儲存的變更，原先存檔不受影響。\n";
            result(op,true,"EXIT");return false;}
        if(op=="new"||op=="open"){
            expect(!session_,"ALREADY_OPEN");
            auto label=pop(rest);name_ok(label,true);
            if(op=="new"){
                bool automatic=false;std::optional<U> seed;
                if(!rest.empty()){
                    auto v=pop(rest);
                    if(v=="off"||v=="auto"){automatic=v=="auto";if(!rest.empty())seed=number(rest);}
                    else {noargs(rest);seed=number(v);}
                }
                expect(store_.empty(),"SLOT_ALREADY_CONTAINS_INDIVIDUAL");
                U chosen=0;if(seed)chosen=*seed;else gslot::random_bytes(&chosen,sizeof(chosen));
                std::array<U,2> ids{};gslot::random_bytes(ids.data(),sizeof(ids));
                ids[0]=(ids[0]&0x3fffffffffffffffULL)|0x4000000000000000ULL;
                ids[1]=(ids[1]&0x3fffffffffffffffULL)|0x8000000000000000ULL;
                session_.emplace(S::birth(label,chosen,ids[0],ids[1],automatic));first_=true;dirty_=true;
                std::cout<<"已建立真正空白個體；模式選定後固定於本生命。\n";
            }else{
                noargs(rest);expect(!store_.empty(),"EMPTY_SLOT");
                auto id=store_.binding();expect(id.name==label,"FOREIGN_IDENTITY");
                try{session_.emplace(S::load(store_.bytes(),label,id.owner,id.world));}
                catch(const std::exception&){throw Reject{"FOREIGN_OR_CORRUPT_IMAGE"};}
                first_=false;dirty_=false;std::cout<<"已恢復同一世界及私人歷史，預設暫停，沒有免費新增步數或資源。\n";
            }
            state(*session_);result(op,true,op=="new"?"BORN":"OPENED");return true;
        }
        auto& s=life();
        if(op=="status"||op=="inspect"||op=="map"||op=="observe"||op=="skills"||op=="memory"||op=="why"||op=="places"){
            noargs(rest);
            if(op=="status"||op=="inspect")state(s);
            else if(op=="map"||op=="observe")map(s);
            else if(op=="skills")skills(s,true);
            else if(op=="places")places(s);
            else if(op=="memory"){skills(s,true);places(s);state(s,false);}
            else{std::cout<<s.why()<<'\n';std::ostringstream o;o<<"{\"type\":\"why\",\"detail\":"<<js(s.why())<<"}";row(o);maintenance(s);}
            result(op,true,"READ_ONLY");return true;
        }
        if(op=="save"){
            noargs(rest);
            try{auto x=s.save();const auto& b=s.body();store_.save(x,{b.owner(),b.world(),s.name()},first_);}
            catch(const std::exception&e){std::cout<<"目前未能確認合法保存切點（"<<e.what()<<"）。不要將這次視為已確認儲存；如遇儲存裝置錯誤，請重新開啟核對。\n";
                result(op,false,"SAVE_REFUSED");return true;}
            first_=false;dirty_=false;std::cout<<"已保存同一個體的最新合法狀態；新程序使用同資料夾 open "<<s.name()<<"。\n";
            result(op,true,"SAVED");return true;
        }
        Text v;
        if(op=="explore"){noargs(rest);v=s.explore(sink_);}
        else if(op=="guide"){v=s.guide(item(rest),sink_);}
        else if(op=="teach"||op=="work"){
            auto t=pop(rest);name_ok(rest);
            if(op=="teach"){expect(t=="P1"||t=="P2"||t=="1"||t=="2","BAD_PLACE");v=s.teach((t=="1"||t=="P1")?0:1,rest,sink_);}
            else v=s.work(item(t),rest,sink_);
        }else if(op=="pause"||op=="resume"){noargs(rest);v=op=="pause"?s.pause():s.resume();}
        else throw Reject{"UNKNOWN_COMMAND"};
        dirty_=true;std::cout<<explain(v)<<'\n';state(s);
        result(op,positive(v),v);return true;
    }
};
bool admitted(const Text& a){return a=="new"||a=="open"||a=="save"||a=="exit"||a=="quit"||a=="help"||
    a=="status"||a=="inspect"||a=="map"||a=="observe"||a=="skills"||a=="memory"||a=="why"||a=="places"||
    a=="explore"||a=="guide"||a=="teach"||a=="work"||a=="pause"||a=="resume";}
Text default_dir(){
    auto home=std::getenv("HOME");gslot::need(home&&*home&&home[0]=='/',"HOME_UNAVAILABLE");
    gslot::FD h(::open(home,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC));gslot::need(h.v>=0,"HOME_UNSAFE");
    const char* child=".genesis-guided-life-preview-v0.1";
    gslot::need(::mkdirat(h.v,child,0700)==0||errno==EEXIST,"WORKDIR_CREATE_FAILED");
    return Text(home)+"/"+child; // never uses the earlier product's default directory
}
}
int main(int argc,char**argv){
    try{
        if(argc==2&&Text(argv[1])=="--help"){std::cout<<"genesis_guided_life [--workdir 私有資料夾]\n"<<help<<'\n';return 0;}
        Text path;
        if(argc==1)path=default_dir();
        else{gslot::need(argc==3&&Text(argv[1])=="--workdir","USE_--workdir_DIRECTORY");path=argv[2];}
        App app(path);std::cout.exceptions(std::ios::badbit|std::ios::failbit);
        std::cout<<"GENESIS 受引導生命預覽 v0.1｜輸入 help 查看指令。正常等待輸入時不執行世界活動。\n"
                 <<"@{\"type\":\"ready\",\"pid\":"<<::getpid()<<"}"<<std::endl;
        // Blocking bounded line reader: no timer, worker, asynchronous polling,
        // periodic model call or activity during a quiet input wait.
        for(;;){
            Text line;bool too_long=false;int c;
            while((c=std::cin.get())!=EOF&&c!='\n'){if(line.size()<MaxLine)line.push_back(char(c));else too_long=true;}
            if(c==EOF&&line.empty()&&!too_long)break;
            if(!line.empty()&&line.back()=='\r')line.pop_back();
            if(too_long){result("invalid",false,"LINE_TOO_LONG");continue;}
            if(line.empty()){result("invalid",false,"EMPTY_COMMAND");continue;}
            auto op=pop(line);
            if(!admitted(op)){result("invalid",false,"UNKNOWN_COMMAND");continue;}
            try{if(!app.command(op,line))break;}
            catch(Reject r){std::cout<<"目前沒有執行這項指令，請核對參數或狀態（"<<r.code<<"）。\n";result(op,false,r.code);}
            catch(const std::exception&e){
                // Do not continue after an unexpected error in an actual
                // paid operation; partial activity is not declared complete.
                if(op!="new"&&op!="open")throw;
                std::cout<<"未建立／開啟個體（"<<e.what()<<"）。\n";result(op,false,"OPEN_OR_CREATE_REFUSED");
            }
        }
        return 0;
    }catch(const std::exception&e){std::cerr<<"停止，未宣告完成："<<e.what()<<'\n';return 2;}
}
