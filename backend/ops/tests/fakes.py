"""Shared fake Redis client for ops tests — no real Redis connection."""


class FakeRedis:
    """Minimal in-memory stand-in for the subset of redis-py used by ops."""

    def __init__(self):
        self._strings: dict[str, str] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self._sets: dict[str, set] = {}
        self._lists: dict[str, list[str]] = {}

    # -- strings ---------------------------------------------------------
    def get(self, key):
        return self._strings.get(key)

    def set(self, key, value, nx=False):
        if nx and key in self._strings:
            return False
        self._strings[key] = str(value)
        return True

    def mget(self, keys):
        return [self._strings.get(key) for key in keys]

    # -- hashes ------------------------------------------------------------
    def hgetall(self, key):
        return dict(self._hashes.get(key, {}))

    def hset(self, key, mapping=None):
        mapping = mapping or {}
        bucket = self._hashes.setdefault(key, {})
        bucket.update({k: str(v) for k, v in mapping.items()})

    def hincrby(self, key, field, amount=1):
        bucket = self._hashes.setdefault(key, {})
        bucket[field] = str(int(bucket.get(field, 0)) + amount)

    def hdel(self, key, *fields):
        bucket = self._hashes.get(key, {})
        for field in fields:
            bucket.pop(field, None)

    def expire(self, key, seconds):
        return True

    # -- sets --------------------------------------------------------------
    def smembers(self, key):
        return set(self._sets.get(key, set()))

    def sadd(self, key, *values):
        self._sets.setdefault(key, set()).update(values)

    # -- lists ---------------------------------------------------------------
    def lpush(self, key, *values):
        lst = self._lists.setdefault(key, [])
        for value in values:
            lst.insert(0, str(value))
        return len(lst)

    def ltrim(self, key, start, end):
        lst = self._lists.get(key, [])
        self._lists[key] = lst[start:] if end == -1 else lst[start : end + 1]

    def lrange(self, key, start, end):
        lst = self._lists.get(key, [])
        return lst[start:] if end == -1 else lst[start : end + 1]

    # -- misc ----------------------------------------------------------------
    def ping(self):
        return True

    def info(self):
        return {"used_memory": 10 * 1024 * 1024}

    def dbsize(self):
        return len(self._strings) + len(self._hashes) + len(self._sets)

    def scan_iter(self, match=None):
        prefix = (match or "").split("*")[0]
        for key in list(self._hashes.keys()):
            if key.startswith(prefix):
                yield key

    def pipeline(self):
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, client: FakeRedis):
        self._client = client
        self._ops = []

    def hincrby(self, key, field, amount=1):
        self._ops.append(("hincrby", key, field, amount))
        return self

    def expire(self, key, seconds):
        self._ops.append(("expire", key, seconds))
        return self

    def execute(self):
        for op in self._ops:
            if op[0] == "hincrby":
                self._client.hincrby(op[1], op[2], op[3])
            elif op[0] == "expire":
                self._client.expire(op[1], op[2])
        self._ops = []
