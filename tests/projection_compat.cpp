#include "private_observation_broker.hpp"
#include <iostream>

using namespace private_delivery;
template<class E=std::runtime_error, class F> void reject(F f) {
    try { f(); } catch (const E&) { return; }
    throw std::logic_error("unexpected acceptance");
}
static void expect(const std::string& got,const char* want) {
    if(got!=want) throw std::logic_error(got+" instead of "+want);
}

// Test-only peer: initial handshake, then an intentionally incorrect reply.
static int badPeer() {
    std::cout.put('R').flush();
    char bytes[10];
    if(!std::cin.read(bytes,10)) return 2;
    std::cout.write("XXXXXXXXXX",10).flush();
    return 0;
}

int main(int argc,char** argv) try {
    if(argc==1) return badPeer();
    if(argc==2 && std::string(argv[1])=="projection") {
        Row row;
        std::string digest;
        std::cout.precision(17);
        while(std::cin>>row.id>>digest>>row.state.tick>>row.state.grant>>row.state.a) {
            row.digest=QByteArray::fromStdString(digest);
            const auto p=Projection::from(row);
            std::cout<<p.id<<" "<<p.digest.constData()<<" "<<p.tick<<" "<<p.grant<<" "<<p.position<<"\n";
        }
        return 0;
    }
    if(argc==2 && std::string(argv[1])=="frames") {
        int tick,actual;
        double position;
        while(std::cin>>tick>>position>>actual) {
            Row row;
            row.state.tick=tick;
            row.state.a=position;
            const auto p=Projection::from(row);
            std::cout<<deliveryFrame(p.packet(),tick+1,actual).toHex().constData()<<"\n";
        }
        return 0;
    }
    if(argc!=3) return 2;
    const QString base=argv[1], probe=argv[2];
    const auto make=[&](QString name){
        auto path=base+"/"+name+".db";
        World::create(path,Config{name.toLatin1(),1,1,100});
        return path;
    };
    Recorder log(base+"/log.json");
    const auto revoke=[](Broker& b){
        return b.apply({admin,"revoke",'R',b.revision(),0});
    };
    const Request j{actor,"first",'J',1,1}, capture{admin,"acquire",'C',1,3};
    {
        auto path=make("idle");
        Broker b(path,"idle",{3,4},probe,log);
        const auto before=fileSHA(path);
        reject([&]{b.apply({admin,"skip",'C',1,5});});
        reject([&]{b.apply({admin,"skipOne",'C',1,4});});
        expect(b.apply(j,true),"ROLLBACK_NO_CAPTURE");
        require(fileSHA(path)==before && b.revision()==1,"failed before commit");
        expect(revoke(b),"REVOKED_EMPTY");
        expect(b.poll(b.ticket()),"DENY_REVOKED");
        b.close();
    }
    {
        Broker b(make("pending"),"pending",{3},probe,log);
        expect(b.apply(capture),"CAPTURE");
        auto old=b.ticket();
        expect(revoke(b),"REVOKE_LOST");
        expect(b.poll(old),"DENY_SCOPE");
        expect(b.poll(b.ticket()),"DENY_REVOKED");
        b.close();
    }
    const auto restart=make("restart");
    Ticket old;
    {
        Broker b(restart,"one",{3},probe,log);
        expect(b.apply(capture),"CAPTURE");
        old=b.ticket();
        b.close(true);
    }
    {
        Broker b(restart,"two",{3,4},probe,log);
        expect(b.apply(capture),"HISTORICAL");
        expect(b.poll(old),"DENY_SCOPE");
        expect(b.poll(b.ticket()),"EMPTY");
        expect(b.apply({admin,"new",'C',2,4}),"CAPTURE");
        auto ok=b.ticket(),bad=ok;
        bad.actorId="private-B";
        expect(b.poll(bad),"DENY_SCOPE");
        bad=ok;bad.sourceDigest="wrong";
        expect(b.poll(bad),"DENY_SOURCE");
        expect(b.poll(ok),"EARLY");
        expect(b.apply({admin,"ready",'C',3,5}),"NONE");
        expect(b.poll(ok),"DELIVER");
        expect(b.poll(ok),"EMPTY");
        b.close();
    }
    const auto broken=make("audit");
    {
        require(QDir(base).mkdir("sink"),"new sink");
        Recorder sink(base+"/sink/events");
        Broker b(broken,"loss",{3},probe,sink);
        require(QDir(base).rename("sink","offline"),"disable sink");
        try { b.apply(j); throw std::logic_error("missing committed failure"); }
        catch(const CommittedFailure& e){require(e.revision==2,"receipt");}
        reject([&]{b.requestIntent();});
        reject([&]{b.apply(j);});
    }
    {
        auto before=fileSHA(broken);
        Broker b(broken,"recover",{3},probe,log);
        require(b.revision()==2,"lost commit");
        expect(b.apply(j),"HISTORICAL");
        reject([&]{b.apply({actor,"second",'J',2,1});});
        require(fileSHA(broken)==before && b.revision()==2,"duplicate effect");
        b.close();
    }
    const auto failed=make("ack");
    const Request ready{admin,"ready",'C',2,4};
    {
        Broker b(failed,"bad",{3},QString::fromLocal8Bit(argv[0]),log);
        expect(b.apply(capture),"CAPTURE");
        auto ticket=b.ticket();
        expect(b.apply(ready),"NONE");
        auto before=fileSHA(failed);
        reject<DispatchUnknown>([&]{b.poll(ticket);});
        reject([&]{b.requestIntent();});
        reject([&]{b.poll(ticket);});
        reject([&]{b.apply(ready);});
        require(fileSHA(failed)==before,"dispatch mutation");
    }
    {
        Broker b(failed,"fresh",{3},probe,log);
        expect(b.apply(ready),"HISTORICAL");
        expect(b.poll(b.ticket()),"EMPTY");
        require(b.revision()==3,"unexpected retry commit");
        b.close();
    }
    std::cout<<"five fresh roots OK\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<"\n";
    return 1;
}
