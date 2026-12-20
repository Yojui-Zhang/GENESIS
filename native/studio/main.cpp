#include "view.hpp"
#include <iostream>

namespace {
const QString outfit=qEnvironmentVariable("GENESIS_STUDIO_OUTFIT","workspace/p3/v1/deploy");
const QString object=qEnvironmentVariable("GENESIS_STUDIO_OBJECT","workspace/production-wtjButX4/deploy");
const QString aster="穿藍色短袖洋裝、戴金色眼鏡與黑色帽子，加一條紅色腰帶與銀色手鐲。";
const QString ring="round ring with a central hole";
QString revision(int n){return QString("r%1").arg(n,6,10,QChar('0'));}
QString token(){return QUuid::createUuid().toString(QUuid::Id128);}
QString hashFile(QString path){
    QFile file(path);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if(!file.open(QFile::ReadOnly) || !hash.addData(&file))return {};
    return hash.result().toHex();
}
QJsonObject readJson(QString path){
    QFile f(path);
    if(!f.open(QFile::ReadOnly) || f.size()>16000000)throw std::runtime_error("Cannot read report");
    auto d=QJsonDocument::fromJson(f.readAll());
    if(!d.isObject())throw std::runtime_error("Invalid report");
    return d.object();
}
bool save(QString path,QJsonObject data){
    QFile f(path);
    auto bytes=QJsonDocument(data).toJson();
    return f.open(QFile::WriteOnly|QFile::NewOnly) && f.write(bytes)==bytes.size() && f.flush();
}
QLabel* label(QString text,QString style={}){
    auto l=new QLabel(text);l->setTextFormat(Qt::PlainText);l->setWordWrap(true);l->setStyleSheet(style);return l;
}

// A read-only comparison of OFFLINE observations. No intents or asset commits.
class Study : public QWidget {
    View* view=new View;
    QComboBox *objects=new QComboBox,*side=new QComboBox;
    QLabel *stats=label(""),*message=label("");
    QJsonArray cases;
    QString root;
    bool refinement=false,conditions=false,paired=false,prior=false;
    QStringList arms;
    void loadPairs(const QJsonObject& report){
        QStringList variants={"tall-solid","flat-solid","tall-bored","flat-bored"};
        if(prior){
            auto runs=report["runs"].toObject();
            side->addItems(arms);
            for(QString seed:{"17","29","43"}){
                for(int i=0;i<(arms.first()=="single"?8:20);++i){
                    bool seen=i>=8;
                    int count=seen?3:2, index=seen?i-8:i;
                    QString variant=variants[index/count];
                    QString id=seed+"/"+(seen?"seen-":"")+variant+"-"+QString::number(index%count);
                    QJsonObject methods;
                    for(const QString& arm:arms){
                        auto run=runs[seed].toObject()[arm].toObject();
                        auto rows=(seen?run["seen"].toObject():run)["rows"].toArray();
                        auto r=rows.at(index).toObject();
                        if(rows.size()!=4*count || run["seed"].toInt()!=seed.toInt() ||
                           r["variant"]!=variant || r["template"].toInt(-1)!=index%count ||
                           (arm==arms.last() && methods[arms.first()].toObject()["prompt"]!=r["prompt"]))
                            throw std::runtime_error("Invalid paired prediction");
                        if(arms.last()=="axis" || arms.last()=="local" || arms.last()=="calibrated"){
                            auto region=run["regions"].toObject()[variant.section('-',0,0)].toObject();
                            if(region["wall_total"].toInt()<=0 || region["blocked"].toArray().size()!=24)
                                throw std::runtime_error("Invalid paired regions");
                            if(variant.endsWith("-bored"))r["region"]=region;
                        }
                        methods[arm]=r;
                    }
                    cases.append(QJsonObject{{"id",id},{"methods",methods}});
                    objects->addItem(id);
                }
            }
        }else{
            side->addItems(variants);
            auto rows=report["rows"].toArray();
            if(rows.size()!=60)throw std::runtime_error("Incomplete E2d dataset");
            for(int i=0;i<15;++i){
                QString id=QString("base-%1").arg(i,2,10,QChar('0'));
                QString split=i<9?"train":i<12?"val":"test";
                QJsonObject methods;
                for(int j=0;j<4;++j){
                    auto r=rows.at(4*i+j).toObject();
                    if(r["base"]!=id || r["variant"]!=variants[j] || r["split"]!=split)
                        throw std::runtime_error("Invalid E2d source pair");
                    methods[variants[j]]=r;
                }
                if(split=="test")continue;
                cases.append(QJsonObject{{"id",id},{"methods",methods}});
                objects->addItem(id+"   /   "+split);
            }
        }
    }
    void loadRefinement(QJsonObject report){
        auto results=report["results"].toObject();
        if(conditions){
            auto rows=report["rows"].toArray();
            if(rows.size()!=72)throw std::runtime_error("Incomplete E2c report");
            for(QString variant:{"original","rewrite","short"})for(int budget:{0,8}){
                QString arm=variant+"-"+QString::number(budget);
                QJsonArray group;
                for(auto value:rows){
                    auto row=value.toObject();
                    if(row["variant"]==variant && row["budget"].toInt(-1)==budget)
                        group.append(row);
                }
                results[arm]=QJsonObject{{"rows",group}};
                side->addItem(arm);
            }
        }else side->addItems({"baseline-0","baseline-1","baseline-2","baseline-3","baseline-8",
                        "skip-8","half-8","first-8"});
        for(QString kind:{"ring","sphere","column","disk"})for(int seed:{17,29,43}){
            QString id=kind+"-"+QString::number(seed);
            QJsonObject methods;
            for(int i=0;i<side->count();++i){
                auto arm=side->itemText(i);
                auto rows=results[arm].toObject()["rows"].toArray();
                if(rows.size()!=12)throw std::runtime_error("Incomplete study arm");
                auto r=rows.at(cases.size()).toObject();
                if(r["kind"]!=kind || r["seed"].toInt()!=seed ||
                   r["budget"].toInt(-1)!=arm.right(1).toInt())
                    throw std::runtime_error("Unexpected study pairing");
                methods[arm]=r;
            }
            cases.append(QJsonObject{{"id",id},{"methods",methods}});
            objects->addItem(id);
        }
    }
    void refresh(){
        view->hide();
        stats->clear();
        auto row=cases.at(objects->currentIndex()).toObject();
        QString id=row["id"].toString(),n=side->currentText();
        auto score=row["methods"].toObject()[n].toObject();
        auto status=score["status"].toString();
        if(refinement ? status!="static_pass" : (status!="valid" && status!="invalid")){
            message->setStyleSheet("color:#ffb278");
            message->setText(status+"   "+score["reason"].toString().left(160));
            return;
        }
        try{
            auto dir=refinement ? root+"/"+n+"/"+id+"-"+n.right(1) : root+"/"+id+"/"+n;
            if(paired)dir=prior ? root+"/"+n+"-"+id : root+"/"+id+"/"+n;
            auto path=dir+"/mesh.obj";
            if((!refinement && !QRegularExpression("^njc-household-[0-9]{5}$").match(id).hasMatch()) ||
               QFileInfo(dir).canonicalFilePath()!=dir || QFileInfo(path).isSymLink() ||
               !QFileInfo(path).isFile() || QFileInfo(path).size()>512LL*1024*1024 ||
               hashFile(path)!=score["mesh"].toString() || score["mesh"].toString().size()!=64)
                throw std::runtime_error("Invalid study path or mesh digest");
            auto mesh=layer::loadMesh(path.toStdString());
            if(!refinement && int(mesh.faces.size())!=score["faces"].toInt())
                throw std::runtime_error("Wrong face count");
            view->load(std::move(mesh),{},dir,true);
            view->show();
            if(refinement){
                bool hit=score["hit"].toBool();
                message->setStyleSheet(hit?"color:#69dfbf":"color:#ffb278");
                QStringList failures;
                for(auto failure:score["failures"].toArray())failures<<failure.toString();
                message->setText(QString("靜態通過    /    形狀必要條件 %1    /    接受 %2 輪")
                    .arg(hit?"達標":"未達標  "+failures.join(", ")).arg(score["accepted"].toInt()));
                if(conditions)message->setText(score["prompt"].toString().left(80)+"   ·   "+message->text());
                if(paired){
                    auto prompt=prior?score["prompt"].toString():score["prompts"].toArray().at(0).toString();
                    message->setText(QString("%1   /   高寬比 %2   /   拓撲 %3   /   比例 %4")
                        .arg(prompt.left(80)).arg(score["ratio"].toDouble(),0,'f',3)
                        .arg(score["topology"].toBool()?"符合":"未符合")
                        .arg(score["height"].toBool()?"符合":"未符合"));
                    if(score.contains("clear"))
                        message->setText(message->text()+(score["clear"].toBool()?"   /   中央暢通":"   /   中央堵塞"));
                }
                auto xyz=score["xyz"].toArray();
                stats->setText(QString("跨度 XYZ   %1 × %2 × %3    /    分量 %4    Euler %5")
                    .arg(xyz.at(0).toDouble(),0,'f',4).arg(xyz.at(1).toDouble(),0,'f',4)
                    .arg(xyz.at(2).toDouble(),0,'f',4).arg(score["pieces"].toInt()).arg(score["euler"].toInt()));
                if(score.contains("region")){
                    auto region=score["region"].toObject();
                    stats->setText(stats->text()+QString("    /    中央全堵 %1 層    孔壁漏填 %2/%3    孔外翻轉 %4")
                        .arg(region["fully_blocked"].toInt()).arg(region["wall_missing"].toInt())
                        .arg(region["wall_total"].toInt()).arg(region["spill"].toInt()));
                }
                return;
            }
            auto match=score["match"].toBool();
            message->setStyleSheet(match?"color:#69dfbf":"color:#ffb278");
            message->setText(QString("靜態 %1   ·   分量 %2 → %3    Euler %4 → %5    /    %6")
                .arg(status).arg(row["pieces"].toInt()).arg(score["pieces"].toInt())
                .arg(row["euler"].toInt()).arg(score["euler"].toInt())
                .arg(match?"兩項相符":"未保留或無效"));
            stats->setText(QString("%1 面    /    輪廓 IoU %2    /    F@0.25% %3    /    法線 %4°    /    GXD1 %5 KiB")
                .arg(score["faces"].toInt()).arg(score["silhouette"].toDouble(),0,'f',4)
                .arg(score["f025"].toDouble(),0,'f',4).arg(score["degrees"].toDouble(),0,'f',2)
                .arg(score["bytes"].toDouble()/1024,0,'f',1));
        }catch(const std::exception& e){message->setText(e.what());}
    }
public:
    void capture(const QString& dest,int index=0){
        if(index==0 && !QDir().mkdir(dest))throw std::runtime_error("new screenshot directory required");
        side->setCurrentIndex(index);
        QTimer::singleShot(450,this,[this,dest,index]{
            auto file=dest+"/"+side->currentText()+".png";
            if(!view->isVisible() || !view->isValid() || !windowHandle()->screen()->grabWindow(winId()).save(file)){
                std::cerr<<message->text().toStdString()<<std::endl;
                qApp->exit(2);return;
            }
            if(index+1==side->count())qApp->quit();
            else capture(dest,index+1);
        });
    }
    explicit Study(QString path){
        root=QFileInfo(path).canonicalPath();
        auto report=readJson(path);
        auto format=report["format"].toString();
        conditions=format=="condition-probe-v1";
        QString title,selector;
        if(format=="paired-height-v1"){
            arms=QStringList{"local","calibrated"};
            title="E2k  扁平件高度校正";selector="實心場";
        }else if(format=="paired-local-v1"){
            arms=QStringList{"delta","local"};
            title="E2j  凍結實心場與局部編輯";selector="生成方式";
        }else if(format=="paired-axis-v1"){
            arms=QStringList{"delta","axis"};
            title="E2i  最弱截面監督";selector="損失對照";
        }else if(format=="paired-fourier-v1"){
            arms=QStringList{"delta","fourier"};
            title="E2g  等寬多頻座標";selector="座標對照";
        }else if(format=="paired-difference-v1"){
            arms=QStringList{"attributes","delta"};
            title="E2f  配對差異區監督";selector="損失對照";
        }else if(format=="paired-attributes-v1"){
            arms=QStringList{"text","attributes"};
            title="E2e  文字與顯式屬性";selector="條件來源";
        }else if(format=="paired-prior-v1"){
            arms=QStringList{"single","multi"};
            title="E2d  條件場短訓驗證";selector="訓練措辭";
        }
        prior=!arms.isEmpty();
        paired=prior || format=="paired-solids-v1";
        refinement=paired || conditions || format=="refine-probe-v1";
        if(!prior){
            title=paired?"E2d  合成訓練與驗證資料":conditions?"E2c  文字條件對照":refinement?"E2b  文字生成精修":"E1  已知網格重建";
            selector=paired?"目標形狀":conditions?"用詞與輪數上限":refinement?"策略與輪數上限":"每軸格數";
        }
        setWindowTitle(QString("GENESIS Studio   /   ")+title);
        resize(1060,780);
        setStyleSheet("QWidget {background:#10161f;color:#dae7ec;font:16px 'Noto Sans CJK TC';}"
                      "QComboBox,QPushButton{background:#25364a;padding:7px;}");
        auto layout=new QVBoxLayout(this);
        layout->addWidget(label(QString("GENESIS   /   ")+title+"    ·    OFFLINE    ·    唯讀，無世界提交","color:#68e5c6"));
        auto bar=new QHBoxLayout;layout->addLayout(bar);
        bar->addWidget(objects,1);
        if(paired)loadPairs(report);
        else if(refinement)loadRefinement(report);
        else {side->addItems({"32","64","128"});side->setCurrentIndex(1);}
        bar->addWidget(label(selector));bar->addWidget(side);
        auto wire=new QCheckBox("線框");bar->addWidget(wire);
        auto reset=new QPushButton("重置視角");bar->addWidget(reset);
        connect(reset,&QPushButton::clicked,this,[this]{view->camera(22,15);});
        connect(wire,&QCheckBox::toggled,this,[this](bool on){view->mode=on?2:1;view->update();});
        layout->addWidget(message);layout->addWidget(view,1);layout->addWidget(stats);
        layout->addWidget(label("左鍵旋轉    /    右鍵平移    /    滾輪縮放    ·    切換時保留相機"));
        if(!refinement){
            cases=report["cases"].toArray();
            if(report["format"]!="studio-ed-v1" || report["split"]!="val" || cases.size()!=36)
                throw std::runtime_error("Expected E1, E2b, E2c, E2d, E2e, E2f, E2g, E2i, E2j or E2k scores.json");
            for(auto value:cases){
                auto row=value.toObject();
                objects->addItem(row["id"].toString()+"   /   "+row["label"].toString());
            }
        }
        for(auto box:{objects,side})
            connect(box,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{refresh();});
        if(prior && arms.first()!="single"){
            objects->setCurrentIndex(arms.last()=="axis" || arms.last()=="local"?4:6);
            auto top=new QPushButton("頂面");
            bar->addWidget(top);
            connect(top,&QPushButton::clicked,this,[this]{view->camera(0,90);});
        }
        view->mode=1;view->camera(22,format=="paired-local-v1"?76:15);refresh();
    }
};

#include "review.hpp"

class Studio : public QWidget {
    QProcess process;
    QElapsedTimer clock;
    QTimer timeout;
    View* view=new View;
    QComboBox *mode=new QComboBox,*display=new QComboBox,*history=new QComboBox,*item=new QComboBox;
    QSpinBox *seed=new QSpinBox,*steps=new QSpinBox,*refine=new QSpinBox;
    QPlainTextEdit *prompt=new QPlainTextEdit,*trace=new QPlainTextEdit;
    QLabel *status=label("READY"),*summary=label("等待生成"),*source=label(""),*metrics=label(""),
           *heading=label("等待第一件作品"),*detail=label(""),*input=label("");
    QListWidget* links=new QListWidget;
    QWidget *controls=new QWidget,*edits=new QWidget;
    QPushButton *generate=nullptr,*color=nullptr,*turn=nullptr,*unsafe=nullptr,*equip=nullptr;
    QString world,folder,run,request,design,next,action;
    int head=-1,smoke=-1;
    QString evidence, firstWorld;
    bool busy=false;
    QJsonArray parts;
    QJsonObject receipt;
    void log(QString message){trace->appendPlainText(QTime::currentTime().toString("HH:mm:ss")+"   "+message);}
    void badge(QString text,QString color){
        status->setText(text);
        status->setStyleSheet("font-weight:600; color:"+color+";padding:6px 10px;background:#121a24;border-radius:5px;");
    }
    QPushButton* button(QLayout* row,QString text,std::function<void()> fn){
        auto b=new QPushButton(text);row->addWidget(b);
        connect(b,&QPushButton::clicked,this,[fn]{fn();});return b;
    }
    void selectMode(){
        bool obj=mode->currentIndex()==1;
        prompt->setPlainText(obj?ring:aster);prompt->setEnabled(mode->currentIndex()!=2);
        input->setText(obj?"24³ 文字條件流  /  獨立診斷":"Aster 骨架  /  服裝輪廓流 + 距離場");
    }
    void create(){
        bool obj=mode->currentIndex()==1;
        QString text=prompt->toPlainText().trimmed();
        if(mode->currentIndex()==2){
            design=QFileDialog::getOpenFileName(this,"正交三面圖",{},"PNG (*.png)");
            if(design.isEmpty())return;
        }else if(text.isEmpty() || text.size()>2048){
            badge("REJECT   請檢查文字長度","#ffac82");return;
        }
        const auto model=obj?object:outfit;
        QStringList args;
        if(obj)args=QStringList{model,text,"@output","--heun","--views","3","--size","512","--strict","--iterations"};
        else args=QStringList{"create",model,"@output","--owner","aster",
            mode->currentIndex()==2?"--sheet":"--prompt",mode->currentIndex()==2?design:text,"--refine"};
        args<<QString::number(refine->value())<<"--seed"<<QString::number(seed->value())
            <<"--threads"<<"2"<<"--steps"<<QString::number(steps->value());
        start(obj?"object":"create",args);
    }
    void edit(QString op,QJsonObject event){
        if(world.isEmpty() || history->currentIndex()!=head || busy)return;
        event["format"]="outfit-intent-v1";event["actor"]="aster";event["event_id"]="ui_"+token();
        event["expected_revision"]=head;event["op"]=op;
        start("apply",{"apply",outfit,world,"@event"},event);
    }
public:
    void reopen(QString path){
        QString base=QDir("workspace/studio").canonicalPath();
        QString target=QDir(path).canonicalPath();
        if(base.isEmpty() || QFileInfo(target).fileName()!="world" ||
           QFileInfo(target).dir().absolutePath()!=base+"/"+QFileInfo(target).dir().dirName()){
            badge("REJECT   請選 Studio 作品的 world 目錄","#ffab85");return;
        }
        start("verify",{"verify",QDir().relativeFilePath(target)});
    }
private:
    void start(QString verb,QStringList args,QJsonObject event={}){
        if(busy)return;
        action=verb;
        run="workspace/studio/"+QDateTime::currentDateTime().toString("yyyyMMdd-hhmmss-")+token().left(10);
        if(!QDir().mkdir(run)){badge("ERROR   無法保存","#ffac82");return;}
        QString exe="build/runtime/bin/genesis-"+QString(verb=="object"?"run":verb=="audit"?"check":"outfit");
        next=verb=="apply"?world:run+(verb=="object"?"/object":"/world");
        if(verb=="apply"){
            args[3]=run+"/intent.json";
            if(!save(args[3],event)){badge("ERROR   意圖寫入失敗","#ffac82");return;}
        }else if(verb=="verify" || verb=="audit")next=args[1];
        else args[2]=next;
        QString model=verb=="object"?object:outfit;
        receipt={{"action",verb},{"exe",exe},{"argv",QJsonArray::fromStringList(args)},
                 {"binary_sha256",hashFile(exe)},{"manifest_sha256",hashFile(model+"/manifest.json")}};
        if(verb=="create" && mode->currentIndex()==2)receipt["image_sha256"]=hashFile(design);
        if(!save(run+"/request.json",receipt)){badge("ERROR   無法保存請求","#ffac82");return;}
        busy=true;controls->setEnabled(false);history->setEnabled(false);
        badge("RUNNING   原生執行中","#ffcd87");
        log(verb+"   →   "+exe+"   ·   "+run);
        clock.start();timeout.start(120000);process.start(exe,args);
    }
    void finish(int code){
        if(!busy)return;
        timeout.stop();busy=false;history->setEnabled(true);controls->setEnabled(true);
        auto err=process.readAllStandardError();
        auto out=process.readAllStandardOutput();
        receipt["exit"]=code;receipt["stderr"]=QString::fromUtf8(err);receipt["stdout"]=QString::fromUtf8(out);
        receipt["wall_ms"]=double(clock.elapsed());
        QString message=QString::fromUtf8(err).trimmed();
        bool accepted=false;
        if(action=="audit"){
            auto audit=QJsonDocument::fromJson(out).object();
            message=audit["incomplete"].toString("請查看 result.json");
            if(code==0 && audit["status"]=="PASS"){
                badge("PASS   靜態複檢","#65e5bd");log("限額複檢通過");accepted=true;
            }
        }else if(code==0){
            try{
                int rev=action=="object"?-1:action=="apply"?head+1:0;
                if(action=="verify"){
                    auto match=QRegularExpression("^([0-9]+) revisions, [a-f0-9]{64} PASS$").match(QString::fromUtf8(out).trimmed());
                    rev=match.captured(1).toInt()-1;
                    if(rev<0 || rev>999999)throw std::runtime_error("Invalid revision count");
                }
                QString path=rev<0?next:next+"/"+revision(rev);
                observe(path,rev);
                world=rev<0?QString():next;head=rev;
                QSignalBlocker block(history);
                history->clear();
                if(rev<0)history->addItem("獨立物件");
                for(int i=0;i<=rev;i++)history->addItem(revision(i));
                history->setCurrentIndex(qMax(0,rev));
                edits->setEnabled(rev>=0);
                accepted=true;
                receipt["asset"]=path;receipt["mesh_sha256"]=hashFile(path+"/mesh.obj");
                receipt["report_sha256"]=hashFile(path+"/report.json");
                log(QString("PASS   ·   %1 ms   ·   %2").arg(clock.elapsed()).arg(path));
            }catch(const std::exception& e){
                message=e.what();edits->setEnabled(false);
            }
        }
        if(!accepted){
            QString tag=code==3?"UNVERIFIED":code==2?"FAIL · REJECT":code==1?"REJECT":"ERROR · UNKNOWN";
            badge(tag,"#ffab85");
            if(code==2 || code==3){
                auto audit=QJsonDocument::fromJson(action=="audit"?out:err).object();
                QStringList failed;
                for(auto row:audit["pairs"].toArray()){
                    auto p=row.toObject();
                    if(p["status"]=="FAIL")failed<<p["a"].toString()+" × "+p["b"].toString();
                }
                if(!failed.isEmpty())message=failed.join("  /  ");
                message=(action=="audit"?"唯讀複檢，原版本未變。":"未提交。")+message;
            }
            log(QString("%1   ·   %2 ms   ·   %3").arg(tag).arg(clock.elapsed()).arg(message.simplified().left(175)));
        }
        receipt["observed"]=accepted;
        if(!save(run+"/result.json",receipt))log("ERROR   result.json 寫入失敗");
        if(smoke>=0)QTimer::singleShot(500,this,[this,accepted,code]{checkDemo(accepted,code);});
    }
    void observe(QString path,int rev){
        auto r=readJson(path+"/report.json");
        if(r["collision"].toObject()["status"]!="PASS" || r["diagnostic_only"].toBool())
            throw std::runtime_error("No validated result");
        bool obj=rev<0;
        QJsonObject state;
        if(!obj){
            if(r["revision"].toInt(-1)!=rev)throw std::runtime_error("Wrong revision");
            auto files=r["files"].toObject();
            for(QString name:{"mesh.obj","color.f32","state.json"})
                if(files[name].toString().size()!=64 || hashFile(path+"/"+name)!=files[name].toString())
                    throw std::runtime_error("Asset hash mismatch");
            state=readJson(path+"/state.json");
        }
        auto mesh=layer::loadMesh((path+"/mesh.obj").toStdString());
        auto listed=r["links"].toArray();
        if(mesh.faces.size()!=size_t(r["faces"].toInt()) || mesh.points.size()!=size_t(r["vertices"].toInt()))
            throw std::runtime_error("Mesh count mismatch");
        view->load(std::move(mesh),listed,path);folder=path;parts=listed;
        heading->setText(obj?"文字物件   /   "+r["prompt"].toString().left(44):
            "Aster   /   "+revision(rev)+"   ·   "+r["event"].toObject()["op"].toString());
        summary->setText(QString("%1 頂點    %2 三角面\n%3").arg(r["vertices"].toInt()).arg(r["faces"].toInt())
          .arg(obj?"尺度未知  ·  24³":QString("%1 部件  ·  m   /   %2 檢查對").arg(parts.size()).arg(r["collision"].toObject()["pair_count"].toInt())));
        if(!obj)summary->setText(summary->text()+QString("\n頭 %1    左臂 %2 rad").arg(r["pose"].toObject()["head"].toDouble()).arg(r["pose"].toObject()["left_arm"].toDouble()));
        badge(obj?"PASS   靜態診斷":"PASS   已提交","#65e5bd");
        source->setText(obj?"ONNX  ·  文字條件生成\n黏土預覽，材質圖見輸出資料夾":"ONNX  ·  條件衣物生成\n程序人偶、飾品、頂點色");
        metrics->setText(QString("CPU   %1 ms    /    %2 MiB").arg(r[obj?"total_ms":"generation_and_check_ms"].toDouble(),0,'f',0)
                         .arg(r[obj?"peak_rss_kib":"peak_kib"].toInt()/1024));
        links->clear();item->clear();detail->setText(obj?"無部件語意標註":"點選部件查看附著關係");
        for(auto p:parts){
            auto l=p.toObject();
            links->addItem(l["id"].toString()+"   ·   "+l["role"].toString());
        }
        item->addItems(state["items"].toObject().keys());item->setCurrentText("dress");
        if(obj)links->addItem("mesh   ·   single field");
        log("觀測   "+path+"   ·   "+metrics->text());
    }
    void checkDemo(bool ok,int code){
        if(!view->isValid() || (smoke==3?code!=2:smoke==6?code!=3:!ok)){
            std::cerr<<trace->toPlainText().toStdString()<<std::endl;qApp->exit(1);return;
        }
        QString name=QStringList{"create","color","pose","reject","object","reopen","unknown"}[smoke];
        if(!screenShot(evidence+"/"+name+".png")){qApp->exit(2);return;}
        std::cout<<name.toStdString()<<" "<<run.toStdString()<<" "<<folder.toStdString()<<std::endl;
        switch(smoke++){
        case 0: firstWorld=world;color->click();break;
        case 1: turn->click();break;
        case 2: unsafe->click();break;
        case 3: mode->setCurrentIndex(1);generate->click();break;
        case 4:
            display->setCurrentIndex(2);
            view->camera(0,75);
            QTimer::singleShot(400,this,[this]{
                if(!screenShot(evidence+"/wire.png")){qApp->exit(2);return;}
                display->setCurrentIndex(0);
                reopen(firstWorld);
            });
            break;
        case 5: start("audit",{folder,"--max-tests","1"});break;
        default:qApp->quit();
        }
    }
    bool screenShot(QString path){
        if(QFile::exists(path))return false;
        return windowHandle()->screen()->grabWindow(winId()).save(path);
    }
    void closeEvent(QCloseEvent* e) override {
        if(busy){log("請等待原生交易結束再關閉");e->ignore();}
    }
public:
    Studio(){
        resize(1390,880);setWindowTitle("GENESIS Studio   /   PoC v0.1");
        setStyleSheet(R"(
            QWidget {background:#10161f;color:#d8e4ee;font:14px 'Noto Sans CJK TC';}
            QComboBox,QPlainTextEdit,QSpinBox,QListWidget {background:#192331;border:1px solid #304052;border-radius:5px;padding:5px;}
            QPushButton {background:#222f40;border:1px solid #354659;border-radius:5px;padding:6px 10px;}
            QPushButton:hover {background:#30475b;border-color:#57c8b1;}
            QPushButton:disabled,QComboBox:disabled {color:#657386;}
            QListWidget::item {padding:3px;}
            QListWidget::item:selected {background:#30596a;}
            QSplitter::handle {background:#2b3645;}
        )");
        auto root=new QVBoxLayout(this);root->setContentsMargins(22,15,22,14);root->setSpacing(12);
        auto top=new QHBoxLayout;root->addLayout(top);
        top->addWidget(label("GENESIS   /   STUDIO","font-size:22px;font-weight:bold;color:#68e5c6"));
        top->addWidget(label("    PoC    0.1     ·     本機研究環境","color:#95aabe"));
        top->addStretch();top->addWidget(status);
        button(top,"E5 造物驗收",[]{auto w=new review::Review;w->setAttribute(Qt::WA_DeleteOnClose);w->show();});
        button(top,"研發對照",[this]{
            auto path=QFileDialog::getOpenFileName(this,"E1 / E2b / E2c / E2d scores.json","workspace/ed","scores.json");
            if(path.isEmpty())return;
            try{
                auto study=new Study(path);
                study->setAttribute(Qt::WA_DeleteOnClose);study->show();
            }catch(const std::exception& e){log(e.what());}
        });
        button(top,"截圖",[&]{QString p="workspace/studio/"+token()+".png";log(screenShot(p)?p:"截圖失敗");});
        button(top,"開啟產物",[&]{QDesktopServices::openUrl(QUrl::fromLocalFile(QDir(folder.isEmpty()?"workspace/studio":folder).absolutePath()));});
        auto body=new QHBoxLayout;root->addLayout(body,1);body->setSpacing(18);
        auto scroll=new QScrollArea;
        scroll->setFrameShape(QFrame::NoFrame);scroll->setWidgetResizable(true);
        scroll->setWidget(controls);scroll->setFixedWidth(280);body->addWidget(scroll);
        auto left=new QVBoxLayout(controls);left->setContentsMargins(0,0,0,0);left->setSpacing(6);
        QString accent="color:#73d8c6;font-weight:bold";
        left->addWidget(label("01    造物條件",accent));
        mode->addItems({"服裝世界   /   文字","獨立物件   /   文字","服裝世界   /   三面圖 PNG"});
        left->addWidget(mode);left->addWidget(input);
        prompt->setFixedHeight(80);left->addWidget(prompt);
        connect(mode,qOverload<int>(&QComboBox::currentIndexChanged),this,[&]{selectMode();});
        selectMode();
        auto params=new QFormLayout;left->addLayout(params);
        seed->setRange(0,2147483647);seed->setValue(17);
        steps->setRange(1,64);steps->setValue(20);refine->setRange(0,12);refine->setValue(8);
        params->addRow("隨機種子",seed);params->addRow("生成步數",steps);params->addRow("精修預算",refine);
        generate=button(left,"生成新作品",[&]{create();});
        generate->setStyleSheet("background:#65dec0;color:#0d2527;font-weight:bold;padding:10px");
        button(left,"重開服裝世界…",[&]{
            auto path=QFileDialog::getExistingDirectory(this,"選擇作品的 world 目錄","workspace/studio");
            if(!path.isEmpty())reopen(path);
        });
        left->addSpacing(8);left->addWidget(label("02    局部操作   /   最新世界",accent));
        auto form=new QVBoxLayout(edits);form->setContentsMargins(0,0,0,0);
        form->addWidget(item);
        color=button(form,"選定配件換色   ·   青綠格紋",[&]{
            edit("adjust",{{"id",item->currentText()},{"changes",QJsonObject{{"color","#235456"},{"trim","#cfb990"},{"pattern","check"}}}});
        });
        equip=button(form,"加上胸針",[&]{
            edit("equip",{{"item",QJsonObject{{"id","lapel"},{"kind","brooch"},{"color","#b7233a"}}}});
        });
        button(form,"卸下選定部件",[&]{edit("unequip",{{"id",item->currentText()}});});
        turn=button(form,"轉頭   +0.55 rad",[&]{edit("pose",{{"angles",QJsonObject{{"head",.55}}}});});
        unsafe=button(form,"測試碰撞   /   左臂 +0.65 rad",[&]{edit("pose",{{"angles",QJsonObject{{"left_arm",.65}}}});});
        left->addWidget(edits);edits->setEnabled(false);left->addStretch();
        auto middle=new QVBoxLayout;body->addLayout(middle,1);middle->addWidget(heading);
        auto bar=new QHBoxLayout;middle->addLayout(bar);
        display->addItems({"預覽","灰模","線框","部件色"});
        bar->addWidget(display);connect(display,qOverload<int>(&QComboBox::currentIndexChanged),this,[&](int n){view->mode=n;view->update();});
        button(bar,"正面",[&]{view->camera(0,0);});button(bar,"側面",[&]{view->camera(90,0);});
        button(bar,"背面",[&]{view->camera(180,0);});button(bar,"頂面",[&]{view->camera(0,90);});
        button(bar,"重置",[&]{links->setCurrentRow(-1);view->camera(22,14);});
        middle->addWidget(view,1);
        middle->addWidget(label("左鍵旋轉    /    右鍵平移    /    滾輪縮放    ·    OpenGL  預覽光照","color:#99adbf"));
        auto right=new QWidget;right->setFixedWidth(275);body->addWidget(right);
        auto info=new QVBoxLayout(right);info->setContentsMargins(0,0,0,0);info->setSpacing(10);
        info->addWidget(label("03    版本與幾何",accent));info->addWidget(history);info->addWidget(summary);
        button(info,"限額複檢   /   1 次測試",[&]{
            if(!busy && !folder.isEmpty())start("audit",{folder,"--max-tests","1"});
        });
        info->addWidget(links,1);info->addWidget(detail);info->addWidget(source);info->addWidget(metrics);
        info->addWidget(label("UNVERIFIED    承重、動態布料\n未接入    自主決策、神經材質場","color:#e1ae70"));
        connect(links,&QListWidget::currentRowChanged,this,[&](int i){
            auto o=parts.at(i).toObject();view->first=o["first_face"].toInt();view->count=o["faces"].toInt();
            detail->setText(i<0 || o.isEmpty()?"":QString("%1  ←  %2\n%3 三角面   粗糙度 %4").arg(o["id"].toString(),o["parent"].toString("root"))
                            .arg(view->count).arg(o["roughness"].toDouble()));
            view->update();
        });
        connect(history,qOverload<int>(&QComboBox::activated),this,[&](int i){
            if(busy || world.isEmpty())return;
            edits->setEnabled(false);
            try{observe(world+"/"+revision(i),i);edits->setEnabled(i==head);}
            catch(const std::exception& e){log(e.what());badge("ERROR","#ffab85");}
        });
        trace->setReadOnly(true);trace->setMaximumBlockCount(200);trace->setFixedHeight(92);
        root->addWidget(label("執行紀錄     /     REQUEST    →    CANDIDATE    →    VALIDATE    →    COMMIT  或  REJECT",accent));
        root->addWidget(trace);
        log("就緒    ·    點選生成新作品。服裝事件由 genesis-outfit 提交，獨立物件只作診斷。");
        timeout.setSingleShot(true);
        connect(&timeout,&QTimer::timeout,this,[&]{log("超時，結果待核對");process.kill();});
        connect(&process,&QProcess::errorOccurred,this,[&](QProcess::ProcessError error){
            if(error==QProcess::FailedToStart)finish(-1);
        });
        connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,
                [&](int code,QProcess::ExitStatus status){finish(status==QProcess::NormalExit?code:-1);});
    }
    void demo(QString path){
        if(!QDir().mkdir(path)){std::cerr<<"new evidence folder required\n";std::exit(2);}
        evidence=path;smoke=0;QTimer::singleShot(400,this,[this]{generate->click();});
    }
};
}

int main(int argc,char** argv){
    QSurfaceFormat format;format.setDepthBufferSize(24);format.setSamples(4);
    format.setVersion(2,1);QSurfaceFormat::setDefaultFormat(format);
    QApplication app(argc,argv);
    if((argc==2 && QString(argv[1])=="--review") || (argc==3 && QString(argv[1])=="--check-review")){
        QString dest=argc==3?QString(argv[2]):QString();
        if(argc==3 && !QDir().mkdir(dest))return 2;
        review::Review window(dest);window.show();return app.exec();
    }
    if((argc==3 || (argc==5 && QString(argv[3])=="--capture")) && QString(argv[1])=="--study"){
        try{
            Study study(argv[2]);study.show();
            if(argc==5)study.capture(argv[4]);
            return app.exec();
        }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
    }
    Studio window;window.show();
    if(argc==3 && QString(argv[1])=="--check")window.demo(argv[2]);
    else if(argc==3 && QString(argv[1])=="--open")window.reopen(argv[2]);
    return app.exec();
}
