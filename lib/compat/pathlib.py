# Tiny `pathlib` stand-in (only Path(__file__).parent.resolve() is used).


class Path:
    def __init__(self, p=""):
        self._p = str(p)

    @property
    def parent(self):
        i = self._p.rstrip("/").rfind("/")
        return Path(self._p[:i] if i > 0 else ("/" if i == 0 else ""))

    def resolve(self):
        return self

    def __str__(self):
        return self._p

    def __fspath__(self):
        return self._p

    def __truediv__(self, other):
        return Path(self._p.rstrip("/") + "/" + str(other))
