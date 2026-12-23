#include <array>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string>
using U=unsigned char;
static bool get(U*b,int n){return bool(std::cin.read(reinterpret_cast<char*>(b),n));}
static void put(int n){std::cout.put(char(n>>8)).put(char(n)).flush();}
int main(int argc,char**argv){
    if(argc!=2)return 2;
    std::string mode(argv[1]);
    if(mode=="teach"||mode=="remember"){U x[2];if(!get(x,2)||256*x[0]+x[1]>2000)return 3;std::cout.write(reinterpret_cast<const char*>(x),2).flush();if(!std::cout)return 4;char extra;if(std::cin.get(extra))return 4;return 0;}
    if(mode!="wake")return 5;
    U first[5];if(!get(first,5))return 6;int goal=256*first[0]+first[1],v=256*first[3]+first[4];
    if((goal>2000&&goal!=65535)||!((first[2]==1&&v<=2000)||(first[2]==2&&v==65535)))return 7;
    int choice=0;if(goal!=65535&&first[2]==1){int least=std::abs(v-goal);for(auto pair:std::array<std::pair<int,int>,2>{{{-163,1},{163,2}}}){int e=std::abs(v+pair.first-goal);if(e<least){least=e;choice=pair.second;}}}
    std::cout.put(char(choice)).flush();U cue;if(!get(&cue,1)||cue!=0x52)return 8;
    std::cout.put(char(choice==0?0:3-choice)).flush();
    for(int i=0;i<2;++i){U obs[3];if(!get(obs,3)||obs[0]!=1||256*obs[1]+obs[2]>2000)return 9;
        put(goal==65535?32767:int(std::uint16_t(std::int16_t(256*obs[1]+obs[2]-goal))));}
    return std::cout?0:10;
}
