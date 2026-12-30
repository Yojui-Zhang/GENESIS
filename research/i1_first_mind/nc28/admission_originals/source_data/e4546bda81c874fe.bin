#pragma once
#include "details.hpp"

namespace outfit {
struct Create {
    fs::path model,world,rig="configs/outfit_rig.json",spec;
    Source design;
    string owner="aster",prompt;
    int threads=2,seed=17,steps=20,refine=8;
    float guidance=1.5f;
};
struct Outfit {
    Pieces pieces;
    JsonV state;
};
JsonV validateItem(const JsonV& input,const JsonV& rig,const JsonV& model);
void equip(Outfit&,Models&,const JsonV& item,FieldResult* design=nullptr);
Outfit generate(Models&,const Create&,const fs::path& dir);
void create(const Create&);
void apply(const fs::path& model,const fs::path& world,const fs::path& event);
void verifyHistory(const fs::path& world);
int wardrobeCommand(int argc,char** argv);
} // namespace outfit
