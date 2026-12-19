#pragma once
#include "runtime.hpp"

// All queries use the final triangles. Rigid motion is linear in each hinge
// angle, not a linear interpolation of endpoint vertices.
namespace contact {
struct Options {
    int subdivisions = 12;
    int max_probes = 4096;
    long long max_tests = 80000000;
    int max_samples = 128;
    double clearance = 0;   // required gap in native mesh units, inclusive contact allowed at zero
    bool sweep = false;
    bool sheetSelf = false;
    Json::Value start{Json::objectValue};
};
Json::Value audit(const Mesh&,const Json::Value& asset,const Options& = {});
// Two-sided gap. Optional self checks exclude faces sharing any vertex.
Json::Value sheetAudit(const Mesh& start,const Mesh& end,const Json::Value& asset,const Options&);
bool passed(const Json::Value&);
} // namespace contact
