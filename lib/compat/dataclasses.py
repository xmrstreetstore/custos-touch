# Minimal `dataclasses` for MicroPython (SeedSigner UI port).
# Field defaults are plain class attributes; positional order comes from the
# generated _dcfields table (MicroPython drops class annotations).
from _dcfields import FIELDS

_MISSING = object()


class Field:
    def __init__(self, default=_MISSING, default_factory=_MISSING):
        self.default = default
        self.default_factory = default_factory


def field(default=_MISSING, default_factory=_MISSING, **kwargs):
    if default is not _MISSING and default_factory is _MISSING:
        return default
    return Field(default, default_factory)


def _factories(cls):
    """[(name, Field)] for attributes that need a fresh value per instance."""
    f = cls.__dict__.get("_dc_factories")
    if f is None:
        f = []
        for name in dir(cls):
            if name.startswith("__"):
                continue
            try:
                v = getattr(cls, name)
            except AttributeError:
                continue
            if isinstance(v, Field):
                f.append((name, v))
        cls._dc_factories = f
    return f


def _init(self, *args, **kwargs):
    cls = type(self)
    if args:
        names = FIELDS.get(cls.__name__)
        if names is None:
            raise TypeError("%s: positional args need a field order (run tools/gen_dc_fields.py)" % cls.__name__)
        for name, value in zip(names, args):
            setattr(self, name, value)
    for name, fld in _factories(cls):
        if name in kwargs:
            continue
        if args and name in FIELDS.get(cls.__name__, ())[:len(args)]:
            continue
        if fld.default_factory is not _MISSING:
            setattr(self, name, fld.default_factory())
        else:
            setattr(self, name, fld.default)
    for name, value in kwargs.items():
        setattr(self, name, value)
    post = getattr(self, "__post_init__", None)
    if post is not None:
        post()


def _eq(self, other):
    if other is self:
        return True
    if type(other) is not type(self):
        return NotImplemented
    names = FIELDS.get(type(self).__name__, ())
    for n in names:
        if getattr(self, n, None) != getattr(other, n, None):
            return False
    return True


def _repr(self):
    names = FIELDS.get(type(self).__name__, ())
    return "%s(%s)" % (type(self).__name__, ", ".join("%s=%r" % (n, getattr(self, n, None)) for n in names))


def dataclass(cls=None, **options):
    def wrap(c):
        # Only install __init__ when the class doesn't define its own
        if "__init__" not in c.__dict__:
            c.__init__ = _init
        if options.get("eq", True) and "__eq__" not in c.__dict__:
            c.__eq__ = _eq
        if "__repr__" not in c.__dict__:
            c.__repr__ = _repr
        return c
    if cls is None:
        return wrap
    return wrap(cls)


def asdict(obj):
    return {n: getattr(obj, n, None) for n in FIELDS.get(type(obj).__name__, ())}


def fields(obj):
    cls = obj if isinstance(obj, type) else type(obj)
    return tuple(Field() for _ in FIELDS.get(cls.__name__, ()))
