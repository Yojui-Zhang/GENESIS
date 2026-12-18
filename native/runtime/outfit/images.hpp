#pragma once
#include "models.hpp"

namespace outfit {
struct Source {
    fs::path front,side,back,sheet,palette;
    bool present()const{return !front.empty() || !sheet.empty();}
};
struct Design {
    string color;
    Field views;
    JsonV pieces{Json::arrayValue};
};
Design readDesign(const Source&,int,JsonV&);
void writePng(const fs::path&,const std::vector<unsigned char>&,int,int,bool alpha=false);
void writeViews(const fs::path&,const Field&,int);
std::array<int,3> rgb(const string&);
string hex(int r,int g,int b);
} // namespace outfit
