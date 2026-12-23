#pragma once
#include "world_impulse.hpp"
// O04 owns exactly the last clock of an opt-in O03 research copy. The archived v3 physical
// event stays decodable. Only the v4 receipt binds the private bytes to the same world revision.
namespace experience {
using namespace impulse;
const B schema4="I2O04.Gravity60.BoundedPersonal.v4", policy="native-two-byte-ruler/905/885/v1", sensor="unsigned-z-mm1-lag1", key4="clock-with-owned-state";
inline int u16(const B&c){require(c.size()==2,"private state length");return uint8_t(c[0])*256+uint8_t(c[1]);}
inline bool capOK(const B&c){return c.size()==2&&(u16(c)<=2000||u16(c)==65535);}
struct Sample{B wire,source;};
struct Seal{B key,owner,name,policy_tag,parent,source,cap;int branch=5;};
struct Ticket{B owner,name,tip,source;int branch=5;};
struct Three{int here[3]{},there[3]{};};
class Joined {
    QString path; World&v3;Connection c;Body bd;B mode,original_epoch,material4,gate;
    sqlite3*d()const{return c.db();}
    B phys(qint64 id,qint64 parent,const B&pd,const State&s,const B&key,const B&pay)const{
        return H({original_epoch,number(id),number(parent),number(5),pd,"coast",number(0),s.bytes(),key,pay});}
    B btag(const B&src,const B&cap)const{return H({gate,number(11),bd.owner,bd.name,policy,src,cap});}
    B payload(const Seal&r)const{return pack({schema4,r.key,r.owner,r.name,r.policy_tag,r.parent,number(r.branch),r.source,r.cap,number(79)});}
    B joint(const B&physical,const B&agent,const B&pay)const{return H({schema4,gate,number(11),physical,agent,pay});}
    void binding()const{
        Query q(d(),"SELECT parent,material,digest FROM o4_gate WHERE epoch=4");
        require(q.row()&&q.number(0)==10&&q.blob(1)==material4&&q.blob(2)==gate,"wrong owned fixture or scope");
        Query g(d(),"SELECT sql FROM sqlite_master WHERE type='trigger' AND name='o4_require_owned'");
        require(g.row()&&g.blob(0)==guard(),"v4 authority fence missing");}
    static B guard(){return "CREATE TRIGGER o4_require_owned BEFORE INSERT ON o3_tail WHEN NEW.id!=11 OR NEW.parent!=10 OR NEW.branch!=5 OR NEW.kind!=X'636f617374' OR NOT EXISTS(SELECT 1 FROM o4_B AS a JOIN o4_receipt AS r ON r.rev=a.rev JOIN o4_gate AS g ON g.epoch=4 WHERE a.rev=NEW.id AND r.physical=NEW.digest AND r.request=NEW.request AND r.agent=a.digest AND r.parent=g.digest) BEGIN SELECT RAISE(ABORT,'O04 unjoined clock refused'); END";}
    static void counts(sqlite3*db,int*x){x[0]=int(scalar(db,"SELECT coalesce(max(id),8) FROM o3_tail"));x[1]=int(scalar(db,"SELECT count(*) FROM o4_B"));x[2]=int(scalar(db,"SELECT count(*) FROM o4_receipt"));}
public:
    Joined(const QString&p,World&w,const Body&body,const B&acquisition):path(p),v3(w),c(p,false),bd(body),mode(acquisition){
        require(mode=="live"||mode=="blind"||mode=="discard","unknown acquisition policy");
        Query e(d(),"SELECT digest FROM o3_contract WHERE epoch=3");require(e.row(),"missing original instance");original_epoch=e.blob(0);
        auto j=v3.read(9),last=v3.read(10);require(j.state.tick==72&&last.state.tick==78&&last.parent==9&&j.branch==5&&last.branch==5,"not the new controlled physical prefix");
        material4=pack({schema4,original_epoch,j.digest,last.digest,bd.owner,bd.name,bd.register_sha,bd.frame,policy,sensor,mode,number(2),number(10)});
        gate=H({material4});}
    void activate(){Tx tx(d());require(v3.head()==10&&scalar(d(),"SELECT count(*) FROM sqlite_master WHERE name LIKE 'o4_%'")==0,"stale or repeated admission");
        sql(d(),"CREATE TABLE o4_gate(epoch INTEGER PRIMARY KEY,parent INTEGER NOT NULL,material BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TABLE o4_B(rev INTEGER PRIMARY KEY,owner BLOB NOT NULL,body BLOB NOT NULL,policy BLOB NOT NULL,source BLOB NOT NULL,private_bytes BLOB NOT NULL,digest BLOB NOT NULL);"
                "CREATE TABLE o4_receipt(rev INTEGER PRIMARY KEY,request BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,parent BLOB NOT NULL,physical BLOB NOT NULL,agent BLOB NOT NULL,composite BLOB NOT NULL);");
        auto s=guard();sql(d(),s.constData());Query q(d(),"INSERT INTO o4_gate VALUES(4,10,?,?)");q.bind(1,material4);q.bind(2,gate);q.row();binding();tx.commit();}
    Sample acquire()const{binding();require(v3.head()==10,"early observation timing");
        auto j=v3.read(9),last=v3.read(10);double z=j.state.at(77).z;
        B obs=mode=="blind"||std::abs(z)>2?world_observer::packet(world_observer::UNKNOWN):world_observer::packet(world_observer::OK,int(std::floor(1000*std::abs(z)+.5)));
        return {obs,H({gate,j.digest,last.digest,number(77),number(78),sensor,obs})};}
    Seal request(const B&source,const B&cap)const{return {key4,bd.owner,bd.name,policy,gate,source,cap,5};}
    B commit(const Seal&r,const B&actuallyDelivered,Three*fault=nullptr){
        Tx tx(d());binding();require(r.key==key4&&r.owner==bd.owner&&r.name==bd.name&&r.policy_tag==policy&&r.branch==5&&r.parent==gate&&r.source==actuallyDelivered&&r.source.size()==64,"invalid private submission scope");
        require(capOK(r.cap),"invalid personal state");const B pay=payload(r);
        {Query q(d(),"SELECT payload,composite FROM o4_receipt WHERE rev=11");if(q.row()){
            require(q.blob(0)==pay,"private request changed");B t=q.blob(1);auto b=load({bd.owner,bd.name,t,r.source,5});require(b==r.cap,"private replay drift");tx.commit();return t;}}
        require(v3.head()==10,"stale joined clock");auto prev=v3.read(10);const State s=prev.state.at(79);
        const B coastpay=pack({impulse::schema,"clock",number(10),number(79)}),physical=phys(11,10,prev.digest,s,key4,coastpay);
        const B agent=btag(r.source,r.cap),stamp=joint(physical,agent,pay);
        Query a(d(),"INSERT INTO o4_B VALUES(11,?,?,?,?,?,?)");a.bind(1,bd.owner);a.bind(2,bd.name);a.bind(3,policy);a.bind(4,r.source);a.bind(5,r.cap);a.bind(6,agent);a.row();
        Query k(d(),"INSERT INTO o4_receipt VALUES(11,?,?,?,?,?,?)");k.bind(1,key4);k.bind(2,pay);k.bind(3,gate);k.bind(4,physical);k.bind(5,agent);k.bind(6,stamp);k.row();
        Query q(d(),"INSERT INTO o3_tail VALUES(11,10,5,?,?,?,?,?,?)");q.bind(1,B("coast"));q.bind(2,qint64(0));q.bind(3,s.bytes());q.bind(4,key4);q.bind(5,coastpay);q.bind(6,physical);q.row();
        if(fault){counts(d(),fault->here);Connection ro(path,true);counts(ro.db(),fault->there);throw std::runtime_error("injected before joint COMMIT");}
        tx.commit();return stamp;}
    Ticket authorized(const B&owner,const B&name)const{
        binding();require(owner==bd.owner&&name==bd.name,"wrong private owner or body");
        Query q(d(),"SELECT r.composite,a.source FROM o4_receipt AS r JOIN o4_B AS a ON a.rev=r.rev WHERE a.rev=11");
        require(q.row()&&v3.head()==11,"no committed personal checkpoint");return {owner,name,q.blob(0),q.blob(1),5};}
    B load(const Ticket&t)const{
        binding();require(t.owner==bd.owner&&t.name==bd.name&&t.branch==5,"wrong private owner, body or branch");require(v3.head()==11,"no committed personal checkpoint");
        Query q(d(),"SELECT a.owner,a.body,a.policy,a.source,a.private_bytes,a.digest,r.request,r.payload,r.parent,r.physical,r.agent,r.composite FROM o4_B AS a JOIN o4_receipt AS r ON a.rev=r.rev WHERE a.rev=11");
        require(q.row()&&q.blob(0)==bd.owner&&q.blob(1)==bd.name&&q.blob(2)==policy&&q.blob(3)==t.source&&q.blob(11)==t.tip,"wrong private source or full head");
        auto cap=q.blob(4),a=btag(t.source,cap),physTag=v3.read(11).digest,pay=payload(request(t.source,cap));
        require(capOK(cap)&&q.blob(5)==a&&q.blob(6)==key4&&q.blob(7)==pay&&q.blob(8)==gate&&q.blob(9)==physTag&&q.blob(10)==a&&joint(physTag,a,pay)==t.tip,"personal checkpoint does not match composite world head");
        return cap;}
};
} // namespace experience
