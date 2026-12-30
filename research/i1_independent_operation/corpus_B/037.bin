#pragma once
#include "../world/background.hpp"
#include <QtWidgets>

namespace sandbox {
// Read-only projections. Defect markers show all depths, not just the cut plane.
struct SolidMap {
    solid::Volume volume;
    solid::Audit report;
    background::Grid basis;
    Vec lo,hi;
    explicit SolidMap(const Mesh& source):volume(solid::Builder().build(source)),
        report(solid::audit(volume,source)),basis(volume),lo(source.points.front()),hi(lo){
        for(auto p:source.points)for(int k=0;k<3;k++){
            lo[k]=std::min(lo[k],p[k]);hi[k]=std::max(hi[k],p[k]);
        }
    }
    QPixmap render(int tick,bool wire,bool mark,bool support) const {
        QPixmap image(560,520);
        image.fill(QColor("#151f2b"));
        QPainter painter(&image);
        double z=lo[2]+(hi[2]-lo[2])*tick/120.;
        double pixels=420/std::max(hi[0]-lo[0],hi[1]-lo[1]);
        auto project=[&](Vec v){
            return QPointF(280+pixels*(v[0]-(lo[0]+hi[0])*.5),224-pixels*(v[1]-(lo[1]+hi[1])*.5));
        };
        painter.setPen(QPen(wire?QColor("#234854"):QColor("#54bdb5"),.6));
        painter.setBrush(QColor("#54bdb5"));
        for(size_t index=0;index<volume.cells.size();index++){
            auto t=volume.cells[index];
            QPolygonF polygon;
            for(int j=0;j<4;j++)for(int k=0;k<j;k++){
                auto a=volume.points[t[j]],b=volume.points[t[k]];
                if((a[2]<z)==(b[2]<z))continue;
                polygon<<project(a)+(project(b)-project(a))*((z-a[2])/(b[2]-a[2]));
            }
            if(polygon.size()<3)continue;
            // K4 edge enumeration emits opposite diagonals in the quad case.
            if(polygon.size()==4)std::swap(polygon[2],polygon[3]);
            if(support){
                const auto& piece=basis.pieces[basis.owner[index]];
                bool extended=std::any_of(piece.nodes.begin(),piece.nodes.end(),
                    [&](int i){return basis.weights[i].size()>1;});
                QColor fill(extended?"#ffae58":piece.fraction<.1?"#b994ee":"#54bdb5");
                painter.setBrush(fill);painter.setPen(fill);
            }
            painter.drawPolygon(polygon);
        }
        if(support){
            // Clip the overlay to grid cells intersecting the chosen height.
            painter.setBrush(Qt::NoBrush);
            painter.setPen(QColor("#34505e"));
            int level=int(std::floor((z+1)*34.5));
            if(wire)for(const auto& piece:basis.pieces)if(piece.base[2]==level){
                auto a=background::position(piece.base);
                auto b=background::position(background::corner(piece.base,3));
                for(int d=0;d<3;d++){a[d]*=10;b[d]*=10;}
                painter.drawRect(QRectF(project(a),project(b)).normalized());
            }
            // The supported corner can be outside the solid. Show both bounding
            // grid planes of the current layer, even for subpixel fragments.
            painter.setPen(Qt::NoPen);
            painter.setBrush(QColor("#ffae58"));
            for(size_t i=0;i<basis.nodes.size();i++){
                auto node=basis.nodes[i];
                if(basis.weights[i].size()==1 || node[2]<level || node[2]>level+1)continue;
                auto v=background::position(node);
                for(auto& x:v)x*=10;
                painter.drawEllipse(project(v),2.4,2.4);
            }
            painter.setPen(Qt::white);
            painter.drawText(14,470,QString("Z = %1 mm   /   橘點  本層上下延拓節點    紫色  小切格未延拓").arg(z*100,0,'f',2));
            painter.drawText(14,500,QString("全件   %1 個節點   ·   %2 個延拓   ·   最遠支撐 %3 格")
                             .arg(basis.nodes.size()).arg(basis.constrained).arg(basis.maxDepth));
            painter.end();
            return image;
        }
        if(mark){
            painter.setRenderHint(QPainter::Antialiasing);
            painter.setPen(QPen(QColor("#ffcb74"),1.2));
            painter.setBrush(QColor(244,76,44,180));
            for(int i:report.thin){
                QPointF p;
                for(int j:volume.cells[i])p+=project(volume.points[j])*.25;
                painter.drawEllipse(p,4.,4.);
            }
        }
        painter.setPen(Qt::white);
        painter.drawText(14,472,QString("Z = %1 mm    /    %2").arg(z*100,0,'f',2)
                         .arg(mark?"橘點為全部深度的劣質單元中心投影":"只顯示目前切面"));
        painter.drawText(14,502,QString("最小 q  %1      •      q < 0.01    %2 / %3")
                         .arg(report.minQuality,0,'g',4).arg(report.thin.size()).arg(volume.cells.size()));
        painter.end();
        return image;
    }
};
}
