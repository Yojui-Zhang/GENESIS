#include "bore.hpp"
#include <future>
#include <atomic>
#include <thread>
#include <iostream>
using namespace sandbox;
template<class F> void reject(F f){
    try{f();}catch(const std::exception&){return;}
    throw std::runtime_error("unexpected acceptance");
}
QByteArray readOnlyDigest(QString path){
    QFile f(path);
    require(f.open(QIODevice::ReadOnly),"open");
    return hash(f.readAll());
}
// Reuse the same request IDs so the whole chain is comparable across runs.
void concurrentViews(){
    std::vector<Revision> baseline;
    for(int readers:{0,2,8}){
        History h(":memory:","capture");
        std::atomic<int> published{0},ready{0};
        std::vector<std::future<void>> jobs;
        try{
            for(int j=0;j<readers;++j){
                jobs.push_back(std::async(std::launch::async,[&]{
                    ++ready;
                    for(int tick=1;tick<=600;++tick){
                        while(published<tick)std::this_thread::yield();
                        auto& ref=baseline[tick-1];
                        require(h.observe(tick+1,tick).bytes()==ref.state.bytes() &&
                                h.read(tick+1).digest==ref.digest,"observer divergence");
                    }
                }));
            }
            while(ready<readers)std::this_thread::yield();
            for(int tick=1;tick<=600;++tick){
                auto id=h.submit(QByteArray::number(tick),tick,tick,tick);
                if(!readers)baseline.push_back(h.read(id));
                published=tick;
            }
        }catch(...){published=600;throw;}
        for(auto& job:jobs)job.get();
        require(h.head()==601 && h.read(601).digest==baseline.back().digest,"unexpected writes");
    }
}
int main(int argc,char** argv){
    concurrentViews();
    QTemporaryDir tmp;
    require(tmp.isValid(),"temp");
    auto path=tmp.filePath("world.db");
    History a(path,"probe"), b(path,"probe");
    for(int i=1;i<=100;i++){
        auto race=[i](History& h,QByteArray key){
            try{h.submit(key+QByteArray::number(i),i,i,i);return 1;}
            catch(const std::runtime_error& e){require(QByteArray(e.what())=="stale revision","unexpected conflict");return 0;}
        };
        auto x=std::async(std::launch::async,race,std::ref(a),"a");
        int y=race(b,"b");
        require(x.get()+y==1,"race");
    }
    reject([&]{a.submit("failure",101,101,125,{},true);});
    require(b.head()==101,"rollback");
    a.submit("advance",101,101,600);
    a.submit("gravity",102,102,600,0.);
    a.submit("future",103,103,3600);
    auto old=a.read(104);
    for(int i=0;i<1000;i++)require(a.observe(104,i%600).g==-9.81,"past");
    require(a.head()==104 && a.read(104).digest==old.digest && a.observe(104,601).g==0,"observation");
    require(a.submit("fork",104,104,300,-2.)==105,"fork");
    require(b.submit("fork",104,104,300,-2.)==105,"retry");
    reject([&]{a.submit("fork",104,104,300,-3.);});
    reject([&]{a.submit("bad",105,105,300,NAN);});
    a.submit("new",105,105,800);
    History reopened(path,"probe");
    require(reopened.observe(106,601).g==-2 && reopened.observe(104,601).g==0,"history");
    reject([&]{History wrong(path,"other");});
    // Reopen a real Studio capture without committing changes.
    if(argc==2 || argc==3){
        auto original=readOnlyDigest(argv[1]);
        QTemporaryDir copy;
        auto target=copy.filePath("copy.db");
        require(QFile::copy(argv[1],target),"copy");
        auto row=samples()[0].toObject();
        if(argc==3){
            for(auto item:samples())if(item.toObject()["id"].toString()==argv[2])row=item.toObject();
            require(row["id"].toString()==argv[2],"unknown replay fixture");
        }
        Bore fixture(row,1,1000);
        History replay(target,fixture.binding,{0,1.15,0,-1});
        require((replay.head()==182 || replay.head()==183) && replay.observe(182,60).g==-.25,"reopen fork");
        require(std::abs(replay.observe(181,90).z-.025)<1e-10,"original");
        if(replay.head()==182)replay.submit("continue",182,182,90);
        else require(replay.read(183).parent==182 && replay.read(183).state.tick==180,"continued fork");
        require(std::abs(replay.observe(183,90).z-.11875)<1e-10,"counterfactual");
        require(readOnlyDigest(argv[1])==original,"history modified");
    }
    for(int n:{600,3600,36000}){
        History h(":memory:","sim");
        auto id=h.submit("run",1,1,n);
        for(int i=0;i<=n;i++){
            auto truth=hash(State{}.at(i).bytes());
            for(int hz:{0,15,30,60,120,-1}){
                if(hz<0 ? i%7>1 : !hz || (i*hz)%60)continue;
                for(int j=0;j<(hz==120?2:1)*(i%60==0?8:2);j++)
                    require(hash(h.observe(id,i).bytes())==truth,"sampling");
            }
        }
        require(h.head()==2,"writes");
    }
    std::cout<<"history PASS\n";
}
