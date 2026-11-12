# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""THE BENCH MODEL'S STANDARD-LIBRARY READER (bim/bench_ifc.py): parse_minimal(text) -> {id: Entity}, what
bench_from_ifc reads with when bim/ifc_read.py is not in the build.
"""
import re


class Ref:
    __slots__ = ("id",)

    def __init__(self, i):
        self.id = i


class Enum:
    __slots__ = ("value",)

    def __init__(self, v):
        self.value = v


class Typed:
    __slots__ = ("type", "value")

    def __init__(self, t, v):
        self.type, self.value = t, v


class Entity:
    __slots__ = ("id", "type", "args")

    def __init__(self, i, t, a):
        self.id, self.type, self.args = i, t, a


_TOK = re.compile(r"""\s*(?:(\#\d+)|('(?:[^']|'')*')|(\.[A-Za-z0-9_]+\.)|([-+]?\d+\.\d*(?:[eE][-+]?\d+)?|[-+]?\d+(?:[eE][-+]?\d+)?)"""
                  r"""|([A-Za-z][A-Za-z0-9_]*)|(\$)|(\*)|(\()|(\))|(,))""")
_ENTITY = re.compile(r"#(\d+)\s*=\s*([A-Za-z][A-Za-z0-9_]*)\s*\(")
_ESC = re.compile(r"\\X2\\((?:[0-9A-F]{4})+)\\X0\\|\\X4\\((?:[0-9A-F]{8})+)\\X0\\|\\\\")


def _string(raw):
    body = raw[1:-1].replace("''", "'")

    def sub(m):
        if m.group(1):
            return "".join(chr(int(m.group(1)[i:i + 4], 16)) for i in range(0, len(m.group(1)), 4))
        if m.group(2):
            return "".join(chr(int(m.group(2)[i:i + 8], 16)) for i in range(0, len(m.group(2)), 8))
        return "\\"
    return _ESC.sub(sub, body)


def parse_minimal(text):
    """{id: Entity} for the simple instances of a STEP DATA section (what build() writes). Standard library."""
    data = text[text.index("DATA;") + 5:]
    out = {}
    pos = 0
    while True:
        m = _ENTITY.search(data, pos)
        if not m:
            break
        args, pos = _list(data, m.end())
        out[int(m.group(1))] = Entity(int(m.group(1)), m.group(2).upper(), args)
    return out


def _list(text, pos):
    """Values up to the ')' that closes a '(' just consumed; returns (values, position after it)."""
    vals = []
    while True:
        m = _TOK.match(text, pos)
        if not m:
            raise ValueError("STEP: cannot read at %d" % pos)
        pos = m.end()
        ref, st, en, num, word, dollar, star, op, cl, comma = m.groups()
        if cl:
            return vals, pos
        if comma:
            continue
        if ref:
            vals.append(Ref(int(ref[1:])))
        elif st is not None:
            vals.append(_string(st))
        elif en:
            vals.append(Enum(en[1:-1]))
        elif num:
            vals.append(float(num) if ("." in num or "e" in num.lower()) else int(num))
        elif dollar:
            vals.append(None)
        elif star:
            vals.append("*")
        elif op:
            sub, pos = _list(text, pos)
            vals.append(sub)
        elif word:
            m2 = re.compile(r"\s*\(").match(text, pos)
            if not m2:
                raise ValueError("STEP: %s without arguments" % word)
            sub, pos = _list(text, m2.end())
            vals.append(Typed(word.upper(), sub[0] if sub else None))
