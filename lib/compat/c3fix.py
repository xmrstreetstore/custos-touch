# MicroPython looks attributes up depth-first through the bases; CPython uses the C3
# MRO. For diamond hierarchies (A(B, C) with B and C sharing a base) that picks the
# shared base's method instead of C's. c3fix(cls) copies the attributes CPython would
# find into cls itself, so lookups agree.


def _mro(cls):
    bases = list(cls.__bases__)
    seqs = [_mro(b) for b in bases] + [bases]
    out = [cls]
    while True:
        seqs = [s for s in seqs if s]
        if not seqs:
            return out
        for s in seqs:
            head = s[0]
            if not any(head in t[1:] for t in seqs):
                break
        else:
            raise TypeError("inconsistent MRO for %s" % cls.__name__)
        out.append(head)
        for t in seqs:
            if t and t[0] is head:
                del t[0]


def c3fix(cls):
    own = cls.__dict__
    resolved = set(own)
    for klass in _mro(cls)[1:]:
        if klass is object:
            continue
        for name, value in klass.__dict__.items():
            if name in resolved or name in ("__dict__", "__module__", "__qualname__"):
                continue
            resolved.add(name)
            setattr(cls, name, value)
    return cls
