# `gettext` stand-in: English only on the board.


def gettext(message):
    return message


def ngettext(singular, plural, n):
    return singular if n == 1 else plural


def bindtextdomain(domain, localedir=None):
    return localedir


def textdomain(domain=None):
    return domain


def translation(*args, **kwargs):
    class _T:
        def gettext(self, m):
            return m

        def install(self, *a):
            pass
    return _T()
