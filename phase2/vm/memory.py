"""Physical memory: frames, dirty bits and reference bits."""

from dataclasses import dataclass


@dataclass
class Frame:
    """One physical frame and the bookkeeping the policies and the trace need."""

    index: int
    page: int = None
    dirty: bool = False
    ref: bool = False
    loaded: int = -1
    last: int = -1
    accesses: int = 0

    @property
    def occupied(self):
        return self.page is not None


class PhysicalMemory:
    """A fixed number of frames.  The simulator owns it; policies only inspect it."""

    def __init__(self, frames):
        if frames < 1:
            raise ValueError("a machine needs at least one frame")
        self.frames = [Frame(index=i) for i in range(frames)]

    def __len__(self):
        return len(self.frames)

    def __iter__(self):
        return iter(self.frames)

    @property
    def capacity(self):
        return len(self.frames)

    def resident(self, page):
        """Return the frame holding ``page``, or ``None``."""
        for frame in self.frames:
            if frame.page == page:
                return frame
        return None

    def resident_pages(self):
        return [frame.page for frame in self.frames if frame.occupied]

    def free_frame(self):
        for frame in self.frames:
            if not frame.occupied:
                return frame
        return None

    @property
    def full(self):
        return self.free_frame() is None

    def load(self, frame, page, tick):
        frame.page = page
        frame.dirty = False
        frame.ref = True
        frame.loaded = tick
        frame.last = tick
        frame.accesses = 0
        return frame

    def touch(self, frame, tick, write=False):
        frame.ref = True
        frame.last = tick
        frame.accesses += 1
        if write:
            frame.dirty = True
        return frame

    def evict(self, frame):
        page = frame.page
        frame.page = None
        frame.dirty = False
        frame.ref = False
        frame.loaded = -1
        frame.last = -1
        frame.accesses = 0
        return page

    def snapshot(self):
        return [
            {
                "frame": frame.index,
                "page": frame.page,
                "dirty": frame.dirty,
                "ref": frame.ref,
                "loaded": frame.loaded,
                "last": frame.last,
                "accesses": frame.accesses,
            }
            for frame in self.frames
        ]
