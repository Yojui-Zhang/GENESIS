// Normal human-operated shared world preview. All observer rows are labeled;
// actual actor execution can occur only under the documented explicit commands.
#include "core.hpp"
#include "store.hpp"
#include "projection.hpp"
#include "pure_helper.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cctype>
#include <iostream>
#include <limits>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/random.h>
#include <unistd.h>
#include <vector>

namespace {
using namespace preview_ui;
using gmshared::Core;using gmshared::Identity;using gmshared::Store;using gmshared::Phase;
constexpr std::size_t MaxLine=1024;
struct Reject{std::string status;};
void check(bool b,const char*s){if(!b)throw Reject{s};}
void row(const std::string&s){std::cout<<'@'<<s<<std::endl;}
void result(const std::string&cmd,bool ok,const std::string&status){row("{\"type\":\"result\",\"cmd\":"+qs(cmd)+",\"ok\":"+bit(ok)+",\"status\":"+qs(status)+"}");}
std::vector<std::string> words(const std::string&line){std::istringstream in(line);std::vector<std::string> a;std::string s;while(in>>s)a.push_back(s);return a;}
U number(const std::string&s){check(!s.empty(),"BAD_NUMBER");U n=0;for(unsigned char c:s){check(c>='0'&&c<='9',"BAD_NUMBER");unsigned d=c-'0';check(n<=(std::numeric_limits<U>::max()-d)/10,"BAD_NUMBER");n=n*10+d;}return n;}
int small(const std::string&s,U max){auto n=number(s);check(n<=max,"NUMBER_OUT_OF_RANGE");return int(n);}
int slot(const std::string&s){if(s=="A"||s=="0")return 0;if(s=="B"||s=="1")return 1;throw Reject{"BAD_ACTOR"};}
bool utf8(const std::string&s){
    for(std::size_t i=0;i<s.size();){unsigned c=static_cast<unsigned char>(s[i++]);if(c<128){if(c<33||c==127||c=='/'||c=='\\')return false;continue;}
        int n=0;unsigned v=0,lo=0;if(c>=0xc2&&c<=0xdf){n=1;v=c&31;lo=0x80;}else if(c>=0xe0&&c<=0xef){n=2;v=c&15;lo=0x800;}else if(c>=0xf0&&c<=0xf4){n=3;v=c&7;lo=0x10000;}else return false;
        while(n--){if(i==s.size())return false;unsigned k=static_cast<unsigned char>(s[i++]);if((k&0xc0)!=0x80)return false;v=(v<<6)|(k&63);}
        if(v<lo||v>0x10ffff||(v>=0xd800&&v<=0xdfff))return false;
    }return true;
}
void name_ok(const std::string&s){check(!s.empty()&&s.size()<=48&&s!="."&&s!=".."&&utf8(s),"BAD_NAME");}
void fresh(std::array<U,5>&ids){
    // One independent opaque draw; restart only EINTR/short system reads,
    // never redraw to obtain a particular world, outcome, or favorable ID.
    std::size_t used=0;auto* p=reinterpret_cast<unsigned char*>(ids.data());
    while(used<sizeof(ids)){auto n=::getrandom(p+used,sizeof(ids)-used,0);if(n<0&&errno==EINTR)continue;check(n>0,"IDENTITY_RANDOM_UNAVAILABLE");used+=std::size_t(n);}
}
bool distinct(const std::array<U,5>&a){std::set<U>s;for(auto x:a)if(!x||!s.insert(x).second)return false;return true;}
Identity identity(const std::vector<std::string>&v){
    check(v.size()==5||v.size()==10,"NEW_ARGUMENTS");name_ok(v[1]);Identity id{};id.name=v[1];id.base=small(v[2],1);id.rotation=small(v[3],3);id.start=slot(v[4]);
    std::array<U,5> x{};if(v.size()==5)fresh(x);else for(unsigned i=0;i<5;++i)x[i]=number(v[i+5]);
    check(distinct(x),"NONUNIQUE_IDENTITY");id.world=x[0];id.owners={x[1],x[2]};id.objects={x[3],x[4]};return id;
}
const char* phase_zh(Phase p){switch(p){case Phase::Blank:return "空白，尚未授予需求";case Phase::First:return "第一階段：搬移";case Phase::Second:return "第二階段：尋找";case Phase::Finished:return "本次有限生命流程已結束";}return "未知";}
const char* belief_zh(gnle29::Status s){using S=gnle29::Status;switch(s){case S::VISIBLE:return "本人已接收視野中可見";case S::LAST_SEEN:return "上次看見（歷史）";case S::INVALIDATED:return "本人證據已推翻舊位置";case S::UNKNOWN:return "目前位置未知";case S::HELD_SELF:return "本人持有";}return "未知";}
const char* clue_zh(gnle29::ClueState s){using C=gnle29::ClueState;switch(s){case C::NONE:return "無線索";case C::AWAITING:return "等待回覆";case C::UNVERIFIED_CLUE:return "未驗證線索";case C::VERIFIED:return "其後本人實際觀察已確認（歷史確認）";case C::REFUTED:return "其後本人實際觀察已反駁";case C::UNKNOWN:return "回覆未知";case C::EXPIRED:return "接觸逾期";case C::NO_ROUTE:return "本人已知路徑不足，未宣稱世界不可達";case C::LIMIT:return "現有搜尋上限";case C::NO_CONTACT:return "未建立合法接觸";case C::OWN_PRIOR_FALLBACK:return "本人原有證據優先，未宣稱新驗證";}return "未知";}
const char* reason_zh(const std::string&s){
    if(s=="ASK_LOCATION")return "依本人需求與可見接觸提出查詢。";
    if(s=="AWAITING_RESPONSE")return "等待正式回覆，未宣稱取得物件。";
    if(s=="UNVERIFIED_CLUE_VERIFY")return "根據未驗證線索選擇本人已知可行的觀察方向。";
    if(s=="VISIBLE_ORIENTED_ROUTE")return "本人現有視野可見目標，比較已知地形的完整路徑（含轉向與最後拿取）。";
    if(s=="VISIBLE_PICK")return "本人現有視野及手部狀態支持拿取提案，結果依實際回條。";
    if(s=="VISIBLE_LEGAL_DROP")return "本人觀測支持放置提案，結果依實際回條。";
    if(s=="SEEK_OWN_OBSERVATION")return "依本人已有觀察靠近目標。";
    if(s=="CARRY_TO_KNOWN_DEST")return "依本人已知位置搬運持有物。";
    if(s=="UNKNOWN_SEARCH")return "依本人已知地形探索，目標位置仍未知。";
    if(s=="WAIT_OCCUPIED")return "目前本人觀察或實際回條顯示占用／無效果，等待合法新觀察。";
    if(s=="WAIT_NO_KNOWN_ROUTE")return "本人已知資料中未確認可行路徑。";
    if(s=="SEARCH_LIMIT")return "已達既有搜尋上限，沒有免費的額外拿取。";
    if(s=="RESOURCE"||s=="NO_RESERVE"||s=="REFUSED")return "可用儲備／授權不足，保留實際失敗，不恢復或免費行動。";
    if(s=="COMPLETE")return "已有實際回條與需求完成紀錄。";
    if(s=="ALREADY_SATISFIED")return "本人觀察到原需求已滿足，沒有新增搬移成果。";
    if(s=="STOPPED")return "已停止或到達既有邊界。";
    if(s=="SAFE_REFUSAL")return "未滿足現有安全條件，保留真實未完成。";
    return "依實際結構化決策與回條；未提供新的內在獨白。";
}
const char* help=
"GENESIS 共享世界預覽 v0.1（有界 2D、兩個獨立個體）\n"
"  new NAME BASE ROT START [WORLD OWNER_A OWNER_B OBJ1 OBJ2]\n"
"      BASE=0/1、ROT=0..3、START=A/B 或 0/1。省略五個唯一識別碼即單次產生新身分；\n"
"      明確提供五個識別碼是重現已準備輸入的正常方式，不是種子搜尋。建立時無需求或實際行動。\n"
"  open NAME | save | exit\n"
"  status | world | view A|B | memory A|B | messages A|B | why A|B\n"
"  grant first | grant second（固定合法需求各一次；第二階段須第一階段真正結束）\n"
"  step | run N（N=1..32，明確繼續排程機會，可能為實際付費行動、訊息或等候） | pause\n"
"  世界畫面是管理者全知視角；本人畫面只使用該個體已接收的觀察／歷史。\n"
"  自然出現未驗證線索時會暫停；下一次 step/run 才繼續。無定時、背景推進、自由控制馬達。\n"
"  @JSON 為人類／稽核用結構化紀錄，不輸入個體。\n"
"工程檢查：程序 --pure-helper-controls 僅執行純規劃函式檢查後離開，不建立世界。\n";
std::string rows_json(const std::vector<std::string>&v){std::ostringstream o;o<<'[';for(unsigned i=0;i<v.size();++i)o<<(i?",":"")<<qs(v[i]);o<<']';return o.str();}
void world_human(const gnle26::Audit&w){
    std::cout<<"管理者全知世界（絕非任何個體輸入）｜實際付費行動 "<<w.paid<<" / 128，庫存 "<<w.stock<<"，累積消耗 "<<w.dissipated<<"。\n";
    std::cout<<"上為北、A/B 身體、1/2 物件、# 牆；身體同格物件另見下列實況。\n";
    for(int y=0;y<w.n;++y){for(int x=0;x<w.n;++x){const auto&c=w.cells[y*w.n+x];char g=c.wall==1?'#':c.terrain==1?':':c.terrain==2?'~':'.';if(c.station)g='S';for(int i=0;i<2;++i)if(c.object==w.object_ids[i])g=char('1'+i);for(int i=0;i<2;++i)if(w.bodies[i].pos==Point{x,y})g=char('A'+i);std::cout<<g;}std::cout<<'\n';}
    for(int i=0;i<2;++i){const auto&b=w.bodies[i];std::cout<<actor(i)<<"：世界位置 "<<xy(b.pos)<<"，朝"<<dir(b.dir)<<"，R="<<b.reserve<<"，自身已付 "<<b.step<<"，持有 "<<token(b.hand)<<(b.refused?"，資源拒絕":b.stopped?"，已停止":"")<<'\n';}
    for(int j=0;j<2;++j){bool found=false;std::cout<<token(w.object_ids[j])<<"：";for(int i=0;i<2;++i)if(w.bodies[i].hand==w.object_ids[j]){std::cout<<"由 "<<actor(i)<<" 持有";found=true;}for(int y=0;y<w.n;++y)for(int x=0;x<w.n;++x)if(w.cells[y*w.n+x].object==w.object_ids[j]){std::cout<<"地面 "<<xy({x,y});found=true;}if(!found)std::cout<<"未確認（權威不一致）";std::cout<<'\n';}
}
void own_brief(const Mind&m,int a){
    const auto&o=m.current();std::cout<<actor(a)<<" 本人已接收 ref "<<m.current_ref()<<"，出生相對座標 "<<xy(o.local)<<"，朝"<<dir(o.dir)<<"，R="<<o.reserve<<"，已付 "<<o.step<<"，持有 "<<token(o.hand)<<"，需求 "<<gnle29::kind_name(m.job_kind())<<"/"<<m.job_reason()<<"，搜尋 "<<m.search_units()<<"（含已接受 ASK）。\n";
    const auto&c=m.clue();if(c.state!=gnle29::ClueState::NONE)std::cout<<"  線索："<<clue_zh(c.state)<<"；確認／反駁 ref="<<c.ref<<'\n';
}
void belief_human(const Mind&m,const OwnProjection&p){
    for(unsigned k=0;k<p.label_count();++k){auto t=p.known(k);auto b=m.belief(t);std::cout<<"  "<<char('1'+k)<<"＝"<<token(t)<<"："<<belief_zh(b.status);if(b.last_ref)std::cout<<"；歷史位置 "<<xy(b.last)<<" @ref "<<b.last_ref;if(b.invalid_ref)std::cout<<"；失效 ref "<<b.invalid_ref;std::cout<<'\n';}
}
void view_human(const Mind&m,int a){
    OwnProjection p(m);const auto&o=m.current();own_brief(m,a);
    std::cout<<"保留的本人視野 5×5（不是即時全知；上為前方，@ 自己、P 匿名可見同伴、? 未知、# 牆、1/2 本人已知物件）。\n";
    std::vector<std::string> local;
    for(int f=2;f>=-2;--f){std::string line;for(int r=-2;r<=2;++r){const int j=(f+2)*5+r+2;line+=f==0&&r==0?'@':p.glyph(o.cells[j]);}local.push_back(line);std::cout<<line<<'\n';}
    const auto mm=p.map();int x0=o.local.x,x1=x0,y0=o.local.y,y1=y0;
    for(int y=-12;y<=12;++y)for(int x=-12;x<=12;++x)if(mm.terrain[OwnProjection::ix({x,y})]){x0=std::min(x0,x);x1=std::max(x1,x);y0=std::min(y0,y);y1=std::max(y1,y);}
    std::vector<std::string> known;std::cout<<"本人實際記憶地形（出生相對、上為北，歷史位置另列，未知仍 ?）；左上 "<<xy({x0,y0})<<"：\n";
    for(int y=y0;y<=y1;++y){std::string line;for(int x=x0;x<=x1;++x){Point pos{x,y};int k=OwnProjection::ix(pos);unsigned val=mm.terrain[k];char g=val==0?'?':val==1?'#':mm.station[k]?'S':val==3?':':val==4?'~':'.';for(int j=0;j<25;++j)if(o.cells[j].wall>=0&&OwnProjection::at(o,j)==pos){g=p.glyph(o.cells[j]);break;}if(pos==o.local)g='@';line+=g;}known.push_back(line);std::cout<<line<<'\n';}
    belief_human(m,p);
    row("{\"type\":\"view\",\"scope\":\"OWN_RETAINED\",\"actor\":"+std::to_string(a)+",\"ref\":"+std::to_string(m.current_ref())+",\"observation\":"+obs(o)+",\"local_rows\":"+rows_json(local)+",\"map_origin\":"+xy({x0,y0})+",\"map_rows\":"+rows_json(known)+",\"own\":"+own(m)+"}");
}
void memory_human(const Mind&m,int a){
    OwnProjection p(m);own_brief(m,a);belief_human(m,p);
    std::cout<<"本人真實觀察與行動紀錄，共 "<<p.count()<<" 筆；顯示最近最多 12 筆（完整機讀紀錄另列）。\n";
    unsigned start=p.count()>12?p.count()-11:1;
    for(unsigned j=start;j<=p.count();++j){auto r=p.row(j);std::cout<<"  ref "<<j<<"："<<(r.kind==0?"出生觀察":r.kind==1?"本人新觀察":r.kind==2?"實際付費回條":"實際拒絕回條");if(r.kind>=2)std::cout<<"、"<<action_name(Action(r.action))<<"、"<<code(gnle26::Code(r.code))<<"、費 "<<r.fee;std::cout<<"、本人位置 "<<xy(r.view.local)<<"、R="<<r.view.reserve<<'\n';}
    std::ostringstream s;s<<"{\"type\":\"memory\",\"scope\":\"OWN_RETAINED\",\"actor\":"<<a<<",\"own\":"<<own(m)<<",\"records\":[";
    for(unsigned j=1;j<=p.count();++j)s<<(j>1?",":"")<<own_row(p.row(j));s<<"]}";row(s.str());
}
void messages_human(const Mind&m,int a){
    own_brief(m,a);const auto&c=m.communication();
    if(!c.attempted&&!c.inbound)std::cout<<"此個體尚無實際通信記錄。\n";
    if(c.attempted)std::cout<<"本人查詢："<<token(c.ask_token)<<" @ref "<<c.ask_ref<<"；"<<(c.ask_accepted?"已接受（搜尋成本 1，非物理動作）":"未建立合法接觸，成本 0")<<"。\n";
    if(c.inbound)std::cout<<"本人已收到詢問："<<token(c.inbound_token)<<" @ref "<<c.inbound_ref<<"。\n";
    if(c.report_sent){std::cout<<"本人已送出 "<<mk(c.sent_kind)<<" @ref "<<c.report_ref;if(c.sent_kind==gnle28::MessageKind::REPORT_PLACEMENT)std::cout<<"，本人歷史放置 ref "<<c.report_evidence<<"，相對向量 "<<xy(c.sent_delta);std::cout<<"。\n";}
    if(c.inbound_expired)std::cout<<"收到的接觸已過期，未送出回報。\n";
    if(c.response_received){std::cout<<"本人已收到 "<<mk(c.received_kind)<<" @ref "<<c.receive_ref;if(c.received_kind==gnle28::MessageKind::REPORT_PLACEMENT)std::cout<<"，歷史相對向量 "<<xy(c.received_delta)<<" → 本人候選 "<<xy(c.clue.candidate)<<"；"<<clue_zh(c.clue.state);std::cout<<"。\n";}
    if(c.clue.state==gnle29::ClueState::EXPIRED)std::cout<<"查詢接觸已過期，未虛構回覆。\n";
    row("{\"type\":\"messages\",\"scope\":\"OWN_ACTUAL_MESSAGES\",\"actor\":"+std::to_string(a)+",\"communication\":"+comm(m)+"}");
}
class App{
    Store store_;std::optional<Core> core_;bool first_=false,dirty_=false;
    struct Last {bool present=false;unsigned opportunity=0,ref=0;gnle29::Decision d{};std::optional<Receipt> receipt;};
    std::array<Last,2> last_{};
    const Core& life()const{check(bool(core_),"NO_CURRENT_WORLD");return *core_;}
    Core& life(){check(bool(core_),"NO_CURRENT_WORLD");return *core_;}
    static std::string ids(const std::array<U,2>&x){return "["+std::to_string(x[0])+","+std::to_string(x[1])+"]";}
    void state(bool human=false)const{
        const auto&c=life();const auto&i=c.identity();const auto w=c.world();const auto s=c.schedule();const auto bytes=c.save();const auto inner_size=gmshared::outer_decode(bytes).inner.size();
        if(human){std::cout<<"世界 "<<i.name<<"｜"<<phase_zh(c.phase())<<(c.paused()?"｜已暫停":"")<<"；下一個體 "<<actor(s.next)<<"，排程機會 "<<s.opportunities<<"，實際付費 "<<w.paid<<"，世界消耗 "<<w.dissipated<<(s.quiescent?"，真正靜止":"")<<"。\n";own_brief(c.mind(0),0);own_brief(c.mind(1),1);}
        std::ostringstream o;o<<"{\"type\":\"state\",\"scope\":\"OBSERVER_AUDIT\",\"pid\":"<<::getpid()<<",\"name\":"<<qs(i.name)<<",\"world_id\":"<<i.world<<",\"owners\":"<<ids(i.owners)<<",\"objects\":"<<ids(i.objects)<<",\"base\":"<<i.base<<",\"rotation\":"<<i.rotation<<",\"start\":"<<i.start<<",\"phase\":"<<qs(gmshared::phase_name(c.phase()))<<",\"paused\":"<<bit(c.paused())<<",\"ready\":"<<bit(c.ready())<<",\"received\":"<<bit(c.received())<<",\"next\":"<<s.next<<",\"opportunities\":"<<s.opportunities<<",\"quiescent\":"<<bit(s.quiescent)<<",\"cap_reached\":"<<bit(s.cap_reached)<<",\"paid\":"<<w.paid<<",\"stock\":"<<w.stock<<",\"dissipated\":"<<w.dissipated<<",\"next_ids\":"<<ids(c.next_ids())<<",\"next_message_ids\":"<<ids(c.next_message_ids())<<",\"world_pin\":"<<c.world_pin()<<",\"schedule_pin\":"<<c.schedule_pin()<<",\"contact_pin\":"<<c.contact_pin()<<",\"joint_pin\":"<<c.joint_pin()<<",\"joint_size\":"<<inner_size<<",\"image_pin\":"<<pin(bytes)<<",\"image_size\":"<<bytes.size()<<",\"mind_pins\":["<<pin(c.mind(0).save())<<','<<pin(c.mind(1).save())<<"],\"world\":"<<world_json(w)<<",\"schedule\":"<<schedule_json(s)<<",\"contact\":"<<contact_json(c.contact())<<",\"minds\":["<<own(c.mind(0))<<','<<own(c.mind(1))<<"]}";row(o.str());
    }
    void event(const gmshared::Event&e){
        const auto&c=life();const auto w=c.world();const auto s=c.schedule();
        bool has=e.actor>=0&&e.actor<=1;
        if(has&&e.decision){auto&l=last_[e.actor];l.present=true;l.opportunity=e.opportunity;l.ref=c.mind(e.actor).current_ref();l.d=*e.decision;l.receipt.reset();}
        if(has&&e.receipt&&last_[e.actor].present&&last_[e.actor].opportunity==e.opportunity)last_[e.actor].receipt=e.receipt;
        std::ostringstream o;o<<"{\"type\":\"event\",\"scope\":\"OBSERVER_AUDIT\",\"kind\":"<<qs(e.kind)<<",\"reason\":"<<qs(e.reason)<<",\"actor\":"<<e.actor<<",\"opportunity\":"<<e.opportunity<<",\"message_id\":"<<e.message_id<<",\"accepted\":"<<bit(e.accepted)<<",\"changed\":"<<bit(e.changed)<<",\"request\":"<<(e.request?req(*e.request):"null")<<",\"receipt\":"<<(e.receipt?receipt(*e.receipt):"null")<<",\"message\":"<<(e.message?message_receipt(*e.message):"null")<<",\"decision\":"<<(e.decision?decision(*e.decision):"null")<<",\"observation\":"<<(e.observation?obs(*e.observation):"null")<<",\"own_view\":"<<(has?obs(c.mind(e.actor).current()):"null")<<",\"own_memory\":"<<(has?own(c.mind(e.actor)):"null")<<",\"world_pin\":"<<c.world_pin()<<",\"schedule_pin\":"<<c.schedule_pin()<<",\"contact_pin\":"<<c.contact_pin()<<",\"joint_pin\":"<<c.joint_pin()<<",\"next_ids\":"<<ids(c.next_ids())<<",\"next_message_ids\":"<<ids(c.next_message_ids())<<",\"world\":"<<world_json(w)<<",\"schedule\":"<<schedule_json(s)<<",\"contact\":"<<contact_json(c.contact())<<'}';row(o.str());
        if(has&&e.decision){const auto&d=*e.decision;std::cout<<actor(e.actor)<<" 決策："<<(d.ask?"查詢":d.action?action_name(*d.action):"等候／無動作")<<"（"<<d.reason<<"）。\n";}
        if(has&&e.receipt){const auto&r=*e.receipt;std::cout<<actor(e.actor)<<" 實際回條："<<code(r.code)<<"，費 "<<r.fee;if(r.picked)std::cout<<"，拿取 "<<token(r.picked_id);if(r.dropped)std::cout<<"，放置 "<<token(r.dropped_id);std::cout<<"。\n";}
        if(has&&e.message)std::cout<<actor(e.actor)<<" 通信回條："<<mc(e.message->code)<<"／"<<mk(e.message->packet.kind)<<"。\n";
    }
    void why(int a)const{
        const auto&l=last_[a];if(!l.present){std::cout<<actor(a)<<"：這個程序尚無本人實際決策紀錄；不重新推理來猜測原因。\n";row("{\"type\":\"why\",\"scope\":\"OWN_ACTUAL_DECISION\",\"actor\":"+std::to_string(a)+",\"status\":\"UNKNOWN_NOT_RECORDED_IN_THIS_PROCESS\"}");return;}
        const auto&d=l.d;std::cout<<actor(a)<<" 最近實際決策 @機會 "<<l.opportunity<<"／本人 ref "<<l.ref<<"："<<reason_zh(d.reason)<<"（"<<d.reason<<"）\n";
        if(d.planning.eligible){std::cout<<"  靜態已知路徑可行性："<<(d.planning.fits?"有完整候選":"未確認可行完整候選")<<"，估計操作 "<<d.planning.steps<<"，費 "<<d.planning.fee<<"；候選不等於將來實際成功。\n";}
        if(l.receipt)std::cout<<"  其實際回條："<<code(l.receipt->code)<<"，費 "<<l.receipt->fee<<"。\n";
        std::ostringstream o;o<<"{\"type\":\"why\",\"scope\":\"OWN_ACTUAL_DECISION\",\"actor\":"<<a<<",\"status\":\"ACTUAL_RECORDED\",\"opportunity\":"<<l.opportunity<<",\"ref\":"<<l.ref<<",\"decision\":"<<decision(d)<<",\"receipt\":"<<(l.receipt?receipt(*l.receipt):"null")<<'}';row(o.str());
    }
    bool noargs(const std::vector<std::string>&v)const{check(v.size()==1,"BAD_ARGUMENTS");return true;}
    void changed(const Bytes&before){if(life().save()!=before)dirty_=true;}
    void read_only(const Bytes&before){state(false);need(life().save()==before,"READ_ONLY_CHANGED_JOINT");}
public:
    explicit App(const std::string&dir):store_(dir){}
    bool has()const{return bool(core_);}
    void state_after_error()const{if(core_)state(false);}
    bool command(const std::vector<std::string>&v){
        check(!v.empty(),"EMPTY_COMMAND");const auto&op=v[0];
        if(op=="help"){noargs(v);std::cout<<help;if(core_){auto before=life().save();read_only(before);}result(op,true,"HELP");return true;}
        if(op=="exit"||op=="quit"){noargs(v);if(dirty_)std::cout<<"目前有尚未儲存的變更；原先存檔不受影響。\n";result(op,true,"EXIT");return false;}
        if(op=="new"||op=="open"){
            check(!core_,"ALREADY_OPEN");
            if(op=="new"){
                const auto id=identity(v);check(store_.empty(),"SLOT_ALREADY_CONTAINS_WORLD");
                core_.emplace(Core::birth(id));first_=true;dirty_=true;
                std::cout<<"已建立一個真正空白的固定情境世界及兩個獨立個體，尚未授予需求或執行行動。\n";
            }else{
                check(v.size()==2,"OPEN_ARGUMENTS");name_ok(v[1]);check(!store_.empty(),"EMPTY_SLOT");auto id=store_.binding();check(id.name==v[1],"FOREIGN_IDENTITY");
                core_.emplace(Core::restore(store_.bytes(),id));first_=false;dirty_=false;
                std::cout<<"已開啟同一實際世界、兩個本人歷史及原排程／通信狀態；不會自行推進。\n";
            }
            last_={};state(true);result(op,true,op=="new"?"BORN":"OPENED");return true;
        }
        auto& c=life();const Bytes before=c.save();
        if(op=="status"||op=="world"||op=="view"||op=="memory"||op=="messages"||op=="why"){
            if(op=="status"){noargs(v);state(true);need(c.save()==before,"READ_ONLY_CHANGED_JOINT");}
            else if(op=="world"){noargs(v);const auto w=c.world();world_human(w);row("{\"type\":\"world\",\"scope\":\"OBSERVER_TRUTH\",\"world\":"+world_json(w)+"}");read_only(before);}
            else{check(v.size()==2&&(v[1]=="A"||v[1]=="B"),"ACTOR_ARGUMENT_REQUIRED");const int a=slot(v[1]);if(op=="view")view_human(c.mind(a),a);else if(op=="memory")memory_human(c.mind(a),a);else if(op=="messages")messages_human(c.mind(a),a);else why(a);read_only(before);}
            result(op,true,"READ_ONLY");return true;
        }
        if(op=="save"){
            noargs(v);store_.save(before,c.identity(),first_);need(c.save()==before,"SAVE_CHANGED_JOINT");first_=false;dirty_=false;
            std::cout<<"已儲存完整共同世界及兩個私人狀態；未新增行動。下次以相同資料夾 open "<<c.identity().name<<"。\n";state(false);result(op,true,"SAVED");return true;
        }
        if(op=="pause"){noargs(v);const bool ok=c.pause();changed(before);state(true);result(op,ok,ok?"PAUSED":"ALREADY_PAUSED_OR_TERMINAL");return true;}
        auto sink=[this](const gmshared::Event&e){event(e);};
        if(op=="grant"){
            check(v.size()==2&&(v[1]=="first"||v[1]=="second"),"GRANT_ARGUMENTS");
            const bool ok=v[1]=="first"?c.grant_first(sink):c.grant_second(sink);changed(before);state(true);
            result(op,ok,ok?(v[1]=="first"?"FIRST_GRANTED":"SECOND_GRANTED"):"GRANT_REFUSED");return true;
        }
        if(op=="step"||op=="run"){
            unsigned n=1;if(op=="step")noargs(v);else{check(v.size()==2,"RUN_ARGUMENTS");n=unsigned(small(v[1],32));check(n>=1,"RUN_ARGUMENTS");}
            check(c.phase()==Phase::First||c.phase()==Phase::Second,"NO_ACTIVE_STAGE");
            // Core::step/run performs the administrative resume itself
            // only if a real opportunity is available, then the one bounded
            // ordinary action. Quiet input never wakes or charges work.
            const std::string status=op=="step"?c.step(sink):c.run(n,sink);
            changed(before);state(true);result(op,true,status);return true;
        }
        throw Reject{"UNKNOWN_COMMAND"};
    }
};
bool known_command(const std::string&s){return s=="new"||s=="open"||s=="status"||s=="world"||s=="view"||s=="memory"||s=="messages"||s=="why"||s=="grant"||s=="step"||s=="run"||s=="pause"||s=="save"||s=="exit"||s=="quit"||s=="help";}
}
int main(int argc,char**argv){
    try{
        if(argc==2&&std::string(argv[1])=="--pure-helper-controls")return gmshared::pure_helper_controls();
        if(argc!=3||std::string(argv[1])!="--workdir"){std::cerr<<"使用方式：preview --workdir 私人既有資料夾\n";return 2;}
        App a(argv[2]);std::cout.exceptions(std::ios::badbit|std::ios::failbit);
        std::cout<<"GENESIS 共享世界預覽 v0.1｜輸入 help。等待輸入期間不執行任何世界活動。\n";
        row("{\"type\":\"ready\",\"pid\":"+std::to_string(::getpid())+"}");
        // Bounded blocking stdin, no worker/timer/poll/idle tick.
        for(;;){std::string line;bool long_line=false;int ch;
            while((ch=std::cin.get())!=EOF&&ch!='\n'){if(line.size()<MaxLine)line+=char(ch);else long_line=true;}
            if(ch==EOF&&line.empty()&&!long_line)break;
            if(!line.empty()&&line.back()=='\r')line.pop_back();
            auto v=words(line);
            if(long_line||v.empty()){result("invalid",false,long_line?"LINE_TOO_LONG":"EMPTY_COMMAND");continue;}
            auto op=v[0];if(!known_command(op)){result("invalid",false,"UNKNOWN_COMMAND");continue;}
            try{if(!a.command(v))break;}
            catch(const Reject&r){std::cout<<"未執行指令，請核對參數與生命狀態（"<<r.status<<"）。\n";a.state_after_error();result(op,false,r.status);}
            catch(const std::exception&e){
                if(op!="new"&&op!="open"&&op!="save")throw;
                std::cout<<"未確認建立、開啟或儲存（"<<e.what()<<"）。\n";a.state_after_error();result(op,false,"OPEN_CREATE_OR_SAVE_REFUSED");
            }
        }
        return 0;
    }catch(const std::exception&e){std::cerr<<"停止（不宣告未驗證工作已完成）："<<e.what()<<"\n";return 2;}
}
