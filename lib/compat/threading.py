# `threading` stand-in for the SeedSigner UI port. The board runs the UI on one
# core without preemptive threads: Thread.start() does nothing unless the class
# sets RUN_INLINE = True (then run() executes synchronously). Background work that
# matters (animated QR, toasts) is driven from the screens' input loops instead.


class Lock:
    def acquire(self, blocking=True, timeout=-1):
        return True

    def release(self):
        pass

    def locked(self):
        return False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


RLock = Lock


class Event:
    def __init__(self):
        self._flag = False

    def set(self):
        self._flag = True

    def clear(self):
        self._flag = False

    def is_set(self):
        return self._flag

    def wait(self, timeout=None):
        return self._flag


class Thread:
    RUN_INLINE = False

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}
        self.daemon = daemon
        self.name = name or type(self).__name__
        self._alive = False

    def start(self):
        if self.RUN_INLINE:
            self._alive = True
            try:
                self.run()
            finally:
                self._alive = False

    def run(self):
        if self._target:
            self._target(*self._args, **self._kwargs)

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return self._alive


def current_thread():
    return None


def get_ident():
    return 0
