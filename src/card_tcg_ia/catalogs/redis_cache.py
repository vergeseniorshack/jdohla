# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import os

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None  # type: ignore[assignment]


def invalidate_tcg_catalog_cache(tcg_id: str) -> int:
    url = os.getenv("REDIS_URL")
    if not url or redis is None:
        return 0
    client = redis.Redis.from_url(url, decode_responses=True)
    pattern = f"tcg:catalog:{tcg_id}:*"
    keys = list(client.scan_iter(match=pattern))
    if not keys:
        return 0
    return int(client.delete(*keys))