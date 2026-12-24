#pragma once
#include "request_scope.hpp"
#include <sys/random.h>

namespace request_scope {
// Diagnostic only. Mint once on trusted creation, never on reopen or retry.
// This binding identifies an instance, not a credential or proof of freshness.
struct Instance {
    QByteArray world, content, creation;
    static Instance fresh(const QByteArray& world, const QByteArray& content) {
        QByteArray id(16, '\0');
        require(::getrandom(id.data(),16,GRND_NONBLOCK)==16,"creation entropy unavailable");
        return {world,content,id};
    }
    QByteArray binding() const {
        require(identifier(world) && hex(content,64) && creation.size()==16,
                "invalid instance");
        return axial_contact::hash(axial_contact::blob({
            "genesis.i1.instance.v1",world,content,creation}));
    }
};

// The trusted supervisor must drop its pin on restore or loss of continuity.
// Never infer the pin from serialized input or from the snapshot itself.
inline Verdict inspect(const std::optional<Instance>& pin, const Snapshot& s,
                       const QByteArray& raw) {
    if (!pin) return Verdict::Unknown;
    if (pin->world!=s.world || pin->binding()!=s.root) return Verdict::Deny;
    return compare(s,raw);
}
} // namespace request_scope
