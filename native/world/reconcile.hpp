#pragma once
#include "instance_scope.hpp"

namespace request_scope {
// Supervisor-only diagnostic. None of these outcomes confers action authority.
enum class Finding { Confirmed, Unknown, Denied, Conflict, OtherKey };

class Inquiry final {
    const QByteArray original;
public:
    // Capture before submission. There is no caller-selected key on lookup.
    explicit Inquiry(const Request& pending): original(pending.bytes()) {}

    // Reader is supplied by the supervisor, never by the peer. A real reader
    // must hold the same verified view across the access check and lookup.
    template<class Reader>
    Finding check(const std::optional<Instance>& pin, const Reader& reader) const {
        if (!pin) return Finding::Unknown;
        try {
            const auto request=Request::from(original);
            if (request.world!=pin->world || request.root!=pin->binding())
                return Finding::Denied;
            if (!reader.permits(request)) return Finding::Denied;
            const auto snapshot=reader.lookup(request.key);
            if (snapshot.live || !snapshot.known || !snapshot.receipt)
                return Finding::Unknown;
            switch (inspect(pin,snapshot,original)) {
                case Verdict::ReceiptOnly: return Finding::Confirmed;
                case Verdict::Conflict: return Finding::Conflict;
                case Verdict::Spent: return Finding::OtherKey;
                default: return Finding::Unknown;
            }
        } catch (const std::runtime_error&) {
            return Finding::Unknown;
        }
    }
};
} // namespace request_scope
