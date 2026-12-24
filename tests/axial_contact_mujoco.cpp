// Independent approximate numerical comparison, no native world authority; never feeds state to candidate.
#include <mujoco/mujoco.h>
#include <iostream>
#include <iomanip>
#include <cmath>
#include <string>
#include <sstream>
#include <algorithm>
int main(){
    std::cout<<"MuJoCo "<<mj_versionString()<<"\n";
    if(mj_version()!=mjVERSION_HEADER)return 2;
    for(int m:{1,3})for(int hz:{240,480})for(int j:{0,1}){
        std::ostringstream ts;ts<<std::setprecision(17)<<1./hz;
        std::string xml="<mujoco><option gravity='0 0 0' integrator='RK4' timestep='"+ts.str()+"'/><worldbody>"
          "<body><joint type='slide' axis='1 0 0'/><geom type='sphere' size='.5' mass='1' friction='0 0 0'/></body>"
          "<body pos='1.105 0 0'><joint type='slide' axis='1 0 0'/><geom type='sphere' size='.5' mass='"+std::to_string(m)+"' friction='0 0 0'/></body></worldbody></mujoco>";
        char err[1024]{};auto spec=mj_parseXMLString(xml.c_str(),nullptr,err,sizeof(err));if(!spec){std::cerr<<err<<"\n";return 2;}
        auto model=mj_compile(spec,nullptr);mj_deleteSpec(spec);if(!model)return 2;auto d=mj_makeData(model);if(!d){mj_deleteModel(model);return 2;}d->qvel[0]=j;
        bool contact=false;double maxP=0;for(int i=0;i<hz/5;i++){mj_step(model,d);contact|=d->ncon>0;maxP=std::max(maxP,std::abs(d->qvel[0]+m*d->qvel[1]-j));}
        double k=.5*(d->qvel[0]*d->qvel[0]+m*d->qvel[1]*d->qvel[1]);
        std::cout<<std::setprecision(17)<<"mB="<<m<<" Hz="<<hz<<" J="<<j<<" contact="<<contact<<" xA="<<d->qpos[0]<<" B_displacement="<<d->qpos[1]<<" momentum_error="<<maxP<<" final_kinetic="<<k<<"\n";
        bool ok=contact==bool(j)&&maxP<=.001&&(j?d->qpos[1]>0:std::abs(d->qpos[1])<1e-10)&&k<=.500001;
        mj_deleteData(d);mj_deleteModel(model);if(!ok)return 1;
    }
}
