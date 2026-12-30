#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace sandbox {
// One metre reference bar. Coordinates are scaled by 1e6 for numerical range:
// u = 1e6 / H_MPa, v = Y_MPa * u. After unloading r_um=max(0,s_MPa*u-v).
class AxialInverse {
    struct Point { double u, v; };
    std::vector<Point> region{{25,4500},{100,18000},{100,31000},{25,7750}};

    template<class F>
    static void clip(std::vector<Point>& polygon, F distance){
        std::vector<Point> out;
        auto a=polygon.back();
        double da=distance(a);
        for(auto b:polygon){
            double db=distance(b);
            if((da>0)!=(db>0)){
                double t=da/(da-db);
                out.push_back({a.u+t*(b.u-a.u),a.v+t*(b.v-a.v)});
            }
            if(db<=0)out.push_back(b);
            a=b;
            da=db;
        }
        if(out.empty())throw std::domain_error("inconsistent unloading measurements");
        polygon.swap(out);
    }
    static void check(double load){
        if(!(load>0 && load<=317))throw std::invalid_argument("invalid peak MPa");
    }
public:
    struct Range {
        double low,high;
        double width() const {return high-low;}
    };
    template<class F>
    Range bounds(F value) const {
        Range result{value(region.front()),value(region.front())};
        for(auto p:region){
            result.low=std::min(result.low,value(p));
            result.high=std::max(result.high,value(p));
        }
        return result;
    }
    Range yieldMPa() const {return bounds([](Point p){return p.v/p.u;});}
    Range hardeningGPa() const {return bounds([](Point p){return 1000/p.u;});}
    Range predictUm(double load) const {
        check(load);
        return bounds([=](Point p){return std::max(0.,load*p.u-p.v);});
    }
    void observe(double load,double residualUm,double errorUm){
        check(load);
        double lo=residualUm-errorUm, hi=residualUm+errorUm;
        if(errorUm<0 || !std::isfinite(lo) || !std::isfinite(hi))
            throw std::invalid_argument("invalid unloading interval");
        if(hi<0)throw std::domain_error("negative unloading interval");
        auto next=region;
        clip(next,[=](Point p){return load*p.u-p.v-hi;});
        if(lo>0)clip(next,[=](Point p){return lo-load*p.u+p.v;});
        region.swap(next);
    }
    double nextLoad(const std::vector<double>& remaining) const {
        if(remaining.empty())throw std::invalid_argument("no available loads");
        double best=0,width=-1;
        for(double load:remaining){
            double w=predictUm(load).width();
            if(w>width+1e-9 || (std::abs(w-width)<=1e-9 && load<best)){
                best=load;
                width=w;
            }
        }
        return best;
    }
};
}
