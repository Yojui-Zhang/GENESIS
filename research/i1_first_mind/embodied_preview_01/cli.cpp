// Genesis Embodied Individual Preview v0.1: a single synchronous local session.
// The controller owns the world; the individual receives only its local observation.
// No teacher, direct action command, background loop, or seed search.
#include "render.hpp"
#include "../growth_09/joint.hpp"

#include <cerrno>
#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <fcntl.h>
#include <iostream>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <system_error>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>

namespace {
using U = std::uint64_t;
using Text = std::string;
using Words = std::vector<Text>;
using gnle7::Bytes;
using gnle7::Individual;
using gnle7::Restored;
constexpr int MaxSteps=128;
constexpr std::size_t MaxLine=512;

void require(bool ok,const char* why) { if (!ok) throw std::runtime_error(why); }
[[noreturn]] void sys_error(const char* where) {
    throw std::system_error(errno,std::generic_category(),where);
}
struct Fatal : std::runtime_error { using std::runtime_error::runtime_error; };
void line(const Text& s) {
    std::cout<<s<<'\n'<<std::flush;
    if (!std::cout) throw Fatal("output failure; no further actions");
}
template<class F> void record(F fill) { std::ostringstream out; fill(out); line(out.str()); }

U decimal(const Text& s) {
    U v=0;
    auto p=std::from_chars(s.data(),s.data()+s.size(),v,10);
    require(!s.empty()&&p.ec==std::errc{}&&p.ptr==s.data()+s.size(),
            "expected unsigned decimal integer");
    return v;
}
int bound(const Text& s) {
    const auto n=decimal(s);
    require(n>=1&&n<=MaxSteps,"step count must be 1..128"); return static_cast<int>(n);
}
const char* action_name(gnle::Action a) {
    switch (a) {
        case gnle::Action::Forward:return "Forward"; case gnle::Action::Left:return "Left";
        case gnle::Action::Right:return "Right"; case gnle::Action::Pick:return "Pick";
        case gnle::Action::Drop:return "Drop"; case gnle::Action::Stop:return "Stop";
    }
    throw Fatal("invalid native action");
}
const char* const help_text=
    "Commands: new [unsigned-decimal-seed] | status | look | map | memory | "
    "resume | step | run N | until pickup [N] | pause | save NAME.gnle | "
    "open NAME.gnle | exit. N is 1..128. New/open start paused; resume does not advance time.";

// Resolve a user-selected directory componentwise without traversing symlinks,
// reject parent components, then pin cwd so the core may use simple basenames.
// The preview is a single writer in an owner-controlled directory, not a server.
void enter_workdir(const Text& path,bool make_default) {
    require(!path.empty()&&path.size()<=4096,"invalid work directory");
    constexpr int flags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
    int fd=::open(path.front()=='/'?"/":".",flags);
    if (fd<0) sys_error("open directory root");
    try {
        bool component=false;
        std::istringstream parts(path);
        for (Text part;std::getline(parts,part,'/');) {
            if (part.empty()||part==".") continue;
            require(part!="..","parent directory not allowed");
            component=true;
            if (make_default) {
                require(part=="genesis_state","bad default directory");
                if (::mkdirat(fd,part.c_str(),0700)<0&&errno!=EEXIST)
                    sys_error("create default work directory");
            }
            const int next=::openat(fd,part.c_str(),flags);
            if (next<0) sys_error("open work-directory component");
            ::close(fd); fd=next;
        }
        require(component||path=="."||path=="./","supply a specific work directory");
        struct stat s{};
        if (::fstat(fd,&s)<0) sys_error("inspect work directory");
        require(S_ISDIR(s.st_mode)&&s.st_uid==::geteuid()&&!(s.st_mode&(S_IWGRP|S_IWOTH)),
                "work directory must be owned by this user and not writable by group/other");
        if (::fchdir(fd)<0) sys_error("select work directory");
    } catch (...) { ::close(fd); throw; }
    ::close(fd);
}
bool alnum_ascii(char c) {
    return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9');
}
void filename(const Text& p) {
    require(p.size()>5&&p.size()<=96&&p.compare(p.size()-5,5,".gnle")==0,
            "expected a basename ending in .gnle");
    require(alnum_ascii(p.front()),"basename must start with ASCII letter or digit");
    for (std::size_t i=0;i<p.size()-5;++i)
        require(alnum_ascii(p[i])||p[i]=='_'||p[i]=='-',"unsafe basename");
}
bool regular_here(const Text& p,bool may_be_absent) {
    filename(p); struct stat s{};
    if (::lstat(p.c_str(),&s)<0) {
        if (may_be_absent&&errno==ENOENT) return false;
        sys_error("inspect checkpoint");
    }
    require(S_ISREG(s.st_mode)&&s.st_uid==::geteuid()&&s.st_nlink==1,
            "checkpoint must be a regular, owned, unlinked-to-elsewhere file");
    require(s.st_size>=0&&std::uint64_t(s.st_size)<=gnle7::FileLimit,"checkpoint size cap");
    return true;
}
struct Header { U owner,world,age; int step; };
// Auto-discovery is restricted to a canonical, checked whole-session file.
// These bindings are for consistency, not proof of authorship/authentication.
Header envelope(const Bytes& b) {
    require(b.size()>=gnle7::JointHeader+8&&b.size()<=gnle7::FileLimit,"joint length");
    gnle7::Reader file(b);
    const auto body=file.blob(b.size()-8); const auto footer=file.u64(); file.end();
    require(gnle7::checksum(body)==footer,"joint checksum mismatch");
    gnle7::Reader r(body);
    static const Bytes magic{'G','M','G','N','L','E','1','\n'};
    require(r.blob(8)==magic&&r.u32()==1,"joint magic/version");
    const U owner=r.u64(), world=r.u64(), age=r.u64(); const int step=r.i32();
    const auto nw=r.u32(), na=r.u32();
    require(owner!=0&&world!=0&&owner!=world&&step>=1&&step<=MaxSteps&&age>=U(step)&&
            nw>0&&na>0&&U(nw)+U(na)==body.size()-gnle7::JointHeader,
            "joint header identity/step/length invalid");
    return {owner,world,age,step};
}
Restored load_checked(const Text& name) {
    regular_here(name,false);
    const auto bytes=gnle7::read_joint_file(name);
    const auto h=envelope(bytes);
    // Existing code restores both independently, checks same observation, private age,
    // inventory, receipt, map, cost, terminal flags, and round-trips the exact bytes.
    return gnle7::unpack_joint(bytes,h.owner,h.world);
}
U mix(U x) {
    x+=0x9e3779b97f4a7c15ULL; x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL; return x^(x>>31);
}
U fresh_seed() {
    std::random_device rd;
    return std::uniform_int_distribution<U>{}(rd);
}
Restored birth(U seed) {
    // Distinct nonzero namespaces, reproducible for an explicitly replayed seed.
    // Seeds/IDs are not credentials. No reshuffle, search or regeneration on open.
    constexpr U low=(U(1)<<62)-1;
    const U owner=(U(1)<<62)|(mix(seed^0x6f776e6572ULL)&low);
    const U world=(U(2)<<62)|(mix(seed^0x776f726c64ULL)&low);
    auto layout=gnle3::generate(gnle::Task::Carry,seed);
    require(gnle3::legal(layout),"invalid generated layout; no redraw");
    gnle3::TerrainWorld w(std::move(layout),gnle3::law(static_cast<int>(seed%4)),owner);
    w.bind_world_id(world);
    Individual a(owner); a.begin_world(world,w.observe()); gnle7::validate_pair(w,a);
    for (int h=0;h<2;++h) for (int s=0;s<3;++s)
        require(!a.known(s,h)&&a.samples(s,h)==0,"new owner has a nonblank cost model");
    require(!a.pending()&&a.lifetime_steps()==0&&a.lifetime_entries()==0&&a.known_cells()==0,
            "new owner has prior experience");
    return {std::move(w),std::move(a)};
}

class Session {
    std::unique_ptr<Restored> current;
    bool paused=true, dirty=false;
    void available() const { require(bool(current),"no current individual; use new or open"); }
    void replaceable() const { require(!current||!dirty,"unsaved state; pause and save first, or exit explicitly"); }
    static void argc_is(const Words& v,std::size_t n) { require(v.size()==n,"wrong argument count"); }

