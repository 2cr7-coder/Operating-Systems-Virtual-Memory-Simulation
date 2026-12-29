"""A browser GUI over the same engine.

`python3 main.py gui` starts a local HTTP server on 127.0.0.1 and opens it.
Every panel calls the same :mod:`vm` modules the command line uses, so a number
on screen and a number in the terminal come from one code path. Standard
library only: no framework, no build step, nothing to install.
"""

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .address import AddressConfig
from .emat import emat_memory_ns, emat_total_ms
from .engine import Simulator
from .policies import POLICY_NAMES
from .traces import PATTERNS, PAGE_SIZE, make_trace

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


class BadRequest(ValueError):
    """A query parameter the GUI cannot use."""


# ---------------------------------------------------------------- parameters
def _raw(params, name):
    values = params.get(name)
    return values[0] if values else None


def _int(params, name, default, low, high):
    raw = _raw(params, name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw, 0)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a whole number")
    if not low <= value <= high:
        raise BadRequest(f"{name} must be between {low} and {high}")
    return value


def _float(params, name, default, low, high):
    raw = _raw(params, name)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a number")
    if not low <= value <= high:
        raise BadRequest(f"{name} must be between {low} and {high}")
    return value


def _policy(params):
    name = _raw(params, "policy") or "lru"
    for known in POLICY_NAMES:
        if known.lower() == name.lower():
            return known
    raise BadRequest(f"policy must be one of {', '.join(POLICY_NAMES)}")


def _config(params):
    levels = _int(params, "levels", 1, 1, 4)
    level_bits = _raw(params, "level_bits") or None
    offset_bits = _int(params, "offset_bits", 8, 4, 16)
    vpn_bits = _int(params, "vpn_bits", 8, 4, 16)
    try:
        return AddressConfig.build(offset_bits=offset_bits, vpn_bits=vpn_bits,
                                   levels=levels, level_bits=level_bits)
    except ValueError as exc:
        raise BadRequest(str(exc))


def _address(params, config):
    raw = _raw(params, "va")
    if raw is None or raw == "":
        return 0x1A3C
    try:
        value = int(raw, 0)
    except (TypeError, ValueError):
        raise BadRequest("va must be a number, for example 0x1A3C")
    if not 0 <= value < config.address_space:
        raise BadRequest(
            f"va must fit in {config.vpn_bits + config.offset_bits} bits "
            f"(0x0 - 0x{config.address_space - 1:X})"
        )
    return value


def _trace(params):
    """The shared zipf trace every panel but translate/parity uses."""
    accesses = _int(params, "accesses", 500, 1, 5000)
    working_set = _int(params, "working_set", 50, 1, 256)
    frames = _int(params, "frames", 10, 1, 256)
    seed = _int(params, "seed", 42, 0, 10 ** 6)
    return make_trace("zipf", seed=seed, working_set=working_set,
                      accesses=accesses, frames=frames), {
        "accesses": accesses, "working_set": working_set,
        "frames": frames, "seed": seed,
    }


def _run(trace, config, frames, policy, tlb_size):
    sim = Simulator(config, frames=frames, policy=policy, tlb_size=tlb_size)
    sim.run(trace)
    return sim


def _rate(value):
    return round(value * 100, 2)


# ---------------------------------------------------------------- panels
def translate(params):
    """One address, end to end, with the frame it lands in."""
    config = _config(params)
    frames = _int(params, "frames", 10, 2, 256)
    policy = _policy(params)
    tlb_size = _int(params, "tlb", 8, 1, 256)
    va = _address(params, config)

    sim = Simulator(config, frames=frames, policy=policy, tlb_size=tlb_size)
    demo_pages = list(range(min(5, frames - 1)))
    for page in demo_pages:
        sim.access(page * PAGE_SIZE)
    step = sim.access(va)

    page, offset = config.split(va)
    hex_width = (config.vpn_bits + config.offset_bits + 3) // 4
    return {
        "va": va,
        "va_hex": f"0x{va:0{hex_width}X}",
        "page": page,
        "offset": offset,
        "offset_hex": f"0x{offset:02X}",
        "indices": config.indices(page),
        "walk": step.walk,
        "frame": step.frame,
        "pa": step.pa,
        "pa_hex": f"0x{step.pa:0{hex_width}X}",
        "page_size": config.page_size,
        "levels": config.levels,
        "level_bits": list(config.level_bits),
        "demo_pages": [demo_pages[0], demo_pages[-1]] if demo_pages else [],
        "frames": frames,
        "policy": policy,
        "tlb_size": tlb_size,
        "tlb_hit": step.tlb_hit,
        "fault": step.fault,
    }


