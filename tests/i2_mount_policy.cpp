#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
static bool get(unsigned char* b,int n){return bool(std::cin.read(reinterpret_cast<char*>(b),n));}
int main(int argc,char**){if(argc!=1)return 2;unsigned char first[5];if(!get(first,5))return 3;
    const int g=256*first[0]+first[1],v=256*first[3]+first[4];if(g>2000||!((first[2]==1&&v<=2000)||(first[2]==2&&v==65535)))return 4;
    unsigned char choice=0;if(first[2]==1){int best=std::abs(v-g);for(auto e:std::array<std::pair<int,unsigned char>,2>{{{-163,1},{163,2}}}){
        int d=std::abs(v+e.first-g);if(d<best){best=d;choice=e.second;}}}
    std::cout.put(char(choice)).flush();if(!std::cout)return 5;unsigned char fin[3];if(!get(fin,3))return 72;int mm=256*fin[1]+fin[2];
    if(fin[0]!=1||mm>2000){return 6;}auto x=std::uint16_t(std::int16_t(mm-g));std::cout.put(char(x>>8)).put(char(x)).flush();return std::cout?0:7;
}
