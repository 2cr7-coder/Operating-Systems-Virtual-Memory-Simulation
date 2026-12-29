"""Effective memory access time.

    EMAT = t + h*m + (1-h)*(L+1)*m + p*(s + w*wb)

t   TLB lookup time
m   one memory access
h   TLB hit rate
L   number of page-table levels
p   page-fault probability per access
s   page-fault service time
w   share of faults that write a dirty page back
wb  write-back time
"""


def emat_memory_ns(tlb_ns=1.0, mem_ns=100.0, levels=1, hit_rate=0.0):
    """Cost of one access without faults: the TLB path plus the walk."""
    return tlb_ns + hit_rate * mem_ns + (1.0 - hit_rate) * (levels + 1) * mem_ns


def emat_fault_ms(faults, accesses, fault_ms=8.0, dirty_evictions=0, writeback_ms=4.0):
    """Fault cost per access, in milliseconds."""
    if accesses <= 0:
        return 0.0
    return (faults * fault_ms + dirty_evictions * writeback_ms) / accesses


def emat_total_ms(tlb_ns=1.0, mem_ns=100.0, levels=1, hit_rate=0.0,
                  faults=0, accesses=0, fault_ms=8.0,
                  dirty_evictions=0, writeback_ms=4.0):
    """Full EMAT per access: memory cost plus fault cost, both in milliseconds."""
    memory_ms = emat_memory_ns(tlb_ns, mem_ns, levels, hit_rate) / 1e6
    return memory_ms + emat_fault_ms(faults, accesses, fault_ms, dirty_evictions, writeback_ms)


def breakdown(hit_rate, levels=2, tlb_ns=1.0, mem_ns=100.0):
    """Human-readable pieces of the memory part."""
    return {
        "tlb_ns": tlb_ns,
        "mem_ns": mem_ns,
        "levels": levels,
        "hit_rate": hit_rate,
        "tlb_path_ns": tlb_ns + hit_rate * mem_ns,
        "walk_ns": (1.0 - hit_rate) * (levels + 1) * mem_ns,
        "memory_ns": emat_memory_ns(tlb_ns, mem_ns, levels, hit_rate),
    }
