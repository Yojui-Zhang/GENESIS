#include "bore.hpp"
#include <mujoco/mujoco.h>
#include <iostream>
using namespace sandbox;

void balls(int hz,int mode){
    // 0 free fall, 1 separated diagonal, 2 head-on impact
    QString xml=QString("<mujoco><option timestep='%1' gravity='0 0 %2' integrator='RK4'/>"
        "<worldbody><body><freejoint/><geom type='sphere' size='.5' mass='1'/></body>"
        "<body pos='%3'><freejoint/><geom type='sphere' size='.5' mass='1'/></body></worldbody></mujoco>")
        .arg(1./hz,0,'g',17).arg(mode?0:-9.81).arg(mode==1?".8 .8 0":"2 0 0");
    char err[1024]{};
    auto spec=mj_parseXMLString(xml.toUtf8(),nullptr,err,sizeof(err));
    require(spec,err);
    auto m=mj_compile(spec,nullptr);
    require(m,"MJCF");mj_deleteSpec(spec);
    auto d=mj_makeData(m);
    if(mode==2){d->qvel[0]=1;d->qvel[6]=-1;}
    bool contact=false;
    double drift=0,peak=0;
    for(int i=0;i<hz;i++){
        mj_step(m,d);
        contact|=d->ncon>0;
        if(!mode)continue;
        for(int k=0;k<3;k++)
            drift=std::max(drift,std::abs(d->qvel[k]+d->qvel[k+6])/2);
        peak=std::max(peak,.5*mju_dot(d->qvel,d->qvel,12));
    }
    std::cout<<hz<<" Hz mode "<<mode<<" contact "<<contact<<" momentum "<<drift
             <<" peak "<<peak<<" z "<<d->qpos[2]<<" vz "<<d->qvel[2]<<std::endl;
    if(!mode)require(std::abs(d->qpos[2]+4.905)<.04905 && std::abs(d->qvel[2]+9.81)<.0981,"fall");
    else require(contact==(mode==2)&&drift<=.001 && peak<=(mode==1?0.:1.000001),"collision");
    mj_deleteData(d);mj_deleteModel(m);
}
int main(){
    std::cout<<"MuJoCo "<<mj_versionString()<<std::endl;
    require(mj_version()==mjVERSION_HEADER,"version mismatch");
    for(int hz:{60,120,240})for(int mode=0;mode<3;mode++)balls(hz,mode);
    Mesh cube;
    for(int i=0;i<8;i++)cube.points.push_back({double(i%2),double(i/2%2),double(i/4)});
    cube.faces={{0,2,3},{0,3,1},{4,5,7},{4,7,6},{0,1,5},{0,5,4},
                {2,6,7},{2,7,3},{0,4,6},{0,6,2},{1,3,7},{1,7,5}};
    auto p=integrate(cube,2,3);
    require(std::abs(p.volume-8)<1e-9 && std::abs(p.mass-24)<1e-9,"volume");
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)
        require(std::abs(p.inertia[i][j]-(i==j?16:0))<1e-9,"inertia");
    require(channel(cube,.5,.5)==0 && channel(cube,2,.5)==1,"sweep");
    try{integrate(cube,0,3);return 1;}catch(std::runtime_error&){}
    auto cases=samples();require(cases.size()==54,"incomplete evidence");
    for(auto row:cases){
        Bore b(row.toObject(),1,1000);
        std::cout<<row.toObject()["id"].toString().toStdString()<<" "<<b.margin<<" "<<b.physical.mass;
        for(auto& v:b.physical.inertia)for(auto x:v)std::cout<<" "<<x;
        std::cout<<std::endl;
    }
}