def compare(params):
    """The five policies on one trace."""
    trace, trace_info = _trace(params)
    config = _config(params)
    tlb_size = _int(params, "tlb", 8, 1, 256)
    rows = []
    for policy in POLICY_NAMES:
        stats = _run(trace, config, trace_info["frames"], policy, tlb_size).stats
        rows.append({
            "policy": policy,
            "faults": stats.faults,
            "fault_rate": _rate(stats.fault_rate),
            "hit_rate": _rate(stats.hit_rate),
        })
    return {"rows": rows, "trace": trace_info, "tlb_size": tlb_size}


def patterns(params):
    """Five access patterns across the five policies."""
    accesses = _int(params, "accesses", 800, 1, 5000)
    working_set = _int(params, "working_set", 60, 1, 256)
    frames = _int(params, "frames", 10, 1, 256)
    seed = _int(params, "seed", 42, 0, 10 ** 6)
    config = _config(params)
    tlb_size = _int(params, "tlb", 8, 1, 256)

    rows = []
    rates = {}
    for pattern in PATTERNS:
        trace = make_trace(pattern, seed=seed, working_set=working_set,
                           accesses=accesses, frames=frames)
        row = {"pattern": pattern, "rates": {}}
        rates[pattern] = {}
        for policy in POLICY_NAMES:
            stats = _run(trace, config, frames, policy, tlb_size).stats
            row["rates"][policy] = _rate(stats.fault_rate)
            rates[pattern][policy] = stats.fault_rate
        rows.append(row)
    gap = round((rates["sequential"]["LRU"] - rates["locality"]["LRU"]) * 100)
    return {
        "rows": rows, "policies": list(POLICY_NAMES), "gap": gap,
        "trace": {"accesses": accesses, "working_set": working_set,
                  "frames": frames, "seed": seed},
    }


def sweep(params):
    """One parameter at a time: page-table levels, then TLB size."""
    vary = _raw(params, "vary") or "levels"
    if vary not in ("levels", "tlb-size"):
        raise BadRequest("vary must be levels or tlb-size")
    raw_values = _raw(params, "values")
    trace, trace_info = _trace(params)
    frames = trace_info["frames"]
    policy = _policy(params)
    tlb_size = _int(params, "tlb", 8, 1, 256)

    if vary == "levels":
        values = [1, 2, 3, 4] if not raw_values else [
            int(v) for v in str(raw_values).split(",") if v.strip()]
        if not 1 <= len(values) <= 6 or any(not 1 <= v <= 4 for v in values):
            raise BadRequest("values must be 1 to 4 levels, for example 1,2,3,4")
        rows = []
        for levels in values:
            config = AddressConfig.build(offset_bits=_int(params, "offset_bits", 8, 4, 16),
                                         vpn_bits=_int(params, "vpn_bits", 8, 4, 16),
                                         levels=levels)
            sim = _run(trace, config, frames, policy, tlb_size)
            rows.append({
                "label": str(levels),
                "level_bits": "+".join(str(b) for b in config.level_bits),
                "tables": sim.page_table.table_count,
                "bytes": sim.page_table_bytes,
                "faults": sim.stats.faults,
                "tlb_hit_rate": _rate(sim.stats.tlb_hit_rate),
            })
        return {"vary": "levels", "rows": rows, "trace": trace_info,
                "policy": policy, "tlb_size": tlb_size,
                "note": "الـ faults ثابتة في كل المستويات: الـ page table تكلفة، مش سياسة"}

    values = [1, 2, 4, 8, 16, 32] if not raw_values else [
        int(v) for v in str(raw_values).split(",") if v.strip()]
    if not 1 <= len(values) <= 8 or any(not 1 <= v <= 512 for v in values):
        raise BadRequest("values must be 1 to 512 entries, for example 1,2,4,8,16,32")
    config = _config(params)
    rows = []
    for size in values:
        sim = _run(trace, config, frames, policy, size)
        rows.append({
            "label": str(size),
            "tlb_hit_rate": _rate(sim.stats.tlb_hit_rate),
            "faults": sim.stats.faults,
            "hit_rate": _rate(sim.stats.hit_rate),
        })
    return {"vary": "tlb-size", "rows": rows, "trace": trace_info,
            "policy": policy, "levels": config.levels,
            "note": "نسبة الـ TLB hit ما بتتعداش نسبة الـ page hit: صفحة مش في الذاكرة مستحيل تكون في الـ TLB"}


