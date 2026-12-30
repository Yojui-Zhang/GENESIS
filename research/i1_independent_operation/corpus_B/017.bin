#pragma once
#include "view.hpp"
#include "solid_map.hpp"
#include "../world/section_elastic.hpp"

namespace sandbox {
class SectionWindow final:public QWidget {
    View* source=new View;
    QLabel *map=new QLabel,*stats=new QLabel,*load=new QLabel;
    QSlider *seek=new QSlider(Qt::Horizontal);
    QComboBox* cases=new QComboBox;
    QCheckBox* grid=new QCheckBox("網格");
    QCheckBox* magnify=new QCheckBox("位移 ×500");
    std::unique_ptr<section::Trial> trial;

    QCheckBox *solidMode=new QCheckBox("三維體積");
    QCheckBox *support=new QCheckBox("背景格");
    QCheckBox *markers=new QCheckBox("標出問題單元");
    QLabel *caption=new QLabel,*hint=new QLabel;
    std::unique_ptr<SolidMap> solidView;

    static QColor color(double mpa){
        // A shared MPa scale for all cases, including the unloaded state.
        const QColor ramp[]={"#173454","#246898","#25b6b0","#e4e490","#ff9145","#df3858"};
        double f=std::clamp(mpa/7.,0.,4.99999);
        int i=int(f);
        auto a=ramp[i],b=ramp[i+1];
        f-=i;
        return QColor::fromRgbF((1-f)*a.redF()+f*b.redF(),(1-f)*a.greenF()+f*b.greenF(),
                                (1-f)*a.blueF()+f*b.blueF());
    }
    void draw(){
        bool volume=solidMode->isChecked();
        support->setVisible(volume);
        markers->setVisible(volume && !support->isChecked());
        magnify->setVisible(!volume);
        if(volume){
            caption->setText("三維四面體網格    /    水平切面");
            hint->setText("拖動滑桿改變切面高度。標記可能重疊。此模式沒有施力或應力預測。");
            map->setPixmap(solidView->render(seek->value(),grid->isChecked(),markers->isChecked(),support->isChecked()));
            load->setText(QString("切面高度   %1 %").arg(100.*seek->value()/120,0,'f',1));
            stats->setText(QString("外殼逐面一致    |    表面相鄰劣質單元  %1    |    一次四面體求解  %2")
                           .arg(solidView->report.thinBoundary)
                           .arg(solidView->report.thin.empty()?"待驗證":"暫停"));
            if(support->isChecked()){
                caption->setText("位移背景格    /    水平切面");
                hint->setText("拖動滑桿掃描高度。顏色表示材料的支撐方式。孔壁自由受力與完整三維求解仍待驗證。");
                stats->setText("青色  一般支撐    |    小切格佔比門檻  10%    |    原表面保持不變    |    僅供離散診斷");
            }
            return;
        }
        caption->setText("Z = 0 試片    /    von Mises 應力  (MPa)");
        hint->setText("起點  0%     →     中點  100%     →     終點  0%       •       僅驗證二維線彈性回復，未計算整件三維強度");
        const auto& t=*trial;
        int tick=seek->value();
        double level=std::min(tick,120-tick)/60.;
        auto mesh=t.frame(level,t.proxyKey(level),section::E,section::scale,false);
        QPixmap image(560,520);
        image.fill(QColor("#151f2b"));
        QPainter p(&image);
        const int gain=magnify->isChecked()?500:1;
        QRectF bounds;
        for(auto v:t.points)bounds|=QRectF(v[0],v[1],1e-12,1e-12);
        auto center=bounds.center();
        double pixels=416/std::max(bounds.width(),bounds.height());
        auto point=[&](int i){
            auto v=t.points[i];
            for(int j=0;j<2;j++)v[j]+=gain*(mesh.points[i][j]-v[j]);
            return QPointF(280+pixels*(v[0]-center.x()),226-pixels*(v[1]-center.y()));
        };
        for(int i=0;i<int(mesh.faces.size());i++){
            auto f=mesh.faces[i];
            auto c=color(t.vm[i]*level/1e6);
            p.setBrush(c);
            p.setPen(QPen(grid->isChecked()?QColor("#213549"):c,1));
            QPolygonF polygon;
            polygon<<point(f[0])<<point(f[1])<<point(f[2]);
            p.drawPolygon(polygon);
        }
        p.setPen(Qt::white);
        for(int i=0;i<490;++i)p.fillRect(35+i,461,1,12,color(i/14.));
        for(int j=0;j<=5;j++)p.drawText(29+j*98,495,QString::number(j*7));
        p.end();map->setPixmap(image);
        load->setText(QString("%1    %2 %").arg(tick<=60?"載入":"卸載").arg(100*level,0,'f',1));
        stats->setText(QString("外圈應變  %1 με     |     單元峰值  %2 MPa     |     儲能  %3 mJ     |     全程間隙下界  %4 mm")
            .arg(1e6*section::strain*level,0,'f',1).arg(level*t.peak/1e6,0,'f',2)
            .arg(1e3*t.energy*level*level,0,'f',4).arg(1000*t.clearance,0,'f',3));
    }
    void select(){
        QString id=cases->currentText();
        auto next=std::make_unique<section::Trial>(id,256);
        for(auto row:samples())if(row.toObject()["id"].toString()==id){
            Bore b(row.toObject(),section::scale,7800);
            solidView=std::make_unique<SolidMap>(b.body);
            source->load(b.body,{},QString());
            source->camera(10,55,1.24);
        }
        trial=std::move(next);
        draw();
    }
public:
    SectionWindow(QString folder,bool capture){
        setWindowTitle("GENESIS Studio   /   WF3b");
        resize(1200,765);
        setStyleSheet("QWidget{background:#101923;color:#e7eff8;font-size:16px;} QComboBox{background:#254054;padding:9px;border-radius:5px;}");
        auto box=new QVBoxLayout(this);
        box->setContentsMargins(22,18,22,18);box->setSpacing(12);
        auto title=new QLabel("GENESIS   /   WF3b      •      G2 體積檢查與中截面試驗     |     合成尺度  0.1 m / unit");
        title->setStyleSheet("font-size:20px;color:#76dfda;font-weight:bold;");
        box->addWidget(title);
        cases->addItems({"17-flat-0","29-flat-0","43-flat-0"});
        auto controls=new QHBoxLayout;
        markers->setChecked(true);
        controls->addWidget(cases);controls->addWidget(solidMode);controls->addWidget(support);controls->addWidget(markers);controls->addWidget(magnify);controls->addWidget(grid);
        controls->addStretch();controls->addWidget(load);
        box->addLayout(controls);
        auto panels=new QGridLayout;
        panels->addWidget(new QLabel("G2 原件    /    僅供觀測，可旋轉及縮放"),0,0);
        panels->addWidget(caption,0,1);
        panels->addWidget(source,1,0);panels->addWidget(map,1,1);
        box->addLayout(panels,1);
        box->addWidget(stats);
        seek->setRange(0,120);seek->setValue(60);box->addWidget(seek);
        box->addWidget(hint);
        select();
        connect(cases,&QComboBox::currentTextChanged,this,[this]{select();});
        connect(seek,&QSlider::valueChanged,this,[this]{draw();});
        for(auto option:{grid,magnify,solidMode,markers,support})connect(option,&QCheckBox::toggled,this,[this]{draw();});
        if(capture)QTimer::singleShot(300,this,[this,folder]{
            for(int i=2;i>=0;--i){
                cases->setCurrentIndex(i);
                seek->setValue(0);grid->click();seek->setValue(120);grid->click();
                magnify->click();seek->setValue(60);magnify->click();
                solidMode->click();markers->click();seek->setValue(30);
                markers->click();support->click();seek->setValue(60);support->click();solidMode->click();
            }
            require(grab().save(folder+"/section.png"),"capture");
            solidMode->click();grid->click();
            require(grab().save(folder+"/solid.png"),"volume capture");
            support->click();seek->setValue(110);
            require(grab().save(folder+"/background.png"),"background capture");
            qApp->quit();
        });
    }
};
}
