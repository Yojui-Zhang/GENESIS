#pragma once

namespace review {
using Object=QJsonObject;
using Array=QJsonArray;

QString number(double n,int digits=2){return QString::number(n,'f',digits);}
QString pairText(Array a,int digits=2){
    return a.size()==2?number(a[0].toDouble(),digits)+" × "+number(a[1].toDouble(),digits):"—";
}
void ensure(bool ok,const char* reason){if(!ok) throw std::runtime_error(reason);}
void validateFile(QString path,QString hash,qint64 limit){
    QFileInfo f(path);
    ensure(f.isFile() && !f.isSymLink() && f.canonicalFilePath()==f.absoluteFilePath() &&
           f.size()>0 && f.size()<=limit && hash.size()==64 && hashFile(path)==hash,"檔案路徑、大小或摘要不符");
}
QString reason(const Object& r){
    auto text=r["reason"].toString();
    if(text=="pin clearance conflict"){
        auto pairs=r["pin_check"].toObject()["pairs"].toArray();
        auto w=pairs.at(0).toObject()["witness"].toObject();
        return QString("量規干涉   ·   %1 對相交三角形").arg(w["crossing_triangle_pairs"].toInt());
    }
    if(text=="unexpected topology"){
        const auto parts=r["components"].toArray();
        return QString("拓撲不符   ·   %1 個分量   ·   Euler %2")
            .arg(parts.size()).arg(parts.at(0).toInt());
    }
    if(text=="insufficient sampled wall")return "實測壁厚低於要求";
    if(text=="unpaired section hits")return "截面交點無法配對";
    if(text.contains("budget"))return "已達檢查上限，未知不放行";
    return text.left(100);
}

// The diagnostic plane uses measured intersections. With no valid section, show
// the actual signed field slice rather than substituting a different mesh.
class Slice final : public QWidget {
    Field field;
    Object data;
public:
    void set(const QString& folder,const Object& r){
        data=r;
        field=layer::read<float>((folder+"/coarse.f32").toStdString(),24*24*24);
        for(float v:field) ensure(std::isfinite(v),"場值非有限數");
        update();
    }
protected:
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.fillRect(rect(),QColor("#17202b"));
        if(field.empty())return;
        const double scale=qMin(width()-20,height()-46)/15.;
        const QPointF origin(width()*.5,height()*.5);
        auto pos=[&](double x,double y){return origin+QPointF(x*scale,-y*scale);};
        auto req=data["request"].toObject();
        auto c=req["center"].toArray();
        const auto center=pos(c.at(0).toDouble(),c.at(1).toDouble());
        auto sample=data["section"].toObject();
        auto inner=sample["inner"].toArray(),outer=sample["outer"].toArray();
        bool measured=inner.size()==64 && outer.size()==64;
        p.setPen(QPen(QColor("#263340"),1));
        for(int i=-7;i<=7;++i){
            p.drawLine(pos(-7,i),pos(7,i));p.drawLine(pos(i,-7),pos(i,7));
        }
        const QColor fill(data["status"]=="PASS"?"#549f9b":"#846056");
        if(measured){
            p.setRenderHint(QPainter::Antialiasing);
            QPainterPath ring;
            for(const auto& values:{outer,inner}){
                QPolygonF poly;
                for(int i=0;i<64;++i){
                    double angle=i*6.283185307179586/64;
                    poly<<center+QPointF(std::cos(angle),-std::sin(angle))*(scale*values[i].toDouble());
                }
                ring.addPolygon(poly);ring.closeSubpath();
            }
            p.setPen(QPen(fill.lighter(150),1.4));p.setBrush(fill);p.drawPath(ring);
        }else{
            p.setPen(Qt::NoPen);p.setBrush(fill);
            for(int x=0;x<24;++x) for(int y=0;y<24;++y)
                if(field[(24*x+y)*24+11]<0)
                    p.drawRect(QRectF(pos(x-12,y-11),QSizeF(scale-.7,scale-.7)));
        }
        p.setRenderHint(QPainter::Antialiasing);
        auto axes=data["effective_axes"].toArray();
        p.setPen(QPen(QColor("#d6f2fa"),1.4,Qt::DashLine));p.setBrush(Qt::NoBrush);
        if(axes.size()==2)p.drawEllipse(center,axes[0].toDouble()*scale,axes[1].toDouble()*scale);
        if(data.contains("gauge_radius")){
            double r=data["gauge_radius"].toDouble()*scale;
            p.setPen(QPen(QColor("#ffbf63"),2));p.setBrush(QColor(255,187,81,60));
            QPolygonF poly;
            for(int i=0;i<48;++i){
                double angle=i*6.283185307179586/48;
                poly<<center+QPointF(std::cos(angle),-std::sin(angle))*r;
            }
            p.drawPolygon(poly);
        }
        p.setPen(QColor("#d8e8ec"));p.drawLine(center-QPointF(5,0),center+QPointF(5,0));
        p.drawLine(center-QPointF(0,5),center+QPointF(0,5));
        p.drawText(15,24,measured?"Z = 0   /   64 向網格量測":"24³ 場切片   /   Z = −0.5 格");
        p.drawText(15,height()-14,QString("XY   ·   每格 1 取樣間距")+
            (axes.isEmpty()?"":"     虛線  目標")+(data.contains("gauge_radius")?"     橙線  量規":""));
    }
};

