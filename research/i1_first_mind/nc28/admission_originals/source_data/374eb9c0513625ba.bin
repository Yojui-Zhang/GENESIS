#pragma once
#include "bore.hpp"

namespace sandbox {
// A single uniform reference element. Engineering stress uses the initial area.
// Transverse dimensions remain fixed. All fields are SI, strain is dimensionless.
struct Axial {
    static constexpr double volume=.01;
    int tick=0,hz=60;
    double peak=317e6,E=200e9,Y=250e6,H=20e9,rho=7800;
    bool rigid=false;
    double stress=0,plastic=0,work=0;

    double strain() const {return rigid?0:plastic+stress/E;}
    double stored() const {return rigid?0:volume*.5*(stress*stress/E+H*plastic*plastic);}
    double loss() const {return volume*Y*plastic;}
    double density() const {return rho/(1+strain());}
    // The same vertex and face IDs parameterize reference, unloaded and live surfaces.
    static Mesh surface(double extension){
        Mesh m;
        for(int i=0;i<8;++i)
            m.points.push_back({(i%2)*(1+extension),.1*(i/2%2),.1*(i/4)});
        m.faces={{0,2,3},{0,3,1},{4,5,7},{4,7,6},{0,1,5},{0,5,4},
                 {2,6,7},{2,7,3},{0,4,6},{0,6,2},{1,3,7},{1,7,5}};
        return m;
    }
    void validate() const {
        require((hz==60||hz==120||hz==240) && tick>=0 && tick<=2*hz,"invalid axial clock");
        require(E==200e9 && Y==250e6 && H==20e9 && rho==7800,"unsupported material");
        require(peak>=0 && peak<=317e6,"unsupported tensile load");
        require(stress>=0 && stress<=peak && plastic>=0 && strain()<=.005 &&
                stress<=Y+H*plastic+1e-5+(rigid?peak:0),"invalid axial state");
        require(std::abs(work-stored()-loss())<=1e-6,"work balance");
        require(std::abs(integrate(surface(strain()),1,density()).mass-rho*volume)<=1e-10*rho*volume,
                "axial mass drift");
    }
    Axial at(int next) const {
        validate();
        require(next>=tick && next<=2*hz,"outside tensile cycle");
        Axial s=*this;
        while(s.tick<next){
            ++s.tick;
            const double target=peak*std::min(s.tick,2*hz-s.tick)/hz;
            if(!rigid){
                const double limit=Y+H*s.plastic;
                const double dp=std::max(0.,target-limit)/H;
                // Trapezoids on elastic strain and on the post-yield interval only.
                s.work+=volume*.5*((target+s.stress)*(target-s.stress)/E+(target+limit)*dp);
                s.plastic+=dp;
            }
            s.stress=target;
            s.validate();
        }
        return s;
    }
    QByteArray bytes() const {
        validate();
        QByteArray data;
        QDataStream out(&data,QIODevice::WriteOnly);
        out<<qint32(tick)<<qint32(hz)<<peak<<E<<Y<<H<<rho<<rigid<<stress<<plastic<<work;
        return data;
    }
};
struct AxialCycle {
    using Snapshot=Axial;
    static void checkInitial(const Axial& s){
        require(!s.tick && !s.plastic && !s.stress && !s.work,"invalid initial bar");
    }
    static QByteArray prefix(){return "wf3a-bar-1x0.1x0.1-v1/";}
    static Axial decode(QDataStream& in){
        Axial a;
        in>>a.tick>>a.hz>>a.peak>>a.E>>a.Y>>a.H>>a.rho>>a.rigid>>a.stress>>a.plastic>>a.work;
        return a;
    }
    static void changeGravity(Axial&,double){throw std::runtime_error("unsupported gravity event");}
};
using AxialHistory=RevisionLog<AxialCycle>;
}
