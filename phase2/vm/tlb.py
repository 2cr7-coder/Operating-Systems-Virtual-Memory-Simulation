"""Translation lookaside buffer.

A TLB entry is a cached translation.  It has to be dropped when the page it
describes leaves memory, otherwise the next access would be a hit that points at
a frame now holding somebody else's page.
"""

from collections import OrderedDict


class TLB:
    """Fully associative TLB with LRU replacement."""

    def __init__(self, size):
        if size < 0:
            raise ValueError("TLB size cannot be negative")
        self.size = size
        self.entries = OrderedDict()   # page -> frame
        self.hits = 0
        self.misses = 0
        self.invalidations = 0

    def __len__(self):
        return len(self.entries)

    @property
    def enabled(self):
        return self.size > 0

    def lookup(self, page):
        """Return the cached frame for ``page`` and count the hit, or ``None``."""
        if not self.enabled:
            self.misses += 1
            return None
        if page in self.entries:
            self.hits += 1
            self.entries.move_to_end(page)
            return self.entries[page]
        self.misses += 1
        return None

    def insert(self, page, frame):
        """Cache ``page -> frame``, evicting the least recently used entry."""
        if not self.enabled:
            return None
        self.entries[page] = frame
        self.entries.move_to_end(page)
        evicted = None
        while len(self.entries) > self.size:
            evicted, _frame = self.entries.popitem(last=False)
        return evicted

    def invalidate(self, page):
        """Drop ``page`` if it is cached.  Called on every eviction."""
        if page in self.entries:
            del self.entries[page]
            self.invalidations += 1
            return True
        return False

    def flush(self):
        count = len(self.entries)
        self.entries.clear()
        return count

    @property
    def accesses(self):
        return self.hits + self.misses

    @property
    def hit_rate(self):
        return self.hits / self.accesses if self.accesses else 0.0

    def snapshot(self):
        return {
            "size": self.size,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": self.hit_rate,
            "invalidations": self.invalidations,
            "entries": dict(self.entries),
        }