def simulate(params):
    """The step-by-step trace and the frame table as of that point."""
    trace, trace_info = _trace(params)
    config = _config(params)
    policy = _policy(params)
    tlb_size = _int(params, "tlb", 8, 1, 256)
    steps_wanted = _int(params, "steps", 4, 1, 40)

    sim = Simulator(config, frames=trace_info["frames"], policy=policy, tlb_size=tlb_size)
    pages = [config.split(va)[0] for va in trace]
    optimal = policy == "Optimal"
    snapshot = None
    for index, va in enumerate(trace):
        future = pages[index + 1:] if optimal else None
        sim.access(va, future=future)
        if index + 1 == steps_wanted and snapshot is None:
            snapshot = [dict(f) for f in sim.frame_table()]
    if snapshot is None:
        snapshot = [dict(f) for f in sim.frame_table()]

    steps = []
    for step in sim.steps[:steps_wanted]:
        steps.append({
            "index": step.index,
            "va_hex": f"0x{step.va:04X}",
            "page": step.page,
            "offset_hex": f"0x{step.offset:02X}",
            "tlb_hit": step.tlb_hit,
            "walk": " -> ".join(step.walk),
            "fault": step.fault,
            "frame": step.frame,
            "pa_hex": f"0x{step.pa:04X}",
            "evicted": step.evicted,
        })
    occupied = [f for f in snapshot if f["page"] is not None]
    frames = [{
        "frame": f["frame"], "page": f["page"],
        "dirty": bool(f["dirty"]), "ref": int(f["ref"]),
        "loaded": f["loaded"], "last": f["last"], "accesses": f["accesses"],
    } for f in occupied]
    stats = sim.stats
    return {
        "steps": steps,
        "frames": frames,
        "free_frames": sim.memory.capacity - len(occupied),
        "trace": trace_info,
        "policy": policy,
        "tlb_size": tlb_size,
        "levels": config.levels,
        "level_bits": list(config.level_bits),
        "stats": {
            "accesses": stats.accesses,
            "faults": stats.faults,
            "fault_rate": _rate(stats.fault_rate),
            "hits": stats.hits,
            "hit_rate": _rate(stats.hit_rate),
            "evictions": stats.evictions,
            "tlb_hits": stats.tlb_hits,
            "tlb_hit_rate": _rate(stats.tlb_hit_rate),
        },
        "page_table_bytes": sim.page_table_bytes,
        "page_table_tables": sim.page_table.table_count,
    }


def emat(params):
    """The memory cost with and without the TLB, then the fault cost."""
    data = simulate(params)
    config = _config(params)
    tlb_ns = _float(params, "tlb_ns", 1.0, 0.0, 1000.0)
    mem_ns = _float(params, "mem_ns", 100.0, 1.0, 10000.0)
    fault_ms = _float(params, "fault_ms", 8.0, 0.0, 1000.0)
    writeback_ms = _float(params, "writeback_ms", 4.0, 0.0, 1000.0)
    hit_rate = data["stats"]["tlb_hit_rate"] / 100.0
    faults = data["stats"]["faults"]
    accesses = data["stats"]["accesses"]

    off = emat_memory_ns(0.0, mem_ns, config.levels, 0.0)
    on = emat_memory_ns(tlb_ns, mem_ns, config.levels, hit_rate)
    total = emat_total_ms(tlb_ns, mem_ns, config.levels, hit_rate, faults, accesses,
                          fault_ms, 0, writeback_ms)
    return {
        "levels": config.levels,
        "tlb_size": data["tlb_size"],
        "tlb_hit_rate": data["stats"]["tlb_hit_rate"],
        "off_ns": round(off, 1),
        "on_ns": round(on, 1),
        "saved": round((off - on) / off * 100) if off else 0,
        "faults": faults,
        "accesses": accesses,
        "fault_ms": fault_ms,
        "writeback_ms": writeback_ms,
        "total_ms": round(total, 2),
        "fault_cost_ms": round(total - on / 1e6, 2),
        "note": "الـ TLB بيقلل تكلفة الذاكرة، والـ faults هي اللي بتحدد الزمن الكلي",
    }


def parity(params):
    """The earlier version's numbers against this engine."""
    from legacy.cache_only import fifo_cache, lru_cache, optimal_cache
    from legacy.cache_only import traces as earlier_traces

    accesses = _int(params, "accesses", 500, 1, 5000)
    working_set = _int(params, "working_set", 50, 1, 256)
    frames = _int(params, "frames", 10, 1, 256)
    seed = _int(params, "seed", 42, 0, 10 ** 6)
    tlb_size = _int(params, "tlb", 8, 1, 256)

    pages = earlier_traces.make_trace(n_unique=working_set, length=accesses, seed=seed)
    trace = [page * PAGE_SIZE for page in pages]
    config = AddressConfig()

    legacy = {
        "FIFO": fifo_cache.simulate_fifo(pages, frames),
        "LRU": earlier_traces.simulate(lru_cache.LRUCache, pages, frames),
        "Optimal": optimal_cache.simulate_optimal(pages, frames),
    }
    rows = []
    all_match = True
    for policy, rate in legacy.items():
        sim = _run(trace, config, frames, policy, tlb_size)
        legacy_hits = round(rate * len(pages))
        match = legacy_hits == sim.stats.hits
        all_match = all_match and match
        rows.append({
            "policy": policy,
            "earlier": f"{legacy_hits} ({_rate(rate)}%)",
            "current": f"{sim.stats.hits} ({_rate(sim.stats.hit_rate)}%)",
            "match": match,
        })
    return {
        "rows": rows, "all_match": all_match,
        "trace": {"accesses": accesses, "working_set": working_set,
                  "frames": frames, "seed": seed},
    }


