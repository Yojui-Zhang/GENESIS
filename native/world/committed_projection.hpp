#pragma once
#include "axial_contact.hpp"

namespace private_delivery {
// Internal value only. There is no Broker operation accepting a caller's projection.
struct Projection {
    int id, tick;
    QByteArray digest;
    bool grant;
    double position;
    static Projection from(const axial_contact::Row& r) {
        return {r.id, r.state.tick, r.digest, r.state.grant, r.state.a};
    }
    QByteArray packet() const {
        sandbox::require(grant && std::abs(position)<=2. && tick>=0 && tick<axial_contact::lastTick,
                         "unavailable own encoder");
        QByteArray body;
        QDataStream out(&body,QIODevice::WriteOnly);
        out << qint16(std::lround(position*1000.)) << quint16(tick) << quint16(tick+1);
        return QByteArray(1,char(1))+body;
    }
};

inline QByteArray deliveryFrame(const QByteArray& packet,int ready,int actual) {
    sandbox::require(packet.size()==7 && ready<=actual && actual<=axial_contact::lastTick,
                     "invalid dispatch frame");
    QByteArray tail;
    QDataStream out(&tail,QIODevice::WriteOnly);
    out << quint16(actual);
    return "D"+packet+tail;
}

// Own the existing writer. No revision lookup or generic submit-by-row interface.
class AxialSource {
    axial_contact::World world;
    QByteArray rootDigest;
public:
    struct Receipt { int id, parent; QByteArray digest; };
    explicit AxialSource(const QString& path):world(path,false) {
        rootDigest=world.verify().front().digest;
    }
    const QByteArray& name() const { return world.config().world; }
    const QByteArray& root() const { return rootDigest; }
    Receipt submit(const axial_contact::Request& request,bool inject) {
        const auto row=world.submit(request,inject);
        return {row.id,row.parent,row.digest};
    }
    Projection head() const {
        const auto rows=world.verify();
        sandbox::require(rows.front().digest==rootDigest,"authority root changed");
        return Projection::from(rows.back());
    }
};
} // namespace private_delivery
