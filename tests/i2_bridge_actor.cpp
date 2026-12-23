// This policy accesses no world, DB, filesystem content, argv, clock or environment.
// fd inspection is a custody check only. All private inputs come from stdin.
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <unistd.h>
namespace {
int32_t number(const unsigned char* s){
    uint32_t x=(uint32_t(s[0])<<24)|(uint32_t(s[1])<<16)|(uint32_t(s[2])<<8)|s[3];
    int32_t n;std::memcpy(&n,&x,4);return n;
}
bool clean(){
    DIR* d=opendir("/proc/self/fd");if(!d)return false;int only=dirfd(d);bool ok=true;
    while(auto* e=readdir(d)){char* end=nullptr;long fd=std::strtol(e->d_name,&end,10);
        if(end!=e->d_name && !*end && fd>2 && fd!=only)ok=false;}
    closedir(d);return ok;
}
}
int main(){
    std::array<unsigned char,20> in{};std::array<unsigned char,8> out{};
    if(!clean() || fread(in.data(),1,in.size(),stdin)!=in.size() || fgetc(stdin)!=EOF)return 2;
    const int at=number(&in[0]),ready=number(&in[4]),mm=number(&in[8]);
    if((at!=0&&at!=2&&at!=4)||ready!=at+1||mm< -1||mm>3000||number(&in[12])!=0)return 3;
    unsigned bits=in[16],seen=in[17],slot=unsigned(at/2);
    if(seen!=(1u<<slot)-1u || bits>>(2*slot))return 4;
    for(unsigned q=0;q<2;++q){
        unsigned id=in[18+q],status=0;
        if(id!=255){
            if((id!=0&&id!=2&&id!=4)||!(seen&(1u<<(id/2))))status=3;
            else if(((bits>>id)&3u)==0)status=2;
            else {bits&=~(3u<<id);status=1;}
        }
        out[6+q]=status;
    }
    unsigned code=mm<0?3u:mm<1350?1u:2u;
    bits|=code<<(2*slot);seen|=1u<<slot;
    int vote=0;for(unsigned s=0;s<3;++s){unsigned c=(bits>>(2*s))&3;vote+=(c==2)-(c==1);}
    int32_t force=vote>0?2000:vote<0?-2000:0;uint32_t f;std::memcpy(&f,&force,4);
    for(unsigned k=0;k<4;++k)out[k]=(f>>(8*(3-k)))&255;
    out[4]=bits;out[5]=seen;
    return fwrite(out.data(),1,out.size(),stdout)==out.size()&&fflush(stdout)==0?0:5;
}
