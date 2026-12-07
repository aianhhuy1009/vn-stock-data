"""
Kho lưu nhỏ cho webapp: đệm báo cáo theo ngày, đếm lượt, cộng chi tiêu.
  REDIS_URL có (Render Key Value, gói free)  -> lưu ở Redis, không mất khi dịch vụ ngủ hay deploy lại.
  REDIS_URL trống                             -> lưu trong RAM (mất khi khởi động lại; chỉ để chạy thử).
Mọi khóa đều có hạn (TTL) nên không cần dọn.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))
URL = os.getenv("REDIS_URL", "").strip()


def today() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d")


def month() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m")


def secs_to_midnight() -> int:
    now = datetime.now(VN_TZ)
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60, int((nxt - now).total_seconds()))


class _Mem:
    def __init__(self):
        self.d: dict[str, tuple[float, object]] = {}
        self.lock = threading.Lock()

    def _get(self, k):
        v = self.d.get(k)
        if v and v[0] < time.time():
            self.d.pop(k, None)
            return None
        return v[1] if v else None

    def get(self, k):
        with self.lock:
            return self._get(k)

    def set(self, k, v, ttl):
        with self.lock:
            self.d[k] = (time.time() + ttl, v)

    def incr(self, k, by, ttl):
        with self.lock:
            cur = self._get(k)
            new = (float(cur) if cur is not None else 0.0) + by
            exp = self.d[k][0] if cur is not None else time.time() + ttl
            self.d[k] = (exp, new)
            return new


class _Redis:
    def __init__(self, url):
        import redis  # requirements.txt
        self.r = redis.Redis.from_url(url, socket_timeout=3, socket_connect_timeout=3,
                                      decode_responses=True)

    def get(self, k):
        return self.r.get(k)

    def set(self, k, v, ttl):
        self.r.set(k, v, ex=int(ttl))

    def incr(self, k, by, ttl):
        p = self.r.pipeline()
        p.incrbyfloat(k, by)
        p.expire(k, int(ttl), nx=True)  # chỉ đặt hạn lần đầu
        return float(p.execute()[0])


_mem = _Mem()
_backend = None
_down_until = 0.0


def _b():
    """Redis nếu có và đang sống, không thì RAM (để web không chết khi Redis lỗi)."""
    global _backend, _down_until
    if not URL or time.time() < _down_until:
        return _mem
    if _backend is None:
        try:
            _backend = _Redis(URL)
        except Exception as e:  # noqa: BLE001
            print(f"Store: không dùng được Redis ({e}), lưu tạm trong RAM", flush=True)
            _down_until = time.time() + 300
            return _mem
    return _backend


def _call(fn, *a):
    global _down_until
    b = _b()
    try:
        return getattr(b, fn)(*a)
    except Exception as e:  # noqa: BLE001
        if b is _mem:
            raise
        print(f"Store: Redis lỗi ({type(e).__name__}: {str(e)[:80]}), dùng RAM 5 phút", flush=True)
        _down_until = time.time() + 300
        return getattr(_mem, fn)(*a)


def backend_name() -> str:
    return "redis" if _b() is not _mem else "ram"


def get_json(k):
    v = _call("get", k)
    if v is None:
        return None
    return json.loads(v) if isinstance(v, str) else v


def set_json(k, v, ttl):
    _call("set", k, json.dumps(v, ensure_ascii=False, default=str), ttl)


def get_num(k) -> float:
    v = _call("get", k)
    return float(v) if v is not None else 0.0


def incr(k, by=1.0, ttl=86400) -> float:
    return _call("incr", k, by, ttl)


# ---------------------------------------------------------------- chi tiêu AI (USD)
def add_spend(usd: float, kind: str) -> None:
    """kind: 'web' | 'telegram'. Cộng vào tổng ngày/tháng (để xem) và riêng phần web (để chặn trần)."""
    if not usd:
        return
    d, m = today(), month()
    for k, ttl in ((f"spend:{kind}:d:{d}", 3 * 86400), (f"spend:{kind}:m:{m}", 40 * 86400)):
        incr(k, usd, ttl)


def spend(kind: str) -> tuple[float, float]:
    """(hôm nay, tháng này)"""
    return get_num(f"spend:{kind}:d:{today()}"), get_num(f"spend:{kind}:m:{month()}")
