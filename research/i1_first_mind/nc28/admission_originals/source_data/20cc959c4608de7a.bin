#pragma once
#include "bore.hpp"
#include <boost/geometry.hpp>
namespace bg=boost::geometry;

static double reference(const Mesh& mesh,double x,double y){
    using Point=bg::model::d2::point_xy<double>;
    double best=INFINITY;
    for(auto face:mesh.faces){
        bg::model::polygon<Point> tri;
        for(int i:face)tri.outer().emplace_back(mesh.points[i][0],mesh.points[i][1]);
        bg::correct(tri);
        best=std::min(best,bg::distance(Point(x,y),tri));
    }
    return best;
}
