#include "world_sweep_reference.hpp"
#include <iostream>
using namespace sandbox;

int main(int argc,char** argv)try{
    require(argc==6,"folder seal expected-request db mode");
    QString folder=argv[1],path=argv[4],mode=argv[5];
    auto req=QJsonDocument::fromJson(argv[3]).object();
    require(!req.isEmpty(),"empty request");
    auto b=Bore::generated(folder,req,argv[2]);
    require(mode=="verify","unexpected admission");
    const auto& s=b.sweep;
    double distance=reference(b.body,s.axisX,s.axisY);
    auto pass=s.assess(1.15*s.pitch,.06*s.pitch).fit==Fit::pass;
    require(std::abs(s.capacity-distance)<=1e-10 && pass==(distance-1.21*s.pitch>1e-10),"reference mismatch");
    State root{0,1.15,0,-1};
    require(!QFile::exists(path),"occupied");
    QByteArray saved;
    {
        History h(path,b.binding,root);
        h.submit("drop",1,1,180);
        saved=h.read(2).digest;
        h.submit("fork",2,2,60,-.25);
        h.submit("continue",3,3,180);
    }
    for(auto wrong:{b.receipt+"/2/1000",b.receipt+"/1/500"}){
        try{History h(path,wrong,root);throw std::logic_error("accepted bad units");}
        catch(const std::runtime_error& e){require(QByteArray(e.what())=="world binding mismatch","wrong rejection");}
    }
    auto reopened=Bore::generated(folder,req,argv[2]);
    History h(path,reopened.binding,root);
    require(h.head()==4 && h.read(2).digest==saved && h.read(3).parent==1 &&
            h.read(4).parent==3 && h.read(4).branch==3,"history changed");
    for(int t=0;t<=180;++t){
        double time=t/60.,elapsed=std::max(0.,time-1),z=1.15-.5*time*time;
        auto a=h.observe(2,t),c=h.observe(4,t);
        require(std::abs(a.z-z)<=1e-10 && std::abs(a.v+time)<=1e-10 && a.g==-1 &&
                std::abs(c.z-z-.375*elapsed*elapsed)<=1e-10 &&
                std::abs(c.v+time-.75*elapsed)<=1e-10 && c.g==(t<60?-1:-.25),"trajectory mismatch");
    }
    QJsonObject result{{"capacity_m",distance},{"margin_m",b.margin},{"probe_pass",pass},
                       {"error_m",std::abs(s.capacity-distance)},{"history",QString(h.read(4).digest)}};
    std::cout<<QJsonDocument(result).toJson().constData();
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 2;}
