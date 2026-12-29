#!/usr/bin/env python3
"""Virtual memory simulator: address translation through multi-level page tables,
a TLB, five replacement policies, five access patterns and an EMAT model.

Commands
    parity      the earlier version's numbers against this engine
    translate   one virtual address, end to end
    sweep       one parameter at a time (levels, tlb-size)
    compare     the five replacement policies on one trace
    patterns    five access patterns across the five policies
    simulate    a step by step trace, with the frame table and EMAT
"""

import argparse
import random
import sys

from vm import (
    AddressConfig, PATTERNS, Simulator, emat_memory_ns, emat_total_ms,
    make_page_trace, make_trace,
)
from vm.policies import POLICY_NAMES
from vm.traces import PAGE_SIZE


# ---------------------------------------------------------------- helpers
def hr(value):
    return f"{value:.2%}"


def build_config(args):
    return AddressConfig.build(
        offset_bits=args.offset_bits,
        vpn_bits=args.vpn_bits,
        levels=args.levels,
        level_bits=args.level_bits,
    )


def writes_for(seed, accesses, rate):
    """Deterministic write flags for a trace (no writes when rate is 0)."""
    if rate <= 0:
        return None
    rng = random.Random(seed + 3)
    return [rng.random() < rate for _ in range(accesses)]


def run_policy(trace, config, frames, policy, tlb_size, writes=None):
    sim = Simulator(config, frames=frames, policy=policy, tlb_size=tlb_size)
    sim.run(trace, writes=writes)
    return sim


def table(headers, rows, aligns=None):
    """Print a simple aligned table."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    aligns = aligns or ["<"] * len(headers)
    line = "  ".join(f"{h:{aligns[i]}{widths[i]}}" for i, h in enumerate(headers))
    print(line)
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(f"{str(c):{aligns[i]}{widths[i]}}" for i, c in enumerate(row)))


# ---------------------------------------------------------------- commands
def cmd_parity(args):
    """The earlier version's numbers have to survive the rewrite."""
    from legacy.cache_only import fifo_cache, lru_cache, optimal_cache
    from legacy.cache_only import traces as earlier_traces

    pages = earlier_traces.make_trace(
        n_unique=args.working_set, length=args.accesses, seed=args.seed
    )
    trace = [page * PAGE_SIZE for page in pages]
    config = AddressConfig()

    earlier = {
        "FIFO": fifo_cache.simulate_fifo(pages, args.frames),
        "LRU": earlier_traces.simulate(lru_cache.LRUCache, pages, args.frames),
        "Optimal": optimal_cache.simulate_optimal(pages, args.frames),
    }

    print("Parity check: the earlier cache-only version against this engine")
    print(f"trace  length={args.accesses}  working-set={args.working_set}  "
          f"frames={args.frames}  seed={args.seed}")
    print()
    rows = []
    all_match = True
    for policy, legacy_rate in earlier.items():
        sim = run_policy(trace, config, args.frames, policy, args.tlb_size)
        legacy_hits = round(legacy_rate * len(pages))
        match = legacy_hits == sim.stats.hits
        all_match = all_match and match
        rows.append([
            policy,
            f"{legacy_hits} ({hr(legacy_rate)})",
            f"{sim.stats.hits} ({hr(sim.stats.hit_rate)})",
            "yes" if match else "NO",
        ])
    table(["policy", "earlier hits", "this engine", "match"], rows)
    print()
    print("parity: " + ("every earlier number is reproduced" if all_match
                        else "MISMATCH - the earlier numbers changed"))
    return 0 if all_match else 1


