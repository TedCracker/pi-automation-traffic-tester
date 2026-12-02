"""Simulated clock for the Mirrored Bits integration tests.

Why: the tests judge millisecond timing (late-message limit ~6 ms, PU counts, outage lengths).  On the wall clock a busy PC stalls a Python thread for
longer than that, the emulator rightly reports a late message, and the test fails although nothing is wrong.  Here the emulators run their REAL loop
(`Emulator.run`, real framer, codec, status logic) over the REAL link code (in-process, termios pty through socat, UDP, TCP), but "now" is a virtual
clock that only moves when every participant is blocked, and exactly one participant runs at a time.  Host load can slow a test down, not change it.
"""
import array
import fcntl
import select
import termios
import threading
import time as _time

from traffic_tester.mbemu import links as L

NS = 1_000_000_000
MIN_STEP_NS = 20_000          # a loop pass is never free: without this a "wait 0" pass would never move the clock
STALL_S = 60.0                # real seconds: a scheduler bug fails the test instead of hanging it
_current = None               # the active clock, if any


def active():
    return _current


class _Part:
    def __init__(self, name):
        self.name, self.state, self.deadline, self.pred, self.last, self.done = name, "starting", 0, None, 0, False


class VClock:
    def __init__(self):
        self.now = 1000 * NS
        self.cv = threading.Condition()
        self.parts = []
        self.cur = None
        self.turn = 0
        self.local = threading.local()

    # ------------------------------------------------------------ time sources
    def mono_ns(self):
        return self.now

    def real_ns(self):
        return 1_700_000_000 * NS + self.now

    def monotonic(self):
        return self.now / NS

    # ------------------------------------------------------------ install
    def __enter__(self):
        global _current
        assert _current is None
        _current = self
        self._saved = (L.mono, L.real, L.time)
        clock = self

        class _Time:
            monotonic = staticmethod(clock.monotonic)
            sleep = staticmethod(clock.sleep)
        L.mono, L.real, L.time = self.mono_ns, self.real_ns, _Time
        main = self.add("script")                  # the test's own thread is a participant too, and holds the baton first
        main.state, self.cur, self.local.part = "running", main, main
        return self

    def __exit__(self, *exc):
        global _current
        L.mono, L.real, L.time = self._saved
        _current = None
        with self.cv:
            self.parts.clear()
            self.cur = None
            self.cv.notify_all()

    # ------------------------------------------------------------ scheduling
    def add(self, name):
        p = _Part(name)
        self.parts.append(p)
        return p

    def _dispatch(self):                           # cv held
        if self.cur is not None or not self.parts or any(p.state == "starting" for p in self.parts):
            return
        while True:
            ready = [p for p in self.parts if p.deadline <= self.now or (p.pred is not None and p.pred())]
            if ready:
                break
            self.now = min(p.deadline for p in self.parts)
        p = min(ready, key=lambda x: x.last)       # least recently run first: nobody starves
        self.turn += 1
        p.last, p.state, self.cur = self.turn, "running", p
        self.cv.notify_all()

    def wait(self, part, deadline_ns, pred=None):
        with self.cv:
            part.state, part.deadline, part.pred = "parked", deadline_ns, pred
            if self.cur is part:
                self.cur = None
            self._dispatch()
            while self.cur is not part:
                if part not in self.parts:
                    raise RuntimeError("simulated clock closed")
                if not self.cv.wait(STALL_S):
                    raise RuntimeError(f"simulated clock stalled: {part.name} waiting, {self.cur and self.cur.name} holds the baton")

    def sleep(self, seconds):
        self.wait(self.local.part, self.now + max(MIN_STEP_NS, int(round(seconds * NS))))

    def park_first(self, part):
        self.local.part = part
        self.wait(part, self.now)

    def finish(self, part):
        with self.cv:
            part.done = True
            if part in self.parts:
                self.parts.remove(part)
            if self.cur is part:
                self.cur = None
            self._dispatch()


def _readable(fd):
    return bool(select.select([fd], [], [], 0)[0])


def _queued(fd):
    n = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, n)
    return n[0]


