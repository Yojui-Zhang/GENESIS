// S01 frozen native predictor. The only dynamic inputs are two legal past rows.
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <limits>
#include <algorithm>
constexpr int NPAR=4122, NM=23;
using Row=std::array<double,4>; using X=std::array<double,8>;
void require(bool b,const char*m){if(!b)throw std::runtime_error(m);}
void get(char*p,std::size_t n){std::cin.read(p,n);require(std::cin.gcount()==static_cast<std::streamsize>(n),"short input");}
void put(const char*p,std::size_t n){std::cout.write(p,n);std::cout.flush();require(bool(std::cout),"short output");}
double getd(){std::array<unsigned char,8> a;get(reinterpret_cast<char*>(a.data()),8);uint64_t u=0;for(int i=0;i<8;i++)u|=uint64_t(a[i])<<(8*i);double x;std::memcpy(&x,&u,8);require(std::isfinite(x),"nonfinite wire");return x;}
void outd(double x,char*p){require(std::isfinite(x),"nonfinite prediction");uint64_t u;std::memcpy(&u,&x,8);for(int i=0;i<8;i++)p[i]=char((u>>(8*i))&255);}
std::array<double,2> net(const double*t,const X&x,bool shared){
    std::array<double,2> q{};
    if(shared){
        std::array<double,20> h{};for(int j=0;j<20;j++){double a=t[160+j];for(int i=0;i<8;i++)a+=x[i]*t[i*20+j];h[j]=std::tanh(a);}
        for(int k=0;k<2;k++){const double*w=t+180+21*k;double a=w[20];for(int j=0;j<20;j++)a+=h[j]*w[j];q[k]=a;}
    }else{
        for(int k=0;k<2;k++){const double*w=t+111*k;double a=w[110];for(int j=0;j<11;j++){double v=w[88+j];for(int i=0;i<8;i++)v+=x[i]*w[i*11+j];a+=std::tanh(v)*w[99+j];}q[k]=a;}
    }return q;
}
std::array<double,2> linear(const double*t,const X&x,bool quadratic){
    std::array<double,44> z{};std::copy(x.begin(),x.end(),z.begin());int n=8;
    if(quadratic)for(int i=0;i<8;i++)for(int j=i;j<8;j++)z[n++]=x[i]*x[j];
    std::array<double,2> y{t[2*n],t[2*n+1]};for(int i=0;i<n;i++)for(int k=0;k<2;k++)y[k]+=z[i]*t[2*i+k];return y;
}
int main(){
    static_assert(sizeof(double)==8 && std::numeric_limits<double>::is_iec559,"binary64 required");
    try{
        std::cin.tie(nullptr);std::ios::sync_with_stdio(false);
        require(std::cin.get()=='B',"boot opcode");char magic[8];get(magic,8);require(std::memcmp(magic,"S01LP001",8)==0,"parent magic");
        std::array<double,NPAR> t{};for(double&v:t)v=getd();char one=1;put(&one,1);
        Row older{},newer{};unsigned n=0;bool pending=false;int op;
        while((op=std::cin.get())!=EOF){
            if(op=='R'){
                require(n<2||pending,"row received before prediction");require(n<2048,"row cap");Row r{};
                for(int j=0;j<4;j++){r[j]=getd();require(r[j]>=0 && r[j]<=(j<2?100.:3.5),"row range");}
                older=newer;newer=r;++n;pending=false;
            }else if(op=='P'){
                require(n>=2 && n<2048 && !pending,"bad prediction timing");X x{};
                for(int i=0;i<4;i++){double scale=i<2?100.:3.5;x[i]=older[i]/scale;x[4+i]=newer[i]/scale;}
                std::array<char,8*2*NM> b{};int at=0;
                auto emit=[&](const std::array<double,2>&d){for(int k=0;k<2;k++){outd(newer[2+k]+3.5*d[k],b.data()+at);at+=8;}};
                for(int i=0;i<18;i++)emit(net(t.data()+222*i,x,i%6!=1));
                emit({0.,0.});emit({x[6]-x[2],x[7]-x[3]});
                emit(linear(t.data()+3996,x,false));emit(linear(t.data()+4014,x,true));emit(linear(t.data()+4104,x,false));
                require(at==int(b.size()),"prediction ABI");put(b.data(),b.size());pending=true;
            }else throw std::runtime_error("bad opcode");
        }
        require(n>=3 && !pending,"incomplete run");return 0;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