def cmd_translate(args):
    """One address, translated end to end."""
    config = build_config(args)
    sim = Simulator(config, frames=args.frames, policy=args.policy, tlb_size=args.tlb_size)
    # A small demo state so the frame number is stable: fill the lowest frames
    # with the first pages, then translate the requested address.
    demo_pages = list(range(min(5, args.frames - 1)))
    for page in demo_pages:
        sim.access(page * PAGE_SIZE)

    page, offset = config.split(args.address)
    step = sim.access(args.address)

    hex_width = (config.vpn_bits + config.offset_bits + 3) // 4
    print(f"virtual address   0x{args.address:0{hex_width}X}  ({args.address})")
    print(f"page              {step.page}")
    print(f"offset            {step.offset}  (0x{step.offset:02X})")
    print(f"walk              {' -> '.join(step.walk)}")
    print(f"frame             {step.frame}")
    print(f"physical address  0x{step.pa:0{hex_width}X}  ({step.pa})")
    print()
    print(f"page size         {config.page_size} bytes")
    print(f"levels            {config.levels} ({'+'.join(str(b) for b in config.level_bits)})")
    print(f"demo state        {args.frames} frames, pages {demo_pages[0]}-{demo_pages[-1]} resident")
    print(f"translation       frame {step.frame} * {config.page_size} + offset {step.offset} "
          f"= 0x{step.pa:04X}")
    return 0


def cmd_sweep(args):
    """One parameter at a time, everything else fixed."""
    trace = make_trace("zipf", seed=args.seed, working_set=args.working_set,
                       accesses=args.accesses, frames=args.frames)
    print(f"trace  length={args.accesses}  working-set={args.working_set}  "
          f"frames={args.frames}  seed={args.seed}  policy={args.policy}")
    print()

    if args.vary == "levels":
        rows = []
        for levels in [int(v) for v in args.values.split(",")]:
            config = AddressConfig.build(offset_bits=args.offset_bits,
                                         vpn_bits=args.vpn_bits, levels=levels)
            sim = run_policy(trace, config, args.frames, args.policy, args.tlb_size)
            rows.append([
                levels,
                "+".join(str(b) for b in config.level_bits),
                sim.page_table.table_count,
                sim.page_table_bytes,
                sim.stats.faults,
                hr(sim.stats.tlb_hit_rate),
            ])
        table(["levels", "level-bits", "tables", "page-table bytes", "faults", "TLB hit rate"], rows)
        print()
        print("faults are identical across levels: the page table is a cost, not a policy")
    elif args.vary == "tlb-size":
        rows = []
        config = build_config(args)
        for size in [int(v) for v in args.values.split(",")]:
            sim = run_policy(trace, config, args.frames, args.policy, size)
            rows.append([
                size,
                hr(sim.stats.tlb_hit_rate),
                sim.stats.faults,
                hr(sim.stats.hit_rate),
            ])
        table(["TLB entries", "TLB hit rate", "faults", "page hit rate"], rows)
        print()
        print("a TLB hit rate can never pass the page hit rate: a page that is not "
              "in memory cannot be in the TLB")
    else:
        print(f"unknown sweep {args.vary!r}; use levels or tlb-size", file=sys.stderr)
        return 2
    return 0


def cmd_compare(args):
    trace = make_trace("zipf", seed=args.seed, working_set=args.working_set,
                       accesses=args.accesses, frames=args.frames)
    writes = writes_for(args.seed, args.accesses, args.write_rate)
    print(f"trace  length={args.accesses}  working-set={args.working_set}  "
          f"frames={args.frames}  seed={args.seed}")
    print()
    rows = []
    for policy in POLICY_NAMES:
        sim = run_policy(trace, build_config(args), args.frames, policy,
                         args.tlb_size, writes)
        rows.append([
            policy, sim.stats.faults, hr(sim.stats.fault_rate), hr(sim.stats.hit_rate),
        ])
    table(["policy", "faults", "fault rate", "hit rate"], rows,
          aligns=["<", ">", ">", ">"])
    print()
    print("every policy saw the same trace, the same frames and the same page table")
    return 0


