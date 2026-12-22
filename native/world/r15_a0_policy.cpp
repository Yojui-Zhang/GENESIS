// Independent fixed-size private-sensor actor. No database, clock, seed, file or world input.
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdio>
static int32_t read32(const unsigned char* s){uint32_t x=(uint32_t(s[0])<<24)|(uint32_t(s[1])<<16)|(uint32_t(s[2])<<8)|uint32_t(s[3]);int32_t out;std::memcpy(&out,&x,4);return out;}
int main(){std::array<unsigned char,16> packet{};if(std::fread(packet.data(),1,16,stdin)!=16||std::fgetc(stdin)!=EOF||std::ferror(stdin))return 2;
    auto a=read32(packet.data()),b=read32(packet.data()+4),r=read32(packet.data()+8),reserved=read32(packet.data()+12);
    if((a!=0&&a!=2&&a!=4)||b!=a+1||reserved||r< -2||r>3000)return 2;
    int32_t force=r>=1350?2000:r>=0?-2000:0;uint32_t bits;std::memcpy(&bits,&force,4);unsigned char out[4];
    for(int k=0;k<4;k++)out[k]=static_cast<unsigned char>(bits>>(8*(3-k)));
    return (std::fwrite(out,1,4,stdout)==4&&std::fflush(stdout)==0)?0:3;
}
