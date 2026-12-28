# Minimal `logging` for MicroPython: warnings and errors go to the USB console.
DEBUG = 10
INFO = 20
WARNING = 30
ERROR = 40
CRITICAL = 50
_level = WARNING


class Logger:
    def __init__(self, name):
        self.name = name

    def _log(self, lvl, msg, *args, **kwargs):
        if lvl >= _level:
            if args:
                try:
                    msg = msg % args
                except Exception:
                    pass
            print("%s:%s: %s" % (("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")[min(4, lvl // 10 - 1)], self.name, msg))

    def debug(self, msg, *a, **k):
        self._log(DEBUG, msg, *a)

    def info(self, msg, *a, **k):
        self._log(INFO, msg, *a)

    def warning(self, msg, *a, **k):
        self._log(WARNING, msg, *a)

    warn = warning

    def error(self, msg, *a, **k):
        self._log(ERROR, msg, *a)

    def exception(self, msg, *a, **k):
        self._log(ERROR, msg, *a)

    def critical(self, msg, *a, **k):
        self._log(CRITICAL, msg, *a)

    def setLevel(self, lvl):
        pass

    def isEnabledFor(self, lvl):
        return lvl >= _level


_loggers = {}


def getLogger(name="root"):
    lg = _loggers.get(name)
    if lg is None:
        lg = _loggers[name] = Logger(name)
    return lg


def basicConfig(level=WARNING, **kwargs):
    global _level
    _level = level


def debug(msg, *a):
    getLogger().debug(msg, *a)


def info(msg, *a):
    getLogger().info(msg, *a)


def warning(msg, *a):
    getLogger().warning(msg, *a)


def error(msg, *a):
    getLogger().error(msg, *a)
