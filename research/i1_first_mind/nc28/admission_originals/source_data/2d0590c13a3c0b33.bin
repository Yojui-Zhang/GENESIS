#pragma once
#include "review_card.hpp"

namespace review {
class Review final : public QWidget {
    Card *a=new Card(false),*b=new Card(true);
    QComboBox *mode=new QComboBox,*seed=new QComboBox,*height=new QComboBox,*sheet=new QComboBox;
    QDoubleSpinBox *x,*y,*dx,*dy,*h,*pin,*gap,*growth,*allowance;
    QCheckBox *wire=new QCheckBox("線框"),*slice=new QCheckBox("XY 截面"),*overlay=new QCheckBox("顯示量規"),
              *limit=new QCheckBox("限額測試  /  1 次");
    QPushButton *go=new QPushButton("生成對照");
    QWidget *controls=new QWidget,*dims=new QWidget,*gauge=new QWidget,*support=new QWidget;
    QLabel *trace=label(""),*hint=label(""),*status=label("");
    QProcess process;
    QTimer timer;
    QString folder,sha,evidence;
    int index=-1,step=0;
    Object requests[2],receipts[2];

    bool busy=false;
    int kind() const {return mode->currentData().toInt();}
    bool originalFirst() const {return mode->currentIndex()==9;}
    void display(){
        for(auto c:{a,b}) c->display(slice->isChecked(),wire->isChecked(),overlay->isChecked());
    }
    void reset(){
        a->view->camera(-25,height->currentIndex()==0 && kind()!=5?55:28,
                        height->currentIndex()==0 && kind()<3?1.5f:kind()==5?1.18f:.94f);
    }
    void preset(){
        int k=kind(),p=mode->currentIndex();
        const bool wall=k==4 || k==6;
        seed->setCurrentIndex(p==6 || originalFirst()?1:0);
        height->setCurrentIndex(k==1?2:k==4 || k==5 || p==6?1:0);
        h->setValue(9);
        x->setValue(k==0 || wall?2.9:k==3?1.6:2);
        y->setValue(k==0 || wall?1.2:k==3?1.6:1.1);
        dx->setValue(wall?1:0);dy->setValue(0);
        pin->setValue(k==4?.7:k==6?1.15:1.67);gap->setValue(.06);growth->setValue(p==5 || k==4?0:.35);
        allowance->setValue(1);limit->setChecked(false);
        sheet->setVisible(k==5);dims->setVisible(k!=5);gauge->setVisible(k==3 || wall);
        support->setVisible(wall);growth->setEnabled(k==3 || k==6);limit->setVisible(k!=5);
        height->setEnabled(k!=1);h->setEnabled(height->currentIndex()==2);
        slice->setChecked(false);slice->setEnabled(k!=5);
        overlay->setText(k==5?"中心位移圖":"顯示量規");
        overlay->setVisible(k>=3);overlay->setChecked(k>=3);wire->setChecked(false);
        go->setText(k==5?"載入薄片對照":"生成對照");
        hint->setText(QStringList{
            "A 只學過一種圓孔。B 依指定半軸開孔。兩側都使用 24³ 粗場。",
            "A 取最接近的高度類別。B 依指定高度壓縮凍結高柱場。",
            "兩側各補 576 次神經查詢。B 集中在孔壁。切至 XY 截面核對。",
            "橙色量規含間隙。B 可在擴孔上限內調整，最終網格仍須通過接觸檢查。",
            "固定孔位和半軸。B 允許局部改變外輪廓。中央截面要求最薄壁 0.75 格。",
            "OFFLINE   已知服裝薄片重建。橙色為較大位移，最大色階為 ¼ 格。",
            "同一銷與外壁補強條件。A 固定半軸，B 可有限擴孔。兩側都須通過壁厚與量規檢查。"}[k]);
        if(originalFirst())hint->setText("A 直接引導擴孔。B 先驗原件，必要時細分量規。確認干涉才可重算，兩次共用限額。");
        reset();
    }
    Object request(bool candidate){
        int k=kind();
        QJsonValue z=height->currentIndex()==2?QJsonValue(h->value()):QJsonValue(height->currentIndex()?"tall":"flat");
        if(k==1 && !candidate) z=h->value()<12?"flat":"tall";
        bool fixed=k==0 && !candidate;
        Object r{{"format","section-request-v1"},{"profile",fixed?"fixed":"scaled"},
                 {"seed",seed->currentText().toInt()},{"height",z},{"center",Array{dx->value(),dy->value()}}};
        if(!fixed)r["axes"]=Array{x->value(),y->value()};
        if(k>=2)r["detail"]=k==2 && !candidate?"uniform":"adaptive";
        if(k>=3)r["pin"]=Object{{"radius",pin->value()},{"gap",gap->value()},
            {"growth",k==4?0.:growth->value()},{"guide",k!=4 && (candidate || originalFirst())}};
        if(k==4 || k==6)r["wall"]=Object{{"minimum",.75},{"allowance",allowance->value()},{"guide",k==6 || candidate}};
        if(originalFirst() && candidate)r["original_first"]=true;
        if(limit->isChecked())r["max_tests"]=1;
        return r;
    }
    QString pinFor(QString config,QString path){
        QFile f(config);ensure(f.open(QFile::ReadOnly),"找不到驗證清單");
        while(!f.atEnd()){
            auto row=f.readLine().simplified().split(' ');
            if(row.size()==2 && row[1]==path.toUtf8()){
                validateFile(path,row[0],1000000);return row[0];
            }
        }
        throw std::runtime_error("驗證清單未列出產物");
    }
    void sheets(){
        folder="workspace/ed/e3a";
        auto path=folder+"/scores.json";
        pinFor("configs/studio_review.sha256",path);
        auto rows=readJson(path)["rows"].toArray();
        ensure(rows.size()==60,"缺少薄片");
        auto r=rows.at(sheet->currentIndex()*3+seed->currentIndex()).toObject();
        auto id=r["id"].toString();
        ensure(r["seed"].toInt()==seed->currentText().toInt() &&
               QRegularExpression("^[A-Za-z0-9_-]+$").match(id).hasMatch(),"薄片配對錯誤");
        folder+="/"+seed->currentText()+"-"+id;
        a->sheet(folder+"/uniform",r["uniform"].toObject(),r["mesh"].toString());
        b->sheet(folder+"/residual",r["residual"].toObject(),r["mesh"].toString());
        done("OFFLINE   /   "+id+"   ·   原始量測固定");
    }
    void run(){
        if(busy)return;
        if(onResult)onResult({}, {}, {});
        busy=true;controls->setEnabled(false);go->setEnabled(false);
        const int k=kind();
        a->begin(originalFirst()?"直接引導":QStringList{"固定截面","最近高度","均勻取樣","只驗證","外壁鎖定","均勻分配","固定半軸"}[k]);
        b->begin(originalFirst()?"原件優先":QStringList{"條件截面","指定高度","孔壁集中取樣","間隙引導","允許補強","殘差分配","受限擴孔"}[k]);
        try{
            if(k==5){sheets();return;}
            sha=pinFor("configs/studio_sections.sha256","workspace/ed/section-model/manifest.json");
            folder="workspace/studio/review-"+token();
            ensure(QDir().mkdir(folder),"無法建立新目錄");
            for(int i:{0,1}){
                requests[i]=request(i);
                ensure(save(folder+QString("/%1.json").arg(i),requests[i]),"無法保存請求");
            }
            index=0;launch();
        }catch(const std::exception& e){fail(e.what());}
    }
    void launch(){
        status->setText(index?"B  /  正在驗證":"A  /  正在驗證");
        trace->setText(folder);
        timer.start(20000);
        QStringList args{"workspace/ed/section-model",sha,
            folder+QString("/%1.json").arg(index),folder+"/"+QString::number(index)};
        if(onResult)args<<"--receipt";
        process.start("build/ed/runtime/genesis-sections",args);
    }
    void finish(int code){
        if(!busy)return;
        timer.stop();
        try{
            auto dir=folder+"/"+QString::number(index),path=dir+"/report.json";
            if(code!=0 && code!=2 && code!=3)
                throw std::runtime_error(("原生執行失敗 "+process.readAllStandardError().left(180)).constData());
            auto r=readJson(path);
            ensure(r["format"]=="section-diagnostic-v1" && r["request"].toObject()==requests[index] &&
                   r["manifest_sha256"]==sha && !r["world_commit"].toBool(true) &&
                   r["status"]==(code==0?"PASS":code==2?"FAIL":"UNVERIFIED"),"原生回執不符");
            if(onResult){
                auto line=process.readAllStandardOutput().trimmed();
                seal=line.left(64);
                ensure(line==seal+" "+r["status"].toString().toLatin1() && seal.size()==64 &&
                       hashFile(path).toLatin1()==seal,"原生摘要不符，請重建 genesis-sections");
            }
            receipts[index]=r;
            (index?b:a)->receive(dir,r);
            if(!index){index=1;launch();return;}
            Object summary{{"format","studio-review-v1"},{"manifest",sha},{"world_commit",false},
                           {"binary",hashFile("build/ed/runtime/genesis-sections")},{"case",mode->currentText()},
                           {"reports",Array{hashFile(folder+"/0/report.json"),hashFile(folder+"/1/report.json")}}};
            ensure(save(folder+"/comparison.json",summary),"無法保存回執");
            done("A   "+receipts[0]["status"].toString()+"     /     B   "+r["status"].toString()+
                 "     ·     模型 "+sha.left(10));
            if(onResult)onResult(folder,receipts[0],r);
        }catch(const std::exception& e){fail(e.what());}
    }
    void fail(QString why){
        timer.stop();busy=false;
        go->setEnabled(true);controls->setEnabled(true);
        a->error(why);b->error(why);status->setText("執行錯誤");trace->setText(why.left(120));
        if(!evidence.isEmpty()){std::cerr<<why.toStdString()<<std::endl;QCoreApplication::exit(2);}
    }
    void done(QString msg){
        display();status->setText(msg);trace->setText(folder);
        busy=false;go->setEnabled(true);controls->setEnabled(true);
        if(!evidence.isEmpty())QTimer::singleShot(350,this,[this]{capture();});
    }
    void capture(){
        auto shot=[&](QString name){
            if(!windowHandle()->screen()->grabWindow(winId()).save(evidence+"/"+name+".png"))
                QCoreApplication::exit(3);
            std::cout<<name.toStdString()<<" "<<folder.toStdString()<<std::endl;
        };
        shot(QString("pair-%1").arg(step));
        if(step==0 || step==2){
            if(step==0){wire->click();a->view->camera(0,90,1.55);}
            else slice->click();
            QTimer::singleShot(350,this,[this,shot]{shot(step==0?"wire":"section");next();});
        }else next();
    }
    void next(){
        if(++step==17){QCoreApplication::quit();return;}
        mode->setCurrentIndex(step>=14?9:step>=11?8:step==10?2:step<=7?step:0);preset();
        if(step==12)growth->setValue(0);
        if(step==13)pin->setValue(1.85);
        if(step==15)seed->setCurrentIndex(0);
        if(step==8 || step==16)limit->setChecked(true);
        if(step==10){
            seed->setCurrentIndex(2);height->setCurrentIndex(2);h->setValue(11.5);
            x->setValue(2.35);y->setValue(1.45);dx->setValue(.35);dy->setValue(-.25);
            reset();
        }
        go->click();
    }
    void closeEvent(QCloseEvent* e)override{if(busy)e->ignore();}
public:
    bool pending() const{return busy;}
    QByteArray seal;
    std::function<void(QString,Object,Object)> onResult;
    void captureControl(bool exhausted){
        seed->setCurrentText("17");
        growth->setValue(exhausted?.35:0.);
        limit->setChecked(exhausted);
        go->click();
    }
    explicit Review(QString captureDir={},bool startOriginal=false):evidence(captureDir){
        setWindowTitle("GENESIS Studio   /   E5 造物驗收");
        resize(1410,850);
        setStyleSheet(R"(
            QWidget {background:#10161f;color:#dce8f1;font:14px 'Noto Sans CJK TC';}
            QFrame#panel {background:#17202b;border:1px solid #2d4051;border-radius:10px;}
            QLabel,QCheckBox {background:transparent;}
            QComboBox,QDoubleSpinBox,QPushButton {background:#1d2a3a;border:1px solid #334659;border-radius:5px;padding:6px;}
            QPushButton:hover {border-color:#65e1bf;}
            QPushButton:disabled,QDoubleSpinBox:disabled,QComboBox:disabled {color:#7890a7;}
            QCheckBox {spacing:6px;}
            QCheckBox::indicator {width:14px;height:14px;border:1px solid #6c8699;border-radius:3px;background:#162231;}
            QCheckBox::indicator:checked {background:#65dec0;border:1px solid #65dec0;}
            QPushButton#run {background:#65dec0;color:#10231f;font-weight:700;padding:11px;}
        )");
        auto root=new QVBoxLayout(this);root->setContentsMargins(20,16,20,15);root->setSpacing(14);
        auto header=new QHBoxLayout;root->addLayout(header);
        header->addWidget(label("GENESIS   /   STUDIO","font-size:21px;font-weight:bold;color:#72e3c8"));
        header->addSpacing(18);header->addWidget(label("G2    ·    E5 造物驗收","font-size:17px"));
        header->addStretch();header->addWidget(label("C++   /   CPU     ·     本機診斷    /    不寫入世界","color:#99afbf"));
        auto body=new QHBoxLayout;root->addLayout(body,1);body->setSpacing(16);
        auto left=new QVBoxLayout;body->addLayout(left);
        auto scroll=new QScrollArea;scroll->setWidgetResizable(true);scroll->setFrameShape(QFrame::NoFrame);
        scroll->setFixedWidth(300);scroll->setWidget(controls);left->addWidget(scroll);
        auto form=new QVBoxLayout(controls);form->setContentsMargins(0,0,7,0);form->setSpacing(9);
        auto heading=[](QString text){return label(text,"font-size:14px;font-weight:600;color:#76dac4");};
        form->addWidget(heading("01     對照案例"));
        QStringList names{"E2l    圓孔與長孔","E2m  高度控制","E3b   孔壁細節","E4a   軸銷配合",
                          "E4b   偏心破壁","E4a   尺寸鎖定","E4a   引導後仍干涉","E3a   服裝薄片  /  離線","WF2  換銷再生成","WF2  原件優先"};
        const int kinds[]={0,1,2,3,4,3,3,5,6,6};
        for(int i=0;i<names.size();++i)mode->addItem(names[i],kinds[i]);
        form->addWidget(mode);form->addWidget(hint);hint->setStyleSheet("color:#a6bbcb;padding:4px 0");
        form->addWidget(heading("02     結構條件    /    格距"));
        auto seedRow=new QHBoxLayout;form->addLayout(seedRow);seedRow->addWidget(label("模型種子"));
        seed->addItems({"17","29","43"});seedRow->addWidget(seed,1);
        for(int i=1;i<=20;++i)sheet->addItem(QString("薄片   %1 / 20").arg(i));
        form->addWidget(sheet);
        auto group=[&](QWidget* w){
            form->addWidget(w);auto l=new QGridLayout(w);l->setContentsMargins(0,0,0,0);
            l->setColumnStretch(1,1);l->setColumnStretch(2,1);l->setVerticalSpacing(8);return l;
        };
        auto num=[](double lo,double hi){
            auto n=new QDoubleSpinBox;n->setRange(lo,hi);n->setSingleStep(.1);n->setDecimals(2);return n;
        };
        auto d=group(dims);
        height->addItems({"扁平","高柱","指定"});h=num(6,18);h->setSingleStep(1);
        d->addWidget(label("高度"),0,0);d->addWidget(height,0,1);d->addWidget(h,0,2);
        d->addWidget(label("半軸 X / Y"),1,0);d->addWidget(x=num(1,3),1,1);d->addWidget(y=num(1,3),1,2);
        d->addWidget(label("偏心 X / Y"),2,0);d->addWidget(dx=num(-1,1),2,1);d->addWidget(dy=num(-1,1),2,2);
        auto g=group(gauge);g->addWidget(heading("03     配合條件"),0,0,1,3);
        g->addWidget(label("銷半徑"),1,0);g->addWidget(pin=num(.1,3),1,1,1,2);
        g->addWidget(label("間隙"),2,0);g->addWidget(gap=num(0,.5),2,1,1,2);gap->setSingleStep(.01);
        g->addWidget(label("擴孔上限"),3,0);g->addWidget(growth=num(0,.5),3,1,1,2);
        auto s=group(support);s->addWidget(label("外壁取樣偏移上限"),0,0);
        s->addWidget(allowance=num(0,1),0,1,1,2);
        form->addWidget(limit);form->addStretch();
        go->setObjectName("run");left->addWidget(go);
        auto right=new QVBoxLayout;body->addLayout(right,1);right->setSpacing(12);
        auto bar=new QHBoxLayout;right->addLayout(bar);
        auto btn=[&](QString text,auto f){auto b=new QPushButton(text);bar->addWidget(b);connect(b,&QPushButton::clicked,this,f);};
        btn("斜視",[this]{slice->setChecked(false);reset();});
        btn("頂面",[this]{slice->setChecked(false);a->view->camera(0,90,1.55);});
        btn("正面",[this]{slice->setChecked(false);a->view->camera(0,0,.88);});
        a->view->link(b->view);b->view->link(a->view);
        bar->addSpacing(12);
        for(auto c:{wire,slice,overlay}){bar->addWidget(c);connect(c,&QCheckBox::toggled,this,[this]{display();});}
        bar->addStretch();btn("開啟產物",[this]{
            if(!busy && !folder.isEmpty())QDesktopServices::openUrl(QUrl::fromLocalFile(QDir(folder).absolutePath()));
        });
        auto cards=new QHBoxLayout;right->addLayout(cards,1);cards->setSpacing(12);
        cards->addWidget(a,1);cards->addWidget(b,1);
        right->addWidget(label("相機連動     左鍵旋轉   /   右鍵平移   /   滾輪縮放       ·       孔徑與壁厚取中央截面，未標定公尺尺度","color:#96acbd"));
        root->addWidget(status);status->setStyleSheet("color:#86ddcc;font-weight:600");
        root->addWidget(trace);trace->setTextInteractionFlags(Qt::TextSelectableByMouse);
        trace->setStyleSheet("font-size:12px;color:#95abbd");
        auto dirty=[this]{if(!busy){if(onResult)onResult({},{},{});status->setText("條件已變更   ·   按下生成更新畫面");}};
        connect(height,qOverload<int>(&QComboBox::currentIndexChanged),this,[this,dirty]{h->setEnabled(height->currentIndex()==2);dirty();});
        for(auto c:{seed,sheet})connect(c,qOverload<int>(&QComboBox::currentIndexChanged),this,dirty);
        for(auto n:{x,y,dx,dy,h,pin,gap,growth,allowance})
            connect(n,qOverload<double>(&QDoubleSpinBox::valueChanged),this,dirty);
        connect(limit,&QCheckBox::toggled,this,dirty);
        if(startOriginal)mode->setCurrentIndex(9);
        connect(mode,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{preset();if(evidence.isEmpty())run();});
        connect(go,&QPushButton::clicked,this,[this]{run();});
        timer.setSingleShot(true);connect(&timer,&QTimer::timeout,this,[this]{process.kill();});
        connect(&process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError e){if(e==QProcess::FailedToStart)fail("請執行 bash scripts/build_sections.sh");});
        connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,
                [this](int code,QProcess::ExitStatus exit){finish(exit==QProcess::NormalExit?code:-1);});
        preset();QTimer::singleShot(100,this,[this]{run();});
    }
};
} // namespace review
