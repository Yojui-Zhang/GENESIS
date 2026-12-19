#pragma once
#include <array>
#include <filesystem>
#include <vector>
#include <string>
#include <jsoncpp/json/json.h>

using Field = std::vector<float>;
using Vec = std::array<double,3>;
namespace fs = std::filesystem;
struct Mesh {
    std::vector<Vec> points;
    std::vector<std::array<int,3>> faces;
};
struct Request {
#ifdef GENESIS_REFINE_PROBE
    std::string probe="baseline";
#endif
    fs::path model, out, lock, storyboard;
    std::string prompt, material="matte ceramic", action;
    int frames=1;
    int steps=32, iterations=4, size=512, views=4, threads=2;
    unsigned seed=42;
    bool heun=false, gray=false, slopeOffset=false;
    float guidance=1.f, isoOffset=0.f;
};
std::vector<int> topology(const Mesh&);
Mesh extract(const Field&,int);
Mesh extractDepth(const Field&,int,int maxFaces=500000);
struct Scene { Field maps; int width=0; std::vector<std::array<float,6>> poses; };
Scene plan(const Mesh&,const Request&,Json::Value&);
void render(const Mesh&,const Scene&,const Request&);
Field infer(const Request&,Json::Value&,Mesh&);
