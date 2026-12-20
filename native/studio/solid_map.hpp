#pragma once
#include "../world/solid.hpp"
#include <QtWidgets>

namespace sandbox {
// Read-only projections. Defect markers show all depths, not just the cut plane.
struct SolidMap {
    solid::Volume volume;
    solid::Audit report;
    Vec lo,hi;
    explicit SolidMap(const Mesh& source):volume(solid::Builder().build(source)),
        report(solid::audit(volume,source)),lo(source.points.front()),hi(lo){
        for(auto p:source.points)for(int k=0;k<3;k++){
            lo[k]=std::min(lo[k],p[k]);hi[k]=std::max(hi[k],p[k]);
        }
    }
    QPixmap render(int tick,bool wire,bool mark) const {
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
        for(auto t:volume.cells){
            QPolygonF polygon;
            for(int j=0;j<4;j++)for(int k=0;k<j;k++){
                auto a=volume.points[t[j]],b=volume.points[t[k]];
                if((a[2]<z)==(b[2]<z))continue;
                polygon<<project(a)+(project(b)-project(a))*((z-a[2])/(b[2]-a[2]));
            }
            if(polygon.size()<3)continue;
            // K4 edge enumeration emits opposite diagonals in the quad case.
            if(polygon.size()==4)std::swap(polygon[2],polygon[3]);
            painter.drawPolygon(polygon);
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
