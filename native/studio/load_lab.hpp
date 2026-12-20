#pragma once
#include "redesign.hpp"
#include <QtWidgets>
#include <random>
#include <set>
#include <map>

namespace sandbox {
class LoadLab final:public QDialog {
    QComboBox *policy=new QComboBox, *noise=new QComboBox;
    QLabel *history=new QLabel, *bounds=new QLabel, *summary=new QLabel;
    QPushButton *designButton=new QPushButton("重新設計");
    QPushButton *next=new QPushButton, *reveal=new QPushButton("揭示留出結果");
    QTableWidget *table=new QTableWidget(5,4);
    const std::vector<double> pool{200,225,240,250,260,275,290,305,317};
    const std::array<int,5> held{235,255,270,300,312};
    struct Step {
        AxialInverse model;
        double load=0, reading=0;
    };
    std::array<std::array<Step,4>,3> paths;
    QSlider *cursor=new QSlider(Qt::Horizontal);
    QLabel *position=new QLabel;
    QTableWidget *comparison=new QTableWidget(3,5);
    int count=0;
    bool revealed=false;
    std::vector<double> errors;
    std::mt19937 random;
    const AxialInverse& selected() const {
        return paths.at(policy->currentIndex()).at(cursor->value()).model;
    }
    static QString decision(const Design& plan){
        switch(plan.status){
            case Decision::accepted:return QString("%1 mm").arg(plan.candidate->mm);
            case Decision::uncertain:return "待補測";
            case Decision::infeasible:return "無解";
            case Decision::unsupported:return "超出範圍";
        }
        throw std::logic_error("invalid decision");
    }
    static double sample(double load,int hz){
        Axial bar;
        bar.peak=load*1e6;
        bar.hz=hz;
        return bar.at(2*hz).strain()*1e6;
    }
    static QString range(AxialInverse::Range r){
        return QString("%1 – %2").arg(r.low,0,'f',3).arg(r.high,0,'f',3);
    }
    void updatePanel(){
        const int t=cursor->value();
        const auto& model=selected();
        bool ready=t==3;
        bool show=ready && revealed;
        position->setText(QString("回看  %1 / %2").arg(t).arg(count));
        bounds->setText(QString("屈服強度 Y   %1 MPa     ·     硬化模數 H   %2 GPa     ·     E 未知")
            .arg(range(model.yieldMPa()),range(model.hardeningGPa())));
        QStringList trace;
        for(int k=0;k<3;++k){
            const auto& run=paths[k];
            const auto& estimate=run[t].model;
            QStringList loads;
            for(int j=1;j<=t;++j){
                loads<<QString::number(run[j].load);
                if(k==policy->currentIndex())
                    trace<<QString("%1 MPa → %2 μm").arg(run[j].load).arg(run[j].reading,0,'f',2);
            }
            double width=0;
            for(int h:held)width+=estimate.predictUm(h).width();
            QStringList row{policy->itemText(k),t?loads.join(" → "):"尚未量測",
                            QString::number(width/held.size(),'f',2),
                            decision(redesign(estimate,goals[2])),decision(redesign(estimate,goals[3]))};
            for(int j=0;j<row.size();++j){
                auto item=new QTableWidgetItem(row[j]);
                item->setTextAlignment(Qt::AlignCenter);
                if(k==policy->currentIndex())item->setForeground(QColor("#76dfda"));
                comparison->setItem(k,j,item);
            }
        }
        history->setText(policy->currentText()+"    /    "+(trace.isEmpty()?"先驗範圍，尚無讀數":trace.join("     ")));
        designButton->setEnabled(ready);
        next->setEnabled(count<3);
        next->setText(count<3?QString("第 %1 次量測").arg(count+1):"量測完成");
        reveal->setEnabled(ready && !show);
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
        paths={};
        revealed=false;
        cursor->setMaximum(0);
        errors.clear();
        std::mt19937 rng(1201);
        random.seed(1202);
        for(size_t i=0;i<pool.size();++i){
            double e=noise->currentData().toDouble();
            errors.push_back(std::uniform_real_distribution<double>(-e,e)(rng));
        }
        updatePanel();
    }
    void measure(){
        if(count>=3)return;
        for(int k=0;k<3;++k){
            auto& run=paths[k];
            auto remaining=pool;
            for(int j=1;j<=count;++j)
                remaining.erase(std::find(remaining.begin(),remaining.end(),run[j].load));
            Step step=run[count];
            double load=317;
            if(count){
                if(k==0)load=count==1?260:290;
                else if(k==1)load=step.model.nextLoad(remaining);
                else load=remaining.at(std::uniform_int_distribution<int>(0,remaining.size()-1)(random));
            }
            step.load=load;
            step.reading=sample(load,60)+errors.at(std::find(pool.begin(),pool.end(),load)-pool.begin());
            step.model.observe(load,step.reading,noise->currentData().toDouble());
            run[count+1]=step;
        }
        cursor->setMaximum(++count);
        cursor->setValue(count);
    }
public:
    explicit LoadLab(QWidget* parent):QDialog(parent){
        setWindowTitle("GENESIS Studio  /  WF3a  ·  材料反推");
        resize(980,730);
        auto layout=new QVBoxLayout(this);
        layout->setContentsMargins(22,20,22,20);
        layout->setSpacing(14);
        auto title=new QLabel("材料反推    /    WF3a 合成測件    /    三策略同步量測，各三次");
        title->setStyleSheet("color:#76dfda;font-size:20px;font-weight:bold;");
        layout->addWidget(title);
        auto controls=new QHBoxLayout;
        policy->addItems({"固定選載","主動選載","隨機選載"});
        noise->addItem("±10 μm",10);
        noise->addItem("±50 μm",50);
        auto reset=new QPushButton("重來");
        for(auto w:std::array<QWidget*,6>{policy,noise,next,reveal,designButton,reset})controls->addWidget(w);
        layout->addLayout(controls);
        auto replay=new QHBoxLayout;
        replay->addWidget(position);
        replay->addWidget(cursor,1);
        replay->addWidget(new QLabel("切換策略查看明細    ·    下次量測從最新一步繼續"));
        layout->addLayout(replay);
        comparison->setHorizontalHeaderLabels({"策略","歷次峰值 MPa","平均預測全寬 μm","維持尺寸預判","質量受限預判"});
        comparison->setFixedHeight(140);
        layout->addWidget(comparison);
        layout->addWidget(history);
        layout->addWidget(bounds);
        table->setHorizontalHeaderLabels({"峰值 MPa","預測殘餘伸長 μm","實測 μm","驗證結果"});
        for(auto grid:{comparison,table}){
            grid->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
            grid->verticalHeader()->hide();
            grid->setEditTriggers(QAbstractItemView::NoEditTriggers);
            grid->setSelectionMode(QAbstractItemView::NoSelection);
            grid->setStyleSheet("QHeaderView::section{background:#254054;padding:8px;} QTableWidget{gridline-color:#405263;}");
            grid->verticalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        }
        layout->addWidget(table);
        layout->addWidget(summary);
        layout->addWidget(new QLabel("僅供合成診斷    ·    種子 1201 / 1202    ·    切換噪聲會重置量測    ·    不寫入世界"));
        connect(next,&QPushButton::clicked,this,[this]{measure();});
        connect(reveal,&QPushButton::clicked,this,[this]{revealed=true;updatePanel();});
        connect(designButton,&QPushButton::clicked,this,[this]{
            RedesignDialog dialog(this,selected());
            dialog.exec();
        });
        connect(reset,&QPushButton::clicked,this,[this]{restart();});
        connect(noise,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{restart();});
        connect(policy,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{updatePanel();});
        connect(cursor,&QSlider::valueChanged,this,[this]{updatePanel();});
        restart();
    }
    void check(const QString& folder){
        QJsonArray log;
        for(int e:{1,0}){
            noise->setCurrentIndex(e);
            require(!reveal->isEnabled() && !designButton->isEnabled() && count==0,"lab reset");
            require(comparison->item(0,3)->text()=="待補測","prior uncertainty");
            for(int h:held)require(std::find(pool.begin(),pool.end(),h)==pool.end(),"held leak");
            for(int i=0;i<3;++i){
                next->click();
                require(table->item(0,2)->text()=="—","early reveal");
            }
            auto before=paths;
            reveal->click();
            std::map<double,double> observed;
            for(int k:{2,1,0}){
                policy->setCurrentIndex(k);
                QJsonArray loads,readings;
                std::set<double> seen;
                for(int t=0;t<=3;++t){
                    cursor->setValue(t);
                    require(designButton->isEnabled()==(t==3) && !reveal->isEnabled(),"replay controls");
                    if(t<3)require(table->item(0,2)->text()=="—","replay leak");
                    if(!t)continue;
                    const auto& step=paths[k][t];
                    require(step.load==before[k][t].load && step.reading==before[k][t].reading &&
                            seen.insert(step.load).second && (t>1 || step.load==317),"selection drift");
                    require(observed.emplace(step.load,step.reading).first->second==step.reading,"noise mismatch");
                    loads.append(step.load);readings.append(step.reading);
                }
                require(summary->text().contains("5 / 5"),"uncovered load");
                log.append(QJsonObject{{"policy",policy->currentText()},{"error_um",noise->currentData().toInt()},
                    {"loads_MPa",loads},{"readings_um",readings},{"mean_width_um",comparison->item(k,2)->text().toDouble()},
                    {"maintain",comparison->item(k,3)->text()},{"restricted",comparison->item(k,4)->text()}});
            }
            require(grab().save(folder+(e?"/loads-50.png":"/loads.png")),"cannot capture load lab");
        }
        QFile report(folder+"/comparison.json");
        auto bytes=QJsonDocument(log).toJson();
        require(report.open(QIODevice::NewOnly|QIODevice::WriteOnly) && report.write(bytes)==bytes.size()
                && report.flush(),"comparison log");
        RedesignDialog dialog(this,selected());
        dialog.show();
        dialog.check(folder);
    }
};
}
