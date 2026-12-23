// Trusted, fixed-scope L06 permission ledger; not a world writer or a general access-control interface.
// Only the independently audited experiment driver supplies the catalog. The native actor never sees it.
#include "r15_a0_native_io.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
using namespace a0;
using Handle=std::unique_ptr<sqlite3,decltype(&sqlite3_close)>;
const B purpose="L06-eligibility-v1";
B fld(const J&x,const char*k){return bytes(word(x,k));}
B unhex(const J&x,const char*k){B a=fld(x,k),b=B::fromHex(a);gate(b.toHex()==a,"DENY_FRAME");return b;}
bool digest(const B& s){return s.size()==64&&B::fromHex(s).toHex()==s;}
Handle openDB(const fs::path&p,int flags){sqlite3*d=nullptr;int r=sqlite3_open_v2(p.c_str(),&d,flags,nullptr);Handle x(d,sqlite3_close);require(r==SQLITE_OK,"permission ledger open");sqlite3_busy_timeout(d,2000);return x;}
struct Tx{
    sqlite3*d;bool active=true;
    explicit Tx(sqlite3*q):d(q){sql(d,"BEGIN IMMEDIATE");}
    ~Tx(){if(active)sqlite3_exec(d,"ROLLBACK",nullptr,nullptr,nullptr);}
    void commit(){sql(d,"COMMIT");active=false;}
    void rollback(){sql(d,"ROLLBACK");active=false;}
};
struct Cat{
    J v;B key;std::map<B,J>sources,children;
    explicit Cat(const J&j):v(j),key(sandbox::hash(compact(j))){
        require(j.isObject()&&j["schema"]=="L06.permission.1"&&j["purpose"]==str(purpose)&&j["sources"].isArray()&&j["subjects"].isArray(),"trusted catalog shape");
        for(const auto& z:j["sources"]){B s=fld(z,"source");require(digest(fld(z,"file"))&&digest(fld(z,"receipt"))&&digest(fld(z,"evidence"))&&sources.emplace(s,z).second,"trusted source identity");}
        for(const auto&z:j["subjects"]){B k=fld(z,"subject");require(digest(k)&&digest(fld(z,"parent"))&&digest(fld(z,"source_receipt"))&&digest(fld(z,"private_receipt"))&&digest(fld(z,"old_frame_hash"))&&digest(fld(z,"file"))&&children.emplace(k,z).second&&sources.count(fld(z,"source"))==1,"trusted child identity");
            require(fld(z,"source_receipt")==fld(sources.at(fld(z,"source")),"receipt")&&z["retained"].isBool()&&(!z["retained"].asBool()||digest(fld(z,"renew_frame_hash"))),"source/continuity scope");}
        require(!sources.empty()&&!children.empty()&&children.size()<=31,"catalog bound");
    }
};
struct ProcResult{B out;int pid;};
ProcResult evaluate(const fs::path&exe,const B&frame){
    QProcess p;QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.setWorkingDirectory("/");
    p.setProgram(QString::fromStdString(fs::canonical(exe).string()));p.start();require(p.waitForStarted(3000),"actor startup");int pid=int(p.processId());
    require(pid>0&&pid!=getpid()&&p.write(frame)==frame.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"actor IPC");p.closeWriteChannel();
    require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0&&p.readAllStandardError().isEmpty(),"actor response failure");
    B v=p.readAllStandardOutput();require(v.size()==(frame.size()==39?51:85),"actor output frame");return {v,pid};
}
class Ledger {
    fs::path path;const Cat&cat;Handle w{nullptr,sqlite3_close};
    static int scalar(sqlite3*d,const char*q){Query x(d,q);require(x.row(),"missing ledger scalar");return int(x.number(0));}
    static int epoch(sqlite3*d,const B&s){Query q(d,"SELECT epoch FROM source WHERE name=?");q.bind(1,s);require(q.row(),"missing source");return int(q.number(0));}
    static B head(sqlite3*d){Query q(d,"SELECT digest FROM receipt ORDER BY seq DESC LIMIT 1");return q.row()?q.blob(0):B();}
    J snapshot(sqlite3*d,const B&id){
        J r;r["gen"]=scalar(d,"SELECT gen FROM rights");r["receipts"]=scalar(d,"SELECT count(*) FROM receipt");
        r["head"]=str(head(d));r["source_epochs"]=J(Json::objectValue);int stale=0;
        for(auto&z:cat.sources)r["source_epochs"][str(z.first)]=epoch(d,z.first);
        for(auto&z:cat.children)stale+=epoch(d,fld(z.second,"source"))!=1;
        r["old_cap_stale_children"]=stale;Query q(d,"SELECT seq FROM receipt WHERE id=?");q.bind(1,id);r["request_present"]=q.row();return r;
    }
    void validate(sqlite3*d){
        Query q(d,"SELECT contract FROM meta");require(q.row()&&q.blob(0)==cat.key&&!q.row(),"foreign or empty authority");
        Query c(d,"SELECT id,entry FROM child ORDER BY id");size_t n=0;
        while(c.row()){auto it=cat.children.find(c.blob(0));require(it!=cat.children.end()&&compact(it->second)==c.blob(1),"changed child catalog");++n;}
        require(n==cat.children.size(),"missing registered child");
        std::map<B,int> epochs;Query src(d,"SELECT name,entry,epoch FROM source ORDER BY name");
        while(src.row()){auto it=cat.sources.find(src.blob(0));require(it!=cat.sources.end()&&compact(it->second)==src.blob(1),"changed source binding");epochs.emplace(src.blob(0),1);}
        require(epochs.size()==cat.sources.size(),"missing registered source");
        B previous;int gen=1,seq=0;Query r(d,"SELECT seq,id,owner,subject,source,kind,payload_hash,rights_gen,epoch,verdict,answer,parent,digest FROM receipt ORDER BY seq");
        while(r.row()){
            require(r.number(0)==++seq&&r.blob(11)==previous&&digest(r.blob(6))&&epochs.count(r.blob(4)),"receipt sequence");
            if(r.blob(5)=="withdraw"){require(r.blob(2)=="L06-steward"&&r.blob(3)==fld(cat.sources.at(r.blob(4)),"evidence")&&epochs.at(r.blob(4))==1,"invalid withdrawal chain");++gen;++epochs.at(r.blob(4));require(r.blob(9)=="REVOKED"&&r.blob(10).isEmpty(),"withdraw receipt shape");}
            else {auto it=cat.children.find(r.blob(3));require(it!=cat.children.end()&&fld(it->second,"owner")==r.blob(2)&&fld(it->second,"source")==r.blob(4)&&(r.blob(5)=="evaluate"||r.blob(5)=="renew"),"receipt ACL chain");require(r.blob(10).size()==(r.blob(5)=="evaluate"?51:85)&&((r.blob(5)=="evaluate"&&epochs.at(r.blob(4))==1)||(r.blob(5)=="renew"&&epochs.at(r.blob(4))==2&&it->second["retained"].asBool())),"receipt answer/rights shape");}
            require(r.number(7)==gen&&r.number(8)==epochs.at(r.blob(4)),"receipt epoch chain");
            B digest0=H({"L06.receipt.1",cat.key,previous,u32(seq),r.blob(1),r.blob(2),r.blob(3),r.blob(4),r.blob(5),r.blob(6),u32(gen),u32(r.number(8)),r.blob(9),sandbox::hash(r.blob(10))});
            require(r.blob(12)==digest0,"receipt hash chain");previous=digest0;
        }
        require(gen==scalar(d,"SELECT gen FROM rights"),"rights rollback");for(auto&z:epochs)require(z.second==epoch(d,z.first),"source rollback");
    }
    void init(){
        Tx tx(w.get());sql(w.get(),"CREATE TABLE meta(contract BLOB NOT NULL);CREATE TABLE rights(gen INTEGER NOT NULL);CREATE TABLE source(name BLOB PRIMARY KEY,entry BLOB NOT NULL,epoch INTEGER NOT NULL);CREATE TABLE child(id BLOB PRIMARY KEY,entry BLOB NOT NULL);CREATE TABLE receipt(seq INTEGER PRIMARY KEY,id BLOB UNIQUE NOT NULL,owner BLOB NOT NULL,subject BLOB NOT NULL,source BLOB NOT NULL,kind BLOB NOT NULL,payload_hash BLOB NOT NULL,rights_gen INTEGER NOT NULL,epoch INTEGER NOT NULL,verdict BLOB NOT NULL,answer BLOB NOT NULL,parent BLOB NOT NULL,digest BLOB NOT NULL);INSERT INTO rights VALUES(1)");
        {Query z(w.get(),"INSERT INTO meta VALUES(?)");z.bind(1,cat.key);z.row();}
        for(auto&x:cat.sources){Query z(w.get(),"INSERT INTO source VALUES(?,?,1)");z.bind(1,x.first);z.bind(2,compact(x.second));z.row();}
        for(auto&x:cat.children){Query z(w.get(),"INSERT INTO child VALUES(?,?)");z.bind(1,x.first);z.bind(2,compact(x.second));z.row();}
        tx.commit();
    }
    J acl(const J&r){
        fields(r,{"id","kind","owner","subject","source","source_receipt","child_receipt","purpose","gen","epoch","frame"});
        B kind=fld(r,"kind"),source=fld(r,"source"),subject=fld(r,"subject");
        gate(idok(word(r,"id"))&&fld(r,"purpose")==purpose&&cat.sources.count(source)==1,"DENY_SCOPE");
        const J&sr=cat.sources.at(source);gate(fld(r,"source_receipt")==fld(sr,"receipt"),"DENY_SCOPE");
        if(kind=="withdraw"){gate(fld(r,"owner")=="L06-steward"&&subject==fld(sr,"evidence")&&fld(r,"child_receipt").isEmpty()&&fld(r,"frame").isEmpty()&&sr["withdrawable"].asBool(),"DENY_SCOPE");return sr;}
        gate((kind=="evaluate"||kind=="renew")&&cat.children.count(subject)==1,"DENY_SCOPE");
        J c=cat.children.at(subject);gate(fld(c,"owner")==fld(r,"owner")&&fld(c,"source")==source&&fld(c,"private_receipt")==fld(r,"child_receipt"),"DENY_SCOPE");return c;
    }
    // Never return a cap, prior verdict or active grant from a historical request.
    bool duplicate(const J&r,J&out){
        Query q(w.get(),"SELECT owner,subject,payload_hash,digest FROM receipt WHERE id=?");q.bind(1,fld(r,"id"));
        if(!q.row())return false;
        gate(q.blob(0)==fld(r,"owner")&&q.blob(1)==fld(r,"subject"),"DENY_SCOPE");
        gate(q.blob(2)==sandbox::hash(compact(r)),"DENY_CONFLICT");out["status"]="HISTORICAL_RECEIPT";out["receipt"]=str(q.blob(3));out["current_grant"]=false;return true;
    }
    B current(const J&r,const J&c){
        B kind=fld(r,"kind"),source=fld(r,"source");int e=epoch(w.get(),source);
        gate(integer(r,"gen")==scalar(w.get(),"SELECT gen FROM rights"),"DENY_STALE_GEN");
        gate(integer(r,"epoch")==e,"DENY_STALE_SOURCE");
        if(kind=="withdraw"){gate(e==1,"DENY_STALE_SOURCE");return {};}
        if(kind=="renew"){gate(e==2,"DENY_STALE_SOURCE");gate(c["retained"].asBool(),"DENY_NO_TAPE");}
        else gate(e==1,"DENY_STALE_SOURCE"); // no shape-valid old cap reuse with a fresh epoch
        B f=unhex(r,"frame");bool old=kind=="evaluate";
        gate(f.size()==(old?39:27)&&int(uint8_t(f[0]))==(old?0:1)&&sandbox::hash(f)==fld(c,old?"old_frame_hash":"renew_frame_hash"),"DENY_FRAME");
        return f;
    }
    J finish(J out){
        // Only this projection is a caller reply. All other fields are isolated trusted study custody.
        J reply;reply["status"]=out["status"];reply["current_grant"]=out["current_grant"];
        if(out.isMember("receipt"))reply["receipt"]=out["receipt"];
        out["client"]=reply;return out;
    }
    B append(const J&r,const B&verdict,const B&answer){
        B prev=head(w.get()),ph=sandbox::hash(compact(r));int seq=1+scalar(w.get(),"SELECT count(*) FROM receipt"),gen=scalar(w.get(),"SELECT gen FROM rights"),ep=epoch(w.get(),fld(r,"source"));
        B h=H({"L06.receipt.1",cat.key,prev,u32(seq),fld(r,"id"),fld(r,"owner"),fld(r,"subject"),fld(r,"source"),fld(r,"kind"),ph,u32(gen),u32(ep),verdict,sandbox::hash(answer)});
        Query z(w.get(),"INSERT INTO receipt VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)");z.bind(1,seq);int k=2;for(auto x:{fld(r,"id"),fld(r,"owner"),fld(r,"subject"),fld(r,"source"),fld(r,"kind"),ph})z.bind(k++,x);
        z.bind(8,gen);z.bind(9,ep);z.bind(10,verdict);z.bind(11,answer);z.bind(12,prev);z.bind(13,h);z.row();return h;
    }
public:
    Ledger(const fs::path&p,const Cat&c,bool create):path(p),cat(c){
        if(create){require(!fs::exists(p)&&!fs::is_symlink(p),"existing authority");w=openDB(p,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE);sql(w.get(),"PRAGMA page_size=4096");}
        else {require(fs::is_regular_file(p)&&!fs::is_symlink(p),"authority not present");{auto ro=openDB(p,SQLITE_OPEN_READONLY);sql(ro.get(),"PRAGMA query_only=ON");validate(ro.get());}w=openDB(p,SQLITE_OPEN_READWRITE);}
        sql(w.get(),"PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA temp_store=MEMORY; PRAGMA max_page_count=64");
        require(scalar(w.get(),"PRAGMA page_size")<=4096&&scalar(w.get(),"PRAGMA max_page_count")==64,"ledger resource bound");if(create)init();validate(w.get());
    }
    J apply(const J&r,const fs::path&actor,bool fault=false
#ifdef L06_DISJOINT_UNIT
    ,const J&interleave=J{}
#endif
    ){
        J out;out["current_grant"]=false;out["actor_called"]=false;out["before"]=snapshot(w.get(),fld(r,"id"));
        try{
            J c=acl(r); // ACL before receipt lookup, then exact idempotency, then rights CAS
            if(duplicate(r,out)){out["after"]=snapshot(w.get(),fld(r,"id"));return finish(out);}
            B frame=current(r,c);B answer,verdict;bool revoke=fld(r,"kind")=="withdraw";
            if(!revoke){
                auto a=evaluate(actor,frame);answer=a.out;out["actor_called"]=true;out["actor_pid"]=a.pid;out["actor_in"]=str(frame.toHex());out["actor_out"]=str(answer.toHex());
                out["before_short_transaction"]=snapshot(w.get(),fld(r,"id"));
                const unsigned char v=uint8_t(answer[answer.size()-17]);require(v<=2,"invalid decision code");verdict=v==1?"ALLOW":v==2?"DENY_BOUND":"UNKNOWN";
#ifdef L06_DISJOINT_UNIT
                if(!interleave.isNull())out["interleaved_withdrawal"]=apply(interleave,actor);
#endif
            }else verdict="REVOKED";
            Tx tx(w.get());c=acl(r);if(duplicate(r,out)){tx.commit();out["after"]=snapshot(w.get(),fld(r,"id"));return finish(out);}
            gate(current(r,c)==frame,"DENY_CHANGED_SNAPSHOT");
            if(revoke){Query z(w.get(),"UPDATE source SET epoch=2 WHERE name=? AND epoch=1");z.bind(1,fld(r,"source"));z.row();require(sqlite3_changes(w.get())==1,"withdrawal CAS");
                sql(w.get(),"UPDATE rights SET gen=gen+1");}
            B h=append(r,verdict,answer);
            if(fault){require(revoke,"wrong fault scope");out["tentative"]=snapshot(w.get(),fld(r,"id"));auto ro=openDB(path,SQLITE_OPEN_READONLY);sql(ro.get(),"PRAGMA query_only=ON");out["concurrent_ro"]=snapshot(ro.get(),fld(r,"id"));tx.rollback();out["status"]="FAULT_ROLLED_BACK";}
            else{tx.commit();out["status"]=str(verdict);out["receipt"]=str(h);out["current_grant"]=verdict=="ALLOW";}
        }catch(const Reject&e){out["status"]=e.code;}
        out["after"]=snapshot(w.get(),fld(r,"id"));return finish(out);
    }
    J final(){validate(w.get());return snapshot(w.get(),"");}
};
int main(int n,char**a){
    try{
        require(n==4&&(std::string(a[1])=="init"||std::string(a[1])=="open"),"trusted endpoint arguments");
        std::string input((std::istreambuf_iterator<char>(std::cin)),{});require(input.size()<=131072,"trusted request bound");J j=parse(bytes(input));
        Cat c(j["catalog"]);Ledger l(a[2],c,std::string(a[1])=="init");J out;out["writer_pid"]=int(getpid());out["initial"]=l.final();out["ops"]=J(Json::arrayValue);
        for(const auto&x:j["ops"]){require(x.isObject()&&x["req"].isObject()&&x["fault"].isBool(),"request envelope");
#ifndef L06_DISJOINT_UNIT
            require(x.size()==2,"unregistered endpoint envelope");
            out["ops"].append(l.apply(x["req"],a[3],x["fault"].asBool()));
#else
            out["ops"].append(l.apply(x["req"],a[3],x["fault"].asBool(),x["interleave"]));
#endif
        }
        out["final"]=l.final();std::cout<<str(compact(out))<<std::endl;return 0;
    }catch(const Reject&e){std::cerr<<e.code<<'\n';return 2;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
