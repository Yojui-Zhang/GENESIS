#include "g2_body_properties.hpp"
#include <sys/stat.h>
#include <unistd.h>
#include <iostream>
using namespace g2_mass;
using J=QJsonObject;using A=QJsonArray;
const B REPORT="8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c",BODY="c77c9d5a2cfeed49c8e7ea48184ec14f2122f58da4fbbcf740d1e48830a1c15a",GAUGE="343d51540eeb1f1d2866421b5c57c1bc44db98402c561cb698d6da09e20b3e44",SCALE="WF2_Bore_explicit_1_m_per_unit_not_intrinsic";
int opens=0;int watch(sqlite3*,char**,const sqlite3_api_routines*){++opens;return SQLITE_OK;}
QString st(const B&b){return QString::fromLatin1(b);}
A ar(const Vec&v){return {v[0],v[1],v[2]};}
J prop(const P&p){require(p.volume>0&&p.mass==p.volume,"unit calculation is not a mass measurement");A mag,per;for(auto v:p.inertia){mag.append(ar(v));for(auto&x:v)x/=p.volume;per.append(ar(v));}
    return {{"V_model_u3",p.volume},{"volume_centroid_model_u",ar(p.center)},{"J_V_model_u5",mag},{"J_V_over_V_model_u2",per}};}
J partjson(const Part&p,const Mesh&m){auto topo=closure(m);require(topo.components>0&&m.faces.size()>0,"empty measured part");
    return {{"role",st(p.role)},{"source_OBJ_sha",st(p.raw)},{"transform",st(p.transform)},{"shape_sha",st(p.shape)},{"registration",st(tag(p))},
        {"topology_V_F_E_components",A{topo.vertices,topo.faces,topo.edges,topo.components}},{"unit_density_geometry",prop(sandbox::integrate(m,1.,1.))}};}
void unit(){require(packed({"ab","c"})==B::fromHex("0000000261620000000163"),"canonical role lengths");Mesh b;b.points={{0,0,0},{.2,0,0},{.2,.3,0},{0,.3,0},{0,0,.4},{.2,0,.4},{.2,.3,.4},{0,.3,.4}};
    b.faces={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},{1,2,6},{1,6,5},{2,3,7},{2,7,6},{3,0,4},{3,4,7}};
    require(closure(b).components==1,"closed positive");auto a=sandbox::integrate(b,1,1);require(std::abs(a.volume-.024)<1e-12&&std::abs(a.inertia[0][0]-.024*(.3*.3+.4*.4)/12)<1e-12,"rectangular reference");
    Mesh open=b;open.faces.pop_back();bool denied=false;try{closure(open);}catch(const std::runtime_error&){denied=true;}require(denied,"open fixture accepted");
    Part ref{"unit-only","not-G2","box",canon(b),"disjoint","metres/unit",1};auto known=eligibility(ref,ref,a.volume,Material{tag(ref),"explicit-unit-fixture",600.},"explicit-unit-fixture");
    require(known.conditional_mass&&std::abs(*known.conditional_mass-14.4)<1e-10,"conditional provenance positive");
    auto wrong=eligibility(ref,ref,a.volume,Material{"other","explicit-unit-fixture",600.},"explicit-unit-fixture");require(!wrong.conditional_mass,"foreign material accepted");}
