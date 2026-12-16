# SPDX-License-Identifier: Apache-2.0
"""Host-side binding admission; not a new configuration or access authority."""
from dataclasses import asdict, dataclass

MAX_PROFILES = 256
MAX_NAMES = 32
MAX_BYTES = 65536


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
