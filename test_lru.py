from lru_cache import LRUCache

def test_evicts_least_recently_used():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.get("a")            # a بقت الأحدث
    c.put("c", 3)         # لازم b يتشال لأنها الأقدم
    assert c.get("b") is None
    assert c.get("a") == 1 and c.get("c") == 3
