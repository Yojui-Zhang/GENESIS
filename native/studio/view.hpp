#pragma once
#include "asset_mesh.hpp"
#include <QtWidgets>
#include <QOpenGLWidget>
#include <GL/gl.h>

// Transient camera and GPU input buffers only. No write access to asset revisions.
class View : public QOpenGLWidget {
    Mesh mesh;
    std::vector<QVector3D> normals, colors, parts;
    QVector3D center;
    float radius=1, pitch=12, yaw=22, zoom=1;
    QPoint last, pan;
    QPointer<View> peer;
    int fixture=-1;
    void syncCamera(){
        if(peer){
            peer->pitch=pitch;peer->yaw=yaw;peer->zoom=zoom;peer->pan=pan;
            peer->update();
        }
        update();
    }
public:
    int mode=0;
    int first=0, count=0;
    bool showFixture=true;
    void link(View* other){peer=other;}
    void camera(float angle,float elevation,float scale=1){
        yaw=angle;pitch=elevation;zoom=scale;pan={};syncCamera();
    }
    void tint(QVector3D color,int fixtureVertex=-1,int fixtureFace=-1){
        std::fill(colors.begin(),colors.end(),color);
        fixture=fixtureFace;
        if(fixtureVertex>=0 && fixtureVertex<int(colors.size()))
            std::fill(colors.begin()+fixtureVertex,colors.end(),QVector3D(.99,.67,.26));
        update();
    }
    void displacements(const Mesh& original,double scale){
        if(original.faces!=mesh.faces || original.points.size()!=mesh.points.size())
            throw std::runtime_error("Surface correspondence changed");
        for(size_t i=0;i<mesh.points.size();++i){
            auto d=layer::minus(original.points[i],mesh.points[i]);
            float t=float(std::clamp(scale*std::sqrt(layer::dot(d,d)),0.,1.));
            parts[i]=QVector3D(.26,.4,.54)*(1-t)+QVector3D(1.,.67,.2)*t;
        }
        update();
    }
    void load(Mesh next,const QJsonArray& links,const QString& folder,bool fixedFrame=false){
        std::vector<QVector3D> paint(next.points.size(),QVector3D(.46,.78,.82));
        if(!links.empty()){
            auto rgb=layer::read<float>((folder+"/color.f32").toStdString(),3*paint.size());
            for(size_t i=0;i<paint.size();++i)
                paint[i]={rgb[3*i],rgb[3*i+1],rgb[3*i+2]};
        }
        mesh=std::move(next);colors=std::move(paint);
        normals.assign(mesh.points.size(),{});
        parts.assign(mesh.points.size(),{.48,.74,.94});
        auto point=[&](int i){auto& p=mesh.points[i];return QVector3D(p[0],p[1],p[2]);};
        QVector3D lo=point(0),hi=lo;
        for(auto f:mesh.faces){
            auto n=QVector3D::crossProduct(point(f[1])-point(f[0]),point(f[2])-point(f[0]));
            for(auto i:f)normals[i]+=n;
        }
        for(int i=0;i<int(normals.size());++i){
            normals[i].normalize();
            for(int k=0;k<3;++k){
                lo[k]=qMin(lo[k],point(i)[k]);hi[k]=qMax(hi[k],point(i)[k]);
            }
        }
        for(int i=0;i<links.size();++i){
            auto l=links.at(i).toObject();
            auto c=QColor::fromHsv((170+i*137)%360,148,245);
            int a=l["first_vertex"].toInt(),n=l["vertices"].toInt();
            if(a>=0 && n>0 && a<=int(parts.size())-n)
                std::fill_n(parts.begin()+a,n,QVector3D(c.redF(),c.greenF(),c.blueF()));
        }
        first=count=0;fixture=-1;
        if(fixedFrame){
            // Household coordinates share a normalized origin and a 1.6 longest axis.
            center={};radius=1;update();return;
        }
        center=(lo+hi)*.5;
        auto span=hi-lo;
        radius=.61f*std::max({span.x(),span.y(),span.z()});
        camera(links.empty()?25:15,links.empty()?35:7);
    }
protected:
    void mousePressEvent(QMouseEvent* e) override {last=e->pos();}
    void mouseMoveEvent(QMouseEvent* e) override {
        auto d=e->pos()-last;last=e->pos();
        if(e->buttons()&Qt::LeftButton){yaw+=d.x()*.6;pitch=qBound(-90.f,pitch+d.y()*.5f,90.f);}
        else pan+=d;
        syncCamera();
    }
    void wheelEvent(QWheelEvent* e) override {
        zoom=qBound(.2f,zoom*float(std::pow(1.0012,e->angleDelta().y())),14.f);syncCamera();
    }
    void paintGL() override {
        glClearColor(.096,.125,.165,1);glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        if(mesh.faces.empty())return;
        glEnable(GL_DEPTH_TEST);glEnable(GL_NORMALIZE);
        glMatrixMode(GL_PROJECTION);glLoadIdentity();
        double scale=radius/(zoom*qMax(1,qMin(width(),height())));
        glOrtho(-width()*scale,width()*scale,-height()*scale,height()*scale,-5*radius,5*radius);
        glMatrixMode(GL_MODELVIEW);glLoadIdentity();
        glTranslated(2*scale*pan.x(),-2*scale*pan.y(),0);
        GLfloat sun[]={-.45f,.75f,1,0},ambient[]={.38f,.4f,.44f,1};
        glLightfv(GL_LIGHT0,GL_POSITION,sun);glLightModelfv(GL_LIGHT_MODEL_AMBIENT,ambient);
        glRotated(pitch-90,1,0,0);glRotated(yaw,0,0,1);
        glTranslatef(-center.x(),-center.y(),-center.z());
        glEnable(GL_LIGHTING);glEnable(GL_LIGHT0);glEnable(GL_COLOR_MATERIAL);
        glEnableClientState(GL_VERTEX_ARRAY);glEnableClientState(GL_NORMAL_ARRAY);
        glVertexPointer(3,GL_DOUBLE,sizeof(Vec),mesh.points.data());
        glNormalPointer(GL_FLOAT,sizeof(QVector3D),normals.data());
        if(mode==0 || mode==3){
            glEnableClientState(GL_COLOR_ARRAY);
            glColorPointer(3,GL_FLOAT,sizeof(QVector3D),(mode==0?colors:parts).data());
        }else glColor3f(.79,.83,.88);
        int faces=fixture>=0 && !showFixture?fixture:int(mesh.faces.size());
        auto draw=[&]{glDrawElements(GL_TRIANGLES,faces*3,GL_UNSIGNED_INT,mesh.faces.data());};
        glEnable(GL_POLYGON_OFFSET_FILL);glPolygonOffset(1,1);draw();glDisable(GL_POLYGON_OFFSET_FILL);
        glDisableClientState(GL_COLOR_ARRAY);
        if(count>0 && first>=0 && first<=int(mesh.faces.size())-count){
            glColor3f(1,.64,.17);
            glDrawElements(GL_TRIANGLES,count*3,GL_UNSIGNED_INT,mesh.faces.data()+first);
        }
        glDisable(GL_LIGHTING);glDisable(GL_COLOR_MATERIAL);
        if(mode==2){
            glColor3f(.07,.2,.26);glPolygonMode(GL_FRONT_AND_BACK,GL_LINE);
            draw();glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
        }
        glDisableClientState(GL_NORMAL_ARRAY);glDisableClientState(GL_VERTEX_ARRAY);
    }
};
