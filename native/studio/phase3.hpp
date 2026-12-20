#pragma once

// Compare immutable receipts only. No transfer of material or world state.
class Phase3 final:public QWidget {
    QTabWidget* tabs=new QTabWidget;
    review::Review* pair=new review::Review({},true);
    Window* world;
    AxialWindow* axial;
    QLabel* status=label("","color:#76e5cc;padding:5px");
    void closeEvent(QCloseEvent* e) override{if(pair->pending())e->ignore();}
public:
    Phase3(QJsonObject row,QString dir,bool capture):
        world(new Window(row,dir+"/history.db",false)),axial(new AxialWindow(dir,false)){
        setObjectName("phase");
        resize(1440,960);
        setWindowTitle("GENESIS Studio   /   Phase 3   ·   "+dir);
        setStyleSheet("QWidget#phase,QTabWidget::pane{background:#10161f;border:0;}"
                      "QTabBar::tab{background:#24374a;color:white;padding:9px 24px;}"
                      "QTabBar::tab:selected{background:#76e5cc;color:#10231f;}");
        auto layout=new QVBoxLayout(this);
        layout->addWidget(status);
        layout->addWidget(tabs);
        tabs->addTab(pair,"01    G2   原件與擴孔");
        tabs->addTab(world,"02    WF2   重力分支");
        tabs->addTab(axial,"03    WF3a   獨立單軸測件");
        const auto& fixture=world->fixture();
        const QString hash=fixture.meshHash;
        require(fixture.request["pin"].toObject()["radius"]==.7,"unexpected reference pin");
        pair->onResult=[this,dir,capture,hash](QString folder,QJsonObject a,QJsonObject b){
            bool match=b["status"]=="PASS" && b["mesh_sha256"]==hash;
            QString verdict=folder.isEmpty()?"尚無原生對照":match?"套筒相符":b["status"]=="PASS"?"套筒不同":"無通過網格";
            status->setText("PHASE 3     /     上次 B  ·  "+verdict+"     |     WF2 固定 29-flat-0  ·  原銷 0.70 格  ·  "+hash.left(12)+
                            "     |     量規不寫入世界，材料測件獨立");
            if(!capture || folder.isEmpty())return;
            if(!match || a["status"]!="PASS" || a["mesh_sha256"]==hash || b["gauge_sides"]!=96 ||
               b.contains("original_attempt") || b["request"].toObject()["pin"].toObject()["radius"]!=1.15 ||
               !save(dir+"/link.json",{{"review",folder},{"case","29-flat-0"},{"mesh_sha256",hash},
                                      {"world_pin",.70},{"diagnostic_pin",1.15},{"world_commit",false}})){
                std::cerr<<"Phase 3 evidence mismatch"<<std::endl;qApp->exit(1);return;
            }
            QTimer::singleShot(400,this,[this,dir]{
                if(!grab().save(dir+"/phase3.png")){qApp->exit(1);return;}
                tabs->setCurrentWidget(axial);
                QTimer::singleShot(350,this,[this,dir]{
                    try{
                        axial->check(dir);
                        tabs->setCurrentWidget(world);
                        world->startCapture(dir+"/history.db","29-flat-0");
                    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;qApp->exit(1);}
                });
            });
        };
        pair->onResult({},{},{});
        if(capture)QTimer::singleShot(90000,this,[]{std::cerr<<"Phase 3 timeout"<<std::endl;qApp->exit(1);});
    }
};
