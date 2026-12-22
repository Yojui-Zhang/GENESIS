#pragma once

// Retain the original fixture. Each accepted live receipt gets its own History.
class Phase3 final:public QWidget {
    QTabWidget* tabs=new QTabWidget;
    review::Review* pair=new review::Review({},true);
    Window* world;
    AxialWindow* axial;
    QLabel* status=label("","color:#76e5cc;padding:5px");
    QPushButton* open=new QPushButton("以 B 建立研究世界");
    QString candidate;
    QJsonObject request;
    int step=0;
    Window* latest=nullptr;
    QString latestPath;
    void closeEvent(QCloseEvent* e) override{if(pair->pending())e->ignore();}
public:
    Phase3(QJsonObject row,QString dir,bool capture,bool demo):
        world(new Window(row,dir+"/history.db",false)),axial(new AxialWindow(dir,false)){
        setObjectName("phase");
        resize(1440,960);
        setWindowTitle("GENESIS Studio   /   Phase 3   ·   "+dir);
        setStyleSheet("QWidget#phase,QTabWidget::pane{background:#10161f;border:0;}"
                      "QTabBar::tab{background:#24374a;color:white;padding:9px 24px;}"
                      "QTabBar::tab:selected{background:#76e5cc;color:#10231f;}");
        auto layout=new QVBoxLayout(this);
        auto bar=new QHBoxLayout;
        bar->addWidget(status,1);
        bar->addWidget(open);
        layout->addLayout(bar);
        connect(open,&QPushButton::clicked,this,[this,dir,demo]{
            try{
                auto asset=Bore::generated(candidate,request,pair->seal);
                auto path=dir+"/live-"+token()+".db";
                auto id="R6 "+QString(asset.receipt.left(10));
                auto name=QString("%1   銷 %2 格   間隙 %3 格").arg(id)
                    .arg(request["pin"].toObject()["radius"].toDouble())
                    .arg(request["pin"].toObject()["gap"].toDouble());
                auto view=new Window(std::move(asset),name,path,false);
                latest=view;
                latestPath=path;
                tabs->setCurrentIndex(tabs->addTab(view,id));
                open->setEnabled(false);
                status->setText(name+"   ·   "+path);
                std::cout<<"live "<<path.toStdString()<<" "<<candidate.toStdString()<<" "
                         <<pair->seal.constData()<<std::endl;
            }catch(const std::exception& e){
                status->setText("拒絕載入   "+QString::fromUtf8(e.what()));
                open->setEnabled(false);
                if(demo)qApp->exit(1);
            }
        });
        layout->addWidget(tabs);
        tabs->addTab(pair,"01    G2   原件與擴孔");
        tabs->addTab(world,"02    WF2   重力分支");
        tabs->addTab(axial,"03    WF3a   獨立單軸測件");
        const auto& fixture=world->fixture();
        const QString hash=fixture.meshHash;
        require(fixture.request["pin"].toObject()["radius"]==.7,"unexpected reference pin");
        pair->onResult=[this,dir,capture,hash,demo](QString folder,QJsonObject a,QJsonObject b){
            candidate=folder;
            request=b["request"].toObject();
            open->setEnabled(!folder.isEmpty() && b["status"]=="PASS" && request["original_first"].toBool());
            bool match=b["status"]=="PASS" && b["mesh_sha256"]==hash;
            QString verdict=folder.isEmpty()?"尚無原生對照":match?"套筒相符":b["status"]=="PASS"?"套筒不同":"無通過網格";
            status->setText("PHASE 3     /     上次 B  ·  "+verdict+"     |     WF2 固定 29-flat-0  ·  原銷 0.70 格  ·  "+hash.left(12)+
                            "     |     量規不寫入世界，材料測件獨立");
            if(demo && !folder.isEmpty()){
                QTimer::singleShot(300,this,[this,dir,b]{
                    try{
                        const QString expected=QStringList{"PASS","FAIL","UNVERIFIED"}.at(step);
                        require(b["status"]==expected && open->isEnabled()==(step==0),"live control");
                        require(grab().save(dir+"/"+expected+".png"),"live control capture");
                        if(step==0){
                            open->click();
                            require(latest && grab().save(dir+"/live.png"),"live capture");
                        }
                        if(++step<3){
                            tabs->setCurrentIndex(0);
                            pair->captureControl(step==2);
                        }else{
                            require(tabs->count()==4,"unexpected world");
                            tabs->setCurrentWidget(latest);
                            latest->startCapture(latestPath,"R6 capture");
                        }
                    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;qApp->exit(1);}
                });
            }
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
        if(capture || demo)QTimer::singleShot(90000,this,[]{std::cerr<<"Phase 3 timeout"<<std::endl;qApp->exit(1);});
    }
};
