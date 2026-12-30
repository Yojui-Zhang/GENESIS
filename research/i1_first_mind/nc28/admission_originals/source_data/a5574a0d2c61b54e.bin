#pragma once
#include "view.hpp"
#include "../world/axial_design.hpp"

namespace sandbox {
class RedesignDialog final:public QDialog {
    AxialInverse material;
    QComboBox *scenario=new QComboBox;
    QCheckBox *lock=new QCheckBox("鎖定 100 mm");
    QLabel *limits=new QLabel,*outcome=new QLabel,*legend=new QLabel;
    View *scene=new View;
    QTableWidget *table=new QTableWidget(2,6);
    void refresh(){
        auto goal=goals[scenario->currentIndex()];
        goal.locked=lock->isChecked();
        const auto plan=redesign(material,goal);
        limits->setText(QString("峰值拉力  %1 kN      永久伸長上限  %2 μm      質量上限  %3 kg")
                        .arg(goal.forceKN).arg(goal.limitUm).arg(goal.maxKg));
        Mesh mesh;
        table->clearContents();
        auto showSection=[&](const Section& s,int row){
            auto test=checkSection(s);
            bool fits=test.massKg<=goal.maxKg+1e-8 && test.residualUm<=goal.limitUm+1e-6;
            require(!row || fits,"candidate verification failed");
            QStringList cells{row?"候選":"原件",QString::number(s.mm),
                QString::number(test.massKg,'f',2),QString::number(s.stressMPa,'f',2),
                QString::number(s.residualUm.high,'f',2),QString::number(test.residualUm,'f',2)};
            for(int j=0;j<cells.size();++j){
                auto item=new QTableWidgetItem(cells[j]);
                item->setTextAlignment(Qt::AlignCenter);
                table->setItem(row,j,item);
            }
            int offset=int(mesh.points.size());
            for(auto v:test.unloaded.points){
                v[1]-=s.mm/2000.;
                v[2]+= (plan.candidate?(row?-.12:.12):0.)-s.mm/2000.;
                mesh.points.push_back(v);
            }
            for(auto f:test.unloaded.faces){
                for(auto& id:f)id+=offset;
                mesh.faces.push_back(f);
            }
        };
        auto original=squareSection(material,goal.forceKN,100);
        showSection(original,0);
        if(plan.candidate){
            auto s=*plan.candidate;
            showSection(s,1);
            outcome->setText(QString("驗證通過    ·    %1 mm 方形截面    ·    質量變化 %2 kg    ·    預測上界距限制 %3 μm")
                .arg(s.mm).arg(s.massKg-original.massKg,0,'f',2)
                .arg(goal.limitUm-s.residualUm.high,0,'f',2));
        }else{
            outcome->setText(plan.status==Decision::uncertain?
                "待補測    ·    仍有相容材料可能超限，保留原件供比較":
                "無可行候選    ·    目前條件下，支援範圍內沒有截面能符合全部限制");
        }
        legend->setText(plan.candidate?"青色  原件    /    橘色  候選    ·    卸載後實際比例":"僅顯示卸載後原件");
        scene->load(std::move(mesh),{},QString());
        scene->camera(23,16,1);
        scene->tint({.38,.85,.84},8);
    }
public:
    RedesignDialog(QWidget* parent,const AxialInverse& model):QDialog(parent),material(model){
        setWindowTitle("GENESIS Studio  /  WF3a  ·  反事實比較");
        resize(940,650);
        auto layout=new QVBoxLayout(this);
        layout->setContentsMargins(20,18,20,18);
        layout->setSpacing(12);
        auto controls=new QHBoxLayout;
        auto title=new QLabel("截面重新設計");
        title->setStyleSheet("color:#76dfda;font-size:20px;font-weight:bold;");
        scenario->addItems({"加強","減重","維持","質量受限"});
        controls->addWidget(title);controls->addWidget(scenario);controls->addWidget(lock);
        controls->addStretch();controls->addWidget(legend);
        layout->addLayout(controls);
        layout->addWidget(limits);
        layout->addWidget(scene,1);
        table->setHorizontalHeaderLabels({"測件","邊長 mm","質量 kg","應力 MPa","預測上界 μm","模擬殘餘 μm"});
        table->verticalHeader()->hide();
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        table->verticalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->setSelectionMode(QAbstractItemView::NoSelection);
        table->setFixedHeight(124);
        table->setStyleSheet("QHeaderView::section{background:#254054;padding:8px;} QTableWidget{gridline-color:#405263;}");
        layout->addWidget(table);
        layout->addWidget(outcome);
        layout->addWidget(new QLabel("WF3a 合成診斷    ·    長 1 m    ·    90–120 mm 每 1 mm 搜尋最輕解    ·    不寫入世界"));
        connect(scenario,qOverload<int>(&QComboBox::currentIndexChanged),this,[this]{refresh();});
        connect(lock,&QCheckBox::toggled,this,[this]{refresh();});
        refresh();
    }
    void check(const QString& folder){
        require(table->item(1,1) && table->item(1,1)->text()=="108","strengthening");
        lock->click();
        require(!table->item(1,1),"locked redesign");
        lock->click();
        scenario->setCurrentIndex(1);
        require(table->item(1,1) && table->item(1,1)->text()=="90","mass reduction");
        scenario->setCurrentIndex(2);
        require(table->item(1,1) && table->item(1,1)->text()=="100","unchanged section");
        scenario->setCurrentIndex(3);
        require(!table->item(1,1),"infeasible design");
        scenario->setCurrentIndex(0);
        require(grab().save(folder+"/redesign.png"),"cannot save redesign");
    }
};
}
