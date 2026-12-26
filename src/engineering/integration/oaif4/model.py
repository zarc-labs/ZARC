"""Standalone OAIF 4.0 authoring dialect for offline declarations and values.

No legacy parser, runtime discovery, hardware or transport dependency.
"""
from __future__ import annotations

import json
import math
import re
import string
from fractions import Fraction
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().with_name("schema.json")
FORMAT = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["properties"]["format"]["const"]
DIALECT_IDENTITY = FORMAT.removeprefix("oaif/")


def record_format(kind: str) -> str:
    """Compose a record's format token from the normative grammar, not the release number."""
    return f"oaif.{kind}/{DIALECT_IDENTITY}"
PRIMITIVES = {"uint32", "uint64", "int32", "int64", "bool", "rational"}

ACTION_STATES = ("idle", "running", "succeeded", "failed", "cancelled")
ACTION_TRANSITIONS = {
    "idle": {"start": "running"},
    "running": {"complete": "succeeded", "fail": "failed", "cancel": "cancelled"},
    "succeeded": {"reset": "idle"},
    "failed": {"reset": "idle"},
    "cancelled": {"reset": "idle"},
}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}\Z")
IDENT = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+\Z")
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
NUMBER = re.compile(r"(?:0|-?[1-9][0-9]*)(?:/[1-9][0-9]*)?\Z")
# JSON numbers in this portable declaration subset must be exactly representable.
MAX_ENUM_CODE = (1 << 53) - 1


class ModelError(ValueError):
    pass


def require(condition, detail):
    if not condition:
        raise ModelError(detail)


def name(value):
    return isinstance(value, str) and bool(NAME.fullmatch(value))


def keys(obj, mandatory, optional=()):
    require(isinstance(obj, dict), "expected mapping")
    require(set(mandatory) <= set(obj) <= set(mandatory) | set(optional), "unknown or missing key")


def number(value, primitive="rational"):
    require(isinstance(value, str) and len(value) <= 80 and bool(NUMBER.fullmatch(value)), "expected exact canonical numeric string")
    result = Fraction(value)
    require(str(result) == value, "noncanonical number")
    if primitive in {"uint32", "uint64"}:
        require(result.denominator == 1 and 0 <= result < 2 ** int(primitive[4:]), "unsigned integer bound")
    if primitive in {"int32", "int64"}:
        width = int(primitive[3:])
        require(result.denominator == 1 and -(2**(width-1)) <= result < 2**(width-1), "signed integer bound")
    return result


def utf8_size(value, limit):
    """Count scalar UTF-8 bytes; refuse over-limit input before allocating encoded bytes."""
    require(type(value) is str and len(value) <= limit, "bounded UTF-8 text required")
    try:
        return len(value.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as error:
        raise ModelError("text contains an unpaired Unicode surrogate") from error


def parse_json(text):
    """One strict JSON reader for contracts, local codecs and corpus records."""
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, "duplicate JSON member")
            result[k] = v
        return result
    def reject_constant(token):
        raise ModelError(f"non-JSON constant: {token}")
    def finite_float(token):
        value = float(token)
        require(math.isfinite(value), "non-finite JSON number")
        return value
    try:
        value = json.loads(text, object_pairs_hook=pairs,
                           parse_constant=reject_constant, parse_float=finite_float)
        # JSON escapes can encode lone surrogate code units even in UTF-8 source bytes.
        # Reject them in keys as well as values rather than silently replacing them.
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                utf8_size(item, len(item))
            elif isinstance(item, list):
                pending.extend(item)
            elif isinstance(item, dict):
                pending.extend(item.keys())
                pending.extend(item.values())
        return value
    except (ValueError, RecursionError) as error:
        if isinstance(error, ModelError):
            raise
        raise ModelError("malformed or excessively deep JSON") from error


def read_json(path: Path):
    try:
        return parse_json(path.read_text(encoding="utf-8", errors="strict"))
    except UnicodeDecodeError as error:
        raise ModelError("JSON input is not UTF-8") from error


