#include "details.hpp"

namespace outfit {
namespace {
using layer::dot;
using layer::minus;
using layer::cross;
const Vec up{0,0,1},front{0,-1,0},right{1,0,0};
constexpr double tau=6.283185307179586;
Vec plus(Vec a,Vec b){for(int i=0;i<3;++i)a[i]+=b[i];return a;}
Vec times(Vec a,double s){for(double& x:a)x*=s;return a;}
Vec unit(Vec v){
    auto n=std::sqrt(dot(v,v));
    check(n>1.e-9,"collapsed detail");
    return times(v,1./n);
}
RGB gold(){return paint("#e3b964");}
RGB graphite(){return paint("#23283a");}
void tube(Part& p,const std::vector<Vec>& path,Vec guide,double radius,RGB color){
    check(path.size()>=2 && path.size()<=128,"invalid tubing");
    const int n=12,first=int(p.rest.points.size());
    for(size_t i=0;i<path.size();++i){
        auto tangent=unit(minus(path[std::min(path.size()-1,i+1)],path[i?i-1:0]));
        auto b=unit(cross(tangent,guide));
        guide=cross(b,tangent);
        for(int j=0;j<n;++j){
            Vec w=plus(times(guide,std::cos(tau*j/n)),times(b,std::sin(tau*j/n)));
            p.rest.points.push_back(plus(path[i],times(w,radius)));
            p.colors.push_back(color);
        }
        if(i)for(int j=0;j<n;++j){
            int a=first+(int(i)-1)*n,b=a+n,k=(j+1)%n;
            p.rest.faces.push_back({a+j,a+k,b+k});
            p.rest.faces.push_back({a+j,b+k,b+j});
        }
    }
    for(int end:{0,1}){
        int k=int(p.rest.points.size()),a=first+n*end*(int(path.size())-1);
        p.rest.points.push_back(end?path.back():path.front());p.colors.push_back(color);
        for(int j=0;j<n;++j){
            int r=(j+1)%n;
            p.rest.faces.push_back({k,a+(end?j:r),a+(end?r:j)});
        }
    }
}

void band(Part& p,Axis axis,double rx,double ry,double h,double depth,RGB color,int n=64,double power=1.){
    double d=depth*.67;
    loft(p,axis,{{-h,rx+d,ry+d,0,0,1},{-h*.85,rx+depth,ry+depth,0,0,1},
                 {-h*.7,rx+depth,ry+depth,0,0,1},{-h*.6,rx+depth,ry+depth},
                 {h*.6,rx+depth,ry+depth},{h*.7,rx+depth,ry+depth,0,0,1},
                 {h*.85,rx+depth,ry+depth,0,0,1},{h,rx+d,ry+d,0,0,1},
                 {h,rx,ry,0,0,2},{-h,rx,ry,0,0,2}},
         {color,blend(gold(),color,.25),tint(color,.63)},n,true,power);
}
// Support is estimated from full-resolution visible geometry at rest. Offset
// requests are applied afterwards and are never silently clamped to a socket.
double envelope(const Pieces& existing,Vec c,double rx,double ry,double dz,double reach){
    double scale=1.;
    for(const auto& p:existing)for(auto q:p.rest.points){
        Vec d=minus(q,c);
        if(std::abs(d[2])<=dz && std::abs(d[0])<reach && std::abs(d[1])<.35)
            scale=std::max(scale,std::hypot(d[0]/rx,d[1]/ry));
    }
    return scale;
}
double support(const Pieces& existing,Vec c,double dx,double dz,bool back=false){
    double h=0;
    for(const auto& p:existing)for(auto f:p.rest.faces){
        const auto& v=p.rest.points;
        if(std::min({v[f[0]][0],v[f[1]][0],v[f[2]][0]})>c[0]+dx ||
           std::max({v[f[0]][0],v[f[1]][0],v[f[2]][0]})<c[0]-dx ||
           std::min({v[f[0]][2],v[f[1]][2],v[f[2]][2]})>c[2]+dz ||
           std::max({v[f[0]][2],v[f[1]][2],v[f[2]][2]})<c[2]-dz)continue;
        for(int j:f)h=std::max(h,(back?1.:-1.)*v[j][1]);
    }
    return h;
}
void cap(Part& p,Vec c,RGB paint){
    // Inward liner, curled brim, contrast band, crown and top cap form a
    // single continuous surface with an open space underneath.
    loft(p,{c,up},{{.084,.008,.009,0,0,1},{.079,.032,.037,0,0,1},{.068,.053,.065,0,0,1},
          {.048,.076,.088,0,0,1},{.022,.085,.101,0,0,1},{.003,.088,.105,0,0,1},
          {-.001,.089,.106,0,0,1},{-.003,.113,.136,-.003,0,1},{-.002,.121,.142,-.004,0,2},
          {.002,.122,.143,-.004,0,2},{.005,.118,.139,-.003},{.009,.095,.111},
          {.012,.094,.11,0,0,1},{.016,.094,.11,0,0,1},{.018,.0945,.11,0,0,2},
          {.021,.0945,.11,0,0,2},{.023,.094,.109,0,0,1},{.032,.093,.108,0,0,1},
          {.035,.092,.106},{.06,.087,.1},{.08,.081,.097},{.091,.074,.091},
          {.096,.064,.08},{.098,.056,.072},{.094,.045,.061},{.09,.025,.036},{.09,.005,.006}},
          {paint,tint(paint,.51),gold()},80);
    gem(p,{{c[0]+.038,c[1]-.110,c[2]+.023},front},{.009,.009,.003},gold());
}
void glasses(Part& p,Vec c,RGB col){
    for(int s:{-1,1}){
        Vec mid=plus(c,{s*.040,0,0});
        band(p,{mid,front},.0327,.0225,.0026,.004,col,48,.72);
        auto arm=plus(c,{s*.081,.007,.007});
        tube(p,{plus(c,{s*.076,.0029,.007}),arm,plus(c,{s*.083,.087,.007}),
                plus(c,{s*.083,.121,.004}),plus(c,{s*.083,.143,-.008})},up,.0019,col);
        gem(p,{plus(c,{s*.073,-.0045,.007}),front},{.0018,.0018,.001},gold(),12);
    }
    tube(p,{plus(c,{-.010,-.0055,.004}),plus(c,{0,-.0058,.007}),plus(c,{.010,-.0055,.004})},
         front,.0022,col);
}
void boots(Part& p,Vec c,RGB col){
    loft(p,{c,up},{{-.006,.056,.126,-.018,0,1},{-.001,.063,.133,-.018,0,1},
          {.012,.063,.133,-.018,0,1},{.015,.063,.133,-.018,0,2},
          {.019,.063,.133,-.018,0,2},{.022,.063,.133,-.018},
          {.051,.063,.132,-.018},{.066,.062,.127,-.015},{.08,.06,.115,-.008},
          {.099,.056,.087,.012},{.12,.053,.057,.037},{.135,.051,.05,.046},
          {.149,.051,.05,.047,0,1},{.153,.052,.051,.047,0,2},
          {.16,.052,.051,.047,0,2},{.164,.052,.051,.047},
          {.204,.055,.056,.051},{.24,.061,.061,.055},{.251,.065,.065,.055,0,1},
          {.262,.065,.065,.055,0,1},{.267,.065,.065,.055,0,2},{.272,.063,.063,.055,0,2},
          {.272,.057,.057,.055,0,1},{.25,.055,.055,.055,0,1},{.215,.049,.05,.05,0,1},
          {.17,.044,.044,.047,0,1},{.127,.044,.047,.042,0,1},
          {.101,.05,.071,.025,0,1},{.084,.053,.096,.0,0,1},
          {.066,.055,.119,-.015,0,1},{.046,.056,.125,-.018,0,1},
          {.001,.056,.125,-.018,0,1}}, {col,graphite(),gold()},56,false,.68);
}
void pack(Part& p,Vec center,RGB color,bool back){
    double h=back?.17:.073,w=back?.137:.106,d=back?.059:.037;
    Vec out=back?Vec{0,1,0}:front;
    loft(p,{center,up},{{-h,w*.78,d*.72,0,0,1},{-h*.98,w*.93,d*.97,0,0,1},
          {-h*.92,w,d,0,0,1},{-h*.82,w,d},{h*.63,w*.97,d},{h*.66,w*.98,d,0,0,1},
          {h*.69,w*.99,d,0,0,2},{h*.71,w*.99,d,0,0,2},{h*.75,w*.99,d},
          {h*.93,w*.91,d*.9},{h*.99,w*.84,d*.76},{h,w*.73,d*.64}},
         {color,tint(color,.64),gold()},48,false,.47);
    Vec face=plus(center,times(out,d+.0007));face[2]-=h*.12;
    loft(p,{face,out},{{0,w*.79,h*.56},{.006,w*.8,h*.56},{.012,w*.76,h*.53,0,0,1},
         {.013,w*.73,h*.51}}, {tint(color,1.15),gold()},40,false,.48);
    Vec clasp=plus(face,times(out,.014));clasp[2]+=h*.32;
    loft(p,{clasp,out},{{0,.016,.008},{.004,.016,.008},{.005,.014,.006}}, {gold()},24,false,.52);
    if(back){
        for(int s:{-1,1}){
            auto start=plus(center,{s*.118,.063,-.08});
            tube(p,{start,plus(start,{0,.005,.146}),plus(start,{-s*.014,.003,.207})},right,.0032,gold());
        }
    }else{
        auto knot=plus(center,{0,0,h+.005});
        tube(p,{plus(knot,{-.071,0,0}),plus(knot,{-.062,0,.055}),plus(knot,{-.045,0,.081}),
                plus(knot,{-.022,0,.091}),plus(knot,{.022,0,.091}),plus(knot,{.045,0,.081}),
                plus(knot,{.062,0,.055}),plus(knot,{.071,0,0})},front,.0044,tint(color,.65));
    }
}
void brooch(Part& p,Vec c,RGB color){
    // Bezel, inset jewel and individually modeled outer petals.
    loft(p,{c,front},{{0,.012,.012},{.0015,.013,.013},{.003,.013,.013},{.004,.0115,.0115}},
         {gold()},32);
    gem(p,{plus(c,{0,-.007,0}),front},{.009,.009,.0026},color,12);
    for(int i=0;i<8;++i){
        double t=tau*i/8;
        auto x=plus(c,{.019*std::cos(t),-.003,.019*std::sin(t)});
        gem(p,{x,front},{.0056,.0056,.0022},i%2?gold():color,12);
    }
}
void necklace(Part& p,const Pieces& existing,Vec c,RGB color){
    double bound=support(existing,c,.128,.137);
    std::vector<Vec> path;
    for(int i=-21;i<=21;++i){
        double t=i/21.;
        path.push_back({c[0]+t*.092,-bound-.006,c[2]+t*t*.182-.104});
    }
    tube(p,path,front,.0023,color);
    Vec jewel{c[0],-bound-.008,c[2]-.129};
    band(p,{jewel,front},.012,.017,.003,.004,gold(),36);
    gem(p,{jewel,front},{.011,.015,.005},color,16);
}
void drops(Part& p,Vec c,RGB color){
    for(int sign:{-1,1}){
        Vec origin{sign*c[0],c[1],c[2]};
        gem(p,{origin,front},{.007,.006,.005},gold());
        Vec pos=plus(origin,{0,0,-.022});
        band(p,{pos,front},.007,.012,.002,.0026,color,32);
        gem(p,{plus(pos,{0,0,-.024}),front},{.005,.008,.004},color,16);
    }
}
Part make(const JsonV& rig,const Pieces& existing,const JsonV& item,const string& socket,JsonV& placement){
    Part out;
    auto kind=identifier(item["kind"]);
    const auto& s=rig["sockets"][socket];
    check(s.isObject(),"missing socket "+socket);
    string id=identifier(item["id"]);
    if(kind=="boots")id+=socket=="left_boot"?"_L":"_R";
    out.link["id"]=identifier(id);
    out.link["item_id"]=item["id"];
    out.link["kind"]=kind;out.link["role"]="accessory";
    out.link["parent"]=identifier(s["parent"]);
    out.link["socket"]=socket;
    bool metal=kind=="brooch" || kind=="necklace" || kind=="earrings" || kind=="glasses" || kind=="bracelet";
    out.link["metallic"]=metal?.68:.08;out.link["roughness"]=metal?.29:.59;
    Vec c=layer::vector(s["origin"]);
    auto color=paint(item.get("color",s.get("color","#d5aa61")).asString());
    if(kind=="hat")cap(out,c,color);
    else if(kind=="glasses")glasses(out,c,color);
    else if(kind=="bracelet"){
        auto w=unit(layer::vector(s["axis"]));
        double radius=.0295;
        for(const auto& part:existing)for(auto q:part.rest.points){
            Vec r=minus(q,c);
            double d=dot(r,w),r2=dot(r,r)-d*d;
            if(std::abs(d)<.021 && r2<.105*.105)radius=std::max(radius,std::sqrt(std::max(r2,0.))+.0035);
        }
        band(out,{c,w},radius,radius,.013,.007,color);
        placement["inside_m"]=radius;
    }else if(kind=="belt" || kind=="scarf"){
        bool belt=kind=="belt";
        double rx=belt?.14:.096,ry=belt?.116:.089;
        double h=belt?.022:.021;
        double factor=envelope(existing,c,rx,ry,h+.014,belt?.35:.159);
        if(belt){
            // Wide sleeves can occupy the entire nominal waist band. Choose
            // the nearest narrow interval within the registered fitting range.
            double cost=rx*factor;
            Vec initial=c;
            for(int i=-11;i<=3;++i){
                Vec q=initial;q[2]+=i*.01;
                double projected=envelope(existing,q,rx,ry,h+.014,.35);
                double score=rx*projected+.0035*std::abs(i);
                if(score<cost){cost=score;c=q;factor=projected;}
            }
            placement["fit_delta_z_m"]=c[2]-initial[2];
        }
        rx=rx*factor+.004;ry=ry*factor+.004;
        check(rx<.45 && ry<.42,"unsupported wrap extent");
        placement["radius_x"]=rx;placement["radius_y"]=ry;
        band(out,{c,up},rx,ry,h,.008,color,80);
        if(belt){
            auto buckle=plus(c,{0,-ry-.0125,0});
            band(out,{buckle,front},.024,.015,.0035,.006,gold(),36,.4);
            tube(out,{plus(buckle,{-.021,0,0}),plus(buckle,{.018,0,0})},up,.0024,gold());
        }else{
            auto fold=plus(c,{-.014,-ry-.017,-.114});
            loft(out,{fold,up},{{-.085,.032,.007,0,0,1},{-.072,.032,.007,0,0,1},
                 {-.067,.032,.007},{.01,.031,.007},{.105,.027,.007},{.122,.028,.007}},
                 {color,gold()},32,false,.6);
        }
    }else if(kind=="boots")boots(out,c,color);
    else if(kind=="earrings")drops(out,c,color);
    else if(kind=="necklace")necklace(out,existing,c,color);
    else if(kind=="bag"){
        c[1]=std::min(c[1]-.055,-support(existing,c,.11,.205)-.043);
        c[2]-=.17;
        pack(out,c,color,false);
    }else if(kind=="backpack"){
        c[1]=support(existing,c,.155,.184,true)+.064;
        pack(out,c,color,true);
    }else if(kind=="brooch"){
        c[1]=-support(existing,c,.033,.033)-.003;
        brooch(out,c,color);
    }else throw std::invalid_argument("unknown accessory type");
    Vec shift{};
    if(item.isMember("offset_mm"))shift=times(layer::vector(item["offset_mm"]),.001);
    double factor=bounded(item.get("scale",1.),.65,1.5);
    for(auto& q:out.rest.points)q=plus(plus(c,shift),times(minus(q,c),factor));
    for(int d=0;d<3;++d)placement["center_m"].append(c[d]+shift[d]);
    placement["scale"]=factor;
    finalize(out);
    return out;
}
} // namespace

Pieces accessory(const JsonV& rig,const Pieces& existing,const JsonV& item,JsonV& placement){
    Pieces pieces;
    string kind=identifier(item["kind"]);
    placement["source"]="parametric-socket-v1";
    if(kind=="boots"){
        for(auto key:{"left_boot","right_boot"})pieces.push_back(make(rig,existing,item,key,placement[key]));
    }else pieces.push_back(make(rig,existing,item,kind,placement[kind]));
    return pieces;
}

void textile(Part& p,const JsonV& item,const string& baseColor){
    auto base=paint(item.get("color",baseColor).asString());
    auto accent=item.isMember("trim")?paint(item["trim"].asString()):blend(base,gold(),.18);
    auto pattern=item.get("pattern","solid").asString();
    check(pattern=="solid" || pattern=="stripe" || pattern=="check","unsupported textile pattern");
    double lo=2,hi=-2;
    for(auto pt:p.rest.points){lo=std::min(lo,pt[2]);hi=std::max(hi,pt[2]);}
    p.colors.clear();p.colors.reserve(p.rest.points.size());
    for(auto v:p.rest.points){
        double h=v[2]-lo;
        double edge=std::min(h,hi-v[2]);
        double amount=std::clamp((.021-edge)*105.,0.,1.);
        if(pattern!="solid"){
            double line=std::clamp(1.5*std::cos(h*tau/.088)-.33,0.,1.);
            if(pattern=="check"){
                double lateral=std::clamp(1.5*std::cos((v[0]+v[1])*(tau/.084))-.33,0.,1.);
                line=.5*(line+lateral);
            }
            amount=std::max(amount,line*.85);
        }
        p.colors.push_back(blend(base,accent,amount));
    }
    p.link["metallic"]=.015;p.link["roughness"]=.79;
    p.link["pattern"]=pattern;
}
} // namespace outfit
