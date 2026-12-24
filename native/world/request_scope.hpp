#pragma once
#include "axial_contact.hpp"
#include <optional>

namespace request_scope {
using axial_contact::require;

// This candidate covers one body, branch and positive J2 only. The legacy
// reader sees three short fields and rejects the two-byte kind before use.
inline const QByteArray prefix = axial_contact::blob({
    "genesis.i1.scope.v2", "private-A/A/body/b1/t11-12/+1", "J2"
});

inline bool identifier(const QByteArray& s) {
    if (s.isEmpty() || s.size()>64) return false;
    for (char c : s)
        if (!(c>='A' && c<='Z') && !(c>='a' && c<='z') &&
            !(c>='0' && c<='9') && c!='-' && c!='.' && c!='_') return false;
    return true;
}

inline bool hex(const QByteArray& s, int length) {
    return s.size()==length &&
           QByteArray::fromHex(s).toHex()==s;
}

struct Request {
    QByteArray world, root, key, session, round, sourceDigest, headDigest;
    int grant, source, head;

    QByteArray bytes() const {
        require(identifier(world) && identifier(key) && key!="root" &&
                identifier(session) && hex(round,32) && hex(root,64) &&
                hex(sourceDigest,64) && hex(headDigest,64) &&
                grant>0 && source>=2 && source<256 && head==source+1,
                "invalid scope");
        return prefix + QList<QByteArray>{world,root,key,session,round,sourceDigest,
            headDigest,QByteArray::number(grant),QByteArray::number(source),
            QByteArray::number(head)}.join('|');
    }
    static Request from(const QByteArray& raw) {
        require(raw.size()<=512 && raw.startsWith(prefix),"foreign or oversized");
        const auto f=raw.mid(prefix.size()).split('|');
        require(f.size()==10,"bad field count");
        Request r{f[0],f[1],f[2],f[3],f[4],f[5],f[6],
                  f[7].toInt(),f[8].toInt(),f[9].toInt()};
        require(r.bytes()==raw,"noncanonical scope");
        return r;
    }
};

enum class Verdict { Deny, Unknown, ReviewOnly, ReceiptOnly, Conflict, Spent };
// No default assumption of an empty slot. A verified snapshot must come from
// the sole authority. Neither a matching receipt nor ReviewOnly grants action.
struct Snapshot {
    QByteArray world, root;
    bool known;
    std::optional<QByteArray> receipt;
    std::optional<QByteArray> live;
};

inline Verdict compare(const Snapshot& s, const QByteArray& raw) {
    const auto r=Request::from(raw);
    auto belongs=[&](const Request& q){return q.world==s.world && q.root==s.root;};
    if (!belongs(r)) return Verdict::Deny;
    if (!s.known) return Verdict::Unknown;
    if (s.receipt) {
        auto prior=Request::from(*s.receipt);
        if (!belongs(prior)) return Verdict::Deny;
        if (prior.key!=r.key) return Verdict::Spent;
        return *s.receipt==raw ? Verdict::ReceiptOnly : Verdict::Conflict;
    }
    return s.live && *s.live==raw ? Verdict::ReviewOnly : Verdict::Deny;
}
} // namespace request_scope
