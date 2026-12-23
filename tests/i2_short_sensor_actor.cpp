// Research recipient: only the 3B local status/range. No geometry, file handles, path, or branch.
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
int main(int n,char**){
    if(n!=1)return 1;
    DIR*d=opendir("/proc/self/fd");if(!d)return 1;
    while(auto*e=readdir(d)){char*z=nullptr;long k=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&k>2&&k!=dirfd(d)){closedir(d);return 1;}}closedir(d);
    for(int i=0;i<10;++i){unsigned char b[3];if(fread(b,1,3,stdin)!=3)return 2;
        int mm=256*b[1]+b[2];if(b[0]<1||b[0]>4||(b[0]==1?mm>500:mm!=65535))return 3;
        if(fwrite(b,1,3,stdout)!=3||fflush(stdout))return 4;}
    return fgetc(stdin)==EOF?0:5;}