PANELS = {
    "translate": translate,
    "compare": compare,
    "patterns": patterns,
    "sweep": sweep,
    "simulate": simulate,
    "emat": emat,
    "parity": parity,
}


# ---------------------------------------------------------------- server
class GuiHandler(BaseHTTPRequestHandler):
    """Serves the page and the JSON behind it."""

    server_version = "VirtualMemorySimulator/2.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send(self, status, body, content_type):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
            return
        if path.startswith("/api/"):
            name = path[len("/api/"):]
            panel = PANELS.get(name)
            if panel is None:
                self._json(404, {"error": f"unknown panel {name!r}"})
                return
            params = parse_qs(parsed.query)
            try:
                self._json(200, panel(params))
            except BadRequest as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:  # a bad combination must not kill the server
                self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
            return
        self._json(404, {"error": "not found"})

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=False), "application/json; charset=utf-8")


def make_server(host=DEFAULT_HOST, port=DEFAULT_PORT):
    """Build the server; a busy port falls back to one the OS picks."""
    try:
        return ThreadingHTTPServer((host, port), GuiHandler)
    except OSError:
        return ThreadingHTTPServer((host, 0), GuiHandler)


def serve(host=DEFAULT_HOST, port=DEFAULT_PORT, open_browser=True):
    """Serve until interrupted, and return the URL in the message."""
    server = make_server(host, port)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"GUI on {url}")
    print("Ctrl+C to stop")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0


