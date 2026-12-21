# SPDX-License-Identifier: Apache-2.0
"""Host-side binding admission; not a new configuration or access authority."""
from dataclasses import asdict, dataclass

MAX_PROFILES = 256
MAX_NAMES = 32
MAX_BYTES = 65536

# Independent peer classification of one advertised adapter binding. The peer
# never mutates the inventory and never implies an acceptance.
PEER_OUTCOMES = ("NORMAL", "UNAVAILABLE", "VERSION_MISMATCH", "PLACEMENT_MISMATCH",
                 "CAPABILITY_REFUSED")
ADAPTER_DECLARATION_SCHEMA = "zarc.binding-adapter-declaration/1"


def _name(value):
    return (type(value) is str and 0 < len(value) <= 128 and value.isascii()
            and all(32 < ord(char) < 127 for char in value))


def _names(values):
    return (type(values) is tuple and 0 < len(values) <= MAX_NAMES
            and all(_name(value) for value in values)
            and len(set(values)) == len(values))


def _limit(value):
    return type(value) is int and 0 < value <= MAX_BYTES


@dataclass(frozen=True)
class BindingProfile:
    id: str
    version: str
    placement: str
    roles: tuple[str, ...]
    operations: tuple[str, ...]
    max_message_bytes: int
    scope: str

    def __post_init__(self):
        if not all(_name(x) for x in (self.id, self.version, self.placement, self.scope)):
            raise ValueError('invalid binding identity or scope')
        if not _names(self.roles) or not _names(self.operations) or not _limit(self.max_message_bytes):
            raise ValueError('invalid binding capabilities')


@dataclass(frozen=True)
class BindingRequest:
    id: str
    version: str
    placement: str
    role: str
    operations: tuple[str, ...]
    max_message_bytes: int

    def __post_init__(self):
        if not all(_name(x) for x in (self.id, self.version, self.placement, self.role)):
            raise ValueError('invalid request identity')
        if not _names(self.operations) or not _limit(self.max_message_bytes):
            raise ValueError('invalid request capabilities')


class BindingRegistry:
    """Immutable inventory; exact edition and placement, no implicit fallback."""

    def __init__(self, profiles):
        if type(profiles) is not tuple or not 1 <= len(profiles) <= MAX_PROFILES:
            raise ValueError('invalid profile inventory')
        self._profiles = {}
        for profile in profiles:
            if type(profile) is not BindingProfile:
                raise ValueError('invalid profile')
            key = (profile.id, profile.version, profile.placement)
            if key in self._profiles:
                raise ValueError('duplicate profile identity')
            self._profiles[key] = profile

    def admit(self, request):
        if type(request) is not BindingRequest:
            raise ValueError('invalid binding request')
        key = (request.id, request.version, request.placement)
        profile = self._profiles.get(key)
        if profile is None:
            raise ValueError('unsupported identity, version or placement')
        if request.role not in profile.roles or not set(request.operations) <= set(profile.operations):
            raise ValueError('unsupported role or operation')
        if request.max_message_bytes > profile.max_message_bytes:
            raise ValueError('message budget exceeds profile')
        return profile

    def describe(self):
        """Return detached machine-readable declarations, not acceptance evidence."""
        return [asdict(self._profiles[key]) for key in sorted(self._profiles)]


def advertise(profile):
    """Declare one advertised adapter binding for an independent peer.

    Records the pinned protocol identity and version, the declared native or
    host placement and the declared operations, roles and message budget. This
    is a declaration only: the caller-declared authority marker is stated and
    no independent review, qualification or acceptance is implied.
    """
    if type(profile) is not BindingProfile:
        raise ValueError('invalid binding profile')
    return {"schema": ADAPTER_DECLARATION_SCHEMA, "protocol": profile.id,
            "protocol_version": profile.version, "placement": profile.placement,
            "roles": list(profile.roles), "operations": list(profile.operations),
            "max_message_bytes": profile.max_message_bytes, "scope": profile.scope,
            "authority": "CALLER_DECLARED_NOT_AUTHENTICATED",
            "execution_authority": False, "acceptance": "NOT RUN"}


def verify_peer(registry, request):
    """Classify one independent peer request against the advertised inventory.

    The peer sees only what the configuration advertises. An adapter that is
    not advertised at all is UNAVAILABLE, a pinned version that was not
    advertised is VERSION_MISMATCH, a declared placement that was not
    advertised is PLACEMENT_MISMATCH, and an admitted identity whose role,
    operation or budget the profile does not declare is CAPABILITY_REFUSED.
    The inventory is never mutated and no acceptance is granted.
    """
    if type(registry) is not BindingRegistry:
        raise ValueError('invalid binding registry')
    if type(request) is not BindingRequest:
        raise ValueError('invalid binding request')
    advertised = [row for row in registry.describe() if row["id"] == request.id]
    versioned = [row for row in advertised if row["version"] == request.version]
    exact = [row for row in versioned if row["placement"] == request.placement]
    if not advertised:
        outcome = "UNAVAILABLE"
    elif not versioned:
        outcome = "VERSION_MISMATCH"
    elif not exact:
        outcome = "PLACEMENT_MISMATCH"
    else:
        try:
            admitted = registry.admit(request)
        except ValueError:
            outcome = "CAPABILITY_REFUSED"
        else:
            outcome = "NORMAL"
    declaration = advertise(BindingProfile(**exact[0])) if exact else None
    return {"outcome": outcome, "adapter": request.id, "placement": request.placement,
            "requested_version": request.version,
            "advertised_versions": tuple(sorted({row["version"] for row in advertised})),
            "advertised_placements": tuple(sorted({row["placement"] for row in advertised})),
            "profile": declaration,
            "authority": "CALLER_DECLARED_NOT_AUTHENTICATED",
            "execution_authority": False, "acceptance": "NOT RUN",
            "limitations": ["Classified from the caller-supplied inventory only; the peer "
                            "is not authenticated and the binding is not exercised."]}


def core_declarations(registry, *, core_ids):
    """Detached declarations of the declared mandatory core identities only.

    Adding, advertising or peer-verifying a selected non-automotive adapter must
    leave this view identical, which is how "no mandatory core change" is made
    observable rather than asserted.
    """
    if type(core_ids) not in (list, tuple) or not 1 <= len(core_ids) <= MAX_PROFILES:
        raise ValueError('invalid mandatory core inventory')
    rows = {}
    for row in registry.describe():
        rows.setdefault(row["id"], []).append(row)
    selected = {}
    for identity in core_ids:
        if type(identity) is not str or identity not in rows:
            raise ValueError('unknown mandatory core identity')
        for row in rows[identity]:
            selected[(row["id"], row["version"], row["placement"])] = row
    return tuple(selected[key] for key in sorted(selected))
