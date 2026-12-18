#pragma once
#include "models.hpp"
#include "../contact.hpp"
namespace outfit {
struct Collider {
    Mesh mesh;
    Field sdf;
    string source;
};
Collider readCollider(const fs::path& dir,int n);
struct Drape {
    float iso=.49f;
    double gap=.004;
    double push=.004;
    int smooth=6;
    int refinements=0;
    bool local=false;
    double regularize=0;
    int minFaces=40;
    int maxFaces=600000;
};
Mesh extractDrape(const Field& prediction,int n,const Drape&,const Field& obstacle,JsonV& trace);
Mesh refineDrape(Mesh candidate,const Field& prediction,int n,const Drape&,const Collider&,JsonV&);
Field visualHull(const Field& views,int n);
void append(Mesh& all,const Mesh& part,JsonV data,JsonV& links);
JsonV auditDrape(const Mesh&,const Collider&);
void saveRaw(const fs::path& path,const Field& values);
} // namespace outfit