    // Exactly one normal (non-training) actor decision -> real world receipt -> private update.
    // No prompt, timeout or save is serviced between decision and confirmation. An unexpected
    // core/evidence failure in this window terminates the process rather than exposing pending state.
    bool tick() {
        auto& w=current->world; auto& a=current->individual;
        try {
            require(!paused&&!a.pending()&&!a.terminal()&&a.step()<MaxSteps,"not a live action boundary");
            const auto before=w.observe();
            auto c=a.decide(before,false);
            require(a.pending()&&c.base.owner==a.owner()&&c.base.step==a.step()&&
                    c.base.observation==gnle::obs_hash(before.base)&&c.observation==gnle3::obs_hash(before),
                    "native precommit mismatch");
            record([&](auto& o){o<<"COMMIT owner="<<a.owner()<<" world="<<a.world_id()
                <<" step="<<c.base.step<<" action="<<action_name(c.base.action)
                <<" base_obs="<<c.base.observation<<" obs="<<c.observation
                <<" pre_hand="<<before.base.holding;});
            const auto r=w.apply(c); // COMMIT has already been flushed.
            require(r.base.accepted,"native world refused its own committed action");
            a.confirm(r); gnle7::validate_pair(w,a);
            require(!a.pending()&&a.step()==c.base.step+1,"unsettled completed action");
            dirty=true;
            record([&](auto& o){o<<"RECEIPT owner="<<r.commit.base.owner<<" world="<<a.world_id()
                <<" step="<<a.step()<<" action="<<action_name(r.commit.base.action)
                <<" accepted="<<int(r.base.accepted)<<" moved="<<int(r.base.moved)
                <<" cost="<<r.cost<<" total="<<r.total<<" pre_hand="<<before.base.holding
                <<" hand="<<r.next.base.holding<<" obs="<<gnle3::obs_hash(r.next)
                <<" terminal="<<int(r.base.terminal)<<" success="<<int(r.base.success);});
            return c.base.action==gnle::Action::Pick&&before.base.holding==0&&
                   r.next.base.holding==before.base.target_object&&!r.base.terminal;
        } catch (const std::exception& e) { throw Fatal(Text("native action stopped: ")+e.what()); }
    }

public:
    void state() const {
        if (!current) { record([](auto& o){o<<"STATE present=0 pid="<<::getpid();}); return; }
        const auto& a=current->individual; const auto& w=current->world;
        const auto& ob=a.observation(); const auto p=a.relative_pos();
        // Read only. Opaque fingerprints for comparing reinstated canonical states.
        // The world fingerprint is printed to the human; no evaluator data flows to decide().
        const U actor_fp=gnle7::checksum(a.export_state()), world_fp=gnle7::checksum(w.export_state(a.world_id()));
        record([&](auto& o){o<<"STATE present=1 pid="<<::getpid()<<" owner="<<a.owner()
            <<" world="<<a.world_id()<<" step="<<a.step()<<" age="<<a.lifetime_steps()
            <<" entries="<<a.lifetime_entries()<<" cost="<<a.world_cost()<<" hand="<<ob.base.holding
            <<" x="<<p.x<<" y="<<p.y<<" dir="<<ob.base.dir<<" target_object="<<ob.base.target_object
            <<" target_station="<<ob.base.target_station<<" remaining="<<ob.base.remaining
            <<" pending="<<int(a.pending())<<" terminal="<<int(a.terminal())<<" success="<<int(a.success())
            <<" paused="<<int(paused)<<" dirty="<<int(dirty)<<" obs="<<gnle3::obs_hash(ob)
            <<" nav="<<a.nav_fingerprint()<<" model="<<a.cost_fingerprint()
            <<" actor_fp="<<actor_fp<<" world_fp="<<world_fp<<" bins=";
            for(int h=0;h<2;++h)for(int s=0;s<3;++s){if(h||s)o<<',';o<<a.samples(s,h);}
        });
    }
    bool command(const Words& v,int& paid) {
        const Text& cmd=v.at(0);
        if (cmd=="exit") { argc_is(v,1); if(dirty) line("NOTICE unsaved state discarded by explicit exit"); return false; }
        if (cmd=="help") { argc_is(v,1); line(help_text); return true; }
        if (cmd=="new") {
            require(v.size()==1||v.size()==2,"usage: new [unsigned-decimal-seed]");
            replaceable();
            const U seed=v.size()==2?decimal(v[1]):fresh_seed();
            auto next=std::make_unique<Restored>(birth(seed));
            current=std::move(next); paused=true; dirty=true;
            record([&](auto& o){o<<"NEW seed="<<seed<<" source="<<(v.size()==2?"explicit":"random_device")
                <<" paused=1";});
            return true;
        }
        if (cmd=="open") {
            argc_is(v,2);
            // Restore into a detached candidate. A bad name/data/identity/receipt cannot
            // replace the current session, even if the current state has unsaved actions.
            auto next=std::make_unique<Restored>(load_checked(v[1]));
            replaceable(); current=std::move(next); paused=true; dirty=false;
            line("OPEN file="+v[1]+" paused=1"); return true;
        }
        available();
        const auto& a=current->individual;
        if (cmd=="status"||cmd=="look"||cmd=="map"||cmd=="memory") {
            argc_is(v,1);
            if(cmd=="status") line(epv::status(a,paused));
            else if(cmd=="look") line(epv::look(a));
            else if(cmd=="map") line(epv::map(a));
            else line(epv::memory(a));
            return true;
        }
        if (cmd=="pause"||cmd=="resume") {
            argc_is(v,1); require(!a.pending(),"not a settled boundary");
            paused=(cmd=="pause"); return true;
        }
        if (cmd=="save") {
            argc_is(v,2); filename(v[1]);
            require(paused&&!a.pending(),"pause before saving");
            require(a.step()>0,"zero-step checkpoint unsupported; no file written");
            if (regular_here(v[1],true)) {
                const auto prior=load_checked(v[1]); const auto& old=prior.individual;
                require(old.owner()==a.owner()&&old.world_id()==a.world_id(),"refused unrelated checkpoint overwrite");
                require(old.lifetime_steps()<=a.lifetime_steps(),"refused to overwrite a newer checkpoint");
                if (old.lifetime_steps()==a.lifetime_steps())
                    require(gnle7::pack_joint(prior.world,old)==gnle7::pack_joint(current->world,a),
                            "conflicting checkpoints at same age; choose another basename");
            }
            gnle7::save_joint(v[1],current->world,a);
            dirty=false; line("SAVE file="+v[1]+" atomic=1"); return true;
        }
        require(cmd=="step"||cmd=="run"||cmd=="until","unknown command; type help");
        int limit=1; const bool until=(cmd=="until");
        if (cmd=="step") argc_is(v,1);
        else if (cmd=="run") { argc_is(v,2); limit=bound(v[1]); }
        else {
            require((v.size()==2||v.size()==3)&&v[1]=="pickup","usage: until pickup [1..128]");
            limit=v.size()==3?bound(v[2]):MaxSteps;
        }
        if (a.terminal()) { line("ADVANCE stop=terminal"); return true; }
        require(!paused,"paused; use resume first");
        if (until&&a.observation().base.holding==a.observation().base.target_object) {
            line("ADVANCE stop=already_holding"); return true;
        }
        const char* stop="bound";
        while (paid<limit&&!a.terminal()&&a.observation().base.remaining>0) {
            const bool picked=tick(); ++paid;
            if (until&&picked) { stop="pickup"; break; }
        }
        if (a.terminal()) stop="terminal";
        line(Text("ADVANCE stop=")+stop); return true;
    }
};
bool read_line(Text& s,bool& invalid) {
    s.clear();invalid=false; bool any=false;
    for (int c;(c=std::cin.get())!=std::char_traits<char>::eof();) {
        any=true; if(c=='\n')return true;
        if(c=='\t'||c=='\r'||(c>=32&&c<=126)) {
            if(s.size()<MaxLine)s.push_back(static_cast<char>(c)); else invalid=true;
        } else invalid=true;
    }
    if (std::cin.bad()) throw Fatal("stdin read error");
    return any;
}
Text tag(const Text& s) {
    for (const char* t:{"new","open","save","pause","resume","status","look","map","memory","step","run","until","exit","help"})
        if (s==t) return s;
    return "unknown";
}
int run(int argc,char** argv) {
    const bool def=argc==1;
    if (argc==2&&Text(argv[1])=="--help") {
        line("Genesis Embodied Individual Preview v0.1 [--workdir EXISTING_DIR]");
        line(help_text); return 0;
    }
    require(def||(argc==3&&Text(argv[1])=="--workdir"),"usage: genesis-preview [--workdir EXISTING_DIR]");
    enter_workdir(def?"./genesis_state":argv[2],def);
    Session session; U n=0; bool cont=true;
    record([](auto& o){o<<"START pid="<<::getpid()<<" version=0.1";});
    line(help_text);
    for(Text input;cont;) {
        bool invalid=false;
        if(!read_line(input,invalid))break;
        Words v;std::istringstream in(input);for(Text t;in>>t;)v.push_back(t);
        if(v.empty()&&!invalid)continue;
        const Text t=invalid||v.empty()?"invalid":tag(v[0]);
        ++n; record([&](auto& o){o<<"BEGIN seq="<<n<<" cmd="<<t;});
        int paid=0; bool ok=false;
        try {
            require(!invalid,"command must be printable ASCII and <=512 bytes");
            cont=session.command(v,paid); ok=true;
        } catch (const Fatal&) { throw; }
        catch (const std::exception& e) { line(Text("ERROR reason=")+e.what()); }
        session.state();
        record([&](auto& o){o<<"END seq="<<n<<" cmd="<<t<<" ok="<<int(ok)<<" steps="<<paid;});
    }
    line(cont?"EXIT reason=eof code=0":"EXIT reason=command code=0"); return 0;
}
} // namespace
int main(int argc,char** argv) {
    try { return run(argc,argv); }
    catch(const std::exception& e) { std::cerr<<"FATAL reason="<<e.what()<<'\n'; return 1; }
}
