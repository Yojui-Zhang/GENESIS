#include <array>
#include <iostream>
#include <string>
int main(int n,char**a){if(n!=2)return 2;std::string mode=a[1];char b[3];if(mode=="cue"){if(!std::cin.read(b,1)||(b[0]!=1&&b[0]!=2))return 3;std::cout.write(b,1).flush();}
else if(mode=="observe"){if(!std::cin.read(b,3)||(b[0]!=1&&b[0]!=2&&b[0]!=4))return 4;std::cout.write(b,3).flush();}
else{return 5;}return std::cout?0:6;}
