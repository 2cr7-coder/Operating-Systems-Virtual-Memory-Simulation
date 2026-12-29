"""Multi-level page tables with real memory accounting.

A table is allocated only when a page needs it, which is the whole point of
multi-level paging: the root always exists, the lower tables exist only for the
parts of the address space the program actually touches.

The structure is a tree of dictionaries.  A non-leaf table maps an index to a
child table; a leaf table maps an index to a frame number.
"""


class PageTable:
    """Page tables for one address space.

    ``entry_bytes`` is the size of one page-table entry.  Memory usage is the
    sum over every allocated table of ``2**level_bits[level] * entry_bytes``.
    """

    def __init__(self, config, entry_bytes=8):
        if entry_bytes <= 0:
            raise ValueError("entry size must be positive")
        self.config = config
        self.entry_bytes = entry_bytes
        self.root = {}

    # -- structure ---------------------------------------------------------
    @property
    def last_level(self):
        return self.config.levels - 1

    def table_size(self, level):
        return (1 << self.config.level_bits[level]) * self.entry_bytes

    def _walk_tables(self, node=None, level=0):
        """Yield ``(level, table)`` for every allocated table."""
        node = self.root if node is None else node
        yield level, node
        if level < self.last_level:
            for child in node.values():
                yield from self._walk_tables(child, level + 1)

    @property
    def table_count(self):
        return sum(1 for _ in self._walk_tables())

    @property
    def bytes_allocated(self):
        return sum(self.table_size(level) for level, _ in self._walk_tables())

    @property
    def entries_used(self):
        return sum(len(node) for level, node in self._walk_tables() if level == self.last_level)

    # -- mapping -----------------------------------------------------------
    def install(self, page, frame):
        """Map ``page`` to ``frame``, allocating the tables on the way down."""
        node = self.root
        indices = self.config.indices(page)
        for level, index in enumerate(indices):
            if level == self.last_level:
                node[index] = frame
            else:
                node = node.setdefault(index, {})
        return frame

    def lookup(self, page):
        """Return the frame mapped to ``page``, or ``None`` if it is not present."""
        node = self.root
        for level, index in enumerate(self.config.indices(page)):
            if index not in node:
                return None
            if level == self.last_level:
                return node[index]
            node = node[index]
        return None

    def present(self, page):
        return self.lookup(page) is not None

    def invalidate(self, page):
        """Drop the mapping for ``page``.  Returns the frame it held, or ``None``.

        The tables themselves stay allocated: a process keeps the tables it
        reached until it exits, so the memory figure is the cost of the address
        space, not of the frames that happen to be resident right now.
        """
        indices = self.config.indices(page)
        path = [(None, self.root)]
        node = self.root
        for level, index in enumerate(indices):
            if index not in node:
                return None
            if level == self.last_level:
                return node.pop(index)
            node = node[index]
            path.append((index, node))
        return None

    def _prune(self, path):
        """Drop empty tables from the deepest level up."""
        for depth in range(len(path) - 1, 0, -1):
            parent_index, node = path[depth]
            parent = path[depth - 1][1]
            if node:
                break
            del parent[parent_index]

    def walk(self, page):
        """Return the walk path of ``page`` as ``['L0[1]', 'L1[10]']``."""
        indices = self.config.indices(page)
        return [f"L{level}[{index}]" for level, index in enumerate(indices)]

    def reset(self):
        self.root = {}

    def snapshot(self):
        return {
            "levels": self.config.levels,
            "level_bits": list(self.config.level_bits),
            "tables": self.table_count,
            "bytes": self.bytes_allocated,
            "entries": self.entries_used,
        }
