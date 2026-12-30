#pragma once
#include "drape.hpp"
#include "images.hpp"
#include <map>

namespace outfit {
using RGB=std::array<float,3>;
struct Part {
    JsonV link;
    Mesh rest;
    std::vector<RGB> colors; // sRGB, one per vertex, independent of pose
};
using Pieces=std::vector<Part>;
struct Sample {
    Mesh mesh;
    std::vector<RGB> colors;
    JsonV info;
};
struct Axis {
    Vec origin,u,v,w;
    Axis(Vec center,Vec direction,Vec reference={1.,0.,0.});
    Vec point(double x,double y,double z) const;
};
struct Ring {
    double h,rx,ry,cy=0.,cx=0.;
    int paint=0;
};
using Profile=std::vector<Ring>;
using Palette=std::vector<RGB>;

RGB paint(const string& hexColor);
RGB tint(RGB c,float amount);
RGB blend(RGB a,RGB b,double t);
void loft(Part& part,const Axis&,const Profile&,const Palette&,int sectors=48,bool hollow=false,double power=1.);
void gem(Part&,const Axis&,Vec radii,RGB,int sectors=24);
void requireKeys(const JsonV& value,std::initializer_list<string> allowed);
string identifier(const JsonV& value);
double bounded(const JsonV& value,double lo,double hi);
string digest(const void* data,size_t bytes);
string digest(const JsonV& data);
string shapeDigest(const Mesh& mesh);
void finalize(Part&);
Sample pose(const Pieces&,const JsonV& controls);
Pieces readRig(const JsonV& rig);
void addObstacle(Field& distances,const Mesh&,int side,double slack);
string fileDigest(const fs::path&,size_t limit=256ull<<20);
struct ClearanceError:std::runtime_error {
    int code;
    explicit ClearanceError(const JsonV& report);
};
void checkPose(Sample&,const contact::Options& opt={});
void saveSample(const fs::path& dir,Sample&);
} // namespace outfit