class SimLink:
    """A real link whose waiting is done on the virtual clock.  After a send it waits (really, a few microseconds) until the bytes are readable at the
    far end, so that delivery happens at the same virtual instant on every run."""

    def __init__(self, clock, inner, name):
        self.__dict__.update(clock=clock, inner=inner, part=clock.add(name), peer=None, is_open=False)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def open(self):
        self.clock.park_first(self.part)
        self.inner.open()
        self.is_open = True

    def close(self):
        self.is_open = False
        try:
            self.inner.close()
        finally:
            self.clock.finish(self.part)

    def _fds(self):
        i = self.inner
        if getattr(i, "ser", None) is not None:
            return [i.ser.fileno()]
        return [s for s in (getattr(i, "sock", None), getattr(i, "conn", None), getattr(i, "listen", None)) if s is not None]

    def _has_data(self):
        q = getattr(self.inner, "_q", None)
        if q is not None:
            return bool(q)
        try:
            return any(_readable(f) for f in self._fds())
        except (OSError, ValueError):
            return True                            # closed under us (a test cut the session): let recv see it

    def _rx_fd(self):
        i = self.inner
        if getattr(i, "ser", None) is not None:
            return i.ser.fileno()
        s = getattr(i, "sock", None) or getattr(i, "conn", None)
        return None if s is None or s.fileno() < 0 else s.fileno()

    def send(self, data):
        p = self.peer
        fd = p._rx_fd() if p is not None and p.is_open and getattr(p.inner, "_q", None) is None else None
        before = _queued(fd) if fd is not None else 0
        n = self.inner.send(data)
        if fd is None or not n:
            return n
        udp = getattr(p.inner, "sock", None) is not None      # FIONREAD on UDP = size of the next datagram only
        want = before + len(data) + (data.count(0xFF) if getattr(p.inner, "parmrk_on", False) else 0)
        end = _time.monotonic() + 5.0
        while not (_readable(fd) if udp else _queued(fd) >= want):
            if _time.monotonic() > end:
                raise AssertionError(f"{len(data)} bytes never arrived at the far end")
            _time.sleep(0.00002)
        return n

    def recv(self, timeout_s):
        self.clock.wait(self.part, self.clock.now + max(MIN_STEP_NS, int(round(timeout_s * NS))), self._has_data)
        return self.inner.recv(0.0)


def wrap_pair(clock, la, lb):
    """B is registered first: it is started first, so it is listening before A speaks."""
    sb = SimLink(clock, lb, "B")
    sa = SimLink(clock, la, "A")
    sa.peer, sb.peer = sb, sa
    return sa, sb


class _SimThread:
    """Stands in for an emulator's thread object, so that a join from the script's thread lets virtual time pass instead of blocking it."""

    def __init__(self, clock, thread, part):
        self.clock, self.thread, self.part = clock, thread, part

    def join(self, timeout=None):
        end = self.clock.now + int((timeout or STALL_S) * NS)
        while not self.part.done and self.clock.now < end:
            self.clock.sleep(0.002)
        if self.part.done:
            self.thread.join(10)

    def is_alive(self):
        return self.thread.is_alive()


def selftest(*args, **kw):
    """`engine.selftest` itself (the app's in-process back-to-back run), on the simulated clock."""
    from traffic_tester.mbemu import engine as E
    with VClock() as clock:
        class SimEmulator(E.Emulator):
            def __init__(self, *a, **k):
                super().__init__(*a, mono=clock.mono_ns, real=clock.real_ns, **k)

            def start(self):
                super().start()
                self.thread = _SimThread(clock, self.thread, self.link.part)

        class _Time:
            monotonic = staticmethod(clock.monotonic)
            sleep = staticmethod(clock.sleep)

            def __getattr__(self, k):
                return getattr(_time, k)
        saved = E.Emulator, E.time
        E.Emulator, E.time = SimEmulator, _Time()
        try:
            r = E.selftest(*args, links=wrap_pair(clock, *L.InternalLink.pair()), **kw)
        finally:
            E.Emulator, E.time = saved
    for e in (r["a"], r["b"]):
        assert e.error is None, (e.name, e.error)
    return r
