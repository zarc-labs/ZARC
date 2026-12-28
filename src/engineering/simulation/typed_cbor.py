"""Bounded deterministic CBOR subset for virtual typed-contract fixtures."""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass


class CborError(ValueError):
    """The selected profile refused a value, wire item or schema."""


@dataclass(frozen=True)
class Limits:
    max_bytes: int = 4096
    max_items: int = 64
    max_depth: int = 8
    max_string: int = 1024

    def __post_init__(self):
        for value, maximum in zip(
            (self.max_bytes, self.max_items, self.max_depth, self.max_string),
            (65536, 1024, 32, 65536),
        ):
            if type(value) is not int or not 1 <= value <= maximum:
                raise CborError("LIMIT_CONFIGURATION")


def _head(major, value):
    if not 0 <= value < 2**64:
        raise CborError("INTEGER_RANGE")
    if value < 24:
        return bytes([(major << 5) | value])
    for code, width in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if value < 1 << (width * 8):
            return bytes([(major << 5) | code]) + value.to_bytes(width, "big")
    raise CborError("INTEGER_RANGE")


def _text(value, limits):
    if len(value) > limits.max_string:
        raise CborError("STRING_LIMIT")
    try:
        raw = value.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise CborError("UTF8") from exc
    if len(raw) > limits.max_string:
        raise CborError("STRING_LIMIT")
    return _head(3, len(raw)) + raw


def _collection_rules(rules, limits):
    """Compile immutable path limits; None denotes an array element."""
    if type(rules) is not tuple or len(rules) > limits.max_items:
        raise CborError("SCHEMA_COLLECTION_RULES")
    compiled = {}
    for rule in rules:
        if type(rule) is not tuple or len(rule) != 2:
            raise CborError("SCHEMA_COLLECTION_RULES")
        path, bound = rule
        if (type(path) is not tuple or len(path) > limits.max_depth
                or any(part is not None and (type(part) is not str or not part)
                       for part in path)
                or type(bound) is not int or not 0 <= bound <= limits.max_items
                or path in compiled):
            raise CborError("SCHEMA_COLLECTION_RULES")
        for part in path:
            if part is not None:
                _text(part, limits)
        compiled[path] = bound
    return compiled


def encode(value, limits=Limits(), *, collection_limits=()):
    """Return one preferred, definite-length item; reject unsupported types."""
    rules = _collection_rules(collection_limits, limits)
    out = bytearray()

    def emit(raw):
        if len(raw) > limits.max_bytes - len(out):
            raise CborError("BYTE_LIMIT")
        out.extend(raw)

    def visit(item, depth, path):
        if depth > limits.max_depth:
            raise CborError("DEPTH_LIMIT")
        kind = type(item)
        if item is None:
            emit(b"\xf6")
        elif kind is bool:
            emit(b"\xf5" if item else b"\xf4")
        elif kind is int:
            emit(_head(0 if item >= 0 else 1, item if item >= 0 else -1 - item))
        elif kind is bytes:
            if len(item) > limits.max_string:
                raise CborError("STRING_LIMIT")
            emit(_head(2, len(item)))
            emit(item)
        elif kind is str:
            emit(_text(item, limits))
        elif kind in (list, dict):
            if len(item) > rules.get(path, limits.max_items):
                raise CborError("ITEM_LIMIT")
            emit(_head(4 if kind is list else 5, len(item)))
            if kind is list:
                for child in item:
                    visit(child, depth + 1, path + (None,))
            else:
                if item and depth == limits.max_depth:
                    raise CborError("DEPTH_LIMIT")
                keys = []
                remaining = limits.max_bytes - len(out)
                for key in item:
                    if type(key) is not str:
                        raise CborError("MAP_KEY_TYPE")
                    raw = _text(key, limits)
                    remaining -= len(raw)
                    if remaining < 0:
                        raise CborError("BYTE_LIMIT")
                    keys.append((raw, key))
                for raw, key in sorted(keys):
                    emit(raw)
                    visit(item[key], depth + 1, path + (key,))
        else:
            raise CborError("UNSUPPORTED_TYPE")

    visit(value, 0, ())
    return bytes(out)


