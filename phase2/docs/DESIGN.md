# Design

Phase 1 answered one question: which page does the cache throw out? It worked on
page numbers, so it could not say what a page was, where it lived, or what an
address cost. Phase 2 builds the system those numbers were standing in for:
addresses, page tables, a TLB, five policies, and a cost model. Phase 1 is not
replaced, it is the bottom layer: its files are kept untouched in
`legacy/phase1/` and `main.py parity` proves the new engine reproduces them.

## 1. Address model

A 16-bit virtual address: 8 bits of page number, 8 bits of offset.

```
0x1A3C = 0001 1010 0011 1100
         ------- --------
          page 26  offset 60
```

* page size = 2^8 = 256 bytes
* 256 pages, 64 KiB of virtual address space
* the offset is copied through translation unchanged; only the page number is
  translated, which is why moving a page costs one entry and not one copy

The page number is split again when the table has more than one level:

| levels | split | page 26 becomes |
| --- | --- | --- |
| 1 | 8 | `L0[26]` |
| 2 | 4+4 | `L0[1] -> L1[10]` |
| 3 | 3+3+2 | `L0[0] -> L1[6] -> L2[2]` |
| 4 | 2+2+2+2 | `L0[0] -> L1[1] -> L2[2] -> L3[2]` |

The split is derived when only the number of levels is given
(`level_bits_for`), or taken verbatim from `--level-bits 4+4`.

## 2. Page tables

`vm/pagetable.py` is a tree of dictionaries. A non-leaf table maps an index to a
child table; a leaf table maps an index to a frame number.

* the root table always exists
* a lower table is allocated the first time a page under it is installed
* a table is never freed while the process runs, because the cost of an address
  space is the tables it reached, not the frames that happen to be resident

Memory cost is the sum over allocated tables of `2**level_bits[level] * 8`
bytes. Measured on the reference trace (49 distinct pages):

| levels | split | tables | bytes |
| --- | --- | ---: | ---: |
| 1 | 8 | 1 | 2048 |
| 2 | 4+4 | 5 | 640 |
| 3 | 3+3+2 | 16 | 608 |
| 4 | 2+2+2+2 | 19 | 608 |

`python3 main.py sweep --vary levels --values 1,2,3,4 --tlb-size 8`

Two things this table is meant to show. First, one level reserves the whole
index space (256 entries) whether the program uses it or not; two levels
reserve the root plus only the groups that were touched. Second, the fault
count is identical in all four rows: the page table is a cost, not a policy.

## 3. TLB

`vm/tlb.py`: fully associative, LRU replacement, `size` entries of page to
frame.

Two rules matter more than the data structure.

**Hit rate ceiling.** A TLB hit means "this page is resident and I remember
where". A page that is not resident cannot be remembered, so the TLB hit rate
can never pass the page hit rate. The sweep shows the TLB reaching the page hit
rate and stopping there:

| TLB entries | 1 | 2 | 4 | 8 | 16 | 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TLB hit rate | 7.40% | 13.60% | 25.20% | 45.20% | 50.60% | 50.60% |

`python3 main.py sweep --vary tlb-size --values 1,2,4,8,16,32 --levels 2`

**Invalidation on eviction.** When a page leaves memory, its frame is handed to
another page. If the TLB kept the old translation, the next access to the old
page would be a hit pointing at a frame that now holds somebody else's data -
a silent wrong answer, not a slow one. So every eviction invalidates the page
in the TLB before the new mapping is installed.

The smallest case that proves it: `[0, 1, 0, 2, 0]` with 2 frames and a 4-entry
TLB. With FIFO: 0 faults in, 1 faults in, 0 hits, 2 faults and evicts 0 (0 is
the oldest), then the last access to 0 must fault again - 4 faults, and the TLB
drops 2 entries. With LRU the same trace costs 3 faults. A stale entry would
have made the last access a hit with the wrong frame, so the test asserts the
fault, the count, and the invalidation count together.

## 4. Five policies behind one interface

`vm/policies.py`. A policy answers one question and nothing else:

```python
def choose_victim(self, memory, tick, future=None) -> int
```

The simulator owns the frames, the page table and the TLB. The policy only
looks at the state it is given and names a frame. That is what makes the
comparison fair: the same trace, the same memory, the same page table, and the
same order of operations for every policy.

