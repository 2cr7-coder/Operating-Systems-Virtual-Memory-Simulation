"""Replacement policies behind one interface.

Every policy answers a single question: which frame goes out.  It never moves
data itself - the simulator owns memory and the page table, so all five policies
are compared against exactly the same state.
"""

INFINITY = float("inf")


class Policy:
    """Base class: the hooks a policy may use, and the question it must answer."""

    name = "policy"

    def __init__(self, frames):
        if frames < 1:
            raise ValueError("a policy needs at least one frame")
        self.frames = frames

    def on_load(self, frame, page, tick):
        """A page was just loaded into ``frame``."""

    def on_access(self, frame, page, tick):
        """A resident page was accessed."""

    def on_evict(self, frame, page, tick):
        """A page was just evicted from ``frame``."""

    def choose_victim(self, memory, tick, future=None):
        """Return the index of the frame to evict."""
        raise NotImplementedError

    def reset(self):
        """Forget all state (used when a simulator is reused)."""


class FIFO(Policy):
    """Oldest loaded page goes out."""

    name = "FIFO"

    def choose_victim(self, memory, tick, future=None):
        return min(memory.frames, key=lambda f: (f.loaded, f.index)).index


class LRU(Policy):
    """Least recently used page goes out."""

    name = "LRU"

    def choose_victim(self, memory, tick, future=None):
        return min(memory.frames, key=lambda f: (f.last, f.index)).index


class Optimal(Policy):
    """Belady: the page whose next use is farthest away goes out.

    Needs the future accesses of the trace, which is why it is a reference and
    not an implementation.
    """

    name = "Optimal"

    def choose_victim(self, memory, tick, future=None):
        future = future or []
        victim = None
        farthest = -1
        for frame in memory.frames:
            try:
                next_use = future.index(frame.page)
            except ValueError:
                next_use = INFINITY
            if next_use > farthest:
                farthest = next_use
                victim = frame.index
        return victim


class Clock(Policy):
    """Second chance: sweep with a hand, clear reference bits, evict the first clear one."""

    name = "Clock"

    def __init__(self, frames):
        super().__init__(frames)
        self.hand = 0

    def on_load(self, frame, page, tick):
        pass

    def choose_victim(self, memory, tick, future=None):
        while True:
            frame = memory.frames[self.hand]
            if frame.ref:
                frame.ref = False
                self.hand = (self.hand + 1) % self.frames
                continue
            victim = self.hand
            self.hand = (self.hand + 1) % self.frames
            return victim

    def reset(self):
        self.hand = 0


class LFU(Policy):
    """Least frequently used page goes out; ties go to the oldest loaded."""

    name = "LFU"

    def choose_victim(self, memory, tick, future=None):
        return min(memory.frames, key=lambda f: (f.accesses, f.loaded, f.index)).index


POLICIES = {
    "fifo": FIFO,
    "lru": LRU,
    "optimal": Optimal,
    "clock": Clock,
    "lfu": LFU,
}

POLICY_NAMES = ["FIFO", "LRU", "Optimal", "Clock", "LFU"]


def make_policy(name, frames):
    """Build a policy by name (case-insensitive)."""
    try:
        cls = POLICIES[str(name).lower()]
    except KeyError:
        raise ValueError(f"unknown policy {name!r}; choose from {sorted(POLICIES)}")
    return cls(frames)
