// Offline gray reference views. Never used to condition conditional sampling.
#include "layer_io.hpp"
#include <charconv>
#include <iostream>
#include <map>

using namespace layer;

int main(int argc, char** argv) try {
    check(argc == 4 || argc == 5,
          "genesis-inspect triangles INPUT.f32 NEW_DIR | field INPUT.f32 NEW_DIR SIDE");
    std::string mode = argv[1];
    Mesh mesh;
    Json::Value info;
    info["source"] = mode;
    Stage stage(argv[3]);
    if (mode == "triangles" && argc == 4) {
        auto bytes = fs::file_size(argv[2]);
        check(bytes && bytes % 36 == 0 && bytes <= 36*1000000, "triangle budget or size");
        auto raw = read<float>(argv[2], bytes/4);
        std::map<Vec,int> index;
        for (size_t i=0; i<raw.size(); i+=9) {
            std::array<int,3> face{};
            for (int j=0; j<3; ++j) {
                Vec v{};
                for (int k=0; k<3; ++k) {
                    v[k] = raw[i+j*3+k];
                    check(std::abs(v[k]) <= 1., "reference is not normalized");
                }
                auto [it, added] = index.emplace(v, int(mesh.points.size()));
                if (added) mesh.points.push_back(v);
                face[j] = it->second;
            }
            mesh.faces.push_back(face);
        }
    } else if (mode == "field" && argc == 5) {
        std::string value = argv[4];
        int side = 0;
        auto [end, ec] = std::from_chars(value.data(), value.data()+value.size(), side);
        check(ec == std::errc{} && end == value.data()+value.size() && side>=8 && side<=192, "side");
        auto field = read<float>(argv[2],size_t(side)*side*side);
        for (float& d : field) {
            check(std::isfinite(d), "non-finite field");
            if (std::abs(d)<1.e-5f) d = d<0 ? -1.e-5f : 1.e-5f;
        }
        mesh = extractDepth(field, side);
        validate(mesh);
        info["side"] = side;
    } else throw std::invalid_argument("invalid mode or arguments");
    writeMesh(stage.path, mesh, info, true);
    report(stage.path, info);
    stage.commit();
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
