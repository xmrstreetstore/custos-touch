# `traceback` stand-in for MicroPython. Code that catches an exception should call
# remember(e) (the Controller does) so format_exc() can describe it.
import sys

_last = None


def remember(e):
    global _last
    _last = e


def _current():
    try:
        return sys.exc_info()[1] or _last
    except AttributeError:
        return _last


def format_exc(limit=None, chain=True):
    e = _current()
    if e is None:
        return "NoneType: None\n"
    try:
        import io
        buf = io.StringIO()
        sys.print_exception(e, buf)
        return buf.getvalue()
    except Exception:
        return "%s: %s\n" % (type(e).__name__, e)


def print_exc(limit=None, file=None, chain=True):
    e = _current()
    if e is not None:
        sys.print_exception(e)


def print_exception(e, *args, **kwargs):
    sys.print_exception(e)
