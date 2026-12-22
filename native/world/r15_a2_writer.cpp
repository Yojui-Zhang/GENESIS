// Acquisition and terminal phases are separate OS invocations of ONE journal implementation.
#include "r15_a2_authority.hpp"
using namespace a2;
static void late(World& w,Channel& ch,int& handle,const J& other){
 std::map<S,std::vector<J>> groups;std::vector<S> order;for(const auto& b:w.p["branches"]){auto name=safe(b["pair_id"]);if(!groups.count(name))order.push_back(name);groups[name].push_back(b);}
 for(auto name:order){auto& grp=groups.at(name);ck(grp.size()==2||(grp.size()==1&&grp.front()["mode"]=="FORCE"),"unpaired intent");
    std::vector<J> ready;for(auto& b:grp){int a=num(b["actor"]);S bid=safe(b["id"]),mode=safe(b["mode"]),task=safe(b["task"]);ck(a==0||a==1,"actor");
        J orig=w.byowner_mem(a);ck(orig["kind"]=="SEAL"&&num(orig["generation"])==0&&num(orig["source_revision"])==9,"late seal missing");S readback=load(w.out/"seals"/w.id/(mut(a)+".bin"));ck(readback.size()==2&&hex(readback)==str(orig["after_hex"]),"durable source mismatch");
        J m=orig;S actual=readback;if(mode=="FORGET_ALL"||mode=="FORGET_UP"||mode=="FORGET_DOWN"){if(mode!="FORGET_DOWN")actual[0]=0;if(mode!="FORGET_UP")actual[1]=0;
            m=w.memory(a,mode,bid,orig,actual,9,1,J(),J(),J(),J());}else ck(mode=="FORCE"||mode=="KEEP"||mode=="RESTART"||mode=="DISPLAY","mode");
        auto expected=bankTicket(w,m,bid),presented=bankTicket(w,m,m["branch_id"]);ck(admit(presented,expected,8).empty(),"invalid memory grant");J route=expected;route["source_memory_id"]=m["memory_id"];route["origin_seal_id"]=orig["memory_id"];route["origin_seal_sha256"]=hash(readback);route["source_payload_sha256"]=hash(actual);route["ancestor_revision"]=9;route["authorization_actor_id"]=w.p["actors"][a]["id"];route["appearance_before"]=w.p["actors"][a]["appearance"];route["appearance_at_dispatch"]=mode=="DISPLAY"?J("outline"):route["appearance_before"];w.add("routes",bid,route);
        auto cur=w.fetch("currents","owner",a);ck(num(cur["at_revision"])==w.base()&&num(cur["q_uL"])==0&&num(cur["tick"])==8&&cur["port"]==w.p["actors"][a]["port"]&&cur["body"]==w.p["actors"][a]["body"],"current binding");auto in=req(4,3,4);in[7]=4;in[8]=4;for(int k=0;k<3;k++)in[9+k]=num(cur["signal"][k]);int g=task=="UP"?1:task=="DOWN"?2:task=="SPAN"?3:0;ck(g!=0,"task");in[13]=g;in[14]=g==1?4000:g==2?-4000:6000;
        auto rx=ch.ask(++handle,in,tail(actual));int q=rx.words[1],status=rx.words[2];ck(rx.payload==actual&&status>=1&&status<=3&&(status==1||q==0),"invalid policy decision");int action=mode=="FORCE"?num(b["forced_uL"]):q;
        auto datedDose=[&](int x){if(g==3)return x==0||x==3072||x==4096||x==6144;return x==0||std::abs(x)==4096||std::abs(x)==8192;};ck(datedDose(q)&&datedDose(action)&&(mode=="FORCE"||b["forced_uL"].isNull()),"unlicensed actuator command");
        J rec=obj({{"parent_id",w.id},{"branch_id",bid},{"pair_id",name},{"owner",a},{"mode",mode},{"task",task},{"parent_revision",9},{"scope_branch",bid},{"generation",m["generation"]},{"source_memory_id",m["memory_id"]},{"source_payload_sha256",hash(actual)},{"current_read_ref",obj({{"parent_id",w.id},{"owner",a},{"at_revision",9}})},{"decide_frame_ordinal",rx.ord},{"proposal_status",status},{"proposal_uL",q},{"H_mask",rx.words[3]},{"action_mask",rx.words[4]},{"authority",mode=="FORCE"?"external-forced":"policy"},{"authorized_uL",action},{"intent_seq",seq()},{"first_step_seq",J()},{"step_revisions",J(Json::arrayValue)},{"closed",false}});
        // Freeze the real intent BEFORE its twin is allowed to act; immutable snapshot; final record below.
        w.add("intent_proposals",bid,rec);ready.push_back(rec);}
    for(auto& rec:ready){auto before=w.fetch("intent_proposals","branch_id",rec["branch_id"]);ck(before==rec,"intent changed");int q=num(rec["authorized_uL"]),owner=num(rec["owner"]);bool span=str(rec["task"])=="SPAN",forced=rec["mode"]=="FORCE";int from=9;
        for(int l=1;l<=(span?4:1);l++){int dose=span&&(l==2||l==3)?-q:q;S auth=forced?"external-forced":l==1?"policy":"registered-macro";from=w.advance(rec["branch_id"],from,owner,l,dose,0,auth,str(rec["branch_id"])+"-leg-"+mut(l));
            if(l==1)rec["first_step_seq"]=w.at(from)["effect"]["seq"];rec["step_revisions"].append(from);}
        rec["closed"]=true;w.add("intents",rec["branch_id"],rec);row(w.out/"terminals.jsonl",rec);}
 }
 for(auto& a:w.p["admin"])control(w,a,other);views(w);
}
int main(int argc,char** argv){try{std::signal(SIGPIPE,SIG_IGN);ck(argc==4&&(S(argv[1])=="acquire"||S(argv[1])=="decide")&&S(argv[2])=="--out","typed phase expected");bool early=S(argv[1])=="acquire";fs::path out=fs::absolute(argv[3]);ck(fs::is_directory(out)&&!fs::is_symlink(out),"invalid output");auto cdir=out.parent_path()/"custody";
    J actual_argv(Json::arrayValue);for(int a=0;a<argc;++a)actual_argv.append(S(argv[a]));
    J startup=obj({{"pid",int(getpid())},{"proc_start",Json::Int64(birth(getpid()))},{"monotonic_ns",now()},{"fd",fdlist(getpid())},{"argv",actual_argv}});writefile(cdir/(early?"acquire-writer-start.json":"decide-writer-start.json"),js(startup)+"\n");
    // Externally supplied stdin. Acquisition requires the narrowed literal dictionary, never a pathname.
    S data((std::istreambuf_iterator<char>(std::cin)),{});J root=parse(data);if(early)keys(root,{"schema","apparatus","parents"});else keys(root,{"schema","apparatus","parents","initial_seq"});
    ck((early?str(root["schema"])=="R15_A2_ACQUISITION_V1":str(root["schema"])=="R15_A2_LATE_V1")&&root["parents"].isArray()&&root["parents"].size()==20,"wrong phase projection");if(!early){ck(fs::is_regular_file(out/"pregoal-index.json"),"missing external barrier");global_seq=num(root["initial_seq"]);}
    auto &ps=root["parents"];auto &ap=root["apparatus"];std::vector<unsigned> eng;if(!early)for(unsigned n=0;n<ps.size();++n)if(ps[n]["admin"].size())eng.push_back(n);
    Channel pipe(out,early);int handle=40;for(unsigned n=0;n<ps.size();++n){auto& p=ps[n];if(early)ck(!fs::exists(out/"db"/(safe(p["id"])+".sqlite")),"nonfresh db");
        World w(out,p,ap,early);if(early){row(cdir/"early-open-fds.jsonl",obj({{"parent_id",w.id},{"pid",int(getpid())},{"captured_ns",now()},{"fd",fdlist(getpid())}}));pre(w,pipe,int(n));}else{auto it=std::find(eng.begin(),eng.end(),n);J next=it==eng.end()?J():ps[eng[(size_t(it-eng.begin())+1)%eng.size()]];late(w,pipe,handle,next);}}
    pipe.finish(cdir,early?"early":"late");writefile(cdir/(early?"acquire-writer-close.json":"decide-writer-close.json"),js(obj({{"pid",int(getpid())},{"last_seq",global_seq},{"monotonic_ns",now()},{"phase",early?"early":"late"}}))+"\n");return 0;
}catch(const std::exception& e){std::cerr<<"world HOLD "<<e.what()<<"\n";return 2;}}
