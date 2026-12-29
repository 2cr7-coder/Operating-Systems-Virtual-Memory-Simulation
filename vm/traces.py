"""Access traces: pages plus offsets, and the five access patterns.

The page stream and the offset stream come from two different random streams so
that a seed reproduces a trace exactly, and so that the same page sequence can
be reused with different offsets.
"""

import random

PAGE_SIZE = 256          # 2**offset_bits for the default configuration
OFFSET_SEED_OFFSET = 1   # offsets use seed + 1


def zipf_weights(n):
    """Zipf weights: page i has weight 1/(i+1), so page 0 is n times page n-1."""
    return [1.0 / (i + 1) for i in range(n)]


def pages_zipf(seed, working_set, accesses):
    rng = random.Random(seed)
    return rng.choices(range(working_set), zipf_weights(working_set), k=accesses)


def offsets_for(seed, accesses, page_size=PAGE_SIZE):
    rng = random.Random(seed + OFFSET_SEED_OFFSET)
    return [rng.randrange(page_size) for _ in range(accesses)]


def _locality_pages(seed, working_set, accesses, window, phases=12):
    """Phases of a small hot window that moves every phase.

    Each phase draws at random from its own window.  With a window equal to the
    number of frames, every page in the window is touched once and stays, so a
    phase costs exactly one fault per page in the window and the rest hits.
    """
    window = max(1, min(window, working_set))
    rng = random.Random(seed)
    pages = []
    boundaries = [i * accesses // phases for i in range(phases + 1)]
    for phase in range(phases):
        length = boundaries[phase + 1] - boundaries[phase]
        start = (phase * window) % working_set
        hot = [(start + i) % working_set for i in range(window)]
        pages.extend(rng.choice(hot) for _ in range(length))
    return pages[:accesses]


def _sequential_pages(working_set, accesses):
    return [i % working_set for i in range(accesses)]


def _loop_pages(working_set, accesses, frames):
    loop = max(1, min(working_set, 2 * frames))
    return [i % loop for i in range(accesses)]


def _random_pages(seed, working_set, accesses):
    rng = random.Random(seed + 2)
    return [rng.randrange(working_set) for _ in range(accesses)]


PATTERNS = ("zipf", "locality", "sequential", "loop", "random")


def pattern_pages(pattern, seed=42, working_set=50, accesses=500, frames=10):
    """Return the page stream of one access pattern."""
    if pattern == "zipf":
        return pages_zipf(seed, working_set, accesses)
    if pattern == "locality":
        return _locality_pages(seed, working_set, accesses, window=frames)
    if pattern == "sequential":
        return _sequential_pages(working_set, accesses)
    if pattern == "loop":
        return _loop_pages(working_set, accesses, frames)
    if pattern == "random":
        return _random_pages(seed, working_set, accesses)
    raise ValueError(f"unknown pattern {pattern!r}; choose from {PATTERNS}")


def make_trace(pattern="zipf", seed=42, working_set=50, accesses=500, frames=10,
               page_size=PAGE_SIZE):
    """Return a list of virtual addresses for one pattern."""
    pages = pattern_pages(pattern, seed=seed, working_set=working_set,
                          accesses=accesses, frames=frames)
    offsets = offsets_for(seed, len(pages), page_size=page_size)
    return [page * page_size + offset for page, offset in zip(pages, offsets)]


def make_page_trace(pattern="zipf", seed=42, working_set=50, accesses=500, frames=10):
    """Return only the page numbers (what the earlier cache-only code works on)."""
    return pattern_pages(pattern, seed=seed, working_set=working_set,
                         accesses=accesses, frames=frames)
