#pragma once
#include "view.hpp"
#include "load_lab.hpp"
#include "../world/axial.hpp"

namespace sandbox {
class AxialWindow final:public QWidget {
    View *view=new View;
    QLabel *plot=new QLabel,*stats=new QLabel,*clock=new QLabel;
    QComboBox *cases=new QComboBox;
    QCheckBox *magnify=new QCheckBox("顯示位移 ×100");
    QPushButton *play=new QPushButton("播放");
    QSlider *seek=new QSlider(Qt::Horizontal);
    QTimer timer;
    std::vector<std::unique_ptr<AxialHistory>> runs;
    std::vector<Axial> frames; // Immutable observations from the selected history.
    void graph(int tick){
        QPixmap image(390,350);
        image.fill(QColor("#18222e"));
        QPainter p(&image);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(Qt::white);
        p.drawText(20,32,"名義應力  MPa");
        p.drawText(230,328,"實際伸長  mm");
        for(int j=0;j<=3;j++){
            p.setPen(QColor("#405263"));
            p.drawLine(50,275-70*j,360,275-70*j);
            p.setPen(Qt::white);
            p.drawText(12,280-70*j,QString::number(j*100));
        }
        for(int j=0;j<=5;j++)p.drawText(46+62*j,298,QString::number(j));
        auto xy=[&](int i){auto& s=frames[i];return QPointF(50+62000*s.strain(),275-.7e-6*s.stress);};
        for(int i=1;i<=tick;i++){
            p.setPen(QPen(QColor(i<=frames[i].hz?"#76dfda":"#ffb557"),3));
            p.drawLine(xy(i-1),xy(i));
        }
        p.setBrush(Qt::white);p.setPen(Qt::NoPen);p.drawEllipse(xy(tick),5,5);
        p.end();plot->setPixmap(image);
    }
    void draw(){
        int t=seek->value();
        const auto& s=frames.at(t);
        Mesh scene;
        int gain=magnify->isChecked()?100:1;
        auto bar=[&](double extension,double y){
            auto part=Axial::surface(gain*extension);
            int offset=scene.points.size();
            for(auto v:part.points){
                v[0]-=.73;v[1]+=y-.05;v[2]-=.05;
                scene.points.push_back(v);
            }
            for(auto f:part.faces){
                for(auto& i:f)i+=offset;
                scene.faces.push_back(f);
            }
        };
        bar(0,.34);bar(s.strain(),0);bar(s.plastic,-.34);
        view->load(std::move(scene),{},QString(),true);
        view->tint({.38,.85,.84},16);
        clock->setText(QString("%1 s   /   %2   ·   %3 MPa").arg(double(t)/s.hz,0,'f',3)
            .arg(t<=s.hz?"載入":"卸載").arg(s.stress/1e6,0,'f',2));
        stats->setText(QString("當下伸長  %1 mm     |     永久伸長  %2 mm     |     外功  %3 J     |     儲能  %4 J     |     耗散  %5 J")
            .arg(s.strain()*1000,0,'f',4).arg(s.plastic*1000,0,'f',4)
            .arg(s.work,0,'f',2).arg(s.stored(),0,'f',2).arg(s.loss(),0,'f',2));
        graph(t);
    }
    void stop(){timer.stop();play->setText("播放");}
    void select(int index){
        stop();
        frames.clear();
        for(int i=0;i<=120;++i)frames.push_back(runs.at(index)->observe(2,i));
        draw();
    }
public:
    AxialWindow(QString folder,bool capture){
        setWindowTitle("GENESIS Studio  /  WF3a");
        resize(1190,650);
        setStyleSheet("QWidget{background:#101923;color:#e7eff8;font-size:16px;} QPushButton,QComboBox{background:#254054;padding:9px;border-radius:5px;}");
        auto layout=new QVBoxLayout(this);
        layout->setContentsMargins(22,20,22,20);layout->setSpacing(16);
        auto title=new QLabel("GENESIS   /   WF3a      •      單軸拉伸與卸載     |     合成材料    1 m   ·   78 kg");
        title->setStyleSheet("color:#76dfda;font-size:20px;font-weight:bold;");
        layout->addWidget(title);
        auto controls=new QHBoxLayout;
        auto reset=new QPushButton("重設視角");
        auto lab=new QPushButton("材料反推");
        connect(lab,&QPushButton::clicked,this,[this]{stop(); LoadLab dialog(this); dialog.exec();});
        controls->addWidget(cases);controls->addWidget(magnify);controls->addWidget(reset);controls->addWidget(lab);controls->addStretch();controls->addWidget(clock);
        layout->addLayout(controls);
        layout->addWidget(new QLabel("由上至下     原始形狀   /   當下形狀   /   完全卸載後的形狀（橘）             曲線與數值使用實際尺寸"));
        auto scene=new QHBoxLayout;
        scene->addWidget(view,1);scene->addWidget(plot);
        layout->addLayout(scene,1);
        layout->addWidget(stats);
        auto timeline=new QHBoxLayout;
        timeline->addWidget(play);timeline->addWidget(seek);layout->addLayout(timeline);
        for(int load:{317,250,125,0,-1}){
            Axial root;
            root.rigid=load<0;root.peak=root.rigid?317e6:load*1e6;
            auto path=folder+QString("/cycle-%1.db").arg(load);
            auto h=std::make_unique<AxialHistory>(path,"bar",root);
            require(h->submit("cycle",1,1,120)==2 && h->head()==2,"unexpected cycle");
            runs.push_back(std::move(h));
            cases->addItem(root.rigid?"剛體對照   317 MPa":QString("合成測件   %1 MPa").arg(load));
        }
        magnify->setChecked(true);
        seek->setRange(0,120);seek->setValue(120);
        view->camera(0,78,1.18);select(0);
        connect(reset,&QPushButton::clicked,this,[this]{view->camera(0,78,1.18);});
        connect(cases,qOverload<int>(&QComboBox::currentIndexChanged),this,[this](int i){select(i);});
        connect(magnify,&QCheckBox::toggled,this,[this]{draw();});
        connect(seek,&QSlider::sliderPressed,this,[this]{stop();});
        connect(seek,&QSlider::valueChanged,this,[this]{draw();});
        connect(play,&QPushButton::clicked,this,[this]{
            if(timer.isActive()){stop();return;}
            if(seek->value()==120)seek->setValue(0);
            timer.start(33);play->setText("暫停");
        });
        connect(&timer,&QTimer::timeout,this,[this]{
            seek->setValue(seek->value()+1);
            if(seek->value()==120)stop();
        });
        if(capture)QTimer::singleShot(300,this,[this,folder]{
            for(int i=4;i>=0;--i){
                cases->setCurrentIndex(i);seek->setValue(60);
                magnify->click();magnify->click();seek->setValue(120);
                require(runs[i]->head()==2,"view mutated history");
            }
            require(grab().save(folder+"/axial.png"),"cannot save image");
            auto history=[this]{
                QByteArray states;
                for(auto& h:runs)for(int t=0;t<=120;++t)states+=h->observe(2,t).bytes();
                return states;
            };
            auto before=history();
            LoadLab dialog(this);dialog.show();dialog.check(folder);
            require(before==history(),"lab changed replayed states");
            for(auto& h:runs)require(h->head()==2,"lab mutated history");
            qApp->quit();
        });
    }
};
}