class Card final : public QFrame {
    QLabel *name=label(""),*state=label(""),*measure=label(""),*detail=label(""),*trace=label("");
    QLabel* waiting=label("等待生成");
    Slice* plane=new Slice;
    QStackedWidget* stack=new QStackedWidget;
    bool available=false,offline=false;
    QVector3D material;
public:
    View* view=new View;
    Card(bool candidate):material(candidate?QVector3D(.30,.81,.73):QVector3D(.51,.68,.87)){
        setObjectName("panel");
        auto layout=new QVBoxLayout(this);layout->setContentsMargins(14,14,14,14);layout->setSpacing(9);
        auto heading=new QHBoxLayout;
        auto letter=label(candidate?"B":"A",candidate?
            "color:#091c1c;background:#67e0c1;font-weight:700;border-radius:5px;":
            "color:#071728;background:#94bff1;font-weight:700;border-radius:5px;");
        letter->setAlignment(Qt::AlignCenter);letter->setFixedSize(26,25);heading->addWidget(letter);
        name->setStyleSheet("font-size:17px;font-weight:600");
        heading->addWidget(name,1);heading->addWidget(state);layout->addLayout(heading);
        waiting->setAlignment(Qt::AlignCenter);
        stack->addWidget(waiting);stack->addWidget(view);stack->addWidget(plane);
        stack->setMinimumSize(220,190);layout->addWidget(stack,1);
        measure->setStyleSheet("font-size:16px;color:#e9f0f4;font-weight:600");
        trace->setStyleSheet("font-size:12px;color:#8ca4b7");
        for(auto line:{measure,detail,trace}){line->setMinimumHeight(23);layout->addWidget(line);}
    }
    void begin(QString title){
        available=offline=false;name->setText(title);state->clear();
        measure->clear();detail->clear();trace->clear();
        waiting->setText("等待原生程序");stack->setCurrentWidget(waiting);
    }
    void error(QString text){
        available=false;waiting->setText(text.left(180));state->setText("執行錯誤");
        state->setStyleSheet("color:#ff9879");stack->setCurrentWidget(waiting);
    }
    void display(bool section,bool wire,bool overlay){
        if(stack->currentWidget()==waiting && !available)return;
        view->showFixture=overlay;
        view->mode=wire?2:offline && overlay?3:0;
        stack->setCurrentWidget((!available || (section && !offline))?static_cast<QWidget*>(plane):view);
        view->update();
    }
    void sheet(QString dir,const Object& data,QString original){
        auto base=dir+"/mesh.obj",path=dir+"/measured.obj";
        validateFile(base,original,16000000);validateFile(path,data["mesh"].toString(),16000000);
        auto before=layer::loadMesh(base.toStdString(),true);
        view->load(layer::loadMesh(path.toStdString(),true),{},dir,true);
        view->tint(material);
        view->displacements(before,4*63./2);
        available=offline=true;
        state->setText("OFFLINE");state->setStyleSheet("color:#ffd281;font-weight:bold");
        measure->setText("雙向距離  "+number(data["forward_mm"].toDouble(),5)+"  /  "+
                         number(data["reverse_mm"].toDouble(),5)+" mm");
        detail->setText("固定點 F@5mm   "+number(data["fixed"].toDouble(),7)+"    ·    靜態檢查通過");
        trace->setText(QString("求解 %1    ·    採用 %2    ·    %3 ms").arg(data["solved"].toInt())
                       .arg(data["proposed"].toInt()).arg(number(data["ms"].toDouble(),1)));
    }
    void receive(QString dir,const Object& r){
        QString status=r["status"].toString();
        bool pass=status=="PASS";
        validateFile(dir+"/coarse.f32",r["field_sha256"].toString(),24*24*24*4);
        plane->set(dir,r);
        if(pass){
            QString path=dir+"/mesh.obj";
            validateFile(path,r["mesh_sha256"].toString(),16000000);
            auto mesh=layer::loadMesh(path.toStdString());
            ensure(int(mesh.faces.size())==r["faces"].toInt(),"面數不符");
            int firstVertex=-1,firstFace=-1;
            if(r.contains("gauge_sha256")){
                path=dir+"/gauge/mesh.obj";
                validateFile(path,r["gauge_sha256"].toString(),1000000);
                auto pin=layer::loadMesh(path.toStdString());
                firstVertex=int(mesh.points.size());firstFace=int(mesh.faces.size());
                mesh.points.insert(mesh.points.end(),pin.points.begin(),pin.points.end());
                for(auto f:pin.faces){for(int& i:f)i+=firstVertex;mesh.faces.push_back(f);}
            }
            view->load(std::move(mesh),{},dir,true);
            view->tint(material,firstVertex,firstFace);
            available=true;
        }else{
            ensure(!QFileInfo::exists(dir+"/mesh.obj") && !QFileInfo::exists(dir+"/gauge/mesh.obj"),
                   "拒絕候選出現輸出網格");
            stack->setCurrentWidget(plane);
        }
        state->setText(pass?(r.contains("pin_check")?"淨空通過":"靜態通過"):status=="FAIL"?"拒絕":"未驗證");
        state->setStyleSheet(QString("font-weight:600;color:")+(pass?"#68e3ba":status=="FAIL"?"#ff9d80":"#fed076"));
        auto s=r["section"].toObject();
        auto span=r["span"].toArray();
        auto d=s["diameter"].toArray();
        measure->setText(pass?(d.isEmpty()?"實心本體":"實測孔徑   "+pairText(d))+
                             QString("    ·    高 %1 格").arg(number(span.at(2).toDouble())):reason(r));
        const auto axes=r["effective_axes"].toArray();
        QString note=axes.isEmpty()?"無開孔":("半軸 "+pairText(axes,3));
        if(s.contains("min_wall"))note+="    ·    最薄壁 "+number(s["min_wall"].toDouble(),3)+" 格";
        if(!pass)note+="    ·    隔離";
        auto original=r["original_attempt"].toObject();
        if(r.contains("total_triangle_tests")){
            note+=QString("    ·    %1 邊").arg(r["gauge_sides"].toInt());
            if(!original.isEmpty())note+="重算";
            else if(pass)note+="保留";
        }
        detail->setText(note);
        trace->setText(QString("%1    ·    %2 次查詢    ·    %3 ms    ·    %4 MiB")
            .arg(pass?QString("%1 面").arg(r["faces"].toInt()):status)
            .arg(r["coarse_queries"].toInt()+r["detail_queries"].toInt()+
                 original["coarse_queries"].toInt()+original["detail_queries"].toInt())
            .arg(number(r["elapsed_ms"].toDouble(),1)).arg(number(r["peak_kib"].toDouble()/1024,1)));
    }
};
} // namespace review
