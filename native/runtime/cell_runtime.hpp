#pragma once
#include "runtime.hpp"

namespace layer {
struct Options {
    fs::path model, lock, restore;
    int side=24, iterations=0, fit=0;
    bool gate=false, fitPreserve=false, hidden=false;
    int orientations=1, maxCells=23*23*23, maxFaces=500000, stride=1, threads=2;
    bool preserve=true, dump=true, prior70=false;
};

// The caller owns the staging directory. A guarded rejection returns the exact
// supplied mesh, if any, without publishing a mismatched sparse field.
Mesh candidate(const Field& coarse, const Options& opts, const fs::path& stage,
               Json::Value& log, const Mesh* original=nullptr);
} // namespace layer
