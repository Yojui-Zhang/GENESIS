#pragma once
#include "view.hpp"
#include "../world/elastic3.hpp"

namespace sandbox {
class PullWindow final:public QWidget {
    Bore bore;
    View *left=new View,*right=new View;
    QSlider* seek=new QSlider(Qt::Horizontal);
    QCheckBox* amplify=new QCheckBox("位移 ×5000");
    QLabel* stats=new QLabel;
    elastic3::Vector surface;
    double force,energy,peak=0;

    void refresh(){
        double level=1-std::abs(seek->value()-60)/60.;
        double gain=amplify->isChecked()?5000:1;
        Mesh mesh=bore.body;
        for(size_t i=0;i<surface.size();i++)
            elastic3::add(mesh.points[i],surface[i],gain*level/.1);
        right->load(std::move(mesh),{},QString(),true);
        right->displacements(bore.body,.1/(gain*peak));
        stats->setText(QString("%1   %2%     每端位移 %3 μm     正端反力 %4 N     儲能 %5 mJ     表面最大位移 %6 μm")
            .arg(seek->value()<=60?"拉伸":"卸載").arg(qRound(100*level))
            .arg(level,0,'f',3).arg(force*level,0,'f',2)
            .arg(1000*energy*level*level,0,'f',4).arg(1e6*peak*level,0,'f',3));
    }
public:
    PullWindow(QJsonObject row,QString folder,bool capture):bore(row,.1,7800){
        auto v=solid::Builder().build(bore.body);
        solid::audit(v,bore.body);
        background::Grid g(v,true,.1);
        elastic3::Pull p(v,g,elastic3::assemble(v,g),bore.body.points.size());
        surface=std::move(p.surface);
        for(auto d:surface)peak=std::max(peak,std::sqrt(layer::dot(d,d)));
        require(peak>0 && std::isfinite(peak),"invalid displacement");
        force=p.force;energy=p.result.energy;
        setWindowTitle("GENESIS Studio · WF3b");
        resize(1120,720);
        setStyleSheet("QWidget{background:#132132;color:#daeaf2;font-size:16px} QLabel{padding:6px}");
        auto layout=new QGridLayout(this);
        layout->setRowStretch(2,1);layout->setColumnStretch(0,1);layout->setColumnStretch(1,1);
        layout->addWidget(new QLabel("GENESIS   /   WF3b      "+row["id"].toString()+"      Y 軸夾持     合成線彈性     E = 200 GPa     ν = 0.30     唯讀"),0,0,1,2);
        layout->addWidget(new QLabel("原件     拖曳旋轉 · 滾輪縮放"),1,0);
        layout->addWidget(new QLabel(QString("位移量     藍灰 0 → 橙 %1 μm     非應力").arg(1e6*peak,0,'f',3)),1,1);
        layout->addWidget(left,2,0);layout->addWidget(right,2,1);
        layout->addWidget(stats,3,0,1,2);
        layout->addWidget(seek,4,0,1,2);
        layout->addWidget(new QLabel("起點零載 → 中點峰值 → 終點卸載     放大僅供觀察"),5,0);
        layout->addWidget(amplify,5,1);
        left->load(bore.body,{},QString(),true);
        left->link(right);right->link(left);right->mode=3;
        left->camera(5,62,1.85);
        amplify->setChecked(true);seek->setRange(0,120);
        connect(seek,&QSlider::valueChanged,this,&PullWindow::refresh);
        connect(amplify,&QCheckBox::toggled,this,&PullWindow::refresh);
        seek->setValue(60);
        if(capture)QTimer::singleShot(350,this,[this,folder]{
            seek->setValue(120);amplify->setChecked(false);
            seek->setValue(60);amplify->setChecked(true);
            QFile out(folder+"/pull.png");
            qApp->exit(out.open(QIODevice::WriteOnly|QIODevice::NewOnly) && grab().save(&out,"PNG")?0:1);
        });
    }
};
}
