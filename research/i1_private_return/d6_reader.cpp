// Reuse the frozen D4 implementation, with no changes to the base reader.
#define main d4_original_entry
#include "d4_reader.cpp"
#undef main
#include <algorithm>

namespace {
enum Judge : Byte { AllShort, AllFixed, AllAdapt, QuotaShort, QuotaFixed, QuotaAdapt, QuotaEven };
constexpr std::string_view judges[]={"all_short","all_fixed","all_adapt","quota_short","quota_fixed","quota_adapt","quota_even"};
struct Self {
    State base{Short};
    std::array<double,4> issued{{.5,.5,.5,.5}}; // ACTUAL p(Y=1), not later recomputation
    double error{};
    Byte mode{}, seen{}, paid{}, warm{}, error_updates{};
    explicit Self(Judge j):mode(j){}
};
static_assert(sizeof(Self)*2<=256);
bool adaptive(const Self& s){return s.mode==AllAdapt||s.mode==QuotaAdapt;}
bool fixed(const Self& s){return s.mode==AllFixed||s.mode==QuotaFixed;}
bool quota(const Self& s){return s.mode>=QuotaShort;}
double expected(const Self& s,double q){
    if (fixed(s)) return 9./16.;
    if (adaptive(s)) return std::clamp(q+s.error,.5+1./1024.,.625);
    return q;
}
bool admit_query(const Self& s,double q) {
    if (!quota(s)) return true;
    require(s.seen<16 && s.paid<=8);
    const unsigned left=16-s.seen, budget=8-s.paid;
    require(budget<=left);
    if (!budget) return false;
    if (budget==left) return true;
    if (s.mode==QuotaEven) return s.seen%2==0;
    return q-.5>=3./32.;
}
std::string view(const Self& s){
    std::ostringstream os;
    os<<snapshot(s.base)<<':'<<int(s.mode)<<':'<<int(s.seen)<<':'<<int(s.paid)<<':'<<int(s.warm)<<':'<<int(s.error_updates)<<':'<<std::hexfloat<<s.error;
    for (double p:s.issued) os<<':'<<p;
    return os.str();
}
}
int main(int argc,char** argv){
    if (argc!=2) return 2;
    unsigned m=0;
    while(m<sizeof(judges)/sizeof(judges[0])&&judges[m]!=argv[1]) ++m;
    if(m==sizeof(judges)/sizeof(judges[0])) return 2;
    Self state(static_cast<Judge>(m));
    std::cout<<std::setprecision(17);
    std::string line;
    while(std::getline(std::cin,line)){
        try{
            require(line.size()<=96);
            std::istringstream in(line);std::string op;require(bool(in>>op));auto next=state;
            if(op=="S"){
                require(end(in));std::cout<<"S "<<view(state)<<' '<<sizeof(Self)<<std::endl;continue;
            }
            if(op=="W"){
                int slot,gen,a,b,lease;
                require(bool(in>>slot>>gen>>a>>b>>lease)&&end(in)&&bit(a)&&bit(b)&&next.seen==0&&next.warm<2);
                auto& x=opened(next.base,slot,gen,lease,0);x.a=Byte(a);x.b=Byte(b);++next.warm;
            }else if(op=="N"){
                require(end(in)&&next.base.waiting==no_wait);
            }else if(op=="Q"){
                int slot,gen,lease,coin;
                require(bool(in>>slot>>gen>>lease>>coin)&&end(in)&&bit(coin)&&next.warm==2&&next.seen<16);
                auto& x=opened(next.base,slot,gen,lease,1);
                const int plan=choose(state.base,coin);const double h=posterior(state.base);
                const double prior=.5+(plan==0?h:1.-h)/8., expectation=expected(state,prior);
                const int q=admit_query(state,expectation)?plan:-1;
                ++next.seen;
                if(q>=0){x.source=Byte(q);next.base.waiting=Byte(slot);++next.paid;}
                state=next;
                std::cout<<"Q "<<q<<' '<<plan<<' '<<prior<<' '<<expectation<<std::endl;continue;
            }else if(op=="C"){
                int slot,gen,q,v;char kind;
                require(bool(in>>slot>>gen>>q>>kind>>v)&&end(in)&&valid_tag(slot,gen)&&bit(q)&&next.base.waiting==slot);
                auto& x=next.base.slots[slot];
                require(x.tag==3+gen&&x.kind==1&&x.source==q&&((kind=='V'&&bit(v))||((kind=='R'||kind=='T')&&v==-1)));
                if(kind=='V'){if(q==0)x.a=Byte(v);else x.b=Byte(v);}
                next.base.waiting=no_wait;next.base.last_source=Byte(q);next.base.last_failed=Byte(kind!='V');
                const double h=posterior(state.base),conf=expected(state,.5+(q==0?h:1.-h)/8.);
                next.issued[slot]=v<0?.5:v?conf:1.-conf;
                const double p=next.issued[slot];state=next;prediction(v,p);continue;
            }else if(op=="R"||op=="E"){
                int slot,gen,actual=-1;
                require(next.base.waiting==no_wait&&bool(in>>slot>>gen)&&valid_tag(slot,gen));
                if(op=="R")require(bool(in>>actual)&&bit(actual));
                require(end(in));auto& x=next.base.slots[slot];require(x.tag==3+gen);
                Evidence e{x.kind,0,0};int changed=0;
                if(op=="R"){
                    if(x.a!=absent)e.a=Byte(x.a==actual?2:1);
                    if(x.b!=absent)e.b=Byte(x.b==actual?2:1);
                    if(adaptive(next)&&x.kind==1&&(e.a||e.b)){
                        const auto pred=x.source==0?x.a:x.b;require(bit(pred));
                        const double issued=next.issued[slot], conf=pred?issued:1.-issued;
                        require(conf>.5&&conf<=.625);
                        next.error=.75*next.error+.25*(int(pred==actual)-conf);
                        ++next.error_updates;changed=1;
                    }
                }
                learn(next.base,e);x=Slot{};x.tag=Byte(1+gen);next.issued[slot]=.5;state=next;
                std::cout<<"OK "<<int(e.a!=0||e.b!=0)<<' '<<changed<<std::endl;continue;
            }else require(false);
            state=next;std::cout<<"OK 0 0"<<std::endl;
        }catch(const std::exception&){std::cout<<"X"<<std::endl;}
    }
    return std::cin.eof()?(state.seen==0||state.seen==16?0:3):3;
}
