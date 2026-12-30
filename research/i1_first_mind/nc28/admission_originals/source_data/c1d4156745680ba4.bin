#pragma once
#include "../world/bore.hpp"
#include "../runtime/pin_envelope.hpp"
#include <QtWidgets>

namespace sandbox {
// Read-only, axial projection of the actual triangles. Only the ideal pin
// envelope changes. Rendering pixels are never used to decide clearance.
class SweepDialog final:public QDialog {
    Sweep geometry;
    QPixmap projection{500,500};
    QLabel *plot=new QLabel,*status=new QLabel,*metrics=new QLabel;
    QLabel *bound=new QLabel;
    QSpinBox *radius=new QSpinBox,*gap=new QSpinBox;
    QPushButton *reset=new QPushButton("恢復原條件");
    Fit current=Fit::contact;
    static constexpr double pixels=75;
    void refresh(){
        const double r=radius->value()/100.,g=gap->value()/100.;
        const double mm=geometry.pitch*1000;
        auto result=geometry.assess(r*geometry.pitch,g*geometry.pitch);
        current=result.fit;
        QString color=current==Fit::pass?"#74e5bd":current==Fit::clearance?"#ffbe65":"#ff8989";
        status->setStyleSheet("font-size:21px;font-weight:bold;color:"+color);
        status->setText(current==Fit::pass?"理想圓銷通過":
                       current==Fit::clearance?"拒絕  /  徑向間隙不足":"拒絕  /  接觸或干涉");
        metrics->setText(QString("銷半徑     %1 mm\n要求間隙  %2 mm\n實際餘隙  %3 mm\n額外裕度  %4 mm")
            .arg(r*mm,0,'f',3).arg(g*mm,0,'f',3).arg(result.freeGap*1000,0,'f',3)
            .arg(result.margin*1000,0,'f',3));
        QStringList margins;
        for(int n:{48,96,192}){
            double slack=geometry.capacity-sections::outerRadius(r+g,n)*geometry.pitch;
            margins<<QString("%1 邊    %2 mm    %3").arg(n).arg(slack*1000,0,'f',4)
                .arg(slack>1e-10?"全方向有餘裕":"無法保證");
        }
        bound->setText("量規頂點最壞方向裕度（僅估算）\n"+margins.join("\n"));
        auto image=projection.copy();
        QPainter painter(&image);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.translate(250,250);
        painter.setPen(QPen(QColor("#ffb557"),2));
        painter.setBrush(QColor(255,181,87,100));
        painter.drawEllipse(QPointF(),r*pixels,r*pixels);
        painter.setPen(QPen(Qt::white,2,Qt::DashLine));
        painter.setBrush(Qt::NoBrush);
        painter.drawEllipse(QPointF(),(r+g)*pixels,(r+g)*pixels);
        painter.drawLine(-5,0,5,0);painter.drawLine(0,-5,0,5);
        painter.end();
        plot->setPixmap(image);
    }
public:
    SweepDialog(QWidget* parent,const Bore& bore,QString id):QDialog(parent),geometry(bore.sweep){
        setWindowTitle("GENESIS Studio  /  共軸掃掠");
        projection.fill(QColor("#192632"));
        QPainter painter(&projection);
        painter.translate(250,250);
        painter.setPen(Qt::NoPen);
        painter.setBrush(QColor("#32888f"));
        for(auto f:bore.body.faces){
            QPointF tri[3];
            for(int i=0;i<3;++i){
                auto& p=bore.body.points[f[i]];
                tri[i]={(p[0]*bore.scale-geometry.axisX)*pixels/geometry.pitch,
                        (geometry.axisY-p[1]*bore.scale)*pixels/geometry.pitch};
            }
            painter.drawPolygon(tri,3);
        }
        painter.end();
        auto layout=new QHBoxLayout(this);
        layout->setContentsMargins(18,18,18,18);
        layout->setSpacing(20);
        layout->addWidget(plot);
        auto panel=new QVBoxLayout;
        layout->addLayout(panel);
        auto title=new QLabel("WF2   /   "+id+"    ·    掃掠診斷");
        title->setStyleSheet("font-size:19px;color:#76dfda;font-weight:bold;");
        panel->addWidget(title);
        panel->addWidget(new QLabel(QString("沿 Z 軸投影    ·    孔軸至最近表面 %1 mm\n青色套筒    橘色圓銷    白虛線含間隙")
            .arg(1000*geometry.capacity,0,'f',3)));
        panel->addWidget(new QLabel(QString("單位為網格間距的百分比，100% = %1 mm").arg(1000*geometry.pitch,0,'f',3)));
        auto form=new QFormLayout;
        panel->addLayout(form);
        radius->setRange(10,300);
        gap->setRange(0,50);
        form->addRow("銷半徑",radius);
        form->addRow("要求間隙",gap);
        for(auto spin:{radius,gap}){
            spin->setSuffix(" %");
            spin->setStyleSheet("padding:6px;background:#254054;");
            connect(spin,qOverload<int>(&QSpinBox::valueChanged),this,[this]{refresh();});
        }
        panel->addWidget(metrics);
        panel->addWidget(status);
        panel->addWidget(bound);
        panel->addWidget(reset);
        panel->addWidget(new QLabel("隔離預覽    ·    不更改世界或原軸銷\n僅限共軸直線，不計算碰撞反力"));
        auto pin=bore.request["pin"].toObject();
        connect(reset,&QPushButton::clicked,this,[this,pin]{
            radius->setValue(qRound(100*pin["radius"].toDouble()));
            gap->setValue(qRound(100*pin["gap"].toDouble()));
            refresh();
        });
        reset->click();
    }
    void check(const QString& path){
        require(current==Fit::pass,"initial sweep");
        radius->setValue(115);
        require(bound->text().contains("192 邊"),"missing gauge bounds");
        require(grab().save(path+".gauge.png"),"gauge capture");
        radius->setValue(100);
        gap->setValue(25);
        require(current==Fit::clearance,"gap rejection");
        require(grab().save(path+".sweep.png"),"sweep capture");
        radius->setValue(300);
        require(current==Fit::contact,"interference rejection");
        reset->click();
        require(current==Fit::pass,"reset sweep");
    }
};
}