def canonical(value):
    try:
        result = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        result.encode("utf-8", errors="strict")
        return result
    except (ValueError, TypeError, RecursionError) as error:
        raise ModelError("value is not canonical Unicode JSON") from error


SYNTAX_NAME = re.compile(r"[a-z][a-z0-9_]*\Z")
SYNTAX_FORMAT = record_format("syntax-classes")
SYNTAX_VOCABULARY = Path(__file__).resolve().parent / "syntax-classes.json"

_vocabulary = None
_alphabets = {}
_parts = {}


def syntax_alphabet(name):
    """Declared order, so a constructed witness is deterministic and readable."""
    cached = _alphabets.get(name)
    if cached is not None:
        return cached
    vocabulary = syntax_vocabulary()
    require(name in vocabulary["alphabet_vocabulary"], "unknown syntax alphabet")
    ordered = []
    for low, high in vocabulary["alphabet_vocabulary"][name]:
        for code in range(ord(low), ord(high) + 1):
            char = chr(code)
            if char not in ordered:
                ordered.append(char)
    _alphabets[name] = tuple(ordered)
    return _alphabets[name]


def syntax_vocabulary():
    """The closed identifier-syntax vocabulary; loaded once and cached."""
    global _vocabulary
    if _vocabulary is None:
        document = read_json(SYNTAX_VOCABULARY)
        require(document.get("format") == SYNTAX_FORMAT, "wrong syntax vocabulary format")
        require(isinstance(document.get("classes"), dict) and document["classes"], "empty syntax vocabulary")
        require(isinstance(document.get("alphabet_vocabulary"), dict), "missing syntax alphabets")
        _vocabulary = document
    return _vocabulary


def _syntax_parts(class_name):
    """Expand a class into matcher parts with character sets resolved."""
    require(isinstance(class_name, str) and bool(SYNTAX_NAME.fullmatch(class_name)), "invalid syntax class name")
    cached = _parts.get(class_name)
    if cached is not None:
        return cached
    definition = syntax_vocabulary()["classes"].get(class_name)
    require(definition is not None, "unknown identifier syntax class")
    parts = []
    for part in definition["parts"]:
        if "literal" in part:
            require(isinstance(part["literal"], str), "invalid syntax literal")
            parts.append(("literal", part["literal"]))
        elif "alphabet" in part:
            parts.append(("run", frozenset(syntax_alphabet(part["alphabet"])), part["min"], part["max"]))
        else:
            spec = part["segmented"]
            parts.append(("segmented", frozenset(syntax_alphabet(spec["alphabet"])), spec["min"], spec["max"],
                          spec["separator"], spec["count_min"], spec["count_max"]))
    _parts[class_name] = parts
    return parts


def syntax_sample(class_name):
    """Shortest deterministic witness the class admits."""
    out = []
    for part in syntax_vocabulary()["classes"][class_name]["parts"]:
        if "literal" in part:
            out.append(part["literal"])
        elif "alphabet" in part:
            out.append(syntax_alphabet(part["alphabet"])[0] * part["min"])
        else:
            spec = part["segmented"]
            out.append(spec["separator"].join(
                syntax_alphabet(spec["alphabet"])[0] * spec["min"] for _ in range(spec["count_min"])))
    return "".join(out)


def syntax_outside_alphabet(class_name):
    """A character this class refuses while the wider vocabulary admits, so a negative
    witness isolates the class instead of merely falling outside every alphabet."""
    definition = syntax_vocabulary()["classes"][class_name]
    forbidden = set()
    for part in definition["parts"]:
        if "literal" in part:
            forbidden.update(part["literal"])
        elif "alphabet" in part:
            forbidden.update(syntax_alphabet(part["alphabet"]))
        else:
            forbidden.update(syntax_alphabet(part["segmented"]["alphabet"]))
            forbidden.update(part["segmented"]["separator"])
    for char in string.ascii_lowercase + "!\"#$%&'()*+,;<>?@[\\]^`{|}~\u00e9":
        if char not in forbidden:
            return char
    raise ModelError("no character outside the class alphabet")


