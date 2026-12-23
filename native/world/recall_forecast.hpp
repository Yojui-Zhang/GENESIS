#pragma once
#include "online_forecast.hpp"
namespace recall {
using forecast::U;using forecast::real;using forecast::i16;using forecast::i32;using forecast::set16;using forecast::set;
using Four=std::array<double,4>;using Matrix=std::array<std::array<double,4>,4>;
constexpr int W=352;using Cap=std::array<U,W>;
inline Matrix initial(){Matrix p{};for(int i=0;i<4;++i)p[i][i]=4;return p;}
inline void pack(Cap&c,int loc,const Matrix&p){for(int j=0;j<4;++j)for(int k=j;k<4;++k){set(c.data()+loc,p[j][k]);loc+=8;}}
inline Matrix unpack(const Cap&c,int loc){Matrix p{};for(int j=0;j<4;++j)for(int k=j;k<4;++k){p[k][j]=p[j][k]=real(c.data()+loc);loc+=8;}return p;}
inline Four vec(const Cap&c,int pos){Four w;for(int j=0;j<4;++j)w[j]=real(c.data()+pos+8*j);return w;}
inline void put(Cap&c,int pos,const Four&w){for(int j=0;j<4;++j)set(c.data()+pos+8*j,w[j]);}
inline Cap init(const Four&w,int){Cap c{};put(c,0,w);put(c,32,w);pack(c,64,initial());pack(c,144,initial());set(c.data()+280,.5);set16(c.data()+304,-1);return c;}
inline double dot(const Four&a,const Four&b){double z=0;for(int j=0;j<4;++j)z+=a[j]*b[j];return z;}
inline void update(Four&w,Matrix&p,const Four&x,double res,double lam,int dim,bool nlms){
    Four z{};double den=nlms?.05:lam;
    if(nlms){for(int j=0;j<dim;++j){den+=x[j]*x[j];z[j]=.55*x[j];}}
    else{for(int j=0;j<dim;++j){for(int k=0;k<dim;++k)z[j]+=p[j][k]*x[k];den+=z[j]*x[j];}
        for(int j=0;j<dim;++j)for(int k=j;k<dim;++k)p[k][j]=p[j][k]=(p[j][k]-z[j]*z[k]/den)/lam;}
    for(int j=0;j<dim;++j)w[j]+=res*z[j]/den;
}
// 0 protected share; 1 protected recent; 2 half; 3 frozen A; 4 single1; 5 singlefast;
// 6 two-speed; 7 inherited NLMS; 8 structural RLS; 9 legal-surprise cold reset; 10 cold fast RLS.
inline bool next(Cap&c,int method,bool learning,int f,const U*raw){
    int tick=i32(raw),mm=i32(raw+8),k=tick/2;
    if(method<0||method>10||tick%2||tick<0||tick>30||i32(raw+4)!=tick+1||i32(raw+12)||
        mm< -1||mm>3000||c[313]!=k||(k==15?f!=0:std::abs(f)>320))return false;
    Four a=vec(c,0),b=vec(c,32),x=vec(c,224);Matrix pa=unpack(c,64),pb=unpack(c,144);
    int old= i16(c.data()+304),u1=i16(c.data()+306),u2=i16(c.data()+308),delta=(mm>=0&&old>=0)?mm-old:0;
    double prevA=real(c.data()+256),prevB=real(c.data()+264),p=real(c.data()+280);
    double loss1=real(c.data()+288),loss2=real(c.data()+296);
    bool prior_valid=c[312]&1,eligible=c[312]&2;bool first=k==0;
    if(first){p=method==3?1.:method>=4&&method!=6?0.:.5;}
    if(mm>=0&&prior_valid){
        ++c[318];double ea=mm-prevA,eb=mm-prevB,diff=eb*eb-ea*ea;loss2=loss1;loss1=diff;
        if(method==0){
            double ev=std::clamp(diff/512.,-6.,6.);
            double l=std::clamp(std::log(p/(1-p))+ev,-12.,12.);
            p=.08+.84/(1+std::exp(-l));}
        else if(method==1||method==6)p=loss1+loss2>=0?1.:0.;
        if(eligible&&learning&&method!=3){
            Four lastA=a,lastB=b;
            if(method==9){
                c[319]=std::abs(eb)>24?U(c[319]+1):0;
                if(c[319]>=2){b={1,0,0,0};pb=initial();c[319]=0;++c[320];eb=mm-(old+160*dot(b,x));}}
            if(method==6){update(a,pa,x,ea/160.,1.,4,false);++c[314];}
            update(b,pb,x,eb/160.,(method==4||method==8)?1.:.75,method==8?2:4,method==7);++c[315];
            if(lastA!=a)++c[316];
            if(lastB!=b)++c[317];
        }
    }
    x={delta/160.,u2/160.,u1/160.,f/160.};if(method==8)x={(3.*u1+f)/1280.,(u2+3.*u1)/1280.,0,0};
    bool valid=mm>=0&&k<15;double base=mm+(method==8?delta:0),ya=valid?base+160*dot(a,x):0,
        yb=valid?base+160*dot(b,x):0,y=valid?p*ya+(1-p)*yb:0;
    if(!std::isfinite(y)||!std::isfinite(p))return false;
    put(c,0,a);put(c,32,b);pack(c,64,pa);pack(c,144,pb);put(c,224,x);
    set(c.data()+256,ya);set(c.data()+264,yb);set(c.data()+272,y);set(c.data()+280,p);
    set(c.data()+288,loss1);set(c.data()+296,loss2);set16(c.data()+304,mm);set16(c.data()+306,f);set16(c.data()+308,u1);set16(c.data()+310,delta);
    c[312]=U(valid+2*(valid&&old>=0));++c[313];return true;
}
}
