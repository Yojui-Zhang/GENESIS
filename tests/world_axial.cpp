#include "axial.hpp"
#include <iostream>
using namespace sandbox;

template<class F> void rejects(F f){
    try{f();}catch(const std::runtime_error&){return;}
    throw std::runtime_error("unexpected acceptance");
}

int main(){
    QTemporaryDir dir;
    require(dir.isValid(),"temp");
    double worstStrain=0,worstWork=0,worstMass=0;
    int count=0;
    auto reference=Axial::surface(0);
    for(int hz:{60,120,240})for(int load:{0,125,250,317,-1}){
        Axial bar;
        bar.hz=hz;bar.rigid=load<0;bar.peak=bar.rigid?317e6:load*1e6;
        auto path=dir.filePath(QString("%1-%2.db").arg(hz).arg(load));
        AxialHistory steps(":memory:","bar",bar);
        {
            AxialHistory log(path,"bar",bar);
            log.submit("cycle",1,1,2*hz);
        }
        AxialHistory log(path,"bar",bar);
        auto digest=log.read(2).digest;
        double last=0;
        for(int t=0;t<=2*hz;++t){
            if(t)steps.submit(QByteArray::number(t),t,t,t);
            auto s=log.observe(2,t);
            require(s.bytes()==steps.read(t+1).state.bytes(),"batch or replay drift");
            // Independent solution in MPa, parameterized by peak history.
            double maxStress=(bar.rigid?317:load)*std::min(1.,double(t)/hz);
            double stress=t<=hz?maxStress:maxStress*(2*hz-t)/hz;
            double p=bar.rigid?0:std::max(0.,maxStress-250)/20000;
            double total=bar.rigid?0:stress/200000+p;
            double work=bar.rigid?0:10000*(stress*stress/400000+250*p+10000*p*p);
            require(std::abs(s.stress-stress*1e6)<1e-5 && s.loss()>=last &&
                    std::abs(s.loss()-2500000*p)<=1e-6,"stress or dissipation");
            last=s.loss();
            worstStrain=std::max({worstStrain,std::abs(s.plastic-p),std::abs(s.strain()-total)});
            worstWork=std::max({worstWork,std::abs(s.work-work),std::abs(s.work-s.stored()-s.loss())});
            auto mesh=Axial::surface(s.strain()),rest=Axial::surface(s.plastic);
            require(mesh.faces==reference.faces && rest.faces==reference.faces,"face mismatch");
            for(int i=0;i<8;i++){
                auto v=reference.points[i];
                for(int k=0;k<3;k++){
                    require(std::abs(mesh.points[i][k]-v[k]*(k?1:1+total))<=1e-10 &&
                            std::abs(rest.points[i][k]-v[k]*(k?1:1+p))<=1e-10,"material point");
                }
            }
            worstMass=std::max(worstMass,std::abs(integrate(mesh,1,s.density()).mass/78-1));
            ++count;
        }
        rejects([&]{log.submit("extra",2,2,2*hz+1);});
        rejects([&]{log.submit("g",2,2,hz,-1.);});
        rejects([&]{AxialHistory wrong(path,"other",bar);});
        rejects([&]{History wrong(path,"bar");});
        require(log.head()==2 && log.read(2).digest==digest,"history changed");
        auto end=log.read(2).state;
        std::cout<<hz<<" Hz "<<(bar.rigid?"rigid":"bar")<<" "<<bar.peak/1e6
                 <<" MPa residual_mm="<<1000*end.strain()<<" work_J="<<end.work
                 <<" stored_J="<<end.stored()<<" loss_J="<<end.loss()<<std::endl;
    }
    for(int i=0;i<7;i++){
        Axial bad;
        switch(i){
        case 0:bad.E=NAN;break;
        case 1:bad.H=0;break;
        case 2:bad.rho=0;break;
        case 3:bad.hz=90;break;
        case 4:bad.peak=-1;break;
        case 5:bad.peak=318e6;break;
        case 6:bad.tick=1;break;
        }
        auto path=dir.filePath("bad.db");
        rejects([&]{AxialHistory invalid(path,"bar",bad);});
        require(!QFile::exists(path),"invalid root persisted");
    }
    require(worstStrain<=1e-10 && worstWork<=1e-6 && worstMass<=1e-10,"outside tolerance");
    std::cout<<"PASS samples="<<count<<" strain="<<worstStrain<<" work_J="<<worstWork
             <<" mass_relative="<<worstMass<<std::endl;
}
