"""
Mỗi agent là một thư mục riêng: agents/<ten>/
  prompt.txt            system prompt
  config.json           model, thinking, temperature, số token, timeout, Google Search, JSON
  input.schema.json     dữ liệu bot gửi vào (user message)
  output.schema.json    khung đầu ra bắt buộc (bot và cio.js đọc theo các khóa này)
Sửa một agent chỉ cần sửa thư mục của nó. Biến môi trường trên Render vẫn được ưu tiên hơn config.json.
Chỉ dùng thư viện chuẩn.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

DIR = Path(__file__).resolve().parent
NAMES = ("fa", "macro", "ta", "cio")
EXTRA = ("giai_thich",)   # agent riêng của webapp (bản chuyên sâu)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load(name: str) -> dict:
    """Cấu hình đã gộp biến môi trường, kèm prompt và schema."""
    d = DIR / name
    cfg = _read_json(d / "config.json")
    env = cfg.get("env") or {}
    if os.getenv(env.get("model") or "", "").strip():
        cfg["model"] = os.environ[env["model"]].strip()
    if os.getenv(env.get("timeout_s") or "", "").strip():
        cfg["timeout_s"] = float(os.environ[env["timeout_s"]])
    if env.get("thinking") and env["thinking"] in os.environ:  # đặt rỗng = tắt thinking
        cfg["thinking"] = os.environ[env["thinking"]].strip()
    cfg["timeout_s"] = float(cfg["timeout_s"])
    cfg["prompt"] = (d / "prompt.txt").read_text(encoding="utf-8").strip()
    cfg["input_schema"] = _read_json(d / "input.schema.json")
    cfg["output_schema"] = _read_json(d / "output.schema.json")
    return cfg


def load_all() -> dict[str, dict]:
    return {n: load(n) for n in (*NAMES, *EXTRA)}


def build_inputs(sym: str, d: dict, today: str) -> dict[str, dict]:
    """Từ dữ liệu api.analyze (hợp đồng n8n) dựng đầu vào cho 3 agent FA, Vĩ mô, Kỹ thuật."""
    meta = {"ma": sym, "san": d.get("exchange"), "ten": d.get("name"), "nganh": d.get("icb"),
            "loai": d.get("sector_type"), "gia": d.get("price")}
    fa_ = d.get("fa") or {}
    return {
        "fa": {**meta, "bctc": fa_.get("quarters"), "npat_ttm": fa_.get("npat_ttm"),
               "cfo_ttm": fa_.get("cfo_ttm"), "cfo_to_npat": fa_.get("cfo_to_npat"),
               "dinh_gia": {**(fa_.get("ratios") or {}), **(d.get("valuation") or {})}},
        "macro": {**meta, "ngay": today},
        "ta": {**meta, "ky_thuat": d.get("ta")},
    }


from . import rules  # noqa: E402


def tong_hop(d: dict, fa: dict, mac: dict, ta: dict) -> tuple[dict, dict | None, dict]:
    """Phần tính bằng code giữa 3 agent và CIO: chọn TP, kiểm tra SL/R:R, áp ma trận quyết định."""
    from . import rules
    chk = None
    if "loi" not in ta:
        ta, chk = rules.ke_hoach(ta, d.get("ta"))
    return ta, chk, rules.quyet_dinh(fa, mac, ta, chk, d.get("ta"))


def cio_input(sym: str, d: dict, fa: dict, mac: dict, ta: dict, chk: dict | None,
              qd: dict | None = None) -> dict:
    return {"ma": sym, "ten": d.get("name"), "san": d.get("exchange"), "gia": d.get("price"),
            "quyet_dinh": qd, "fa": fa, "vi_mo": mac, "ky_thuat": ta, "kiem_tra_ta": chk}


# ---------------------------------------------------------------- kiểm tra schema (bản rút gọn)
_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "null": type(None),
          "number": (int, float), "boolean": bool}


def _words(v) -> int:
    if isinstance(v, str):
        return len(v.split())
    if isinstance(v, dict):
        return sum(_words(x) for x in v.values())
    if isinstance(v, list):
        return sum(_words(x) for x in v)
    return 0


def validate(v, s: dict, path: str = "") -> list[str]:
    """Trả về danh sách lỗi (rỗng = đạt). Hỗ trợ type, required, properties, items, enum,
    maxItems, minimum, maximum, pattern, maxWords và 'lines' (tiền tố bắt buộc của từng dòng)."""
    p = path or "gốc"
    types = s.get("type")
    if types:
        types = types if isinstance(types, list) else [types]
        ok = any(isinstance(v, _TYPES[t]) and not (t in ("number", "integer") and isinstance(v, bool))
                 for t in types)
        if not ok:
            return [f"{p}: cần {'/'.join(types)}, nhận {type(v).__name__}"]
    err: list[str] = []
    if "enum" in s and v not in s["enum"]:
        err.append(f"{p}: '{v}' không thuộc {s['enum']}")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            err.append(f"{p}: {v} < {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            err.append(f"{p}: {v} > {s['maximum']}")
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        err.append(f"{p}: '{v[:30]}' sai định dạng")
    if "maxWords" in s and _words(v) > s["maxWords"]:
        err.append(f"{p}: {_words(v)} từ > {s['maxWords']}")
    if isinstance(v, str) and "lines" in s:
        miss = [x for x in s["lines"] if not any(l.strip().startswith(x) for l in v.splitlines())]
        if miss:
            err.append(f"{p}: thiếu dòng {' '.join(miss)}")
    if isinstance(v, dict):
        err += [f"{p}: thiếu khóa '{k}'" for k in s.get("required", []) if k not in v]
        for k, sub in (s.get("properties") or {}).items():
            if k in v:
                err += validate(v[k], sub, f"{path}.{k}" if path else k)
    if isinstance(v, list):
        if "maxItems" in s and len(v) > s["maxItems"]:
            err.append(f"{p}: {len(v)} mục > {s['maxItems']}")
        if "items" in s:
            for i, x in enumerate(v):
                err += validate(x, s["items"], f"{p}[{i}]")
    return err