PAGE = r"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>محاكي الذاكرة الافتراضية</title>
<style>
  :root {
    --bg: #081424; --panel: #0a1628; --card: #13233f; --card2: #1b2f52;
    --line: #1e3a52; --cyan: #22d3ee; --teal: #14b8a6; --amber: #f59e0b;
    --text: #e6eef8; --muted: #a9bbd6;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: "Segoe UI", Tahoma, "DejaVu Sans", Arial, sans-serif;
    font-size: 15px; line-height: 1.6;
  }
  header {
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
    padding: 14px 22px; background: var(--panel); border-bottom: 1px solid var(--line);
  }
  .dot { width: 11px; height: 11px; border-radius: 50%; background: var(--cyan); }
  h1 { font-size: 19px; margin: 0; font-weight: 600; }
  .sub { color: var(--muted); font-size: 13px; margin-inline-start: auto; }
  nav {
    display: flex; gap: 6px; flex-wrap: wrap; padding: 10px 22px;
    background: var(--panel); border-bottom: 1px solid var(--line);
  }
  nav button {
    background: transparent; color: var(--muted); border: 1px solid transparent;
    padding: 7px 14px; border-radius: 999px; font: inherit; font-size: 14px; cursor: pointer;
  }
  nav button:hover { color: var(--text); background: var(--card); }
  nav button.on { color: #081424; background: var(--cyan); font-weight: 600; }
  main { padding: 20px 22px 60px; max-width: 1180px; margin: 0 auto; }
  section { display: none; }
  section.on { display: block; }
  h2 { font-size: 17px; margin: 4px 0 2px; }
  .lead { color: var(--muted); font-size: 13.5px; margin: 0 0 14px; }
  form.controls {
    display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end;
    background: var(--card); border: 1px solid var(--line); border-radius: 12px;
    padding: 14px 16px; margin-bottom: 16px;
  }
  label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--muted); }
  input, select {
    background: var(--panel); color: var(--text); border: 1px solid var(--line);
    border-radius: 8px; padding: 8px 10px; font: inherit; font-size: 14px; min-width: 108px;
  }
  input:focus, select:focus { outline: 2px solid var(--cyan); outline-offset: 1px; }
  button.run {
    background: var(--cyan); color: #081424; border: 0; border-radius: 8px;
    padding: 10px 20px; font: inherit; font-weight: 600; cursor: pointer;
  }
  button.run:hover { filter: brightness(1.08); }
  .cards { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
  .card {
    background: var(--card); border: 1px solid var(--line); border-radius: 12px;
    padding: 12px 16px; min-width: 132px;
  }
  .card .k { color: var(--muted); font-size: 12.5px; }
  .card .v { font-size: 22px; font-weight: 600; color: var(--cyan); font-variant-numeric: tabular-nums; }
  .card .v.small { font-size: 16px; }
  .card .n { color: var(--muted); font-size: 11.5px; }
  table { width: 100%; border-collapse: collapse; margin: 8px 0 14px; font-variant-numeric: tabular-nums; }
  th, td { padding: 8px 10px; text-align: start; border-bottom: 1px solid var(--line); font-size: 14px; }
  th { color: var(--muted); font-weight: 600; font-size: 12.5px; }
  tbody tr:hover { background: var(--card); }
  td.num, th.num { text-align: center; }
  .ok { color: var(--teal); }
  .no { color: var(--amber); }
  .bars { display: grid; gap: 8px; margin: 10px 0 16px; }
  .bar { display: grid; grid-template-columns: 92px 1fr 62px; gap: 10px; align-items: center; }
  .bar .name { color: var(--muted); font-size: 13px; }
  .bar .track { display: block; background: var(--card); border-radius: 6px; height: 20px; overflow: hidden; }
  .bar .fill { display: block; height: 100%; background: linear-gradient(90deg, var(--teal), var(--cyan)); }
  .bar .val { font-size: 13px; color: var(--text); font-variant-numeric: tabular-nums; }
  pre.steps {
    background: #050e1a; border: 1px solid var(--line); border-radius: 10px;
    padding: 12px 14px; overflow-x: auto; direction: ltr; text-align: left;
    font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 12.5px;
    color: #cfe3f7; margin: 0 0 14px;
  }
  pre.steps .hit { color: var(--teal); }
  pre.steps .fault { color: var(--amber); }
  .label { color: var(--muted); font-size: 12.5px; margin: 0 0 6px; }
  .note {
    border-inline-start: 3px solid var(--teal); background: var(--card);
    padding: 9px 14px; border-radius: 8px; color: var(--muted); font-size: 13.5px;
  }
  .err { border-inline-start: 3px solid var(--amber); background: #2a1f0a; color: #fde3b0;
         padding: 10px 14px; border-radius: 8px; }
  .mono { font-family: Consolas, "DejaVu Sans Mono", monospace; direction: ltr; }
  .iso { unicode-bidi: isolate; direction: ltr; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  @media (max-width: 760px) { .grid2 { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<header>
  <span class="dot"></span>
  <h1>محاكي الذاكرة الافتراضية</h1>
  <span class="sub">ترجمة العنوان · TLB · سياسات الاستبدال</span>
</header>

<nav id="tabs">
  <button data-panel="translate" class="on">ترجمة عنوان</button>
  <button data-panel="compare">مقارنة السياسات</button>
  <button data-panel="patterns">أنماط الوصول</button>
  <button data-panel="sweep">المستويات والـ TLB</button>
  <button data-panel="simulate">trace خطوة بخطوة</button>
  <button data-panel="emat">الـ EMAT</button>
  <button data-panel="parity">parity مع فيز 1</button>
</nav>

<main>
  <section id="p-translate" class="on">
    <h2>ترجمة عنوان افتراضي</h2>
    <p class="lead">العنوان بينقسم لرقم صفحة وإزاحة، والـ page table بيترجم الصفحة لـ frame، والعنوان الفيزيائي بيتبني من الـ frame والإزاحة.</p>
    <form class="controls" data-api="translate">
      <label>العنوان (hex)<input name="va" value="0x1A3C"></label>
      <label>المستويات<input name="levels" type="number" value="2" min="1" max="4"></label>
      <label>level bits<input name="level_bits" value="4+4"></label>
      <label>frames<input name="frames" type="number" value="10" min="2" max="256"></label>
      <label>السياسة<select name="policy"><option>LRU</option><option>FIFO</option><option>Optimal</option><option>Clock</option><option>LFU</option></select></label>
      <label>TLB entries<input name="tlb" type="number" value="8" min="1" max="256"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-translate"></div>
  </section>

  <section id="p-compare">
    <h2>مقارنة الخمس سياسات على نفس الـ trace</h2>
    <p class="lead">نفس الذاكرة، نفس عدد الـ frames، نفس الـ page table: اللي بيتغير بس قرار الطرد.</p>
    <form class="controls" data-api="compare">
      <label>accesses<input name="accesses" type="number" value="500" min="1" max="5000"></label>
      <label>working set<input name="working_set" type="number" value="50" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <label>seed<input name="seed" type="number" value="42" min="0"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-compare"></div>
  </section>

  <section id="p-patterns">
    <h2>أنماط الوصول الخمسة</h2>
    <p class="lead">نفس المحاكي ونفس الذاكرة، والفرق في نمط الوصول. النسبة هي نسبة الـ faults.</p>
    <form class="controls" data-api="patterns">
      <label>accesses<input name="accesses" type="number" value="800" min="1" max="5000"></label>
      <label>working set<input name="working_set" type="number" value="60" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <label>seed<input name="seed" type="number" value="42" min="0"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-patterns"></div>
  </section>

  <section id="p-sweep">
    <h2>مستويات الـ page table وحجم الـ TLB</h2>
    <p class="lead">باراميتر واحد بيتغير والباقي ثابت، والمقاس هو ذاكرة الـ page table ونسبة الـ TLB hit.</p>
    <form class="controls" data-api="sweep">
      <label>المتغير<select name="vary"><option value="levels">levels</option><option value="tlb-size">tlb-size</option></select></label>
      <label>القيم<input name="values" value="1,2,3,4"></label>
      <label>accesses<input name="accesses" type="number" value="500" min="1" max="5000"></label>
      <label>working set<input name="working_set" type="number" value="50" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <label>TLB entries<input name="tlb" type="number" value="8" min="1" max="256"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-sweep"></div>
  </section>

  <section id="p-simulate">
    <h2>trace خطوة بخطوة وجدول الـ frames</h2>
    <p class="lead">كل وصول بيبان بحالته: TLB، مسار الـ walk، هل ده fault، وأي frame اتطرد.</p>
    <form class="controls" data-api="simulate">
      <label>steps<input name="steps" type="number" value="6" min="1" max="40"></label>
      <label>المستويات<input name="levels" type="number" value="2" min="1" max="4"></label>
      <label>level bits<input name="level_bits" value="4+4"></label>
      <label>TLB entries<input name="tlb" type="number" value="8" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <label>السياسة<select name="policy"><option>LRU</option><option>FIFO</option><option>Optimal</option><option>Clock</option><option>LFU</option></select></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-simulate"></div>
  </section>

  <section id="p-emat">
    <h2>الـ EMAT: تكلفة الذاكرة مقابل تكلفة الـ faults</h2>
    <p class="lead">EMAT = t + h·m + (1−h)·(L+1)·m + p·(s + w·wb). الأزمنة باراميترات، واللي حقيقي هو نسب الـ hits والـ faults.</p>
    <form class="controls" data-api="emat">
      <label>t (ns)<input name="tlb_ns" value="1"></label>
      <label>m (ns)<input name="mem_ns" value="100"></label>
      <label>fault (ms)<input name="fault_ms" value="8"></label>
      <label>write-back (ms)<input name="writeback_ms" value="4"></label>
      <label>TLB entries<input name="tlb" type="number" value="8" min="1" max="256"></label>
      <label>المستويات<input name="levels" type="number" value="2" min="1" max="4"></label>
      <label>accesses<input name="accesses" type="number" value="500" min="1" max="5000"></label>
      <label>working set<input name="working_set" type="number" value="50" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-emat"></div>
  </section>

  <section id="p-parity">
    <h2>parity: أرقام المرحلة الأولى زي ما هي</h2>
    <p class="lead">بيشغّل كود المرحلة الأولى نفسه ويقارنه بالمحرك الجديد على نفس الـ trace.</p>
    <form class="controls" data-api="parity">
      <label>accesses<input name="accesses" type="number" value="500" min="1" max="5000"></label>
      <label>working set<input name="working_set" type="number" value="50" min="1" max="256"></label>
      <label>frames<input name="frames" type="number" value="10" min="1" max="256"></label>
      <label>seed<input name="seed" type="number" value="42" min="0"></label>
      <button class="run" type="submit">شغّل</button>
    </form>
    <div class="out" id="o-parity"></div>
  </section>
</main>

<script>
const nf = (n, d) => Number(n).toLocaleString("en-US", {minimumFractionDigits: d || 0, maximumFractionDigits: d || 0});
const iso = s => `<span class="iso">${s}</span>`;

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
}

function table(headers, rows) {
  const th = headers.map(h => `<th class="${h.num ? "num" : ""}">${esc(h.label)}</th>`).join("");
  const tr = rows.map(r => "<tr>" + r.map((c, i) =>
    `<td class="${headers[i].num ? "num" : ""}">${c}</td>`).join("") + "</tr>").join("");
  return `<table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table>`;
}

function bars(items, fixedMax) {
  const max = fixedMax || Math.max(1, ...items.map(i => i.value));
  return `<div class="bars">` + items.map(i => `
    <div class="bar">
      <span class="name">${esc(i.label)}</span>
      <span class="track"><span class="fill" style="width:${Math.max(1, i.value / max * 100).toFixed(1)}%"></span></span>
      <span class="val">${iso(esc(i.text))}</span>
    </div>`).join("") + `</div>`;
}

function card(k, v, n, small) {
  return `<div class="card"><div class="k">${esc(k)}</div>
    <div class="v${small ? " small" : ""}">${iso(esc(v))}</div>
    ${n ? `<div class="n">${n}</div>` : ""}</div>`;
}

const render = {
  translate(d) {
    const walk = d.walk.length ? d.walk.join(" &rarr; ") : "TLB HIT";
    return `<div class="cards">
      ${card("العنوان الافتراضي", d.va_hex, iso(d.va))}
      ${card("رقم الصفحة", d.page, "المؤشرات " + iso(d.indices.join(" · ")))}
      ${card("الإزاحة", d.offset, iso(d.offset_hex) + " · مش بتترجم")}
      ${card("الـ frame", d.frame, "من الـ page table")}
      ${card("العنوان الفيزيائي", d.pa_hex, iso(d.frame + " × " + d.page_size + " + " + d.offset))}
    </div>
    <div class="note mono" dir="ltr">walk: ${walk}</div>
    <div style="height:14px"></div>
    ${table([{label: "البند"}, {label: "القيمة"}], [
      ["حجم الصفحة", iso(d.page_size + " bytes")],
      ["المستويات", iso(d.levels + " (" + d.level_bits.join("+") + ")")],
      ["الحالة", iso((d.tlb_hit ? "TLB HIT" : "TLB MISS") + (d.fault ? " · FAULT" : " · hit"))],
      ["الذاكرة التجريبية", iso(d.frames + " frames · " + d.policy + " · TLB " + d.tlb_size)],
    ])}`;
  },
  compare(d) {
    const rows = d.rows.map(r => [esc(r.policy), nf(r.faults), nf(r.fault_rate, 2) + "%", nf(r.hit_rate, 2) + "%"]);
    return `<div class="label">نسبة الـ faults لكل سياسة — المقياس من 0% لـ 100%</div>`
      + bars(d.rows.map(r => ({label: r.policy, value: r.fault_rate, text: nf(r.fault_rate, 2) + "%"})), 100)
      + table([{label: "السياسة"}, {label: "faults", num: 1}, {label: "fault rate", num: 1}, {label: "hit rate", num: 1}], rows)
      + `<div class="note mono" dir="ltr">accesses ${d.trace.accesses} · working set ${d.trace.working_set} · frames ${d.trace.frames} · seed ${d.trace.seed} · TLB ${d.tlb_size} entries</div>`;
  },
  patterns(d) {
    const heads = [{label: "النمط"}].concat(d.policies.map(p => ({label: p, num: 1})));
    const rows = d.rows.map(r => [esc(r.pattern)].concat(d.policies.map(p => {
      const v = r.rates[p];
      return `<span class="${v >= 99.99 ? "no" : "ok"}">${nf(v, 2)}%</span>`;
    })));
    const loc = d.rows.find(r => r.pattern === "locality").rates.LRU;
    const seq = d.rows.find(r => r.pattern === "sequential").rates.LRU;
    return table(heads, rows)
      + `<div class="note">locality مع LRU ${iso(nf(loc, 2) + "%")} مقابل sequential ${iso(nf(seq, 2) + "%")} بنفس الـ ${iso(d.trace.frames + " frames")}: الفرق ${iso(d.gap + " نقطة")}.</div>`;
  },
  sweep(d) {
    if (d.vary === "levels") {
      return table([{label: "levels"}, {label: "level bits"}, {label: "tables", num: 1}, {label: "page-table bytes", num: 1}, {label: "faults", num: 1}, {label: "TLB hit", num: 1}],
        d.rows.map(r => [r.label, r.level_bits, nf(r.tables), nf(r.bytes), nf(r.faults), nf(r.tlb_hit_rate, 2) + "%"]))
        + `<div class="label">ذاكرة الـ page table بالبايت — طول الشريط نسبة لأكبر قيمة (${iso(nf(Math.max(...d.rows.map(r => r.bytes))) + " B")})</div>`
        + bars(d.rows.map(r => ({label: r.label + " level", value: r.bytes, text: nf(r.bytes) + " B"})))
        + `<div class="note">${esc(d.note)}</div>`;
    }
    return table([{label: "TLB entries", num: 1}, {label: "TLB hit rate", num: 1}, {label: "faults", num: 1}, {label: "page hit rate", num: 1}],
      d.rows.map(r => [r.label, nf(r.tlb_hit_rate, 2) + "%", nf(r.faults), nf(r.hit_rate, 2) + "%"]))
      + `<div class="label">نسبة الـ TLB hit لكل حجم — المقياس من 0% لـ 100%</div>`
      + bars(d.rows.map(r => ({label: r.label + " entry", value: r.tlb_hit_rate, text: nf(r.tlb_hit_rate, 2) + "%"})), 100)
      + `<div class="note">${esc(d.note)}</div>`;
  },
  simulate(d) {
    const steps = d.steps.map(s => {
      const tlb = s.tlb_hit ? "TLB HIT " : "TLB MISS";
      const walk = (s.walk || "").padEnd(22, " ");
      const kind = s.fault ? `<span class="fault">FAULT</span>` : `<span class="hit">hit  </span>`;
      const ev = s.evicted === null || s.evicted === undefined ? "" : `  evicted page ${s.evicted}`;
      return `#${String(s.index).padStart(4, "0")}  VA ${s.va_hex}  page ${String(s.page).padEnd(3)} off ${s.offset_hex}  ${tlb}  ${esc(walk)} ${kind}  frame ${s.frame}  PA ${s.pa_hex}${ev}`;
    }).join("\n");
    const frames = table([{label: "frame", num: 1}, {label: "page", num: 1}, {label: "dirty"}, {label: "ref", num: 1}, {label: "loaded", num: 1}, {label: "last", num: 1}, {label: "acc", num: 1}],
      d.frames.map(f => [f.frame, f.page, f.dirty ? "yes" : "no", f.ref, f.loaded, f.last, f.accesses]));
    return `<div class="label">أول ${iso(d.steps.length)} وصول من ${iso(d.stats.accesses)} — كل سطر بحالته</div>`
      + `<pre class="steps">${steps}</pre>`
      + `<div class="grid2"><div><div class="label">جدول الـ frames بعد ${iso(d.steps.length)} وصول (مش بعد آخر الـ trace)</div>${frames}<div class="note mono" dir="ltr">${d.free_frames} frames free</div></div>
      <div><div class="label">إجمالي التشغيل الكامل: ${iso(d.stats.accesses)} وصول</div><div class="cards">
        ${card("faults", nf(d.stats.faults), iso(nf(d.stats.fault_rate, 2) + "%") + " من " + iso(nf(d.stats.accesses)))}
        ${card("TLB hits", nf(d.stats.tlb_hits), iso(nf(d.stats.tlb_hit_rate, 2) + "%"))}
        ${card("page table", nf(d.page_table_bytes) + " bytes", iso(nf(d.page_table_tables) + " tables · " + d.levels + " level(s)"))}
      </div><div class="note">السياسة ${esc(d.policy)} · TLB ${iso(d.tlb_size + " entries")} · ${iso(d.level_bits.join("+"))}</div></div></div>`;
  },
  emat(d) {
    return `<div class="cards">
      ${card("تكلفة الذاكرة بدون TLB", nf(d.off_ns, 1) + " ns", iso("L+1 walks"))}
      ${card("تكلفة الذاكرة مع TLB", nf(d.on_ns, 1) + " ns", "hit rate " + iso(nf(d.tlb_hit_rate, 2) + "%"))}
      ${card("الموفّر", nf(d.saved) + "%", "من تكلفة الذاكرة")}
      ${card("الـ EMAT الكلي", "≈ " + nf(d.total_ms, 2) + " ms", iso(nf(d.faults) + " faults × " + nf(d.fault_ms) + " ms"))}
    </div>
    ${bars([{label: "بدون TLB", value: d.off_ns, text: nf(d.off_ns, 1) + " ns"}, {label: "مع TLB", value: d.on_ns, text: nf(d.on_ns, 1) + " ns"}])}
    ${table([{label: "البند"}, {label: "القيمة"}], [
      ["تكلفة الذاكرة في الـ EMAT", iso(nf(d.on_ns, 1) + " ns")],
      ["تكلفة الـ faults", iso(nf(d.fault_cost_ms, 2) + " ms")],
      ["المستويات", iso(String(d.levels))],
    ])}
    <div class="note">${esc(d.note)}</div>`;
  },
  parity(d) {
    return table([{label: "السياسة"}, {label: "النسخة الأولى", num: 1}, {label: "هذا المحرك", num: 1}, {label: "match", num: 1}],
      d.rows.map(r => [esc(r.policy), iso(r.earlier), iso(r.current), r.match ? `<span class="ok">yes</span>` : `<span class="no">NO</span>`]))
      + `<div class="note">${d.all_match ? "كل رقم من أرقام المرحلة الأولى اتطلع زي ما هو" : "فيه اختلاف — المرحلة الأولى اتغيرت"}</div>`;
  },
};

async function run(form) {
  const api = form.dataset.api;
  const out = document.getElementById("o-" + api);
  const qs = new URLSearchParams();
  for (const el of form.elements) {
    if (el.name && el.value !== "") qs.set(el.name, el.value);
  }
  out.innerHTML = `<div class="note">بيحسب…</div>`;
  try {
    const res = await fetch("/api/" + api + "?" + qs.toString());
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
    out.innerHTML = render[api](data);
  } catch (err) {
    out.innerHTML = `<div class="err">${esc(err.message)}</div>`;
  }
}

document.querySelectorAll("form.controls").forEach(f => {
  f.addEventListener("submit", ev => { ev.preventDefault(); run(f); });
});
function activate(panel) {
  const tab = document.querySelector(`#tabs button[data-panel="${panel}"]`);
  if (!tab) return;
  document.querySelectorAll("#tabs button").forEach(x => x.classList.toggle("on", x === tab));
  document.querySelectorAll("main section").forEach(s => s.classList.toggle("on", s.id === "p-" + panel));
  const form = document.querySelector(`section#p-${panel} form.controls`);
  if (form) run(form);
}
document.querySelectorAll("#tabs button").forEach(b => {
  b.addEventListener("click", () => activate(b.dataset.panel));
});
// first paint: the query string prefills the forms and picks the panel
const qp = new URLSearchParams(location.search);
document.querySelectorAll("form.controls input, form.controls select").forEach(el => {
  if (el.name && qp.has(el.name)) el.value = qp.get(el.name);
});
activate(qp.get("panel") || "translate");
</script>
</body>
</html>
"""
