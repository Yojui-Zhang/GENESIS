// Minimal authored-intent adapter, not a learned policy. One message, no db or world arguments.
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
int main(int argc,char**){
    if(argc!=1)return 1;
    DIR*d=opendir("/proc/self/fd");if(!d)return 1;
    while(auto*e=readdir(d)){char*z=nullptr;long fd=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&fd>2&&fd!=dirfd(d)){closedir(d);return 1;}}closedir(d);
    unsigned char m[4],o[3];if(fread(m,1,4,stdin)!=4||fgetc(stdin)!=EOF)return 2;
    if(m[1]!=1 || (int(m[2])*256+m[3])>2000 || m[0]>3)return 3;
    if(m[0]==3){o[0]='R';o[1]=m[2];o[2]=m[3];}else{int j=m[0]==1?200:m[0]==2?-200:0;
        o[0]=j?'J':'S';o[1]=static_cast<unsigned char>(static_cast<unsigned>(j)>>8);o[2]=static_cast<unsigned char>(j);}
    return fwrite(o,1,3,stdout)==3&&fflush(stdout)==0?0:4;}
