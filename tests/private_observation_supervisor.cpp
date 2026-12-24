// Real trusted supervisor exercises the published operation table; separate probe is only a typed pipe consumer.
#include "private_observation_broker.hpp"
#include <iostream>
using namespace private_delivery;
static void expect(std::string actual,const char*want){if(actual!=want)throw std::runtime_error("unexpected disposition: "+actual+" expected "+want);}
static QString dbpath(const QString&dir,const char*name){return dir+'/'+QString::fromLatin1(name)+".db";}
static Request clockReq(Broker&b,const char*id,int t){return {admin,id,'C',b.revision(),t};}
static void adv(Broker&b,const char*id,int t,const char*expectation){expect(b.apply(clockReq(b,id,t)),expectation);}
static void bootAction(Broker&b){require(b.requestIntent()==QByteArray("J\0\1",3),"invalid own intent");expect(b.apply({actor,"own-J",'J',b.revision(),1}),"NONE");}
static void writeScope(const QString&path,const Ticket&t){require(!QFileInfo::exists(path),"new prior ticket file required");QSaveFile f(path);auto raw=QJsonDocument(t.json()).toJson(QJsonDocument::Compact);require(f.open(QIODevice::WriteOnly)&&f.write(raw)==raw.size()&&f.commit(),"save old trusted ticket");}
static Ticket readScope(const QString&path){QFile f(path);require(f.open(QIODevice::ReadOnly)&&f.size()<4096,"old trusted ticket read");auto j=QJsonDocument::fromJson(f.readAll());require(j.isObject(),"bad old trusted ticket");return Ticket::from(j.object());}
int main(int argc,char**argv){
    try{
        require(argc==5,"supervisor MODE OUTDIR PROBE AUDIT");QString mode=QString::fromLatin1(argv[1]),dir=QString::fromLocal8Bit(argv[2]),exe=QString::fromLocal8Bit(argv[3]);Recorder log(QString::fromLocal8Bit(argv[4]));
        if(mode=="AB"){
            auto aPath=dbpath(dir,"A"),bPath=dbpath(dir,"B");World::create(aPath,Config{"transport-A",1,1,100});World::create(bPath,Config{"transport-B",3,1,100});
            Broker a(aPath,"A1",{5,10},exe,log),b(bPath,"B1",{5,10},exe,log);for(auto*p:{&a,&b})bootAction(*p);
            for(auto*p:{&a,&b}){adv(*p,"a5",5,"CAPTURE");auto t=p->ticket();expect(p->poll(t),"EARLY");adv(*p,"a6",6,"NONE");expect(p->poll(t),"DELIVER");expect(p->poll(t),"EMPTY");adv(*p,"a10",10,"CAPTURE");}
            auto ta=a.ticket(),tb=b.ticket();expect(a.poll(tb),"DENY_SCOPE");expect(b.poll(ta),"DENY_SCOPE");
            for(int k=0;k<9;++k){auto t=ta;switch(k){case 0:t.world="foreign-display";break;case 1:t.root="foreign-root";break;case 2:t.branch=2;break;case 3:t.actorId="private-B";break;case 4:t.body="B/body";break;case 5:t.session="foreign-session";break;case 6:t.grant=0;break;case 7:++t.source;break;case 8:t.sourceDigest="foreign-source";break;}expect(a.poll(t),k<7?"DENY_SCOPE":"DENY_SOURCE");}
            for(auto*p:{&a,&b}){auto t=p->ticket();adv(*p,"a11",11,"NONE");expect(p->poll(t,false),"SKIP_NO_WAKE");adv(*p,"a12",12,"NONE");expect(p->poll(t),"DELIVER");expect(p->poll(t),"EMPTY");p->close();}
        }else if(mode=="C"){
            auto path=dbpath(dir,"C");World::create(path,Config{"transport-C",1,1,100});Broker c(path,"C1",{5,6,7,10},exe,log);auto c5=clockReq(c,"c5",5);expect(c.apply(c5),"CAPTURE");auto t=c.ticket();expect(c.apply(c5),"HISTORICAL");adv(c,"c6",6,"DROP_FULL");expect(c.poll(t),"DELIVER");expect(c.poll(t),"EMPTY");adv(c,"c8",8,"MISS_TICK");expect(c.apply(clockReq(c,"rollback",10),true),"ROLLBACK_NO_CAPTURE");adv(c,"c10",10,"CAPTURE");auto old=c.ticket();auto wrong=old;wrong.actorId="private-B";expect(c.poll(wrong),"DENY_SCOPE");wrong=old;++wrong.source;expect(c.poll(wrong),"DENY_SOURCE");expect(c.apply({admin,"revoke",'R',c.revision(),0}),"REVOKE_LOST");adv(c,"c11",11,"NONE");expect(c.poll(old),"DENY_SCOPE");expect(c.poll(c.ticket()),"DENY_REVOKED");c.close();
        }else if(mode=="D1"){
            auto path=dbpath(dir,"D");World::create(path,Config{"transport-D",1,1,100});Broker d(path,"D1",{5},exe,log);adv(d,"d5",5,"CAPTURE");writeScope(dir+"/D-previous-scope.json",d.ticket());d.close(true);
        }else if(mode=="D2"){
            auto path=dbpath(dir,"D");auto old=readScope(dir+"/D-previous-scope.json");Broker d(path,"D2",{5},exe,log);require(d.tick()==5&&d.revision()==2,"cold world head mismatch");adv(d,"d6",6,"NONE");expect(d.poll(old),"DENY_SCOPE");expect(d.poll(d.ticket()),"EMPTY");d.close();
        }else throw std::runtime_error("unknown bounded operation table");
        return 0;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
