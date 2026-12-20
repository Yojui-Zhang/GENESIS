#include "section_elastic.hpp"
#include <iostream>
using namespace sandbox;
using namespace sandbox::section;
template<class F> void reject(F f){
    try{f();}catch(const std::runtime_error&){return;}
    throw std::runtime_error("unexpected acceptance");
}
int main()try{
    for(auto id:{"17-flat-0","29-flat-0","43-flat-0"})for(int n:{64,128,256}){
        Trial t(id,n);
        reject([&]{t.frame(1,t.proxyKey(0),E,scale,false);});
        reject([&]{t.frame(1,t.proxyKey(1),E/2,scale,false);});
        reject([&]{t.frame(1,t.proxyKey(1),E,0,false);});
        reject([&]{t.frame(1,t.proxyKey(1),E,scale,true);});
        reject([&]{t.frame(2,t.proxyKey(2),E,scale,false);});
        auto peak=t.frame(1,t.proxyKey(1),E,scale,false);
        auto unloaded=t.frame(0,t.proxyKey(0),E,scale,false);
        require(peak.points!=t.points && unloaded.points==t.points && peak.faces==unloaded.faces,"unload");
        QJsonArray xy,u,vm;
        for(auto p:t.points)xy.append(QJsonArray{p[0],p[1]});
        for(auto x:t.u)u.append(x);
        for(auto x:t.vm)vm.append(x);
        QJsonObject row{{"id",id},{"n",n},{"xy",xy},{"u",u},{"vm",vm},{"J",t.energy},
                        {"residual",t.residual},{"patch",t.patch},{"margin",t.clearance},{"iterations",t.iterations}};
        std::cout<<QJsonDocument(row).toJson(QJsonDocument::Compact).constData()<<std::endl;
        std::cerr<<id<<" "<<n<<" "<<t.energy<<" J "<<t.peak/1e6<<" MPa "<<t.iterations<<" iterations\n";
    }
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