def syntax_matches(class_name, value):
    """True when the value satisfies the class shape and the whole value is consumed."""
    parts = _syntax_parts(class_name)
    pos = 0
    length = len(value)
    for part in parts:
        if part[0] == "literal":
            text = part[1]
            if value[pos:pos + len(text)] != text:
                return False
            pos += len(text)
        elif part[0] == "run":
            _, allowed, low, high = part
            run = 0
            while pos + run < length and run < high and value[pos + run] in allowed:
                run += 1
            if not low <= run <= high:
                return False
            pos += run
        else:
            _, allowed, low, high, separator, count_low, count_high = part
            segments = 0
            trailing = False
            while True:
                run = 0
                while pos + run < length and run < high and value[pos + run] in allowed:
                    run += 1
                if not low <= run <= high:
                    break
                segments += 1
                pos += run
                trailing = False
                if pos >= length:
                    break
                if value[pos] != separator:
                    break
                trailing = True
                pos += 1
            if trailing and pos == length:
                return False
            if not count_low <= segments <= count_high:
                return False
            if pos != length:
                return False
    return pos == length


def syntax_max_code_points(class_name):
    """Widest value the class can produce; a derived ceiling, not a policy."""
    total = 0
    for part in _syntax_parts(class_name):
        if part[0] == "literal":
            total += len(part[1])
        elif part[0] == "run":
            total += part[3]
        else:
            _, _, _, high, separator, _, count_high = part
            total += count_high * high + (count_high - 1) * len(separator)
    return total


