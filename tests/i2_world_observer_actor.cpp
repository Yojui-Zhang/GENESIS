// Conformance-only observer process. No world path, credentials, source, clock flags, or audit fields.
#include <array>
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
int main(int argc,char**){if(argc!=1)return 1;DIR*d=opendir("/proc/self/fd");if(!d)return 1;
    while(auto*e=readdir(d)){char*z=nullptr;long fd=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&fd>2&&fd!=dirfd(d)){closedir(d);return 1;}}
    closedir(d);
    const std::array<std::array<unsigned char,4>,17> q={{
        {1,0,0,42},{1,0,0,42},{0,0,0,48},{1,0,0,48},{1,0,0,54},
        {1,1,0,54},{1,2,0,54},{1,3,0,54},{1,4,0,54},{1,5,0,54},{1,6,0,54},
        {1,7,0,54},{1,0,0,30},{1,0,0,51},{1,0,0,61},{2,0,0,54},{1,0,0,54}}};
    for(auto&cmd:q){unsigned char b[3];if(fwrite(cmd.data(),1,4,stdout)!=4||fflush(stdout)||fread(b,1,3,stdin)!=3)return 2;
        int mm=(int(b[1])<<8)|b[2];if(b[0]<1||b[0]>4||(b[0]==1?mm>2000:mm!=65535))return 3;}
    return 0;}
