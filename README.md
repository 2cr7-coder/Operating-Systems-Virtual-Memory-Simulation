# Virtual Memory Simulator

A virtual memory simulator in Python: virtual-to-physical address translation through a
multi-level page table and a TLB, five page-replacement policies behind one interface, five
access patterns, and an effective-memory-access-time (EMAT) model. It runs from the command
line and from a browser GUI, and it is checked by 166 tests.

I built it to see what an address actually costs. A hit rate tells you which page got thrown
out; it does not tell you how many memory reads a single access turned into, or what an extra
level of page table buys and what it charges. This project answers those questions with
numbers that come from one code path, so a figure on the screen and a figure in the terminal
can never disagree.

![The trace panel of the GUI](docs/shots/simulate.png)

## What it does

- **Address translation.** A 16-bit virtual address splits into a page number and an offset.
  The page number is split again across 1–4 page-table levels; the offset passes through
  untouched, which is why moving a page costs one entry instead of one copy.
- **Page tables.** Multi-level tables with a real memory cost, so the simulator can say what
  an extra level saves in bytes and what it costs in lookups.
- **A TLB.** LRU replacement, per-entry validity, and invalidation on replacement, with hit
  and miss accounting feeding the EMAT model.
- **Five policies** behind one interface: FIFO, LRU, Optimal (Belady), Clock and LFU.
- **Five access patterns** — locality, sequential, looping, random, and a mixed one — over
  pages and offsets rather than bare page numbers.
- **EMAT**, computed from the measured TLB hit rate and the page-table depth.
- **A parity command** that re-runs the earlier cache-only version and proves the new engine
  reproduces its numbers exactly.

## Results

Five policies over one trace — 500 accesses, 50 pages, 10 frames, seed 42:

| policy | faults | fault rate | hit rate |
| --- | ---: | ---: | ---: |
| FIFO | 275 | 55.00% | 45.00% |
| LRU | 247 | 49.40% | 50.60% |
| Optimal | 152 | 30.40% | 69.60% |
| Clock | 252 | 50.40% | 49.60% |
| LFU | 209 | 41.80% | 58.20% |

The same memory under a different access pattern — 800 accesses, 60 pages, 10 frames:

| pattern | faults with LRU |
| --- | ---: |
| locality | 15.00% |
| sequential | 100.00% |

The pattern is worth more than the policy.

Page-table memory for the same address space: 2048 bytes with one level, 640 with two, 608
with three — and exactly the same number of faults in all three.

## The GUI

```bash
python3 main.py gui
```

That starts a local server on `127.0.0.1:8000` and opens it in the browser. Seven panels:
address translation, the five policies, the five access patterns, the level and TLB sweeps,
the step-by-step trace with the frame table, the EMAT, and the parity check. Each panel takes
the same parameters as its command and calls the same `vm` modules, so the GUI holds no logic
of its own.

It is standard library only (`http.server`): no tkinter, no framework, no build step.
`--port` moves it, `--no-browser` keeps the browser closed, `--host 0.0.0.0` exposes it to the
network. Panels are linkable: `http://127.0.0.1:8000/?panel=simulate&steps=4` opens the trace
panel with four steps already set.

![Translation and policy comparison](docs/shots/compare.png)

## Run it

Python 3.8 or newer. The simulator itself needs nothing installed.

```bash
python3 main.py compare --accesses 500 --working-set 50 --frames 10 --seed 42
python3 main.py parity
python3 main.py translate --address 0x1A3C --levels 2 --level-bits 4+4
python3 main.py sweep --vary levels --values 1,2,3,4 --tlb-size 8
python3 main.py sweep --vary tlb-size --values 1,2,4,8,16,32 --levels 2
python3 main.py patterns --accesses 800 --working-set 60 --frames 10
python3 main.py simulate --tlb-size 8 --levels 2 --level-bits 4+4 --trace-steps 4
python3 main.py simulate --tlb-size 8 --levels 2 --level-bits 4+4 --emat
python3 main.py gui
```

The tests need `pytest`; regenerating the charts needs `matplotlib` (the chart command prints
the same numbers without it).

```bash
python3 -m pytest          # 166 tests
python3 tools/make_charts.py all
```

## Structure

```
main.py                 command line interface, plus `main.py gui`
vm/gui.py               the browser GUI: a stdlib HTTP server over the same engine
vm/address.py           address splitting, level splits, physical address
vm/memory.py            frames, dirty bit, reference bit, counters
vm/pagetable.py         multi-level page tables with memory accounting
vm/tlb.py               TLB with LRU replacement and invalidation
vm/policies.py          FIFO, LRU, Optimal, Clock, LFU behind one interface
vm/engine.py            the simulator: one access, end to end
vm/traces.py            five access patterns, pages and offsets
vm/emat.py              effective memory access time
tests/                  166 tests
tools/make_charts.py    regenerates the charts and prints their data
charts/                 the generated charts
docs/DESIGN.md          the design, the measurements and the limits
docs/shots/             GUI screenshots
legacy/phase1/          the earlier cache-only version, unchanged
```

## The earlier version, and parity

Before the full simulator there was a smaller one: three page-replacement algorithms (FIFO,
LRU, Optimal) over a Zipfian trace of bare page numbers. It could not say what a page was,
where it lived, or what an address cost. It is kept unchanged in `legacy/phase1/`, and
`python3 main.py parity` runs it against the new engine on the same trace:

| policy | earlier version | this engine |
| --- | --- | --- |
| FIFO | 225 hits (45.00%) | 225 hits (45.00%) |
| LRU | 253 hits (50.60%) | 253 hits (50.60%) |
| Optimal | 348 hits (69.60%) | 348 hits (69.60%) |

Same numbers, two independent code paths. That is the check that the rewrite did not quietly
change an answer.

## Limits

- The address space is fixed at 16 bits with a 256-byte page, which keeps the trace readable.
  The level split is configurable; the width is not.
- Replacement is simulated on a trace, not driven by a real process, so the numbers describe
  the policies and the patterns, not any particular workload.
- No write-back cost, no dirty-page write traffic in the EMAT model, and no prefetching.

## Licence

MIT. See [LICENSE](LICENSE).