def cmd_patterns(args):
    print(f"accesses={args.accesses}  working-set={args.working_set}  "
          f"frames={args.frames}  seed={args.seed}")
    print()
    rows = []
    rates = {}
    for pattern in PATTERNS:
        trace = make_trace(pattern, seed=args.seed, working_set=args.working_set,
                           accesses=args.accesses, frames=args.frames)
        row = [pattern]
        rates[pattern] = {}
        for policy in POLICY_NAMES:
            sim = run_policy(trace, build_config(args), args.frames, policy, args.tlb_size)
            rates[pattern][policy] = sim.stats.fault_rate
            row.append(hr(sim.stats.fault_rate))
        rows.append(row)
    table(["pattern"] + POLICY_NAMES, rows)
    print()
    gap = rates["sequential"]["LRU"] - rates["locality"]["LRU"]
    print(f"locality vs sequential, LRU: {hr(rates['locality']['LRU'])} vs "
          f"{hr(rates['sequential']['LRU'])} - a gap of {gap * 100:.0f} points")
    print("on sequential and loop the working set is larger than memory: FIFO, LRU, "
          "Clock and LFU fault on every access, and only Optimal keeps hitting, "
          "because it knows the cycle")
    return 0


def cmd_simulate(args):
    config = build_config(args)
    trace = make_trace("zipf", seed=args.seed, working_set=args.working_set,
                       accesses=args.accesses, frames=args.frames)
    writes = writes_for(args.seed, args.accesses, args.write_rate)
    sim = Simulator(config, frames=args.frames, policy=args.policy, tlb_size=args.tlb_size)
    pages = [config.split(va)[0] for va in trace]
    optimal = sim.policy.name == "Optimal"

    shown = False
    for i, va in enumerate(trace):
        if args.trace_steps and i == args.trace_steps and not shown:
            _print_steps(sim, config, args)
            shown = True
        write = bool(writes[i]) if writes else False
        future = pages[i + 1:] if optimal else None
        sim.access(va, write=write, future=future)
    if args.trace_steps and not shown:
        _print_steps(sim, config, args)

    stats = sim.stats
    print(f"accesses {stats.accesses}  faults {stats.faults} ({hr(stats.fault_rate)})  "
          f"hits {stats.hits} ({hr(stats.hit_rate)})  evictions {stats.evictions}")
    note = "" if sim.tlb.invalidations else "  (no evicted page was still cached)"
    print(f"TLB {args.tlb_size} entries: hits {stats.tlb_hits} ({hr(stats.tlb_hit_rate)})  "
          f"misses {stats.tlb_misses}  invalidations {sim.tlb.invalidations}{note}")
    print(f"page table: {sim.page_table.table_count} tables, "
          f"{sim.page_table_bytes} bytes, {config.levels} level(s)")

    if args.emat:
        print()
        print(f"EMAT  (t={args.tlb_ns:g} ns, m={args.mem_ns:g} ns, L={config.levels}, "
              f"s={args.fault_ms:g} ms, wb={args.writeback_ms:g} ms)")
        off = emat_memory_ns(0.0, args.mem_ns, config.levels, 0.0)
        on = emat_memory_ns(args.tlb_ns, args.mem_ns, config.levels, stats.tlb_hit_rate)
        print(f"  memory cost, TLB off        {off:.1f} ns   (L+1 walks, no TLB lookup)")
        print(f"  memory cost, TLB {args.tlb_size:<2d} entries  {on:.1f} ns  "
              f"(hit rate {hr(stats.tlb_hit_rate)})")
        print(f"  memory cost saved           {(off - on) / off:.0%}")
        total = emat_total_ms(args.tlb_ns, args.mem_ns, config.levels, stats.tlb_hit_rate,
                              stats.faults, stats.accesses, args.fault_ms,
                              stats.dirty_writebacks, args.writeback_ms)
        print(f"  fault cost                  {stats.faults} faults x {args.fault_ms:g} ms "
              f"over {stats.accesses} accesses")
        print(f"  total EMAT per access       {total:.2f} ms")
        print("  the faults set the total; the TLB only shrinks the memory part")
    return 0


