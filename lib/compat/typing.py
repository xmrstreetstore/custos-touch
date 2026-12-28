# Minimal `typing` for MicroPython: names only (annotations are ignored).


class _Any:
    def __getitem__(self, item):
        return self

    def __call__(self, *args, **kwargs):
        return self


Any = List = Tuple = Type = Dict = Optional = Union = Callable = Set = Iterable = _Any()
ClassVar = Sequence = Mapping = Generator = Iterator = Literal = Final = _Any()
TYPE_CHECKING = False


def cast(t, v):
    return v