class Contract:
    """Immutable-by-copy 4.0 contract and independent semantic checker."""

    def __init__(self, declaration):
        self._d = json.loads(canonical(declaration))
        keys(self._d, ("format", "identity", "revision", "purpose", "types", "interactions"))
        require(self._d["format"] == FORMAT, "wrong dialect")
        require(isinstance(self._d["identity"], str) and bool(IDENT.fullmatch(self._d["identity"])), "invalid identity")
        require(isinstance(self._d["revision"], str) and bool(VERSION.fullmatch(self._d["revision"])), "invalid revision")
        require(isinstance(self._d["purpose"], str) and self._d["purpose"].strip(), "missing purpose")
        self._types = self._d["types"]
        self._members = self._d["interactions"]
        require(type(self._types) is dict and type(self._members) is dict and bool(self._members), "missing type/interaction inventory")
        require(all(name(t) and t not in PRIMITIVES for t in self._types), "invalid type name")
        require(all(name(t) for t in self._members), "invalid interaction name")
        self._check()

    def declaration(self):
        return json.loads(canonical(self._d))

    def _ref(self, t):
        require(isinstance(t, str) and (t in PRIMITIVES or t in self._types), "unresolved type")

    def _check(self):
        refs = {}
        for t, d in self._types.items():
            require(type(d) is dict, "type must be object")
            form = d.get("form")
            children = []
            if form in ("text", "octets"):
                keys(d, ("form", "limit"), ("min_length", "min_chars", "max_chars", "syntax") if form == "text" else ())
                require(type(d["limit"]) is int and 1 <= d["limit"] <= 1048576, "invalid byte limit")
                if "min_length" in d:
                    require(type(d["min_length"]) is int and 0 <= d["min_length"] <= d["limit"], "invalid text minimum")
                if form == "text":
                    for key in ("min_chars", "max_chars"):
                        if key in d:
                            require(type(d[key]) is int and 0 <= d[key] <= 1048576, "invalid character bound")
                    low = d.get("min_chars", 0)
                    high = min(d.get("max_chars", d["limit"]), d["limit"])
                    require(low <= high and d.get("min_length", 0) <= 4 * high, "inconsistent text bounds")
                    if "syntax" in d:
                        _syntax_parts(d["syntax"])
            elif form == "enum":
                keys(d, ("form", "symbols"))
                symbols = d["symbols"]
                require(type(symbols) is dict and bool(symbols)
                        and all(name(k) and type(v) is int and -MAX_ENUM_CODE <= v <= MAX_ENUM_CODE
                                for k, v in symbols.items()), "invalid or inexact enum code")
                require(len(set(symbols.values())) == len(symbols), "duplicate enum code")
            elif form == "number":
                keys(d, ("form","representation","bounds"), ("unit",))
                rep = d["representation"]
                require(isinstance(rep, str) and rep in PRIMITIVES - {"bool"}, "unsupported representation")
                require(type(d["bounds"]) is list and len(d["bounds"]) == 2, "invalid bounds")
                low, high = (number(v, rep) for v in d["bounds"])
                require(low <= high, "reversed bounds")
                if "unit" in d:
                    require(isinstance(d["unit"], str) and d["unit"].strip() == d["unit"] and 0 < len(d["unit"]) <= 80, "invalid unit label")
            elif form == "list":
                keys(d, ("form","element","limit"), ("min_length", "unique"))
                require(type(d["limit"]) is int and 1 <= d["limit"] <= 4096, "list limit")
                if "min_length" in d:
                    require(type(d["min_length"]) is int and 0 <= d["min_length"] <= d["limit"], "invalid list minimum")
                if "unique" in d:
                    require(type(d["unique"]) is bool, "unique must be boolean")
                children.append(d["element"])
            elif form == "array":
                keys(d, ("form","element","length"))
                require(type(d["length"]) is int and 1 <= d["length"] <= 4096, "array length")
                children.append(d["element"])
            elif form == "nullable":
                keys(d, ("form","element"))
                children.append(d["element"])
            elif form == "map":
                keys(d, ("form","element","limit","key_limit"))
                require(type(d["limit"]) is int and 1 <= d["limit"] <= 4096 and type(d["key_limit"]) is int and 1 <= d["key_limit"] <= 1024, "map limits")
                children.append(d["element"])
            elif form == "struct":
                keys(d, ("form","fields"))
                require(type(d["fields"]) is dict and bool(d["fields"]), "empty struct")
                for k, f in d["fields"].items():
                    require(name(k), "invalid field name")
                    keys(f, ("type","presence"))
                    require(f["presence"] in ("required","optional"), "invalid presence")
                    children.append(f["type"])
            elif form == "choice":
                keys(d, ("form","alternatives"))
                require(type(d["alternatives"]) is dict and bool(d["alternatives"]) and all(name(k) for k in d["alternatives"]), "invalid choice")
                children.extend(d["alternatives"].values())
            else:
                raise ModelError("unknown type form")
            for child in children:
                self._ref(child)
            refs[t] = children

        heights = {}
        def visit(t, active):
            if t in PRIMITIVES:
                return 0
            require(t not in active and len(active) <= 64, "recursive or excessively deep type")
            if t not in heights:
                heights[t] = 1 + max((visit(c, active | {t}) for c in refs[t]), default=0)
            require(heights[t] + len(active) <= 64, "type depth exceeds 64")
            return heights[t]
        for t in refs:
            visit(t, set())

        for d in self._members.values():
            require(type(d) is dict, "interaction must be object")
            form = d.get("interaction")
            if form in ("observation","notification"):
                keys(d, ("interaction","value","availability","purpose"))
                self._ref(d["value"])
            elif form == "calculation":
                keys(d, ("interaction","request","result","errors","availability","purpose"))
                self._ref(d["request"])
                self._ref(d["result"])
                require(isinstance(d["errors"], dict), "errors must be mapping")
                for key, typ in d["errors"].items():
                    require(name(key), "invalid error name")
                    self._ref(typ)
            elif form == "local_action":
                keys(d, ("interaction","goal","result","feedback","errors","availability","purpose","lifecycle"))
                for field in ("goal","result","feedback"):
                    self._ref(d[field])
                require(type(d["errors"]) is dict, "action errors must be mapping")
                for key, typ in d["errors"].items():
                    require(name(key), "invalid action error name")
                    self._ref(typ)
                require(d["lifecycle"] == "cooperative_study_v1", "unknown action lifecycle")
            elif form == "sample_series":
                keys(d, ("interaction","sample","capacity","ordering","overflow","availability","purpose"))
                self._ref(d["sample"])
                require(type(d["capacity"]) is int and 1 <= d["capacity"] <= 4096, "invalid series capacity")
                require(d["ordering"] == "insertion" and d["overflow"] == "reject", "unsupported series policy")
            else:
                raise ModelError("unsupported interaction")
            require(d["availability"] in ("required","optional"), "invalid availability")
            require(isinstance(d["purpose"], str) and d["purpose"].strip(), "missing interaction purpose")

    def value(self, type_name, value):
        self._ref(type_name)
        self._validate(type_name, value)
        return value

    def _validate(self, t, v):
        if t == "bool":
            require(type(v) is bool, "boolean required")
        elif t in PRIMITIVES:
            number(v, t)
        else:
            d = self._types[t]
            form = d["form"]
            if form == "number":
                x = number(v, d["representation"])
                low, high = (number(z, d["representation"]) for z in d["bounds"])
                require(low <= x <= high, "number outside bounds")
            elif form == "text":
                require(d.get("min_length", 0) <= utf8_size(v, d["limit"]) <= d["limit"],
                        "bounded UTF-8 text required")
                require(d.get("min_chars", 0) <= len(v) <= d.get("max_chars", d["limit"]), "text character bound")
                if "syntax" in d:
                    require(syntax_matches(d["syntax"], v), "identifier syntax violated")
            elif form == "octets":
                require(type(v) is str and len(v) % 2 == 0 and len(v) // 2 <= d["limit"],
                        "bounded lowercase octets required")
                require(all(c in "0123456789abcdef" for c in v), "bounded lowercase octets required")
            elif form == "enum":
                require(type(v) is str and v in d["symbols"], "unknown enum symbol")
            elif form == "list":
                require(type(v) is list and d.get("min_length", 0) <= len(v) <= d["limit"], "list bound exceeded")
                seen = set() if d.get("unique") else None
                for item in v:
                    self._validate(d["element"], item)
                    if seen is not None:
                        key = canonical(item)
                        require(key not in seen, "duplicate list element")
                        seen.add(key)
            elif form == "array":
                require(type(v) is list and len(v) == d["length"], "array length mismatch")
                for item in v:
                    self._validate(d["element"], item)
            elif form == "nullable":
                if v is not None:
                    self._validate(d["element"], v)
            elif form == "map":
                require(type(v) is dict and len(v) <= d["limit"], "map bound exceeded")
                for k, item in v.items():
                    require(0 < utf8_size(k, d["key_limit"]) <= d["key_limit"], "map key bound")
                    self._validate(d["element"], item)
            elif form == "struct":
                fields = d["fields"]
                required = {k for k,f in fields.items() if f["presence"] == "required"}
                keys(v, required, set(fields) - required)
                for k, item in v.items():
                    self._validate(fields[k]["type"], item)
            elif form == "choice":
                keys(v, ("tag","value"))
                require(type(v["tag"]) is str and v["tag"] in d["alternatives"], "unknown choice")
                self._validate(d["alternatives"][v["tag"]], v["value"])

    def observation(self, interaction, value):
        d = self._members.get(interaction)
        require(d is not None and d["interaction"] in ("observation","notification"), "not an observation or notification")
        return self.value(d["value"], value)

    def calculation_request(self, interaction, value):
        d = self._members.get(interaction)
        require(d is not None and d["interaction"] == "calculation", "not a calculation")
        return self.value(d["request"], value)

    def calculation_result(self, interaction, value):
        d = self._members.get(interaction)
        require(d is not None and d["interaction"] == "calculation", "not a calculation")
        return self.value(d["result"], value)

    def action_value(self, interaction, phase, value):
        d = self._members.get(interaction)
        require(d is not None and d["interaction"] == "local_action", "not a local action")
        require(phase in ("goal","feedback","result"), "unknown action phase")
        return self.value(d[phase], value)

    def series_sample(self, interaction, value):
        d = self._members.get(interaction)
        require(d is not None and d["interaction"] == "sample_series", "not a sample series")
        return self.value(d["sample"], value)
