// Embodied Individual Preview v0.2: a terminal window onto an actual GNLE10 life.
// Only birth() is an evaluator-side setup; all UI projections below are public
// observations, retained own records, or the actual committed own decision.
#include "../growth_12/grounded.hpp"
#include <array>
#include <cerrno>
#include <charconv>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fcntl.h>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>

namespace {
using G=gnle10::Grounded;
using U=std::uint64_t;
using S=std::string;
using Out=std::ostringstream;
using Args=std::vector<S>;
using Scene=gnle8::OwnScene;
using Bytes=gnle7::Bytes;
namespace fs=std::filesystem;
void ck(bool ok,const char* e){if(!ok)throw std::runtime_error(e);}
const char* b(bool x){return x?"true":"false";}
S q(const S& x){
    S v="\""; const char* hex="0123456789abcdef";
    for(unsigned char c:x){if(c=='"'||c=='\\'){v+='\\';v+=char(c);}
        else if(c<32){v+="\\u00";v+=hex[c>>4];v+=hex[c&15];}else v+=char(c);}
    return v+'"';
}
U number(const S& s){
    U n=0;auto r=std::from_chars(s.data(),s.data()+s.size(),n);
    ck(!s.empty()&&r.ec==std::errc{}&&r.ptr==s.data()+s.size(),"expected unsigned decimal");
    return n;
}
template<class P>S xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U entropy(){
    U value{};std::size_t off=0;
    while(off<sizeof(value)){const auto n=::getrandom(reinterpret_cast<char*>(&value)+off,sizeof(value)-off,0);
        if(n<0&&errno==EINTR)continue;
        ck(n>0,"system randomness unavailable");off+=static_cast<std::size_t>(n);}
    return value;
}
void valid_label(const S& t){
    ck(!t.empty()&&t.size()<=48,"label must have 1..48 letters, digits, hyphens or underscores");
    for(char c:t)ck((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='-'||c=='_',
                    "invalid label; paths are not accepted");
}
struct StateDir{
    int fd=-1;S root;
    explicit StateDir(const S& dir){
        fd=::open(dir.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        ck(fd>=0,"state directory must already exist and not be a symlink");
        struct stat st{};
        if(::fstat(fd,&st)||st.st_uid!=::geteuid()||::flock(fd,LOCK_EX|LOCK_NB)){
            ::close(fd);fd=-1;throw std::runtime_error("state directory is not owned or is in use");}
        // Anchor every following access to the same, now open, Linux directory.
        root="/proc/self/fd/"+std::to_string(fd)+"/";
    }
    ~StateDir(){if(fd>=0)::close(fd);}
    StateDir(const StateDir&)=delete;StateDir& operator=(const StateDir&)=delete;
    S slot(const S& label)const{valid_label(label);return root+label+".ggr";}
    bool empty()const{return fs::is_empty(root);}
    std::pair<U,U> identity()const{
        const auto bytes=gnle10::read_grounded(root+".genesis-identity");
        ck(bytes.size()<=48,"invalid state directory identity");
        S s(bytes.begin(),bytes.end());std::istringstream in(s);S o,w,extra;
        ck(bool(in>>o>>w)&&!(in>>extra),"invalid state directory identity");
        const auto owner=number(o),world=number(w);
        ck(owner>=1&&owner<=4&&world&&s==std::to_string(owner)+" "+std::to_string(world)+"\n",
           "invalid state directory identity");return {owner,world};
    }
    void bind(U o,U w)const{
        S txt=std::to_string(o)+" "+std::to_string(w)+"\n";
        int out=::openat(fd,".genesis-identity",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        ck(out>=0,"state directory already bound or not writable");
        try{for(std::size_t at=0;at<txt.size();){
            auto n=::write(out,txt.data()+at,txt.size()-at);if(n<0&&errno==EINTR)continue;
            ck(n>0,"could not write instance identity");at+=static_cast<std::size_t>(n);}
            ck(::fsync(out)==0,"could not sync instance identity");
            int temp=out;out=-1;ck(::close(temp)==0&&::fsync(fd)==0,"could not persist instance identity");
        }catch(...){if(out>=0)::close(out);throw;}
    }
};
S letter(const G& g,gnle8::Symbol sym){return sym==g.lineage().words[0]?"A":"B";}
const std::array<S,6> names={"near","far","id1","id2","left","right"};
S scene_json(const Scene& s){
    Out v;v<<"{\"objects\":["<<(s.object_seen[0]?xy(s.object[0]):"null")<<','
       <<(s.object_seen[1]?xy(s.object[1]):"null")<<"],\"station\":"<<(s.station_seen?xy(s.station):"null")
       <<",\"body\":"<<xy(s.body)<<",\"heading\":"<<s.heading<<",\"reference\":"<<s.reference_station<<'}';return v.str();
}
S state(const G* g){
    if(!g)return "null";
    const auto s=g->sight();const auto o=g->observe();Out v;
    v<<"{\"owner\":\""<<g->owner()<<"\",\"world_id\":\""<<g->world_id()<<"\",\"steps\":"<<g->steps()
       <<",\"expense\":"<<g->expense()<<",\"paused\":"<<b(g->paused())<<",\"ready\":"<<b(g->ready())
       <<",\"finished\":"<<b(g->finished())<<",\"decided\":"<<b(g->decided())<<",\"choice\":"<<g->choice()
       <<",\"pending\":"<<b(g->has_pending())<<",\"symbol\":"<<q(letter(*g,g->symbol()))
       <<",\"holding\":"<<o.holding<<",\"remaining\":"<<o.remaining<<",\"relative\":"<<xy(s.body)
       <<",\"heading\":"<<s.heading<<",\"own_bytes\":"<<g->own_bytes()<<'}';return v.str();
}
S memory(const G& g){
    Out a;a<<",\"records\":[";
    for(unsigned i=0;i<g.lineage().count;++i){
        const auto& r=g.lineage().records[i];
        if(i)a<<',';
        a<<"{\"index\":"<<i<<",\"symbol\":"<<q(letter(g,r.symbol))<<",\"token\":\""<<r.symbol
         <<"\",\"point\":"<<int(r.point)<<",\"actual\":"<<int(r.actual)<<",\"matched\":"<<b(r.matched!=0)
         <<",\"confirmed\":"<<b(r.confirmed!=0)<<",\"before\":"<<int(r.before)<<",\"after\":"<<int(r.after)
         <<",\"scene\":"<<scene_json(r.scene)<<",\"receipt\":";
        if(!r.matched)a<<"null";else a<<"{\"action\":\"pick\",\"cost\":"<<int(r.charge)
            <<",\"front_before\":"<<int(r.front_before)<<",\"hand_before\":"<<int(r.hand_before)
            <<",\"front_after\":"<<int(r.front_after)<<",\"hand_after\":"<<int(r.hand_after)<<'}';
        a<<'}';
    }a<<']';return a.str();
}
S knowledge(const G& g){
    Out v;v<<",\"words\":[";
    for(int i=0;i<2;++i){const auto w=g.lineage().words[i];const auto mask=g.knowledge().mask(w);
        if(i)v<<',';
        v<<"{\"symbol\":"<<q(letter(g,w))<<",\"token\":\""<<w<<"\",\"mask\":"<<int(mask)
         <<",\"confirmed\":"<<g.knowledge().confirmed(w)<<",\"candidates\":[";
        bool sep=false;for(unsigned h=0;h<names.size();++h)if(mask&(1u<<h)){
            if(sep)v<<',';
            sep=true;v<<q(names[h]);}v<<"]}";
    }v<<']';return v.str();
}
// The decision-evidence frame is already present in GMGROUND1. After open read
// ONLY its validated fixed header, never physics, success, task or hidden goal.
// Nothing is evaluated/cached for an individual that has not committed a choice.
struct DecisionView {bool present=false,live=false;Scene scene{};};
DecisionView saved_decision(const Bytes& data,const G& g){
    DecisionView d;if(!g.decided())return d;
    gnle7::Reader r(data);const auto tag=r.blob(9);
    ck(S(tag.begin(),tag.end())=="GMGROUND1"&&r.u32()==1&&r.u64()==g.owner()&&r.u64()==g.world_id(),
       "decision display header");
    (void)r.blob(4);(void)r.u64();ck(r.u64()==g.symbol()&&r.i32()==g.choice(),"decision display binding");
    (void)r.u8();(void)r.i32();(void)r.i32();(void)r.boolean();
    ck(!r.boolean(),"decision display requires settled snapshot");
    d.present=true;d.live=r.boolean();auto pos=[&](){return gnle8::Point{r.i32(),r.i32()};};
    for(auto& p:d.scene.object)p=pos();
    d.scene.station=pos();d.scene.body=pos();d.scene.heading=r.i32();
    for(auto& seen:d.scene.object_seen)seen=r.boolean();
    d.scene.station_seen=r.boolean();d.scene.reference_station=r.i32();return d;
}
S why(const G& g,const DecisionView& d){
    ck(g.decided()==d.present,"decision display not bound to actual commit");
    const auto s=d.present?d.scene:g.scene();const auto mask=g.knowledge().mask(g.symbol());
    const unsigned confirmed=g.knowledge().confirmed(g.symbol());
    const char* phase=!g.decided()?(g.finished()?"scout_ended":g.ready()?"at_decision":"scouting"):
                       g.choice()==0?"abstained":g.finished()?"finished":"acting";
    const char* reason=!g.decided()?(g.finished()?"scouting_ended":g.ready()?"awaiting_actor_decision":"missing_observations"):
        !d.live?"scouting_ended_without_live_decision":g.choice()>0?"surviving_candidates_agreed":
        !confirmed?"no_confirmed_record":!gnle8::complete(s)?"incomplete_observations":gnle8::distance_tie(s)?"observed_distance_tie":
        !mask?"no_surviving_candidate":"candidate_undefined_or_disagreement";
    Out v;v<<",\"why\":{\"phase\":"<<q(phase)<<",\"basis\":"<<q(d.present?"decision_observation":"current_observation")
       <<",\"scene\":"<<scene_json(s)<<",\"mask\":"<<int(mask)<<",\"confirmed\":"<<confirmed
       <<",\"choice\":"<<g.choice()<<",\"reason\":"<<q(reason)<<",\"candidates\":[";
    bool sep=false;for(unsigned h=0;h<names.size();++h)if(mask&(1u<<h)){
        if(sep)v<<',';
        sep=true;const int id=gnle8::referent(s,h);
        v<<"{\"name\":"<<q(names[h])<<",\"local_id\":"<<(id?std::to_string(id):"null")<<'}';
    }v<<"]}";return v.str();
}
using Rows=std::vector<S>;
S rows_json(const Rows& rows){
    S s="[";for(std::size_t i=0;i<rows.size();++i){if(i)s+=',';s+=q(rows[i]);}return s+"]";
}
char glyph(int wall,int st,int obj){
    return wall<0?'?':wall?'#':obj?char('0'+obj):st?char('a'+st-1):'.';
}
S observe(const G& g,bool human){
    const auto ob=g.observe();const auto body=g.sight().body;
    // Eighty-two bytes of existing Explorer header, then Navigator's canonical
    // 25x25 actor-relative retained cells. Do not read the authoritative map.
    const auto trace=g.trace_body();gnle7::Reader r(trace);
    ck(trace.size()==2585&&r.u8()==8&&r.u8()==1,"unsupported own navigator snapshot");
    (void)r.blob(76);ck(r.u32()==2503&&r.u8()==1,"unsupported retained grid");
    const int x=r.u8(),y=r.u8();ck(x==12+body.x&&y==12+body.y,"retained body mismatch");
    Rows map(25,S(25,'?')),cover(25,S(25,'?')),local(5,S(5,'?'));
    for(int j=0;j<25;++j)for(int i=0;i<25;++i){
        int wall=int(r.u8())-1,sta=r.u8(),obj=r.u8();(void)r.u8(); // encoded surface, not needed for this glyph
        map[j][i]=glyph(wall,sta,obj);if(wall>=0)cover[j][i]='M';
    }r.end();
    // Current sensor frame is newer than retained terrain (e.g. after Pick).
    // Overlay only actual, non-occluded cells; never infer unseen continuations.
    constexpr int dx[]={0,1,0,-1},dy[]={-1,0,1,0};int d=ob.dir,right=(d+1)%4;
    for(int f=-2;f<=2;++f)for(int side=-2;side<=2;++side){
        const auto& c=ob.cells[(2+f)*5+side+2];const char ch=glyph(c.wall,c.station,c.object);
        local[2-f][side+2]=ch;if(c.wall<0)continue;
        const int col=x+f*dx[d]+side*dx[right],row=y+f*dy[d]+side*dy[right];
        if(col>=0&&row>=0&&col<25&&row<25){map[row][col]=ch;cover[row][col]='V';}
    }
    cover[y][x]='@';local[2][2]='@';
    if(human){
        std::cerr<<"眼前（朝前為上）\n";for(const auto& s:local)std::cerr<<"  "<<s<<'\n';
        std::cerr<<"以出生點為原點，北上／東右。地面與地標    │ 看見的範圍\n";
        for(int k=0;k<25;++k)std::cerr<<map[k]<<" │ "<<cover[k]<<'\n';
        std::cerr<<"@ 自己　V 現在可見　M 先前觀察　? 未知　# 牆　. 地面　1/2 物件　a/b 站點\n";
    }
    Out v;v<<",\"cells\":[";for(std::size_t i=0;i<25;++i){
        if(i)v<<',';
        const auto c=ob.cells[i];
        v<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<ob.surface[i]<<']';
    }v<<"],\"local\":"<<rows_json(local)<<",\"map\":"<<rows_json(map)<<",\"coverage\":"<<rows_json(cover);return v.str();
}
gnle10::Lineage profile(const S& dir,U owner){
    int fd=::open(dir.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    ck(fd>=0,"profiles directory not found or symlink");
    Bytes wire;try{wire=gnle10::read_grounded("/proc/self/fd/"+std::to_string(fd)+"/owner"+std::to_string(owner)+".lin");}
    catch(...){::close(fd);throw;}::close(fd);
    ck(wire.size()==854,"unexpected research capsule size");return gnle10::decode_lineage(wire,owner);
}
// Evaluator only. Reconstruct the archived curriculum's convention from actual
// confirmed non-tied historic pointing + first-hand transfers; never ship a
// predecoded owner-answer table. No old trial geometry/score nor the true new
// target enters the actor or display. The learner still keeps ALL surviving
// competing hypotheses, and it may genuinely abstain in this new world.
G::Ptr birth(const gnle10::Lineage& l,int word,U seed,int reference,int permutation,U world){
    int near=-1;
    for(const auto& e:l.records)if(e.word==word&&e.confirmed){
        ck(e.point==e.actual&&e.matched&&gnle8::complete(e.scene)&&!gnle8::distance_tie(e.scene),
           "unqualified historic convention evidence");
        const int candidate=(gnle8::referent(e.scene,0)==e.actual);
        ck(near<0||near==candidate,"conflicting historic world convention");near=candidate;
    }
    ck(near>=0,"unqualified world convention; no redraw");
    const auto map=gnle8::prepare_map(seed,reference,permutation,false); // one and only one geometry draw
    ck(map.valid,"unqualified new map; no replacement drawn");
    const int goal=map.tie?0:(near?map.near_id:map.far_id);
    auto g=G::birth(map,goal,gnle3::law(int(l.owner)-1),l,world);
    g->request(l.words[word]);return g;
}
const char* action(gnle::Action a){
    switch(a){case gnle::Action::Forward:return "forward";case gnle::Action::Left:return "left";
        case gnle::Action::Right:return "right";case gnle::Action::Pick:return "pick";
        case gnle::Action::Stop:return "stop";default:throw std::logic_error("unexpected public action");}
}
struct Session {
    StateDir& dir;const S& profiles;bool human;G::Ptr g;DecisionView d{};bool quit=false,in_action=false;
    void size(const Args& a,std::size_t n)const{ck(a.size()==n,"wrong number of arguments");}
    S advance(int cap){
        ck(!g->paused(),"paused; resume first");ck(!g->finished(),"terminal; no further action");
        Out v;v<<",\"actions\":[";bool sep=false;in_action=true;
        for(int n=0;n<cap&&!g->finished();++n){
            // Single explicit decision on the actual, settled public cue; never
            // before birth/open/save/readonly. A refusal incurs zero paid acts.
            if(!g->decided()&&g->ready()){
                const auto real_cue=g->scene();(void)g->decide();d={true,true,real_cue};
                if(g->finished())break;
            }
            const auto intent=g->begin();const auto receipt=g->finish().pub;
            if(sep)v<<',';
            sep=true;
            v<<"{\"step\":"<<receipt.commit.step<<",\"action\":"<<q(action(receipt.commit.action))
             <<",\"cost\":"<<receipt.cost<<",\"total\":"<<receipt.total<<",\"moved\":"<<b(receipt.moved)
             <<",\"picked\":"<<b(receipt.picked)<<",\"picked_id\":"<<receipt.picked_id
             <<",\"front_before\":"<<intent.before.cells[17].object<<",\"hand_before\":"<<intent.before.holding
             <<",\"front_after\":"<<receipt.next.cells[17].object<<",\"hand_after\":"<<receipt.next.holding<<'}';
            if(human)std::cerr<<"步 "<<receipt.commit.step+1<<"　"<<action(receipt.commit.action)
                              <<"　耗費 "<<receipt.cost<<(receipt.picked?"　物件已轉到手中":"")<<"\n";
        }v<<']';in_action=false;return v.str();
    }
    void explain_for_human(const S& cmd)const{
        if(!human||!g)return;
        const auto& l=g->lineage();const auto& m=g->knowledge();const auto o=g->observe();
        const std::array<const char*,6> zh={"離指定站較近","離指定站較遠","固定物件1","固定物件2","身體左側","身體右側"};
        if(cmd=="memory"){
            int i=0;for(const auto& e:l.records){
                std::cerr<<++i<<". "<<letter(*g,e.symbol)<<"　";
                if(!e.confirmed)std::cerr<<"未確認，沒有指認及拿取收據";
                else std::cerr<<"歷史指認 "<<int(e.point)<<"；實際從前方拿起 "<<int(e.actual)<<"；手中 "
                              <<int(e.hand_before)<<"→"<<int(e.hand_after)<<"，花費 "<<int(e.charge);
                std::cerr<<'\n';
            }
        }
        if(cmd=="knowledge")for(auto w:l.words){
            std::cerr<<letter(*g,w)<<"　已確認紀錄 "<<m.confirmed(w)<<"，尚可能：";
            for(unsigned h=0;h<6;++h)if(m.mask(w)&(1u<<h))std::cerr<<zh[h]<<" ";
            std::cerr<<'\n';
        }
        if(cmd=="why"){
            auto s=d.present?d.scene:g->scene();
            auto pt=[](bool seen,gnle8::Point p){return seen?xy(p):S("未知");};
            std::cerr<<(d.present?"實際決定時的觀察":"目前實際觀察，尚未做選擇")<<"：物件1 "<<pt(s.object_seen[0],s.object[0])
                     <<"，物件2 "<<pt(s.object_seen[1],s.object[1])<<"，指定站 "<<pt(s.station_seen,s.station)<<"。\n";
            for(unsigned h=0;h<6;++h)if(m.mask(g->symbol())&(1u<<h)){
                const int i=gnle8::referent(s,h);std::cerr<<zh[h]<<" → "<<(i?std::to_string(i):"無法判定")<<"　";
            }std::cerr<<'\n';
            if(g->decided())std::cerr<<(g->choice()?"已選擇物件 "+std::to_string(g->choice()):"依現有證據棄權，未為此操作")<<"。\n";
        }
        std::cerr<<"來源個體 "<<g->owner()<<"　世界 "<<g->world_id()<<"　符號 "<<letter(*g,g->symbol())
                 <<"　步數 "<<g->steps()<<"/128　總耗費 "<<g->expense()<<"　位置 "<<xy(g->sight().body)
                 <<"　朝向 "<<std::array<const char*,4>{"北","東","南","西"}.at(o.dir)
                 <<"　手中 "<<o.holding<<(g->finished()?"　已結束":g->paused()?"　暫停":"　可前進")<<"\n";
    }
    S command(const Args& a){
        ck(!a.empty(),"empty command");const S& c=a[0];
        if(c=="quit"){size(a,1);quit=true;return "";}
        if(c=="new"){
            ck(!g,"one life per session");ck(a.size()==3||a.size()==6,"new OWNER A|B [SEED REF PERM]");
            U owner=number(a[1]);ck(owner>=1&&owner<=4,"research owner must be 1..4");
            ck(a[2]=="A"||a[2]=="B","only original A or B at birth");
            ck(dir.empty(),"new needs a new empty state directory; use open or choose another directory");
            U seed=0,reference=0,permutation=0;
            if(a.size()==6){seed=number(a[3]);reference=number(a[4]);permutation=number(a[5]);
                ck(reference>=1&&reference<=2&&permutation<=1,"invalid world factors");}
            else{seed=entropy();const auto factors=entropy();reference=1+(factors&1);permutation=(factors>>1)&1;}
            const auto lineage=profile(profiles,owner);
            const auto wid=entropy()|(U{1}<<63); // distinct namespace from past low research IDs; not the seed.
            auto fresh=birth(lineage,a[2]=="B",seed,int(reference),int(permutation),wid);
            dir.bind(owner,wid);g=std::move(fresh);return "";
        }
        if(c=="open"){
            size(a,2);ck(!g,"open only in a fresh process without an active life");
            const auto file=dir.slot(a[1]);const auto identity=dir.identity();
            const auto bytes=gnle10::read_grounded(file);
            auto fresh=G::open(bytes,identity.first,identity.second);
            ck(fresh->paused()&&fresh->pack()==bytes,"noncanonical saved state");
            auto dv=saved_decision(bytes,*fresh);d=dv;g=std::move(fresh);return "";
        }
        ck(bool(g),"no active individual");
        if(c=="save"){
            size(a,2);const auto file=dir.slot(a[1]);ck(g->paused()&&!g->has_pending(),"pause before saving");
            const auto id=dir.identity();ck(id.first==g->owner()&&id.second==g->world_id(),"different instance binding");
            const auto bytes=g->pack();struct stat st{};
            if(::lstat(file.c_str(),&st)==0){
                ck(S_ISREG(st.st_mode)&&gnle10::read_grounded(file)==bytes,
                   "label occupied by different data; use another label");
            }else{
                ck(errno==ENOENT,"cannot validate destination");gnle10::atomic_grounded(file,bytes);
                ck(::fsync(dir.fd)==0,"could not sync checkpoint directory");
            }return ",\"label\":"+q(a[1])+",\"bytes\":"+std::to_string(bytes.size());
        }
        if(c=="run"){size(a,2);const auto n=number(a[1]);ck(n>=1&&n<=256,"run accepts 1..256");return advance(int(n));}
        size(a,1);
        if(c=="step")return advance(1);
        if(c=="pause"){g->pause();return "";}
        if(c=="resume"){ck(!g->finished(),"terminal; no further action");g->resume();return "";}
        if(c=="inspect")return "";
        if(c=="observe")return observe(*g,human);
        if(c=="memory")return memory(*g);
        if(c=="knowledge")return knowledge(*g);
        if(c=="why")return why(*g,d);
        throw std::invalid_argument("unknown command; no new goals or motor commands are accepted");
    }
};
} // namespace
int main(int argc,char** argv){
    try{
        ck(argc==5&&S(argv[1])=="--profiles"&&S(argv[3])=="--state",
           "usage: genesis_embodied --profiles DIR --state DIR");
        StateDir dir(argv[4]);const S profiles=argv[2];
        const bool human=::isatty(STDIN_FILENO)&&::isatty(STDOUT_FILENO);
        Session app{dir,profiles,human,{}, {},false,false};
        if(human)std::cerr<<"GENESIS 個體預覽 v0.2。新生：new 1 A　讀取：open 標籤\n"
            <<"inspect（狀態）observe（視野）memory（記憶）knowledge（候選詞義）why（理由）\n"
            <<"resume（解除暫停）step（一步）run N（至多 N 步）pause（暫停）save 標籤（存檔）quit（不自動存檔）\n> ";
        for(;;){
            S line;bool longline=false;int ch=0;
            while((ch=std::cin.get())!=EOF&&ch!='\n'){
                if(line.size()<512)line+=char(ch);else longline=true;
            }
            if(ch==EOF&&line.empty()&&!longline)break;
            S cmd="invalid",extra;bool ok=true;
            try{
                ck(!longline,"command too long");std::istringstream in(line);Args a;S t;
                while(in>>t){ck(a.size()<8,"too many arguments");a.push_back(t);}
                if(!a.empty()&&a[0].size()<=16&&a[0].find_first_not_of("abcdefghijklmnopqrstuvwxyz")==S::npos)cmd=a[0];
                extra=app.command(a);
                if(cmd!="quit")app.explain_for_human(cmd);
                if(human&&cmd=="save")std::cerr<<"已保存。下次用同一個狀態目錄執行 open "<<a[1]<<"。\n";
            }catch(const std::exception& e){ok=false;extra=",\"error\":"+q(e.what());if(human)std::cerr<<"未完成："<<e.what()<<'\n';}
            if(!human)std::cout<<"{\"cmd\":"<<q(cmd)<<",\"ok\":"<<b(ok)<<",\"state\":"<<state(app.g.get())<<extra<<"}\n"<<std::flush;
            if(app.in_action)return 2; // unexpected native failure: no retry/fabricated safe result
            if(app.quit||ch==EOF)break;
            if(human)std::cerr<<"> ";
        }return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
