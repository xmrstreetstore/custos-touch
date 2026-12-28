# CPython-`re` features SeedSigner uses that MicroPython's re lacks: IGNORECASE,
# findall(), and counted repetition (X{m}, X{m,n}). Wraps the built-in re.
import re as _re

IGNORECASE = I = 2

_cache = {}


def _atom_end(p, i):
    """End index of the regex atom starting at p[i]."""
    c = p[i]
    if c == "\\":
        return i + 2
    if c == "[":
        j = i + 1
        if j < len(p) and p[j] == "^":
            j += 1
        if j < len(p) and p[j] == "]":
            j += 1
        while p[j] != "]":
            if p[j] == "\\":
                j += 1
            j += 1
        return j + 1
    if c == "(":
        depth, j = 0, i
        while True:
            if p[j] == "\\":
                j += 2
                continue
            if p[j] == "(":
                depth += 1
            elif p[j] == ")":
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
    return i + 1


def _translate(p, ignorecase):
    out = []
    i = 0
    last_atom = None
    while i < len(p):
        c = p[i]
        if c == "{" and last_atom is not None:
            j = p.index("}", i)
            spec = p[i + 1:j]
            if "," in spec:
                lo, hi = spec.split(",")
                lo = int(lo or 0)
                hi = int(hi) if hi else None
            else:
                lo = hi = int(spec)
            atom = out.pop()
            rep = atom * lo
            if hi is None:
                rep += atom + "*"
            else:
                rep += (atom + "?") * (hi - lo)
            out.append(rep)
            last_atom = None
            i = j + 1
            continue
        end = _atom_end(p, i)
        atom = p[i:end]
        if ignorecase:
            # upper-case literal letters, keeping escapes (\d, \D, \s ...) intact
            if atom[0] == "\\":
                pass
            elif atom[0] == "(":
                atom = "(" + _translate(atom[1:-1], True) + ")"
            elif atom[0] == "[":
                buf = []
                k = 0
                while k < len(atom):
                    if atom[k] == "\\":
                        buf.append(atom[k:k + 2])
                        k += 2
                    else:
                        buf.append(atom[k].upper())
                        k += 1
                atom = "".join(buf)
            else:
                atom = atom.upper()
        out.append(atom)
        last_atom = atom if atom not in ("*", "+", "?", "^", "$", "|") else None
        i = end
    return "".join(out)


class _Match:
    def __init__(self, m, s):
        self._m = m
        self._s = s

    def group(self, i=0):
        a, b = self._m.span(i)
        if a < 0:
            return None
        return self._s[a:b]

    def groups(self):
        out = []
        i = 1
        while True:
            try:
                out.append(self.group(i))
            except Exception:
                return tuple(out)
            i += 1

    def span(self, i=0):
        return self._m.span(i)

    def start(self, i=0):
        return self._m.span(i)[0]

    def end(self, i=0):
        return self._m.span(i)[1]


class _Pattern:
    def __init__(self, pattern, flags=0):
        self.pattern = pattern
        self.flags = flags
        self._ic = bool(flags & IGNORECASE)
        self._re = _re.compile(_translate(pattern, self._ic))

    def _subject(self, s):
        return s.upper() if self._ic else s

    def search(self, s):
        m = self._re.search(self._subject(s))
        return _Match(m, s) if m else None

    def match(self, s):
        m = self._re.match(self._subject(s))
        return _Match(m, s) if m else None

    def findall(self, s):
        out = []
        subj = self._subject(s)
        pos = 0
        while pos <= len(subj):
            m = self._re.search(subj[pos:])
            if not m:
                break
            a, b = m.span(0)
            mm = _Match(m, s[pos:])
            ngroups = len(mm.groups())
            if ngroups == 0:
                out.append(mm.group(0))
            elif ngroups == 1:
                out.append(mm.group(1))
            else:
                out.append(mm.groups())
            pos += b if b > a else a + 1
        return out

    def sub(self, repl, s, count=0):
        if self._ic:
            raise NotImplementedError("sub with IGNORECASE")
        return self._re.sub(repl, s, count)


def compile(pattern, flags=0):
    key = (pattern, flags)
    p = _cache.get(key)
    if p is None:
        p = _Pattern(pattern, flags)
        if len(_cache) < 32:
            _cache[key] = p
    return p


def search(pattern, s, flags=0):
    return compile(pattern, flags).search(s)


def match(pattern, s, flags=0):
    return compile(pattern, flags).match(s)


def findall(pattern, s, flags=0):
    return compile(pattern, flags).findall(s)


def sub(pattern, repl, s, count=0, flags=0):
    return compile(pattern, flags).sub(repl, s, count)
