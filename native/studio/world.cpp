#include "pull.hpp"
#include "axial.hpp"
#include "section.hpp"
#include "../world/bore.hpp"
#include <atomic>
#include <thread>
#include <iostream>

using namespace sandbox;
namespace {
State start(){return {0,1.15,0,-1};}
QByteArray key(){return QUuid::createUuid().toRfc4122();}

class Window final:public QWidget {
    Bore bore;
    History world;
    View *a=new View,*b=new View;
    QLabel *info=new QLabel,*trace=new QLabel;
    QSlider* seek=new QSlider(Qt::Horizontal);
    QComboBox* branches=new QComboBox;
    QDoubleSpinBox* gravity=new QDoubleSpinBox;
    QPushButton *play=new QPushButton("▶  運行"),*fork=new QPushButton("從此刻分支");
    QTimer refresh;
    qint64 live=0,selected=0;
    std::atomic_bool running{false};
    std::thread worker;
    void draw(int tick){
        auto state=world.observe(selected,tick);
        auto scene=bore.body;
        int offset=scene.points.size(),faces=scene.faces.size();
        for(auto p:bore.pin.points){
            p[2]+=state.z/bore.scale;
            scene.points.push_back(p);
        }
        for(auto f:bore.pin.faces){
            for(auto& i:f)i+=offset;
            scene.faces.push_back(f);
        }
        for(auto* view:{a,b}){
            view->load(scene,{},QString(),true);
            view->tint({.29,.76,.8},offset,faces);
        }
        info->setText(QString("T %1   ·   %2 s     |     Z %3 m     |     V %4 m/s     |     G %5 m/s²")
            .arg(tick).arg(tick/60.,0,'f',3).arg(state.z,0,'f',4).arg(state.v,0,'f',4).arg(state.g));
        trace->setText(QString("觀測版本 %1    最新 %2    ·    %3    ·    %4")
            .arg(selected).arg(live).arg(QString(hash(bore.binding+state.bytes()).left(16)))
            .arg(running?"獨立時鐘運行中":"暫停   /   拖動時間軸只讀回放"));
        play->setEnabled(worker.joinable() || (selected==live && tick==world.read(live).state.tick && tick<180));
    }
    void select(qint64 id){
        selected=id;
        auto s=world.read(id).state;
        QSignalBlocker guard(seek);
        seek->setRange(0,s.tick);seek->setValue(s.tick);draw(s.tick);
    }
    void menu(){
        QSignalBlocker guard(branches);
        branches->clear();
        qint64 prev=0;
        for(qint64 i=live;i>0;--i){
            auto r=world.read(i);
            if(r.branch!=prev)branches->addItem(QString("分支 %1   ·   T%2").arg(r.branch).arg(r.state.tick),i);
            prev=r.branch;
        }
    }
    void pause(){
        running=false;
        if(worker.joinable())worker.join();
        refresh.stop();
        live=world.head();
        play->setText("▶  運行");
        for(QWidget* w:QList<QWidget*>{seek,fork,branches})w->setEnabled(true);
        menu();select(live);
    }
    void toggle(){
        if(worker.joinable()){pause();return;}
        auto r=world.read(live);
        if(selected!=live||seek->value()!=r.state.tick||r.state.tick>=180)return;
        running=true;
        play->setText("Ⅱ  暫停");
        for(QWidget* w:QList<QWidget*>{seek,fork,branches})w->setEnabled(false);
        worker=std::thread([this,r]{
            try{
                auto deadline=std::chrono::steady_clock::now();
                auto id=r.id;
                for(int tick=r.state.tick+1;running && tick<=180;++tick){
                    deadline+=std::chrono::nanoseconds(1000000000/60);
                    std::this_thread::sleep_until(deadline);
                    if(running)id=world.submit(key(),id,id,tick);
                }
            }catch(const std::exception& e){
                auto msg=QString::fromUtf8(e.what());
                QMetaObject::invokeMethod(this,[this,msg]{trace->setText("REJECT   "+msg);},Qt::QueuedConnection);
            }
            running=false;
        });
        refresh.start(33);
    }
public:
    Window(QJsonObject row,QString path,bool capture):bore(row,1,1000),
        world(path,bore.binding,start()){
        setWindowTitle("GENESIS Studio   /   WF2");
        resize(1260,780);
        setStyleSheet("QWidget{background:#111923;color:#e7eff8;font-size:15px;} QPushButton,QComboBox,QDoubleSpinBox{background:#233449;border-radius:6px;padding:9px;} QPushButton:disabled{color:#768794;} QPushButton:hover{background:#245a65;}");
        auto box=new QVBoxLayout(this);
        box->setContentsMargins(22,20,22,18);box->setSpacing(14);
        auto title=new QLabel("GENESIS    /    WORLD LAB      •      WF2     |     "+row["id"].toString()+"     軸銷自由落體");
        title->setStyleSheet("font-size:20px;font-weight:bold;color:#68dfc9");
        box->addWidget(title);
        box->addWidget(new QLabel(QString("固定套筒   %1 kg    ·    1 m / unit    ·    1000 kg/m³    |    共軸掃掠 PASS    ·    額外裕度 %2 mm    |    僅限直線無接觸")
            .arg(bore.physical.mass,0,'f',3).arg(1000*bore.margin,0,'f',3)));
        auto views=new QHBoxLayout;box->addLayout(views,1);
        views->addWidget(a);views->addWidget(b);
        a->camera(25,18,.72);b->camera(0,90,1.55);
        box->addWidget(info);box->addWidget(seek);
        auto controls=new QHBoxLayout;box->addLayout(controls);
        controls->addWidget(play);controls->addWidget(branches);
        controls->addWidget(new QLabel("分支重力 m/s²"));
        gravity->setRange(-9.81,0);gravity->setValue(-.25);
        controls->addWidget(gravity);controls->addWidget(fork);
        auto reset=new QPushButton("重設視角");controls->addWidget(reset);
        box->addWidget(trace);
        connect(reset,&QPushButton::clicked,this,[this]{a->camera(25,18,.72);b->camera(0,90,1.55);});
        connect(play,&QPushButton::clicked,this,[this]{toggle();});
        connect(&refresh,&QTimer::timeout,this,[this]{
            if(!running){pause();return;}
            live=world.head();select(live);
        });
        connect(seek,&QSlider::valueChanged,this,[this](int t){draw(t);});
        connect(branches,qOverload<int>(&QComboBox::currentIndexChanged),this,[this](int i){
            select(branches->itemData(i).toLongLong());
        });
        connect(fork,&QPushButton::clicked,this,[this]{
            try{world.submit(key(),live,selected,seek->value(),gravity->value());pause();}
            catch(const std::exception& e){trace->setText("REJECT   "+QString::fromUtf8(e.what()));}
        });
        pause();
        if(capture){
            QTimer::singleShot(200,this,[this]{play->click();});
            QTimer::singleShot(5000,this,[this,path]{
                require(!running && seek->maximum()==180,"clock stalled");
                auto old=live;
                auto before=world.read(old).digest;
                for(int i=0;i<1000;++i){
                    (i%2?a:b)->camera(i%360,i%161-80,.75f+i%10*.05f);
                    if(i%50==0){a->repaint();b->repaint();}
                }
                require(world.head()==old && world.read(old).digest==before,"camera wrote history");
                a->camera(25,18,.72);b->camera(0,90,1.55);
                seek->setValue(60);fork->click();
                require(live!=old && world.observe(live,60).g==-.25,"fork");
                branches->setCurrentIndex(1);seek->setValue(90);
                require(selected==old && world.observe(selected,90).g==-1,"playback");
                require(grab().save(path+".png"),"capture");
                qApp->quit();
            });
        }
    }
    ~Window(){running=false;if(worker.joinable())worker.join();}
};
}

int main(int argc,char** argv)try{
    QApplication app(argc,argv);
    auto args=app.arguments();
    if(args.value(1)=="--pull"){
        require(args.size()==4 || (args.size()==5 && args[4]=="--capture"),"--pull DIR CASE [--capture]");
        for(auto item:samples())if(item.toObject()["id"].toString()==args[3] && args[3].endsWith("-flat-0")){
            PullWindow window(item.toObject(),args[2],args.size()==5);
            window.show();return app.exec();
        }
        throw std::runtime_error("unsupported pull case");
    }
    require(args.size()>=3 && args.size()<=4,"CASE DATABASE [--capture]");
    if(args[1]=="--section"){
        SectionWindow window(args[2],args.size()==4 && args[3]=="--capture");
        window.show();return app.exec();
    }
    if(args[1]=="--axial"){
        AxialWindow window(args[2],args.size()==4 && args[3]=="--capture");
        window.show();return app.exec();
    }
    for(auto row:samples())if(row.toObject()["id"].toString()==args[1]){
        Window window(row.toObject(),args[2],args.size()==4 && args[3]=="--capture");
        window.show();return app.exec();
    }
    throw std::runtime_error("unsupported case");
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