def cmd_gui(args):
    """The same engine behind a local browser GUI."""
    from vm.gui import serve

    return serve(host=args.host, port=args.port, open_browser=not args.no_browser)


def _print_steps(sim, config, args):
    """The step-by-step printout and the frame table as of that point."""
    print(f"trace  first {args.trace_steps} accesses  "
          f"tlb={args.tlb_size}  levels={config.levels} "
          f"({'+'.join(str(b) for b in config.level_bits)})  policy={sim.policy.name}")
    print()
    for step in sim.steps[:args.trace_steps]:
        walk = " -> ".join(step.walk) if step.walk else ""
        print(
            f"#{step.index:04d}  VA 0x{step.va:04X}  page {step.page:<3d} "
            f"off 0x{step.offset:02X}  "
            f"{'TLB HIT ' if step.tlb_hit else 'TLB MISS'}  "
            f"{walk:<22s} "
            f"{'FAULT' if step.fault else 'hit  '}  frame {step.frame}  "
            f"PA 0x{step.pa:04X}"
            + (f"  evicted page {step.evicted}" if step.evicted is not None else "")
        )
    print()
    occupied = [f for f in sim.frame_table() if f["page"] is not None]
    table(["frame", "page", "dirty", "ref", "loaded", "last", "acc"],
          [[f["frame"], f["page"], "yes" if f["dirty"] else "no", int(f["ref"]),
            f["loaded"], f["last"], f["accesses"]] for f in occupied],
          aligns=[">", ">", "<", ">", ">", ">", ">"])
    free = sim.memory.capacity - len(occupied)
    print(f"{free} frames free" if free else "no free frames")
    print()


# ---------------------------------------------------------------- parser
def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Virtual memory simulation: translation, page tables, TLB, "
                    "five replacement policies.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--accesses", type=int, default=500)
        p.add_argument("--working-set", type=int, default=50)
        p.add_argument("--frames", type=int, default=10)
        p.add_argument("--seed", type=int, default=42)
        p.add_argument("--offset-bits", type=int, default=8)
        p.add_argument("--vpn-bits", type=int, default=8)
        p.add_argument("--levels", type=int, default=1)
        p.add_argument("--level-bits", default=None,
                       help="explicit split, for example 4+4")
        p.add_argument("--tlb-size", type=int, default=8)
        p.add_argument("--policy", default="lru")

    p = sub.add_parser("parity", help="the earlier version's numbers against this engine")
    common(p)
    p.set_defaults(func=cmd_parity)

    p = sub.add_parser("translate", help="translate one virtual address")
    common(p)
    p.add_argument("--address", type=lambda s: int(s, 0), required=True)
    p.set_defaults(func=cmd_translate)

    p = sub.add_parser("sweep", help="sweep one parameter")
    common(p)
    p.add_argument("--vary", default="levels", choices=["levels", "tlb-size"])
    p.add_argument("--values", default="1,2,3,4")
    p.set_defaults(func=cmd_sweep)

    p = sub.add_parser("compare", help="the five policies on one trace")
    common(p)
    p.add_argument("--write-rate", type=float, default=0.0)
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("patterns", help="five access patterns across the policies")
    common(p)
    p.set_defaults(func=cmd_patterns)

    p = sub.add_parser("simulate", help="step by step trace, frame table, EMAT")
    common(p)
    p.add_argument("--trace-steps", type=int, default=0)
    p.add_argument("--emat", action="store_true")
    p.add_argument("--write-rate", type=float, default=0.0)
    p.add_argument("--tlb-ns", type=float, default=1.0)
    p.add_argument("--mem-ns", type=float, default=100.0)
    p.add_argument("--fault-ms", type=float, default=8.0)
    p.add_argument("--writeback-ms", type=float, default=4.0)
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("gui", help="browser GUI over the same engine")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true",
                   help="do not open a browser window")
    p.set_defaults(func=cmd_gui)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
