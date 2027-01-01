// Genesis Guided Individual Preview v0.1. Normal, synchronous user interface.
// Queries read actor-private/public fields only. No work scheduling, answer
// keys, teacher files, maps, hand primers, or test modes are accepted here.
#include "session.hpp"
#include "slot_store.hpp"
#include <algorithm>
#include <charconv>
#include <cstdio>
#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <unistd.h>
namespace {
using S=guided01::Session;using Text=std::string;
constexpr std::size_t MaxLine=256;
struct Reject{const char* code;};
void expect(bool b,const char*c){if(!b)throw Reject{c};}
void end(const Text& op,bool ok,const Text& code){
    std::cout<<"STATUS "<<(ok?"OK ":"REFUSED ")<<code<<'\n'<<"END "<<op<<std::endl;
}
const char* help=
    "建立／恢復：new 姓名 [世界碼]、open 姓名、save、quit\n"
    "看看本人：inspect、observe、skills、places、memory、why\n"
    "學習：explore [最多步數]、guide [1 或 2]、teach P1 地名、teach P2 地名\n"
    "工作：deliver 物件編號 地名、run [最多步數]；pause 暫停、resume 允許後續行動。\n"
    "每道指令輸入一行。指令不交給 shell；help 只顯示這份說明。";
std::uint64_t number(const Text& s,std::uint64_t max){
    std::uint64_t n{};auto t=std::from_chars(s.data(),s.data()+s.size(),n,10);
    expect(!s.empty()&&t.ec==std::errc()&&t.ptr==s.data()+s.size()&&n<=max,"BAD_NUMBER");return n;
}
Text pop(Text& s){
    auto at=s.find(' ');if(at==Text::npos){Text v=std::move(s);s.clear();return v;}
    Text v=s.substr(0,at);s.erase(0,at+1);return v;
}
void noargs(const Text& s){expect(s.empty(),"WRONG_ARGUMENT_COUNT");}
void check_name(const Text& s,bool owner=false){
    expect(guided01::label_ok(s)&&(!owner||s.find(' ')==Text::npos),"INVALID_NAME");
}
unsigned maxsteps(const Text& t){if(t.empty())return 128;auto n=number(t,128);expect(n>0,"BAD_STEP_COUNT");return unsigned(n);}
const char* heading(int d){static constexpr const char* h[]={"北","東","南","西"};return d>=0&&d<4?h[d]:"未知";}
char glyph(int wall,int station,int object,int terrain){
    if(wall<0)return '?';if(wall==1)return '#';if(object)return object==1?'1':'2';
    if(station)return station==1?'A':'B';return terrain==1?':':terrain==2?'~':'.';
}
void inspect(const S& s){
    const auto& b=s.individual().body;auto sc=b.scene();const auto& v=b.view();
    std::cout<<"個體「"<<s.name()<<"」；身體朝"<<heading(v.dir)<<"，";
    if(v.holding)std::cout<<"手持物件 "<<v.holding;else std::cout<<"空手";
    std::cout<<"。已用 "<<b.step()<<"/128 步，累計成本 "<<b.cost()<<"。\n"
        <<"STATE pid="<<::getpid()<<" owner="<<b.owner()<<" world="<<b.world()
        <<" x="<<sc.body.x<<" y="<<sc.body.y<<" dir="<<v.dir<<" hand="<<v.holding
        <<" step="<<b.step()<<" total="<<b.cost()<<" remaining="<<v.remaining<<" paused="<<int(s.paused())
        <<" guided_object="<<s.guided_object()<<" has_skill="<<int(s.guided())<<" taught="<<s.individual().places.count()
        <<" private_bytes="<<(s.extra_bytes()+gnle17::reserve_private(s.individual()))
        <<" integration_bytes="<<(s.extra_bytes()+gnle17::integration_bytes())
        <<" active_object="<<s.current_object()<<" active_code="<<s.current_code()
        <<" last_object="<<s.last_object()<<" last_code="<<s.last_code()<<" last_result="<<s.last_result()<<'\n';
}
void observe(const S& s){
    const auto& body=s.individual().body;const auto& v=body.view();const auto me=body.scene().body;
    std::cout<<"本人此刻的 5×5 視野，上方是身體前方；@ 本人、? 未知、# 牆、1/2 物件、A/B 站點，. : ~ 為三種地面。\n";
    for(int f=2;f>=-2;--f){for(int r=-2;r<=2;++r){auto i=(f+2)*5+r+2;auto c=v.cells[i];
        std::cout<<(!f&&!r?'@':glyph(c.wall,c.station,c.object,v.surface[i]));}std::cout<<'\n';}
    // The pinned native actor v1 wire ends in exactly K four-byte *owned*
    // Spots. No authority bytes, hidden terrain, future outcome or seed here.
    const auto ab=body.actor_bytes();constexpr int N=gnle11::CarryOwn::N,K=N*N,R=N/2;
    if(ab.size()<4u*K||ab.size()<8||ab[4]!=1||ab[5]||ab[6]||ab[7])throw std::runtime_error("ACTOR_MAP_FORMAT");
    const auto start=ab.size()-4u*K;
    auto cell=[&](int x,int y){auto p=start+4*((y+R)*N+x+R);
        return glyph(int(ab[p])-1,ab[p+1],ab[p+2],int(ab[p+3])-1);};
    int xmin=me.x,xmax=me.x,ymin=me.y,ymax=me.y;
    for(int y=-R;y<=R;++y)for(int x=-R;x<=R;++x)if(cell(x,y)!='?'){
        xmin=std::min(xmin,x);xmax=std::max(xmax,x);ymin=std::min(ymin,y);ymax=std::max(ymax,y);}
    std::cout<<"本人曾看過的範圍（上北下南；不是世界全圖），左上出生相對座標 ("<<xmin<<','<<ymin<<")：\n";
    for(int y=ymin;y<=ymax;++y){for(int x=xmin;x<=xmax;++x)
        std::cout<<(me.x==x&&me.y==y?'@':cell(x,y));std::cout<<'\n';}
}
void skills(const S&s){
    const auto& i=s.individual();std::cout<<"本人首次工作保留 "<<i.hand.count()<<" 筆手部操作回條；";
    if(i.skill.frozen()&&i.skill.nodes())std::cout<<"已由經驗形成 "<<i.skill.nodes()<<" 個搬運技能節點。";
    else std::cout<<"尚無可用的搬運技能。";
    std::cout<<"\nSKILL frozen="<<int(i.skill.frozen())<<" hand_records="<<i.hand.count()<<" nodes="<<i.skill.nodes()
             <<" guided_object="<<s.guided_object()<<'\n';
}
void bindings(const S&s){
    const auto& i=s.individual();const auto& names=s.labels();
    std::cout<<"私人地點記憶："<<i.places.count()<<"/2。\n";
    for(std::size_t k=0;k<names.size();++k)if(!names[k].empty()){
        auto goal=gnle17::personal_goal(i.places,i.body.owner(),i.body.world(),{1,gnle17::Symbol(k+1),true});
        if(!goal)throw std::runtime_error("UNBOUND_PRIVATE_LABEL");
        std::cout<<"地名「"<<names[k]<<"」→ ("<<goal->dest.x<<','<<goal->dest.y<<")\n"
                 <<"BIND code="<<k+1<<" x="<<goal->dest.x<<" y="<<goal->dest.y<<" name="<<names[k]<<'\n';
    }
}
void places(const S& s){
    const auto c=s.candidates();if(!c){std::cout<<"目前沒有一對可指認的位置。先查看技能與探索狀態；不會顯示未觀察的猜測。\n";return;}
    std::cout<<"可教導的位置（相對出生座標）：\n";
    for(int j=0;j<2;++j)std::cout<<"PLACE P"<<j+1<<" x="<<c->at[j].x<<" y="<<c->at[j].y<<'\n';
    bindings(s);
}
gnle12::Hooks recorder(){
    gnle12::Hooks h;h.on_paid=[](const gnle11::Carry&,const gnle11::Paid& e,gnle11::Point pre_front){
        std::cout<<"TRACE step="<<e.commit.step<<" action="<<int(e.commit.action)
            <<" cost="<<e.cost<<" total="<<e.total<<" pick="<<e.picked_id<<" drop="<<e.dropped_id
            <<" move="<<int(e.moved)<<" fx="<<pre_front.x<<" fy="<<pre_front.y<<'\n';
    };return h;
}
bool positive(const Text& v){
    return v=="EXPLORED"||v=="EXPLORING"||v=="GUIDED"||v=="TAUGHT"||v=="AUTHORIZED"||
           v=="RUNNING"||v=="DONE"||v=="PAUSED"||v=="RESUMED";
}
const char* explain(const Text& v){
    if(v=="EXPLORED")return "探索已取得所需的局部證據。";
    if(v=="EXPLORING")return "本次探索段落結束，可用 observe 檢視所得。";
    if(v=="GUIDED")return "首次引導搬運已結束；用 skills 查看真正保留下來的能力。";
    if(v=="TAUGHT")return "名稱已連到本人見過的位置。";
    if(v=="AUTHORIZED")return "已收到終局要求，尚未因此移動物件。輸入 run 才執行。";
    if(v=="RUNNING")return "這段步數已用完，工作尚未完成。請用 inspect 或 why 查看。";
    if(v=="DONE")return "個體確認物件已在要求位置且本人空手。";
    if(v=="PAUSED")return "已暫停，沒有背景活動。";
    if(v=="RESUMED")return "已允許後續活動，這個指令本身不推進時間。";
    if(v=="IS_PAUSED")return "目前已暫停，沒有付費行動；輸入 resume 才允許後續活動。";
    if(v=="WORK_ACTIVE")return "已有一份進行中的工作，不能同時再接受一份。";
    if(v=="NO_LEGAL_PLACES")return "本人目前沒有一對可教導的已見位置。";
    if(v=="DUPLICATE_NAME")return "這個名稱和位置已教過，未增加或覆寫記憶。";
    if(v=="PLACE_LIMIT")return "兩個地點記憶已滿，未覆寫先前的名稱。";
    if(v=="NO_SKILL")return "尚無可用搬運技能，沒有把工作算成完成。";
    if(v=="UNKNOWN_NAME")return "本人不認識這個名稱，不會猜位置。";
    if(v=="NAME_CONFLICT")return "地名或位置已有不相容的綁定，保留原記憶。";
    if(v=="GUIDE_ALREADY_ISSUED")return "首次引導已使用，不會重設或再授予技能。";
    if(v=="EXPLORATION_REQUIRED")return "還缺足夠的合法觀察，請先 explore。";
    if(v=="PLACE_OCCUPIED")return "所指位置已有其他物件，不能宣告送達。";
    if(v=="NO_ACTIVE_WORK")return "沒有進行中的工作，不自行搬動物件。";
    if(v=="CLOCK_EXPIRED")return "這條生命的步數已用盡，重新開啟不會補充額度。";
    if(v=="NO_KNOWN_ROUTE")return "本人的已知地圖找不到可用路徑。";
    if(v=="UNKNOWN")return "目前沒有足夠證據可選擇下一步。";
    return "請以本次狀態代碼、inspect 與 why 為準；這不是成功送達的宣告。";
}
class App {
    gslot::Store store;std::optional<S> session;bool first=false,dirty=false;const gnle12::Hooks hooks=recorder();
    S& life(){expect(bool(session),"NO_CURRENT_INDIVIDUAL");return *session;}
public:
    App(Text path,bool def):store(std::move(path),def){}
    // Returns false only after a normal quit. An unanticipated core exception
    // during paid work propagates to main; never continue a partial action.
    bool command(Text op,Text rest) {
        if(op=="help"){noargs(rest);std::cout<<help<<'\n';end(op,true,"HELP");return true;}
        if(op=="quit"){noargs(rest);if(dirty)std::cout<<"這次尚有未儲存的變更；先前的存檔不受影響。\n";
            end(op,true,"QUIT");return false;}
        if(op=="new"||op=="open"){
            expect(!session,"ALREADY_OPEN");auto name=pop(rest);check_name(name,true);
            if(op=="new"){
                std::optional<std::uint32_t> code;
                if(!rest.empty())code=static_cast<std::uint32_t>(number(rest,UINT32_MAX));
                expect(store.empty(),"SLOT_ALREADY_CONTAINS_INDIVIDUAL");
                std::uint32_t seed{};if(code)seed=*code;else gslot::random_bytes(&seed,sizeof(seed));
                std::array<std::uint64_t,2> ids{};gslot::random_bytes(ids.data(),sizeof(ids));
                // Separate ID spaces, independent of the reproducible terrain.
                ids[0]=(ids[0]&0x3fffffffffffffffULL)|0x4000000000000000ULL;
                ids[1]=(ids[1]&0x3fffffffffffffffULL)|0x8000000000000000ULL;
                session.emplace(S::birth(name,seed,ids[0],ids[1]));first=true;dirty=true;
                std::cout<<"已建立空白個體「"<<name<<"」，沒有繼承其他生命。\n";
            }else{
                noargs(rest);expect(!store.empty(),"EMPTY_SLOT");auto id=store.binding();expect(id.name==name,"FOREIGN_IDENTITY");
                try{session.emplace(S::load(store.bytes(),name,id.owner,id.world));}
                catch(const std::exception&){throw Reject{"FOREIGN_OR_CORRUPT_IMAGE"};}
                first=false;dirty=false;std::cout<<"已從最新存檔恢復同一個體與世界；關閉期間沒有消耗步數。\n";
            }
            inspect(*session);end(op,true,op=="new"?"BORN":"OPENED");return true;
        }
        auto& s=life();
        if(op=="inspect"||op=="observe"||op=="skills"||op=="places"||op=="memory"||op=="why"){
            noargs(rest);if(op=="inspect")inspect(s);else if(op=="observe")observe(s);else if(op=="skills")skills(s);
            else if(op=="places")places(s);else if(op=="memory"){skills(s);bindings(s);inspect(s);}
            else std::cout<<s.why()<<'\n';
            end(op,true,"READ_ONLY");return true;
        }
        if(op=="save"){
            noargs(rest);try {auto b=s.save();const auto& body=s.individual().body;
                store.save(b,{body.owner(),body.world(),s.name()},first);}
            catch(const std::exception& e){std::cout<<"無法確認保存；請在可恢復的完整動作邊界再試（"<<e.what()<<"）。\n";end(op,false,"SAVE_REFUSED");return true;}
            first=false;dirty=false;std::cout<<"已保存最新狀態。下一次在同一資料夾輸入 open "<<s.name()<<"。\n";end(op,true,"SAVED");return true;
        }
        Text value;
        if(op=="explore"||op=="run"){unsigned n=maxsteps(rest);value=op=="explore"?s.explore(n,hooks):s.run(n,hooks);}
        else if(op=="guide"){unsigned n=rest.empty()?1:static_cast<unsigned>(number(rest,2));expect(n>=1,"BAD_OBJECT");value=s.guide(int(n),hooks);}
        else if(op=="teach"||op=="deliver"){
            auto src=pop(rest);check_name(rest);if(op=="teach"){expect(src=="P1"||src=="P2","BAD_PLACE");value=s.teach(src=="P1"?0:1,rest);}
            else{expect(src=="1"||src=="2","BAD_OBJECT");value=s.deliver(src=="1"?1:2,rest);}
        }
        else if(op=="pause"||op=="resume"){noargs(rest);value=op=="pause"?s.pause():s.resume();}
        else throw Reject{"UNKNOWN_COMMAND"};
        // A refused exploration/run can still have genuine paid receipts: never
        // discard them or infer completion from an authorization or receipt count.
        dirty=true;std::cout<<explain(value)<<'\n';
        if(op=="run")std::cout<<"RESULT "<<(value=="DONE"?"DONE":value=="RUNNING"?"RUNNING":"INCOMPLETE")<<'\n';
        end(op,positive(value),value);return true;
    }
};
bool canonical(const Text& a){return a=="new"||a=="inspect"||a=="observe"||a=="explore"||a=="guide"||a=="skills"||
    a=="places"||a=="teach"||a=="memory"||a=="deliver"||a=="why"||a=="run"||a=="pause"||a=="save"||
    a=="open"||a=="resume"||a=="quit"||a=="help";}
}
int main(int argc,char**argv){
    try {
        if(argc==2&&Text(argv[1])=="--help"){std::cout<<"genesis_guided [--workdir 專用資料夾]\n"<<help<<'\n';return 0;}
        const bool def=argc==1;Text path;
        if(def){auto h=std::getenv("HOME");gslot::need(h&&*h,"HOME_UNAVAILABLE");path=Text(h)+"/.genesis-guided-preview-v0.1";}
        else{gslot::need(argc==3&&Text(argv[1])=="--workdir","USE_--workdir_DIRECTORY");path=argv[2];}
        App app(path,def);std::cout.exceptions(std::ios::badbit|std::ios::failbit);
        std::cout<<"GENESIS 受引導個體預覽 v0.1｜輸入 help 查看指令。";
        std::cout<<"每次僅控制當前生命；不會自行在背景行動。\nREADY"<<std::endl;
        for(;;){Text text;bool longline=false;int c;
            while((c=std::cin.get())!=EOF&&c!='\n'){
                if(text.size()<MaxLine)text.push_back(char(c));else longline=true;}
            if(c==EOF&&text.empty()&&!longline)break;
            if(!text.empty()&&text.back()=='\r')text.pop_back();
            if(longline){end("invalid",false,"LINE_TOO_LONG");continue;}
            if(text.empty())continue;auto op=pop(text);
            if(!canonical(op)){end("invalid",false,"UNKNOWN_COMMAND");continue;}
            try{if(!app.command(op,text))break;}
            catch(Reject e){std::cout<<"指令未執行。請核對參數、身分與目前狀態（"<<e.code<<"）。\n";end(op,false,e.code);}
            catch(const std::exception& e){
                // Only filesystem/creation failures here can safely leave the
                // session alive. Unknown mutation errors stop the native process.
                if(op!="new"&&op!="open")throw;
                std::cout<<"未建立／開啟個體（"<<e.what()<<"）。\n";end(op,false,"OPEN_OR_CREATE_REFUSED");
            }
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<"停止，未繼續執行："<<e.what()<<'\n';return 2;}
}