def decode(data, limits=Limits(), *, collection_limits=(), require_map_order=True):
    """Decode one bounded item; map order is strict unless explicitly relaxed."""
    if type(require_map_order) is not bool:
        raise CborError("MAP_ORDER_CONFIGURATION")
    if type(data) is not bytes:
        raise CborError("INPUT_TYPE")
    if len(data) > limits.max_bytes:
        raise CborError("BYTE_LIMIT")
    rules = _collection_rules(collection_limits, limits)
    pos = 0

    def take(count):
        nonlocal pos
        if count > len(data) - pos:
            raise CborError("TRUNCATED")
        result = data[pos:pos + count]
        pos += count
        return result

    def argument(code):
        if code < 24:
            return code
        if code not in (24, 25, 26, 27):
            raise CborError("UNSUPPORTED_ARGUMENT")
        n = int.from_bytes(take(1 << (code - 24)), "big")
        if n < (24, 256, 65536, 2**32)[code - 24]:
            raise CborError("NON_MINIMAL")
        return n

    def visit(depth, path):
        if depth > limits.max_depth:
            raise CborError("DEPTH_LIMIT")
        first = take(1)[0]
        major, code = first >> 5, first & 31
        if major == 7:
            if code == 20:
                return False
            if code == 21:
                return True
            if code == 22:
                return None
            raise CborError("UNSUPPORTED_TYPE")
        if major == 6:
            raise CborError("UNSUPPORTED_TYPE")
        n = argument(code)
        if major == 0:
            return n
        if major == 1:
            return -1 - n
        if major in (2, 3):
            if n > limits.max_string:
                raise CborError("STRING_LIMIT")
            raw = take(n)
            if major == 2:
                return raw
            try:
                return raw.decode("utf-8", errors="strict")
            except UnicodeError as exc:
                raise CborError("UTF8") from exc
        if n > rules.get(path, limits.max_items):
            raise CborError("ITEM_LIMIT")
        if n * (2 if major == 5 else 1) > len(data) - pos:
            raise CborError("TRUNCATED")
        if major == 4:
            return [visit(depth + 1, path + (None,)) for _ in range(n)]
        result = {}
        previous = None
        for _ in range(n):
            start = pos
            if pos == len(data) or data[pos] >> 5 != 3:
                raise CborError("MAP_KEY_TYPE")
            key = visit(depth + 1, path)
            raw = data[start:pos]
            if key in result or (require_map_order and previous is not None and raw <= previous):
                raise CborError("MAP_KEY_ORDER_OR_DUPLICATE")
            previous = raw
            result[key] = visit(depth + 1, path + (key,))
        return result

    value = visit(0, ())
    if pos != len(data):
        raise CborError("TRAILING_DATA")
    return value


@dataclass(frozen=True)
class RecordSchema:
    """Local exact-version, closed field contract; no operation admission."""
    version: int
    fields: tuple
    limits: Limits = Limits()
    collection_limits: tuple = ()

    def __post_init__(self):
        if type(self.version) is not int or not 1 <= self.version < 2**64:
            raise CborError("SCHEMA_VERSION")
        if type(self.fields) is not tuple or len(self.fields) > self.limits.max_items:
            raise CborError("SCHEMA_FIELDS")
        rules = _collection_rules(self.collection_limits, self.limits)
        names = set()
        for spec in self.fields:
            if type(spec) is not tuple or len(spec) != 2:
                raise CborError("SCHEMA_FIELDS")
            name, kind = spec
            if type(name) is not str or not name or name in names or kind not in (
                int, str, bytes, bool, list, dict, type(None)
            ):
                raise CborError("SCHEMA_FIELDS")
            _text(name, self.limits)
            names.add(name)
        if any(path and path[0] not in names for path in rules):
            raise CborError("SCHEMA_COLLECTION_RULES")
        _collection_rules(self._wire_rules(), self.limits)

    def _wire_rules(self):
        return tuple((("fields",) + path, bound)
                     for path, bound in self.collection_limits)

    def _validate(self, record):
        if (type(record) is not dict or len(record) != len(self.fields)
                or set(record) != {name for name, _ in self.fields}):
            raise CborError("RECORD_FIELDS")
        for name, kind in self.fields:
            if type(record[name]) is not kind:
                raise CborError("RECORD_TYPE")

    def encode(self, record):
        self._validate(record)
        return encode({"version": self.version, "fields": record}, self.limits,
                      collection_limits=self._wire_rules())

    def decode(self, wire):
        envelope = decode(wire, self.limits, collection_limits=self._wire_rules())
        if type(envelope) is not dict or set(envelope) != {"version", "fields"}:
            raise CborError("RECORD_ENVELOPE")
        if type(envelope["version"]) is not int or envelope["version"] != self.version:
            raise CborError("RECORD_VERSION")
        self._validate(envelope["fields"])
        return envelope["fields"]
