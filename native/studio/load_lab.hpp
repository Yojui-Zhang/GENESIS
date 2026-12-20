#pragma once
#include "redesign.hpp"
#include <QtWidgets>
#include <random>

namespace sandbox {
class LoadLab final:public QDialog {
    QComboBox *policy=new QComboBox, *noise=new QComboBox;
    QLabel *history=new QLabel, *bounds=new QLabel, *summary=new QLabel;
    QPushButton *designButton=new QPushButton("重新設計");
    QPushButton *next=new QPushButton, *reveal=new QPushButton("揭示留出結果");
    QTableWidget *table=new QTableWidget(5,4);
    const std::vector<double> pool{200,225,240,250,260,275,290,305,317};
    const std::array<int,5> held{235,255,270,300,312};
    AxialInverse model;
    int count=0;
    std::vector<double> remaining,errors;
    QStringList trace;
    std::mt19937 random;
    static double sample(double load,int hz){
        Axial bar;
        bar.peak=load*1e6;
        bar.hz=hz;
        return bar.at(2*hz).strain()*1e6;
    }
    static QString range(AxialInverse::Range r){
        return QString("%1 – %2").arg(r.low,0,'f',3).arg(r.high,0,'f',3);
    }
    void updatePanel(bool show){
        bounds->setText(QString("屈服強度 Y   %1 MPa     ·     硬化模數 H   %2 GPa")
            .arg(range(model.yieldMPa()),range(model.hardeningGPa())));
        history->setText(trace.isEmpty()?"尚未量測。每次使用全新測件，卸載後讀取殘餘伸長。":trace.join("     "));
        designButton->setEnabled(count==3);
        next->setEnabled(count<3);
        next->setText(count<3?QString("第 %1 次量測").arg(count+1):"量測完成");
        reveal->setEnabled(count==3 && !show);
        int hits=0;
        double width=0;
        for(int i=0;i<5;++i){
            auto r=model.predictUm(held[i]);
            width+=r.width();
            QStringList row{QString::number(held[i]),range(r),"—","未揭示"};
            if(show){
                double truth=sample(held[i],120);
                bool ok=r.low<=truth+1e-6 && truth<=r.high+1e-6;
                hits+=ok;
                row[2]=QString::number(truth,'f',3);
                row[3]=ok?"涵蓋":"超出";
            }
            for(int j=0;j<4;++j){
                auto item=new QTableWidgetItem(row[j]);
                item->setTextAlignment(Qt::AlignCenter);
                table->setItem(i,j,item);
            }
        }
        summary->setText(QString("平均預測全寬   %1 μm     ·     ").arg(width/5,0,'f',3)
            +(show?QString("涵蓋 %1 / 5     ·     真值 Y 250 MPa、H 20 GPa").arg(hits)
                  :"參數仍有多解，卸載端點無法辨識彈性模數 E"));
    }
    void restart(){
        count=0;
        trace.clear();
        model=AxialInverse{};
        remaining=pool;
        errors.clear();
        std::mt19937 rng(1201);
        random.seed(1202);
        for(size_t i=0;i<pool.size();++i){
            double e=noise->currentData().toDouble();
            errors.push_back(std::uniform_real_distribution<double>(-e,e)(rng));
        }
        updatePanel(false);
    }
    void measure(){
        if(count>=3)return;
        double load=317;
        if(count){
            if(policy->currentIndex()==0)load=count==1?260:290;
            else if(policy->currentIndex()==1)load=model.nextLoad(remaining);
            else load=remaining.at(std::uniform_int_distribution<int>(0,remaining.size()-1)(random));
        }
        double y=sample(load,60)+errors.at(std::find(pool.begin(),pool.end(),load)-pool.begin());
        model.observe(load,y,noise->currentData().toDouble());
        remaining.erase(std::find(remaining.begin(),remaining.end(),load));
        trace<<QString("%1 MPa → %2 μm").arg(load).arg(y,0,'f',2);
        ++count;
        updatePanel(false);
    }
public:
    explicit LoadLab(QWidget* parent):QDialog(parent){
        setWindowTitle("GENESIS Studio  /  WF3a  ·  材料反推");
        resize(860,520);
        auto layout=new QVBoxLayout(this);
        layout->setContentsMargins(22,20,22,20);
        layout->setSpacing(14);
        auto title=new QLabel("材料反推    /    單軸合成測件  ·  1 m    /    三次量測，五組留出載荷");
        title->setStyleSheet("color:#76dfda;font-size:20px;font-weight:bold;");
        layout->addWidget(title);
        auto controls=new QHBoxLayout;
        policy->addItems({"固定選載","主動選載","隨機選載"});
        noise->addItem("±10 μm",10);
        noise->addItem("±50 μm",50);
        auto reset=new QPushButton("重來");
        for(auto w:std::array<QWidget*,6>{policy,noise,next,reveal,designButton,reset})controls->addWidget(w);
        layout->addLayout(controls);
        layout->addWidget(history);
        layout->addWidget(bounds);
        table->setHorizontalHeaderLabels({"峰值 MPa","預測殘餘伸長 μm","實測 μm","驗證結果"});
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        table->verticalHeader()->hide();
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->setSelectionMode(QAbstractItemView::NoSelection);
        table->setStyleSheet("QHeaderView::section{background:#254054;padding:8px;} QTableWidget{gridline-color:#405263;}");
        table->verticalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        layout->addWidget(table);
        layout->addWidget(summary);
        layout->addWidget(new QLabel("僅供合成診斷    ·    種子 1201 / 1202    ·    切換設定會重置量測    ·    不寫入世界"));
        connect(next,&QPushButton::clicked,this,[this]{measure();});
        connect(reveal,&QPushButton::clicked,this,[this]{updatePanel(true);});
        connect(designButton,&QPushButton::clicked,this,[this]{
            RedesignDialog dialog(this,model);
            dialog.exec();
        });
        connect(reset,&QPushButton::clicked,this,[this]{restart();});
        for(auto box:{policy,noise})
            connect(box,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{restart();});
        restart();
    }
    void check(const QString& folder){
        for(int e:{1,0})for(int k:{2,1,0}){
            policy->setCurrentIndex(k);
            noise->setCurrentIndex(e);
            require(!reveal->isEnabled() && !designButton->isEnabled() && count==0,"lab reset");
            for(int i=0;i<3;++i){
                next->click();
                require(table->item(0,2)->text()=="—","early reveal");
            }
            reveal->click();
            require(summary->text().contains("5 / 5"),"uncovered load");
        }
        require(grab().save(folder+"/loads.png"),"cannot capture load lab");
        require(designButton->isEnabled(),"design disabled");
        RedesignDialog dialog(this,model);
        dialog.show();
        dialog.check(folder);
    }
};
}