| policy | decision rule | tie-break |
| --- | --- | --- |
| FIFO | smallest `loaded` tick | lowest frame |
| LRU | smallest `last` tick | lowest frame |
| Optimal | farthest next use, never-used pages first | lowest frame |
| Clock | sweep a hand; referenced pages get their bit cleared and a second pass | hand order |
| LFU | smallest access count | oldest loaded, then lowest frame |

Optimal is a reference, not an implementation: it needs the future of the trace,
which a real system does not have. It is in the comparison to show how much a
policy could win if it knew what was coming.

Results on the reference trace (500 accesses, 50 pages, 10 frames, seed 42):

| policy | faults | fault rate |
| --- | ---: | ---: |
| FIFO | 275 | 55.00% |
| LRU | 247 | 49.40% |
| Optimal | 152 | 30.40% |
| Clock | 252 | 50.40% |
| LFU | 209 | 41.80% |

`python3 main.py compare --accesses 500 --working-set 50 --frames 10 --seed 42`

Clock lands between LRU and FIFO, which is what an approximation of LRU should
do. LFU does better than LRU on a stationary Zipf trace, because frequency is a
good predictor when the popularity of pages does not change; the patterns
command shows what happens to LFU when it does change (section 6).

## 5. One access, in order

`vm/engine.py`, `Simulator.access`:

1. split the virtual address into page and offset;
2. ask the TLB;
3. on a TLB miss, walk the page table (`L0[i] -> L1[j] ...`);
4. on a page-table miss, take a fault: choose a victim, evict it, invalidate its
   page-table entry and its TLB entry, load the new page, install the new
   mapping;
5. fill the TLB, update the frame (`ref`, `last`, `accesses`, `dirty`), and build
   the physical address as `frame * page_size + offset`.

`python3 main.py simulate --tlb-size 8 --levels 2 --level-bits 4+4 --trace-steps 4`
prints every one of those fields per access, plus the frame table at that
moment (the occupied frames, then how many are free). The fourth line is the one to read out loud: the same page that faulted
two lines earlier is now a TLB hit with no walk at all.

## 6. Access patterns

`vm/traces.py`. The page stream and the offset stream come from separate random
streams (`seed` for pages, `seed + 1` for offsets, `seed + 2` for the random
pattern, `seed + 3` for write flags), so a seed reproduces a trace exactly and
the same page sequence can be reused with different offsets.

| pattern | what it does |
| --- | --- |
| zipf | page i drawn with weight 1/(i+1): page 0 is 50 times page 49 |
| locality | 12 phases, each drawing from its own hot window the size of the frame count |
| sequential | a linear sweep of the working set, repeated |
| loop | a tight cycle over twice the frame count |
| random | uniform over the working set |

The locality pattern is built so the arithmetic is checkable: 800 accesses in
12 phases, each phase touching exactly 10 distinct pages with 10 frames, gives
exactly 12 x 10 = 120 faults = 15.00%.

800 accesses, 60 pages, 10 frames, fault rate:

| pattern | FIFO | LRU | Optimal | Clock | LFU |
| --- | ---: | ---: | ---: | ---: | ---: |
| zipf | 58.75% | 53.50% | 32.50% | 55.88% | 45.25% |
| locality | 15.00% | 15.00% | 15.00% | 15.00% | 76.50% |
| sequential | 100.00% | 100.00% | 85.38% | 100.00% | 100.00% |
| loop | 100.00% | 100.00% | 53.75% | 100.00% | 100.00% |
| random | 81.75% | 81.12% | 55.00% | 81.62% | 81.88% |

Two rows are worth defending in the discussion.

**Locality.** 15% for four policies and 76.50% for LFU. Every phase throws away
the previous window, but the previous pages still carry high access counts, so
LFU keeps choosing them and evicts the pages the program is using right now.
Frequency is a good predictor only while the popularity of pages is stable.

**Sequential and loop.** The working set is larger than memory, so FIFO, LRU,
Clock and LFU fault on every single access - a pure cyclic reference has no
reuse inside the frame window at all. Optimal does not: it keeps the pages the
cycle will need soonest and evicts the ones it will not need for longest, which
is exactly the information it is allowed to cheat with. That is the 85.38%.

## 7. EMAT

`vm/emat.py`:

```
EMAT = t + h*m + (1-h)*(L+1)*m + p*(s + w*wb)
```

| symbol | meaning | value |
| --- | --- | --- |
| t | TLB lookup | 1 ns |
| m | one memory access | 100 ns |
| L | page-table levels | 1 to 4 |
| s | page-fault service | 8 ms |
| wb | dirty write-back | 4 ms |

