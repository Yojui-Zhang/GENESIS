#pragma once
#include "layer_io.hpp"
#include <sstream>
#include <locale>

namespace layer {
inline Mesh parseMesh(std::istream& file,bool sheet=false) {
    file.imbue(std::locale::classic());
    Mesh mesh;
    std::string row;
    while(std::getline(file,row)){
        check(row.size()<256,"invalid OBJ row");
        std::istringstream s(row);
        char c;
        check(bool(s>>c),"empty row");
        if(c=='v') {
            Vec p;
            check(mesh.points.size()<5000000 && bool(s>>p[0]>>p[1]>>p[2]),"invalid vertex");
            for(auto x:p) check(std::abs(x)<=1.e6,"nonfinite vertex or scale");
            mesh.points.push_back(p);
        } else if(c=='f') {
            std::array<int,3> f;
            check(mesh.faces.size()<5000000 && bool(s>>f[0]>>f[1]>>f[2]),"invalid face");
            for(int& x:f) {
                check(x>0 && size_t(x)<=mesh.points.size(),"vertex index");
                --x;
            }
            mesh.faces.push_back(f);
        } else throw std::invalid_argument("expected a native triangulated asset");
        std::string extra;
        check(!(s>>extra),"extra OBJ columns");
    }
    check(file.eof(),"OBJ read failure");
    validate(mesh,sheet);
    return mesh;
}

inline Mesh loadMesh(const fs::path& path,bool sheet=false) {
    check(fs::is_regular_file(path) && !fs::is_symlink(path) && fs::file_size(path)<=512*1024*1024,"mesh budget");
    std::ifstream file(path);
    return parseMesh(file,sheet);
}
} // namespace layer
