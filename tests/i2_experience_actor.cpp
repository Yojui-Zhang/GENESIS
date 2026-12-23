// Resident acquisition and a distinct cold choice process. No world or audit handle.
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
static bool put(const unsigned char*p,int n){return fwrite(p,1,n,stdout)==size_t(n)&&fflush(stdout)==0;}
int main(int argc,char**){
    if(argc!=1)return 1;
    DIR*d=opendir("/proc/self/fd");if(!d)return 1;
    while(auto*e=readdir(d)){char*z=nullptr;long fd=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&fd>2&&fd!=dirfd(d)){closedir(d);return 1;}}closedir(d);
    int mode=fgetc(stdin);unsigned char a[3];
    if(mode=='D'){
        unsigned char c[2];if(fread(c,1,2,stdin)!=2||fread(a,1,3,stdin)!=3||a[0]!=2||a[1]!=255||a[2]!=255)return 1;
        int mm=256*c[0]+c[1];if(mm>2000&&mm!=65535)return 1;
        unsigned char choose=mm==65535?'U':mm<905?'R':'S';if(!put(&choose,1))return 1;
        if(choose=='R'){if(fread(a,1,3,stdin)!=3||a[0]!=1)return 1;unsigned char report[]={static_cast<unsigned char>(256*a[1]+a[2]<=885?'Y':'N'),a[1],a[2]};if(!put(report,3))return 1;}
    }else if(mode=='A'||mode=='N'){
        if(fread(a,1,3,stdin)!=3||a[0]!=1)return 1;
        const unsigned char motor[]={'J',0,200};if(!put(motor,3))return 1;
        if(fread(a,1,3,stdin)!=3||(a[0]!=1&&a[0]!=2))return 1;
        unsigned char cap[]={255,255};if(mode=='A'&&a[0]==1){cap[0]=a[1];cap[1]=a[2];}if(!put(cap,2))return 1;
    }else return 1;
    return fgetc(stdin)==EOF?0:2;
}