The model deliberately keeps two costs apart:

* the memory part, `t + h*m + (1-h)*(L+1)*m`: 300.0 ns with no TLB (three
  accesses for two levels), 210.6 ns with an 8-entry TLB at a 45.20% hit rate.
  The TLB removes 30% of the memory cost.
* the fault part, `p*(s + w*wb)`: 247 faults x 8 ms over 500 accesses = 3.95 ms
  per access.

The TLB shrinks the part that does not matter. The faults decide the total, by
three orders of magnitude. `python3 main.py simulate --tlb-size 8 --levels 2
--level-bits 4+4 --emat` prints both lines separately.

## 8. Parity with phase 1

`legacy/phase1/` holds the phase 1 files exactly as submitted, including their
own tests and the phase 1 web demo (index.html, style.css, about.html, images). `main.py parity` imports them, runs them on the phase 1 trace
(`n_unique=50, length=500, seed=42`), runs the phase 2 engine on the same page
sequence, and compares hit counts:

| policy | phase 1 hits | phase 2 hits | match |
| --- | ---: | ---: | --- |
| FIFO | 225 (45.00%) | 225 (45.00%) | yes |
| LRU | 253 (50.60%) | 253 (50.60%) | yes |
| Optimal | 348 (69.60%) | 348 (69.60%) | yes |

This is the reason the extension is safe: a rewrite that changes the old
numbers is a rewrite that changed the old behaviour.

## 9. Tests

166 tests, `python3 -m pytest`.

| file | tests | what it pins down |
| --- | ---: | --- |
| `test_address.py` | 31 | splits, offsets, physical addresses, level splits |
| `test_pagetable.py` | 18 | table allocation, memory accounting, walks, invalidation |
| `test_tlb.py` | 11 | hits, misses, LRU order, invalidation, capacity |
| `test_memory.py` | 9 | frames, dirty and reference bits, eviction |
| `test_policies.py` | 24 | every policy's victim on hand-built states |
| `test_engine.py` | 19 | translation, faults, stale TLB, page table vs frames, fault counts |
| `test_emat.py` | 7 | each term of the formula, the documented numbers |
| `test_traces.py` | 13 | reproducibility, documented first pages and offsets, patterns |
| `test_parity.py` | 6 | phase 1 files unchanged and reproduced |
| `test_cli.py` | 4 | the commands run and print what the deck says |
| `test_gui.py` | 24 | the panels return the command line's numbers, the HTTP layer answers, a bad parameter is a 400 |

The phase 1 tests asserted that a hit rate was between 0 and 1, which is true of
a broken simulator as well. These assert behaviour: a specific victim, a specific
fault count, a specific byte count, a translation that must not be trusted after
an eviction.

## 10. The GUI

`vm/gui.py` is a thin layer, not a second program. It exposes seven JSON
endpoints - one per command - and each one calls the same functions `main.py`
calls; the only code that lives in the GUI is the HTTP plumbing and the
rendering. That is what makes the screen trustworthy: there is no second
implementation to drift.

* transport: `http.server.ThreadingHTTPServer`, standard library only, so the
  GUI runs wherever the simulator runs, with nothing to install;
* panels: translate, compare, patterns, sweep (levels and TLB size), simulate
  (steps and frame table), EMAT, parity;
* errors are HTTP 400 with the parameter named, so a bad value shows a message
  instead of a wrong number;
* `?panel=...` plus any parameter prefills the form, which is how the deck's
  screenshots were taken and how a demo can be set up in advance.

The tests pin the GUI to the command line: `test_gui.py` asserts the same 275 /
247 / 152 / 252 / 209 faults, the same 2048 / 640 / 608 / 608 bytes, the same
`L0[1] -> L1[10]`, the same 210.6 ns and 3.95 ms, and then speaks HTTP to a real
server on an ephemeral port.

## 11. Limits

* one address space, one process: no frame allocation between processes;
* the fault service time is a constant, not a model of the disk;
* no copy-on-write, no shared pages, no variable page sizes;
* no working-set model, so thrashing is observed but not measured;
* LFU never ages its counters, which is the weakness the locality row exposes;
* the GUI runs on the loopback interface and is single user: no accounts, no
  saved runs, nothing written to disk.

Everything in this document can be produced by a command in `README.md`; the
numbers were taken from this code, not the other way round. The three charts in
the deck are regenerated by `python3 tools/make_charts.py all`, which prints the
same numbers it plots, so a picture can never drift away from the code.
