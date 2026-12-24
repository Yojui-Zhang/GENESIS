#include "axial_contact.hpp"
#include <iostream>

using namespace axial_contact;

template<class Test>
static bool rejects(Test test, const char* expected) {
    try { test(); }
    catch (const std::runtime_error& error) {
        if (QByteArray(error.what()) != expected) throw;
        return true;
    }
    return false;
}

int main() {
    const Config a{"world-A"}, b{"world-B"};
    const Request first{actor,"attempt",'J',1,1};
    auto roundTrip = Request::from(first.bytes());
    roundTrip.validate();
    require(roundTrip.bytes()==first.bytes(),"roundtrip");
    auto conflict=first, retry=first, unknown=first, newline=first;
    conflict.value=-1;
    retry.key="other";
    unknown.kind='X';
    newline.key.append('\n');
    conflict.validate();
    retry.validate();
    require(first.key==conflict.key && first.bytes()!=conflict.bytes(),"lost conflict");
    require(retry.key!=first.key && retry.bytes()!=first.bytes(),"lost rekey");
    require(a.bytes()!=b.bytes(),"lost registration");
    auto foreign=a.bytes();
    require(foreign.contains(codec),"missing marker");
    foreign.replace(codec,"genesis.axial-contact.si60.vX");
    require(rejects([&]{Config::from(foreign);},"bad world registration"),"foreign marker");
    require(rejects([&]{Request::from(first.bytes()+"!");},"noncanonical request"),"suffix");
    require(rejects([&]{Request::from(unknown.bytes()).validate();},"wrong authority scope"),"unknown kind");
    std::cout<<"roundtrip OK, same-key conflict distinguishable, rekey validates, "
             <<"foreign registration / suffix / unknown kind rejected\n";
    const bool strict=rejects([&]{Request::from(newline.bytes()).validate();},"bad request id/parent");
    std::cout<<"trailing LF rejected: "<<strict<<std::endl;
    return strict ? 0 : 1;
}
