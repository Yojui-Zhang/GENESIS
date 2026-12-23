// One fixed-size, externally paced record per invocation of the inner update. Nothing is read ahead.
#ifdef GENESIS_RECALL_PROFILE
#include "recall_forecast.hpp"
namespace engine=recall;
#else
#include "online_forecast.hpp"
namespace engine=forecast;
#endif
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
int main(){using namespace engine;DIR*d=opendir("/proc/self/fd");if(!d)return 2;
    while(auto*e=readdir(d)){char*z=nullptr;long fd=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&fd>2&&fd!=dirfd(d)){closedir(d);return 2;}}
    closedir(d);std::array<U,W+20> pkt{};
    for(;;){auto n=fread(pkt.data(),1,pkt.size(),stdin);if(n==0)return ferror(stdin)?2:0;
        if(n!=pkt.size()||pkt[1]>1)return 3;
        Cap c;std::copy_n(pkt.begin()+4,W,c.begin());
        if(!next(c,pkt[0],pkt[1]!=0,i16(pkt.data()+2),pkt.data()+4+W))return 4;
        if(fwrite(c.data(),1,c.size(),stdout)!=c.size()||fflush(stdout)!=0)return 5;
    }}
