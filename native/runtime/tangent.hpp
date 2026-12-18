#pragma once
#include "sparse_cells.hpp"
#include <vtkCellArray.h>
#include <vtkCellLocator.h>
#include <vtkGenericCell.h>
#include <vtkNew.h>
#include <vtkPoints.h>
#include <vtkPolyData.h>

namespace layer {
struct Contact {
    Vec surface;
    Vec normal;
    double error;
    double weight;
};
struct Residuals {
    std::vector<Contact> contacts;
    double mean=0;
};

inline double maxSlope(const Field& coarse,const Layout& grid) {
    double maximum=0;
    for(int i=0;i<int(coarse.size());++i){
        auto p=coord(i,grid.side);
        for(int d=0;d<3;++d) if(p[d]<grid.side-1){
            auto q=p;
            ++q[d];
            maximum=std::max(maximum,double(std::abs(coarse[flat(q,grid.side)]-coarse[i])/grid.dx));
        }
    }
    return maximum;
}

inline Residuals measureRadii(const Mesh& mesh,const Field& coarse,const Layout& grid) {
    vtkNew<vtkPoints> pts;
    pts->SetDataTypeToDouble();
    for(const auto& v:mesh.points) pts->InsertNextPoint(v.data());
    vtkNew<vtkCellArray> polys;
    for(const auto& face:mesh.faces){
        vtkIdType ids[]={face[0],face[1],face[2]};
        polys->InsertNextCell(3,ids);
    }
    vtkNew<vtkPolyData> geometry;
    geometry->SetPoints(pts.GetPointer());
    geometry->SetPolys(polys.GetPointer());
    vtkNew<vtkCellLocator> locator;
    locator->SetDataSet(geometry.GetPointer());
    locator->BuildLocator();
    vtkNew<vtkGenericCell> hit;
    Residuals result;
    double denom=0;
    for(int id=0;id<int(coarse.size());++id){
        double r=std::abs(coarse[id])/grid.dx;
        if(r>2.25) continue;
        const auto p=coord(id,grid.side);
        Vec origin{},nearest{};
        for(int d=0;d<3;++d) origin[d]=2.*p[d]/grid.cells-1.;
        vtkIdType cell=-1;
        double d2=0;
        int sub=0;
        locator->FindClosestPoint(origin.data(),nearest.data(),hit.GetPointer(),cell,sub,d2);
        check(cell>=0 && d2>=0 && std::isfinite(d2),"invalid closest point");
        double length=std::sqrt(d2);
        double sign=coarse[id]<0?-1.:1.;
        double residual=sign*(r-length/grid.dx);
        double w=1./(1.+r*r);
        result.mean+=w*std::abs(residual);
        denom+=w;
        if(length<1e-8) continue;
        Vec normal{};
        for(int d=0;d<3;++d) {
            normal[d]=sign*(origin[d]-nearest[d])/length;
            nearest[d]=(nearest[d]+1.)*(grid.cells*.5);
        }
        result.contacts.push_back({nearest,normal,std::clamp(residual,-.35,.35),w});
    }
    check(denom>0,"no near-surface metric anchors");
    result.mean/=denom;
    return result;
}

struct Splat {
    float weight[WIDTH]{};
    float value[WIDTH]{};
};

inline std::vector<Splat> corrections(const Grid& grid,const Residuals& residual) {
    // Spread each tangency mismatch only near its witness, favouring points
    // in the same tangent plane and with the same normal orientation.
    constexpr double radius=.78;
    std::vector<Splat> data(grid.blocks.size());
    for(const auto& contact:residual.contacts){
        const Vec& q=contact.surface;
        I3 lo{},hi{};
        for(int d=0;d<3;++d){
            lo[d]=std::max(0,int(std::floor(q[d]-radius)));
            hi[d]=std::min(grid.cells-1,int(std::floor(q[d]+radius)));
        }
        for(int x=lo[0];x<=hi[0];++x)
        for(int y=lo[1];y<=hi[1];++y)
        for(int z=lo[2];z<=hi[2];++z){
            int index=grid.index[flat({x,y,z},grid.cells)];
            if(index<0 || grid.blocks[index].locked) continue;
            const auto& block=grid.blocks[index];
            auto& entries=data[index];
            I3 low{},high{};
            for(int d=0;d<3;++d){
                low[d]=std::max(0,int(std::ceil((q[d]-radius-block.cell[d])*FACTOR)));
                high[d]=std::min(FACTOR,int(std::floor((q[d]+radius-block.cell[d])*FACTOR)));
            }
            for(int i=low[0];i<=high[0];++i)
            for(int j=low[1];j<=high[1];++j)
            for(int k=low[2];k<=high[2];++k){
                Vec delta={x+i/double(FACTOR)-q[0],y+j/double(FACTOR)-q[1],z+k/double(FACTOR)-q[2]};
                double d2=dot(delta,delta);
                if(d2>=radius*radius) continue;
                double h=dot(delta,contact.normal);
                double weight=1.-d2/(radius*radius)-5.*h*h;
                if(weight<=0) continue;
                const I3 p{i,j,k};
                int node=flat(p,W);
                if(std::abs(block.values[node])>.55*grid.dx) continue;
                Vec grad{};
                for(int d=0;d<3;++d){
                    I3 a=p,b=p;
                    if(a[d]>0) --a[d];
                    if(b[d]<FACTOR) ++b[d];
                    grad[d]=(block.values[flat(b,W)]-block.values[flat(a,W)])/(b[d]-a[d]);
                }
                double alignment=dot(grad,contact.normal);
                if(alignment<=0) continue;
                weight=weight*weight*contact.weight*alignment*alignment/(dot(grad,grad)+1.e-10);
                entries.weight[node]+=float(weight);
                entries.value[node]+=float(weight*contact.error);
            }
        }
    }
    return data;
}

inline void applyCorrection(Grid& candidate,const std::vector<Splat>& splats,double gain) {
    for(size_t j=0;j<candidate.blocks.size();++j){
        auto& block=candidate.blocks[j];
        const auto& a=splats[j];
        for(int i=0;i<WIDTH;++i) {
            auto& v=block.values[i];
            const float band=std::max(0.f,1-std::abs(v)/(.55f*candidate.dx));
            v+=float(gain*candidate.dx)*band*a.value[i]/(a.weight[i]+.12f);
        }
    }
    candidate.merge();
}

inline void fitAnchors(Grid& grid,Mesh& mesh,const Field& prior,int steps,int stride,
                       int limit,bool preserve,bool locks,Json::Value& log) {
    const double slope=maxSlope(prior,grid);
    log["max_slope"]=slope;
    if(slope>1.08) {
        log["fit_skipped"]="non-metric input";
        return;
    }
    auto score=measureRadii(mesh,prior,grid);
    log["radius_mae"]=score.mean;
    const auto original=topology(mesh);
    for(int step=1;step<=steps;++step){
        auto data=corrections(grid,score);
        bool accepted=false;
        for(double gain:{.8,.4,.2}){
            Grid proposal=grid;
            applyCorrection(proposal,data,gain);
            constrain(proposal,prior,locks);
            Json::Value entry;
            entry["iteration"]=step;
            entry["gain"]=gain;
            entry["before"]=score.mean;
            try {
                Mesh next=surface(proposal,stride,limit);
                if(preserve && topology(next)!=original) throw std::domain_error("fit topology change");
                auto proposed=measureRadii(next,prior,grid);
                entry["after"]=proposed.mean;
                if(proposed.mean+1.e-9<score.mean){
                    grid=std::move(proposal);
                    mesh=std::move(next);
                    score=std::move(proposed);
                    accepted=true;
                } else entry["reason"]="no reduction";
            } catch(const std::domain_error& e){entry["reason"]=e.what();}
            entry["accepted"]=accepted;
            log["fit_history"].append(entry);
            if(accepted) break;
        }
        if(!accepted) break;
    }
    log["fit_mae"]=score.mean;
}
} // namespace layer