J measure(const QString&root){
    require(QDir::setCurrent(root),"no asset folder");J row;for(auto x:sandbox::samples())if(x.toObject()["id"]=="29-flat-0"){require(row.isEmpty(),"duplicate part");row=x.toObject();}
    require(!row.isEmpty(),"missing 29-flat-0");sandbox::Bore bore(row,1,1000);
    require(bore.receipt==REPORT&&bore.meshHash==BODY&&bore.gaugeHash==GAUGE&&bore.binding==REPORT+"/1/1000","cannot bind selected parts");
    const QString pre="workspace/ed/e4b/29-flat-0/support/candidate/";auto rb=sandbox::verified(pre+"report.json",REPORT);auto r=QJsonDocument::fromJson(rb).object();
    require(r["meters_per_unit"].isNull()&&!r.contains("mass")&&!r.contains("density")&&r["gauge_sides"]==48,"unexpected source material/units or shape");
    std::istringstream io(sandbox::verified(pre+"gauge/mesh.obj",GAUGE).toStdString());Mesh raw=layer::parseMesh(io),xy=raw;
    const auto c=bore.request["center"].toArray();const double pitch=r["grid_pitch"].toDouble(),cx=c[0].toDouble()*pitch,cy=c[1].toDouble()*pitch;
    const double k=bore.request["pin"].toObject()["radius"].toDouble()*pitch/(pitch*r["gauge_radius"].toDouble());
    for(auto&v:xy.points){v[0]=cx+k*(v[0]-cx);v[1]=cy+k*(v[1]-cy);}
    require(raw.faces==bore.pin.faces&&raw.points.size()==98&&raw.faces.size()==192&&closure(bore.pin).components==1,"unregistered cylinder topology");
    double e=0;for(size_t i=0;i<raw.points.size();++i){auto s=xy.points[i];s[2]*=.15;for(int j=0;j<3;++j)e=std::max(e,std::abs(s[j]-bore.pin.points[i][j]));}
    require(e<=1e-10,"published short mesh not bound to rendering transform");auto autoP=[&](const B&role,const B&source,const B&x,const Mesh&m){return Part{role,source,x,canon(m),REPORT,SCALE,1};};
    Part a=autoP("clearance_gauge",GAUGE,"identity",raw),l=autoP("xy_only_long_control",GAUGE,"registered_xy_only",xy),
        s=autoP("short_moving_pin",GAUGE,"registered_xy__z_times_0.15",bore.pin),housing=autoP("stationary_sleeve",BODY,"identity",bore.body);
    const double vol=sandbox::integrate(bore.pin,1.,1.).volume;A gates;auto claim=[&](const char*label,Part p,B untrusted=B()){
        auto v=eligibility(s,p,vol,std::nullopt,untrusted);require(!v.conditional_mass,"invented a moving mass");
        gates.append(J{{"case",QString::fromLatin1(label)},{"geometry",st(geometry(s,p))},{"mass_and_impulse",st(v.response)}});};
    claim("honest_geometry_missing_material",s);auto h=housing;h.role=s.role;claim("sleeve_as_pin",h);auto g=a;g.role=s.role;claim("long_gauge_as_pin",g);
    auto y=l;y.role=s.role;claim("xy_long_as_pin",y);auto x=s;x.role="stationary";claim("wrong_role",x);x=s;x.report="wrong-version";claim("wrong_report",x);
    x=s;x.scale=.5;claim("unregistered_scale",x);x=s;x.scale_source.clear();claim("unproven_scale",x);claim("borrowed_sleeve_density",s,"WF2_sleeve_density_1000");
    A scales;for(double unit:{.5,1.,2.})scales.append(J{{"coordinate_factor",unit},{"numeric_only",prop(sandbox::integrate(bore.pin,unit,1.))}});
    require(opens==0,"a world database was unexpectedly opened");return {{"writer_study_pid",int(getpid())},{"sqlite_connections",opens},{"report_sha",st(REPORT)},{"assumed_units",st(SCALE)},
        {"affine",J{{"k",k},{"center_xy",A{cx,cy}},{"z_factor",.15},{"max_mesh_error",e}}},{"parts",A{partjson(a,raw),partjson(l,xy),partjson(s,bore.pin),partjson(housing,bore.body)}},
        {"scale_controls",scales},{"access",gates},{"moving_material_source",QJsonValue::Null},{"moving_mass_kg",QJsonValue::Null},
        {"moving_mass_centroid_m",QJsonValue::Null},{"moving_inertia_kg_m2",QJsonValue::Null},{"impulse_authorized",false},{"world_commits",0}};}
int main(int n,char**a){umask(0077);try{require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(watch))==SQLITE_OK,"connection counter setup");if(n==2&&B(a[1])=="unit"){unit();std::cout<<"OK\n";return 0;}
    require(n==3&&B(a[1])=="parts","parts READONLY_GENESIS_MODEL_ROOT");auto j=measure(QString::fromLocal8Bit(a[2]));require(opens==0,"world DB was opened");
    std::cout<<QJsonDocument(j).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O06: "<<e.what()<<"\n";return 2;}}
