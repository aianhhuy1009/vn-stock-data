"""
Webapp cho nhóm nhỏ: trang tĩnh trong thư mục web/ + API JSON, chạy chung dịch vụ api.py.

  GET  /                      trang webapp (web/index.html)
  GET  /web/<tệp>             css, js của trang
  GET  /web/api/config        cấu hình công khai (giới hạn, có cần mã truy cập không)
  POST /web/api/report        {"symbol": "FPT", "mode": "short"|"deep"}  header X-Access-Code
  GET  /web/api/stats         chi tiêu và lượt dùng, header X-API-Key = DATA_API_KEY (chỉ chủ dùng)

Khóa AI chỉ nằm trên máy chủ. Chống lạm dụng: mã truy cập theo người, giới hạn lượt/người/ngày,
giới hạn lượt/IP/ngày, khóa IP nhập sai mã nhiều lần, trần chi tiêu ngày/tháng, đệm báo cáo theo mã trong ngày.
Khuyến nghị vẫn do agents/rules.py quyết định; webapp chỉ trình bày thêm (đèn chỉ số, biểu đồ, diễn giải).

Biến môi trường:
  WEB_ACCESS_CODES      "Ten1:ma1,Ten2:ma2" (bắt buộc; trống = web tắt). Mã nên dài >= 8 ký tự.
  WEB_USER_PER_DAY      báo cáo MỚI mỗi người mỗi ngày (mặc định 5; xem lại báo cáo đã có trong ngày không tính)
  WEB_DEEP_PER_DAY      trong đó bản chuyên sâu tối đa (mặc định 2)
  WEB_IP_PER_DAY        báo cáo MỚI mỗi IP mỗi ngày (mặc định 10)
  WEB_VIEW_PER_DAY      tổng lượt xem (kể cả đệm) mỗi người mỗi ngày (mặc định 60)
  WEB_BUDGET_DAY_USD    trần chi tiêu AI của web mỗi ngày (mặc định 0.5)
  WEB_BUDGET_MONTH_USD  trần chi tiêu AI của web mỗi tháng (mặc định 10)
  WEB_ALLOWED_ORIGINS   tên miền khác được gọi API (VD trang Cloudflare Pages), cách nhau dấu phẩy
  REDIS_URL             Render Key Value để đệm/đếm không mất khi dịch vụ ngủ (xem store.py)
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import mimetypes
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import agents
import store

DIR = Path(__file__).resolve().parent / "web"
CODES: dict[str, str] = {}
for _item in os.getenv("WEB_ACCESS_CODES", "").split(","):
    if ":" in _item:
        _n, _c = _item.split(":", 1)
        if _n.strip() and _c.strip():
            CODES[_c.strip()] = _n.strip()

USER_PER_DAY = int(os.getenv("WEB_USER_PER_DAY", "5"))
DEEP_PER_DAY = int(os.getenv("WEB_DEEP_PER_DAY", "2"))
IP_PER_DAY = int(os.getenv("WEB_IP_PER_DAY", "10"))
VIEW_PER_DAY = int(os.getenv("WEB_VIEW_PER_DAY", "60"))
BAD_CODE_PER_DAY = 10
BUDGET_DAY = float(os.getenv("WEB_BUDGET_DAY_USD", "0.5"))
BUDGET_MONTH = float(os.getenv("WEB_BUDGET_MONTH_USD", "10"))
EST = {"short": 0.05, "deep": 0.09}   # giữ chỗ ngân sách trước khi chạy, trừ lại theo chi phí thật
ORIGINS = {o.strip().rstrip("/") for o in os.getenv("WEB_ALLOWED_ORIGINS", "").split(",") if o.strip()}
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{2}$")

DISCLAIMER = ("Báo cáo do AI tạo tự động từ dữ liệu công khai, chỉ để tham khảo và học tập, "
              "KHÔNG phải khuyến nghị đầu tư. Bạn tự chịu trách nhiệm với quyết định của mình.")
DATA_NOTE = ("Dữ liệu giá và BCTC lấy từ API công khai không chính thức của Vietcap (VCI), "
             "có thể trễ, thiếu hoặc ngừng bất cứ lúc nào.")

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def enabled() -> bool:
    return bool(CODES)


# ---------------------------------------------------------------- đèn chỉ số (0 token, cùng ngưỡng prompt FA)
def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _light(nhom, ten, val, fmt, muc, nguong, y_nghia=""):
    return {"nhom": nhom, "ten": ten, "gia_tri": (fmt.format(val) if val is not None else "–"),
            "muc": muc if val is not None else "xam", "nguong": nguong, "y_nghia": y_nghia}


def _band(v, good, bad, higher_better=True):
    """xanh nếu đạt ngưỡng tốt, do nếu chạm ngưỡng xấu, còn lại vang."""
    if v is None:
        return "xam"
    if higher_better:
        return "xanh" if good is not None and v > good else "do" if bad is not None and v < bad else "vang"
    return "xanh" if good is not None and v < good else "do" if bad is not None and v > bad else "vang"


def lights(d: dict, fa: dict, mac: dict, ta: dict, chk: dict | None) -> list[dict]:
    """Đèn xanh/vàng/đỏ cho từng chỉ số. Ngưỡng chép từ agents/fa/prompt.txt, agents/ta/prompt.txt
    và rules.py để đèn không mâu thuẫn với khuyến nghị. Chỉ để trình bày, không đổi quyết định."""
    out: list[dict] = []
    bank = d.get("sector_type") == "bank"
    r = ((d.get("fa") or {}).get("ratios") or {})
    q = (d.get("fa") or {}).get("quarters") or []
    v = d.get("valuation") or {}
    q0 = q[0] if q else {}

    diem = None if "loi" in fa else _n(fa.get("diem_bctc"))
    out.append(_light("co_ban", "Điểm sức khỏe BCTC" + (" (điểm tạm)" if fa.get("diem_tam") else ""), diem, "{:g}/10",
                      "xanh" if diem and diem >= 7 else "vang" if diem and diem >= 6 else "do",
                      "≥7 tốt · 6-7 trung bình · dưới 6 yếu", "Python chấm theo bộ tiêu chí ngành (mỗi nhóm ±1), AI chỉ giải thích"))
    roe = _n(r.get("roe"))
    out.append(_light("co_ban", "ROE (lãi trên vốn chủ)", roe, "{:.1f}%", _band(roe, 15, 10),
                      "trên 15% tốt · dưới 10% yếu", "Mỗi 100 đồng vốn chủ tạo ra bao nhiêu đồng lãi/năm"))
    npat_yoy = _n(q0.get("npat_yoy"))
    if bank:
        prev = _n(q[1].get("npat_yoy")) if len(q) > 1 else None
        muc = ("xanh" if npat_yoy is not None and npat_yoy > 0 and prev is not None and prev > 0
               else "do" if npat_yoy is not None and npat_yoy < 0 else "vang")
        out.append(_light("co_ban", f"LNST {q0.get('q', '')} so cùng kỳ", npat_yoy, "{:+.1f}%", muc,
                          "tăng 2 quý liền tốt · giảm là xấu", "Lợi nhuận sau thuế so với cùng quý năm trước"))
        npl = _n(r.get("npl_pct"))
        out.append(_light("co_ban", "Nợ xấu NPL", npl, "{:.2f}%", _band(npl, 1.5, 2.5, False),
                          "dưới 1,5% tốt · trên 2,5% xấu", "Tỷ lệ khoản vay khó đòi trên tổng cho vay"))
        llr = _n(r.get("llr_pct"))
        llr = abs(llr) if llr is not None else None
        out.append(_light("co_ban", "Bao phủ nợ xấu LLR", llr, "{:.0f}%", _band(llr, 100, 80),
                          "trên 100% tốt · dưới 80% xấu", "Dự phòng đã trích so với nợ xấu: đệm chống lỗ"))
        cir = _n(r.get("cir_pct") if "cir_pct" in r else v.get("cir_pct"))
        cir = abs(cir) if cir is not None else None
        out.append(_light("co_ban", "Chi phí/thu nhập CIR", cir, "{:.1f}%", _band(cir, 35, None, False),
                          "dưới 35% tốt", "Ngân hàng tốn bao nhiêu chi phí để tạo 100 đồng thu nhập"))
        for k, ten, y in (("nim_pct", "Biên lãi ròng NIM", "Chênh lệch lãi cho vay và lãi huy động"),
                          ("casa_pct", "Tiền gửi không kỳ hạn CASA", "Vốn rẻ: càng cao càng giảm chi phí vốn")):
            val = _n(r.get(k))
            out.append(_light("co_ban", ten, val, "{:.2f}%", "xam", "tham khảo, không chấm", y))
    else:
        out.append(_light("co_ban", f"LNST {q0.get('q', '')} so cùng kỳ", npat_yoy, "{:+.1f}%",
                          _band(npat_yoy, 15, 0), "trên 15% tốt · âm là xấu",
                          "Lợi nhuận sau thuế so với cùng quý năm trước"))
        rev_yoy = _n(q0.get("rev_yoy"))
        out.append(_light("co_ban", f"Doanh thu {q0.get('q', '')} so cùng kỳ", rev_yoy, "{:+.1f}%",
                          _band(rev_yoy, 0, -30), "tăng là tốt · sụt trên 30% xấu", "Quy mô bán hàng so với cùng kỳ"))
        gm = [_n(x.get("gm_pct")) for x in q[:3]]
        if None not in gm and len(gm) == 3:
            muc = "xanh" if gm[0] > gm[1] > gm[2] else "do" if gm[0] < gm[1] < gm[2] else "vang"
            out.append(_light("co_ban", "Biên lợi nhuận gộp", gm[0], "{:.1f}%", muc,
                              "mở rộng 2 quý tốt · co hẹp 2 quý xấu",
                              f"3 quý gần nhất: {gm[2]:g}% → {gm[1]:g}% → {gm[0]:g}%"))
        de = _n(r.get("de"))
        if de is None and _n(q0.get("debt")) is not None and _n(q0.get("equity")):
            de = _n(q0["debt"]) / _n(q0["equity"])
        out.append(_light("co_ban", "Nợ vay/Vốn chủ", de, "{:.2f} lần", _band(de, 0.8, 1.5, False),
                          "dưới 0,8 tốt · trên 1,5 rủi ro", "Mức dùng đòn bẩy: càng cao càng nhạy với lãi suất"))
        cfo = _n((d.get("fa") or {}).get("cfo_to_npat"))
        out.append(_light("co_ban", "Dòng tiền kinh doanh / LNST (4 quý)", cfo, "{:.2f} lần", _band(cfo, 1, 0.5),
                          "trên 1 tốt · dưới 0,5 cờ đỏ", "Lãi trên sổ sách có thu về thành tiền mặt không"))
    # định giá: ngân hàng, BĐS dùng P/B; còn lại P/E (giống prompt FA)
    use_pb = bank or "bất động sản" in json.dumps(d.get("icb") or {}, ensure_ascii=False).lower()
    k, k5, ten = ("pb", "pb_5y_avg", "P/B") if use_pb else ("pe", "pe_5y_avg", "P/E")
    cur = _n(r.get(k))
    avg = _n(v.get(f"{k}_hist_med")) if v.get(f"{k}_hist_med") is not None else _n(v.get(k5))  # trung vị nếu có
    lech = (cur / avg - 1) * 100 if cur and avg else None
    out.append(_light("co_ban", f"{ten} so với lịch sử", lech, "{:+.0f}%", _band(lech, -15, 20, False),
                      "thấp hơn 15% rẻ · cao hơn 20% đắt",
                      f"{ten} hiện tại {cur:g} so với mốc lịch sử {avg:g}" if cur and avg else
                      "Thiếu lịch sử định giá"))
    if "loi" not in mac:
        tac = mac.get("tac_dong")
        if mac.get("do_tin_cay") == "Thấp" or tac not in ("Thuận lợi", "Trung tính", "Bất lợi"):
            tac = "Chưa đủ bằng chứng"  # thiếu tin có ngày, nguồn, URL: không ghi Trung tính
        out.append({"nhom": "vi_mo", "ten": "Tác động vĩ mô & ngành", "gia_tri": tac,
                    "muc": {"Thuận lợi": "xanh", "Trung tính": "vang", "Bất lợi": "do"}.get(tac, "xam"),
                    "nguong": "Thuận lợi · Trung tính · Bất lợi", "y_nghia": "Lãi suất, tỷ giá, giá hàng hóa, tin 30 ngày"})
    if "loi" not in ta:
        xh, dt = ta.get("xu_huong"), ta.get("dong_tien")
        out.append({"nhom": "ky_thuat", "ten": "Xu hướng giá", "gia_tri": xh or "–",
                    "muc": {"Tăng": "xanh", "Đi ngang": "vang", "Giảm": "do"}.get(xh, "xam"),
                    "nguong": "giá và EMA9 so với WMA45", "y_nghia": "Tăng khi giá và EMA9 cùng nằm trên WMA45"})
        out.append({"nhom": "ky_thuat", "ten": "Dòng tiền",
                    "gia_tri": "Chưa xác nhận dòng tiền phiên" if dt == "Chưa xác nhận" else (dt or "–"),
                    "muc": {"Vào": "xanh", "Trung tính": "vang", "Ra": "do"}.get(dt, "xam"),
                    "nguong": "khối lượng ≥1,5 lần TB20 kèm giá tăng/giảm", "y_nghia": "Tiền lớn đang mua vào hay bán ra"})
    rsi = _n(((d.get("ta") or {}).get("rsi14")))
    out.append(_light("ky_thuat", "RSI 14", rsi, "{:.0f}",
                      "do" if rsi is not None and rsi > 70 else "vang" if rsi is not None and rsi < 30 else "xanh",
                      "30-70 bình thường · trên 70 quá mua", "Đo đà tăng giảm: quá cao dễ chỉnh, quá thấp chờ đảo chiều"))
    if chk:
        ok = chk["dat_sl"] and chk["dat_rr"]
        out.append({"nhom": "ky_thuat", "ten": "Kỷ luật lệnh", "gia_tri": f"cắt lỗ {chk['sl_pct']}% · R:R 1:{chk['rr']}",
                    "muc": "xanh" if ok else "do", "nguong": "cắt lỗ ≤7% và R:R ≥1:2",
                    "y_nghia": "Lãi kỳ vọng phải gấp ít nhất 2 lần lỗ chấp nhận"})
    return out


# ---------------------------------------------------------------- dựng báo cáo
def _color(act: str) -> str:
    if act.startswith("MUA") or act.startswith("LƯỚT") or act == agents.rules.TICH_LUY:
        return "xanh"
    if act in ("QUAN SÁT", agents.rules.THEO_DOI, agents.rules.CHO_GIA):
        return "vang"
    return "xam" if act == agents.rules.THIEU_DL else "do"


def _summary_html(p: dict, sym: str) -> str:
    import bot
    t = bot.bao_cao(sym, p)
    return t  # chỉ còn thẻ <b> <i> <u> <code> không thuộc tính: an toàn khi chèn vào trang


def build_short(sym: str, d: dict) -> dict:
    import bot
    t0 = time.time()
    p = bot.run_pipeline(sym, d, kenh="web")
    if p.get("loi"):
        return {"ok": False, "error": "AI_ERROR", "message": re.sub(r"<[^>]+>", "", p["loi"]),
                "cost_usd": p.get("usd", 0.0)}
    fa, mac, ta, chk, qd = p["fa"], p["macro"], p["ta"], p["chk"], p["qd"]
    kt = d.get("ta") or {}
    names = {"fa": "Cơ bản", "macro": "Vĩ mô", "ta": "Kỹ thuật"}
    return {
        "ok": True, "symbol": sym, "name": d.get("name"), "exchange": d.get("exchange"),
        "nganh": fa.get("nganh") or (d.get("icb") or {}).get("level1"), "sector_type": d.get("sector_type"),
        "price": d.get("price"),
        "recommendation": {**qd, "muc": _color(qd["hanh_dong"]),
                           **({"trung_dai_han": {**qd["trung_dai_han"], "muc": _color(qd["trung_dai_han"]["hanh_dong"])}}
                              if qd.get("trung_dai_han") else {})},
        "plan": {"entry": ta.get("entry"), "sl": ta.get("sl"), "tp": ta.get("tp"),
                 "sl_pct": (chk or {}).get("sl_pct"), "rr": (chk or {}).get("rr"),
                 "dat": bool(chk and chk["dat_sl"] and chk["dat_rr"]),
                 "co_diem_mua": qd["hanh_dong"] in agents.rules.MUA},
        "fa": fa, "macro": mac, "ta": ta,
        "lights": lights(d, fa, mac, ta, chk),
        "chart": {"series": d.get("chart") or [], "support": kt.get("support") or [],
                  "resistance": kt.get("resistance") or []},
        "quarters": [{k: x.get(k) for k in ("q", "revenue", "net_profit", "cfo", "gm_pct", "npat_yoy")}
                     for x in ((d.get("fa") or {}).get("quarters") or [])][:8][::-1],
        "summary_html": _summary_html(p, sym),
        # dấu hiệu báo trước: Python tính, thử nghiệm, chỉ hiển thị (không vào điểm, không vào AI diễn giải)
        "dau_hieu": d.get("dau_hieu_bao_truoc"),
        "missing": [f"{names[k]}: {r['error']}" for k, r in p["res"].items() if not r["ok"]],
        "_explain_in": {"ma": sym, "ten": d.get("name"), "nganh": fa.get("nganh"), "gia": d.get("price"),
                        "quyet_dinh": qd, "fa": fa, "vi_mo": mac, "ky_thuat": ta, "kiem_tra_ta": chk},
        "cost_usd": round(p["usd"], 5), "ms": int((time.time() - t0) * 1000),
    }


def add_deep(rep: dict) -> tuple[dict, float]:
    """Thêm các tab diễn giải (1 lượt AI). Trả (báo cáo, chi phí lượt này)."""
    import bot
    t0 = time.time()
    payload = {**rep["_explain_in"], "den": [{k: x[k] for k in ("ten", "gia_tri", "muc", "nguong")}
                                             for x in rep["lights"]],
               "bctc": rep["quarters"][-4:]}
    r = bot.run_agent("giai_thich", payload)
    rep = dict(rep)
    if r["ok"]:
        rep["explain"] = {k: v for k, v in r["json"].items()
                          if k in ("tong_quan", "co_ban", "vi_mo", "ky_thuat", "ke_hoach", "rui_ro", "thuat_ngu")}
    else:
        rep["explain"] = None
        rep["missing"] = [*rep.get("missing", []), f"Diễn giải: {r['error']}"]
    rep["ms_deep"] = int((time.time() - t0) * 1000)
    return rep, r.get("usd", 0.0)


def public(rep: dict) -> dict:
    """Phần trả cho trình duyệt. Kèm diễn giải mọi từ viết tắt có trong báo cáo (Anh yêu cầu 09/12)."""
    import viet_tat
    out = {k: v for k, v in rep.items() if not k.startswith("_") and k != "viet_tat"}
    out["viet_tat"] = viet_tat.tim(re.sub(r"<[^>]+>", " ", json.dumps(out, ensure_ascii=False)))
    return out


# ---------------------------------------------------------------- giới hạn, ngân sách, đệm
class Deny(Exception):
    def __init__(self, code: int, err: str, msg: str):
        super().__init__(msg)
        self.code, self.err, self.msg = code, err, msg


def _ip_key(ip: str) -> str:
    return hashlib.sha256(f"ip:{ip}".encode()).hexdigest()[:16]  # không lưu IP thô


def check_budget(mode: str) -> None:
    day, mon = store.spend("web")
    if mon + EST[mode] > BUDGET_MONTH:
        raise Deny(429, "BUDGET_MONTH", "Nhóm đã dùng hết ngân sách AI của tháng này. "
                                        "Hẹn bạn đầu tháng sau nhé! Báo cáo đã có trong ngày vẫn xem được.")
    if day + EST[mode] > BUDGET_DAY:
        raise Deny(429, "BUDGET_DAY", "Hôm nay nhóm đã dùng hết ngân sách AI. Mai quay lại nhé! "
                                      "Báo cáo đã có trong ngày vẫn xem được.")


# Phiên bản code trong khóa đệm (08/12): triển khai bản mới thì báo cáo cũ trong ngày không được dùng lại.
# Render tự đặt RENDER_GIT_COMMIT cho mỗi lần triển khai.
VER = (os.getenv("RENDER_GIT_COMMIT") or "dev")[:7]


def _phien(d: dict) -> dict:
    return {"date": (d.get("price") or {}).get("date"),
            "dang_gd": bool((d.get("ta") or {}).get("phien_dang_giao_dich"))}


def con_moi(hit: dict, d: dict | None) -> bool:
    """Báo cáo trong đệm còn dùng được: cùng phiên giá với dữ liệu hiện tại, và không phải bản làm
    trong phiên đang giao dịch khi phiên đã đóng cửa. Không lấy được dữ liệu thì vẫn dùng đệm."""
    if not d:
        return True
    cu, moi = hit.get("_phien") or {}, _phien(d)
    if not cu.get("date") or not moi.get("date"):
        return True
    return cu["date"] == moi["date"] and not (cu.get("dang_gd") and not moi["dang_gd"])


def report(sym: str, mode: str, user: str, ip: str) -> dict:
    d0 = store.today()
    k0 = f"rep:{d0}:{VER}"
    uk, ik = f"u:{d0}:{user}", f"ip:{d0}:{_ip_key(ip)}"
    if store.incr(f"{uk}:view", 1, 2 * 86400) > VIEW_PER_DAY:
        raise Deny(429, "VIEW_LIMIT", "Bạn đã xem quá nhiều lượt hôm nay. Mai quay lại nhé!")
    data: dict = {}

    def du_lieu():
        """Dữ liệu (không tốn AI, api có đệm 10 phút), lấy 1 lần cho cả kiểm tra đệm và làm báo cáo."""
        if "d" not in data:
            import api
            data["code"], data["d"] = api.analyze(sym)
        return data["code"], data["d"]

    def hop_le(x):
        if not x:
            return None
        code, d = du_lieu()
        if con_moi(x, d if code == 200 else None):
            return x
        data.setdefault("cu", x)  # bản cũ: chỉ trả khi không làm được bản mới (hết lượt, ngân sách, AI lỗi)
        return None

    def cached():
        deep = hop_le(store.get_json(f"{k0}:deep:{sym}"))
        if deep:
            return deep          # bản sâu có đủ mọi thứ của bản ngắn
        return hop_le(store.get_json(f"{k0}:short:{sym}")) if mode == "short" else None

    hit = cached()
    if hit:
        return {**public(hit), "cached": True}
    try:
        return _lam_moi(sym, mode, user, uk, ik, k0, cached, hop_le, du_lieu)
    except Deny as e:
        if data.get("cu") and e.code in (429, 502, 503):
            return {**public(data["cu"]), "cached": True, "outdated": True,
                    "outdated_note": "Báo cáo này làm trên dữ liệu phiên trước. " + e.msg}
        raise


def _lam_moi(sym, mode, user, uk, ik, k0, cached, hop_le, du_lieu) -> dict:
    with _locks_guard:
        lock = _locks.setdefault(f"{sym}", threading.Lock())
    with lock:  # 2 người hỏi cùng mã: người sau dùng đệm, không gọi AI lần 2
        hit = cached()
        if hit:
            return {**public(hit), "cached": True}
        base = hop_le(store.get_json(f"{k0}:short:{sym}")) if mode == "deep" else None
        need = "deep" if mode == "deep" else "short"
        est = (EST["deep"] - EST["short"]) if base else EST[need]
        # kiểm tra lượt trước khi tốn tiền
        if store.get_num(f"{uk}:new") >= USER_PER_DAY:
            raise Deny(429, "USER_LIMIT", f"Bạn đã dùng hết {USER_PER_DAY} báo cáo mới hôm nay. "
                                          "Các mã người khác đã xem trong ngày vẫn mở được. Mai quay lại nhé!")
        if mode == "deep" and store.get_num(f"{uk}:deep") >= DEEP_PER_DAY:
            raise Deny(429, "DEEP_LIMIT", f"Bạn đã dùng hết {DEEP_PER_DAY} bản chuyên sâu hôm nay. "
                                          "Bản ngắn vẫn dùng được.")
        if store.get_num(f"{ik}:new") >= IP_PER_DAY:
            raise Deny(429, "IP_LIMIT", "Mạng của bạn đã dùng hết lượt hôm nay. Mai quay lại nhé!")
        check_budget(need)
        # giữ chỗ ngân sách để nhiều người cùng lúc không vượt trần
        store.add_spend(est, "web")
        spent = 0.0
        try:
            code, d = du_lieu()
            if code == 404:
                raise Deny(404, "SYMBOL_NOT_FOUND", f"Không tìm thấy mã {sym} trên HOSE/HNX/UPCOM.")
            if code != 200:
                raise Deny(502, "SOURCE_ERROR", "Nguồn dữ liệu đang lỗi, thử lại sau ít phút.")
            rep = base
            if not rep:
                rep = build_short(sym, d)
                spent += rep.get("cost_usd", 0.0)
                if not rep.get("ok"):
                    raise Deny(503, rep.get("error", "AI_ERROR"), rep.get("message", "AI đang lỗi, thử lại sau."))
                rep["generated_at"] = datetime.now(store.VN_TZ).strftime("%H:%M %d/%m/%Y")
                rep["mode"] = "short"
                rep["_phien"] = _phien(d)
                store.set_json(f"{k0}:short:{sym}", public(rep) | {"_explain_in": rep["_explain_in"],
                                                                   "_phien": rep["_phien"]},
                               store.secs_to_midnight())
            if mode == "deep":
                rep, usd = add_deep(rep)
                spent += usd
                rep["cost_usd"] = round(rep.get("cost_usd", 0.0) + usd, 5)
                rep["mode"] = "deep"
                if rep.get("explain"):
                    store.set_json(f"{k0}:deep:{sym}", public(rep) | {"_phien": rep.get("_phien") or _phien(d)},
                                   store.secs_to_midnight())
        finally:
            store.add_spend(spent - est, "web")  # trả lại phần giữ chỗ, chỉ tính chi phí thật
        store.incr(f"{uk}:new", 1, 2 * 86400)
        store.incr(f"{ik}:new", 1, 2 * 86400)
        if mode == "deep":
            store.incr(f"{uk}:deep", 1, 2 * 86400)
        print(f"Web {sym} {mode} user={user} chi phí={spent:.5f} USD", flush=True)
        return {**public(rep), "cached": False}


def quota_left(user: str) -> dict:
    d0 = store.today()
    return {"new_left": max(0, USER_PER_DAY - int(store.get_num(f"u:{d0}:{user}:new"))),
            "deep_left": max(0, DEEP_PER_DAY - int(store.get_num(f"u:{d0}:{user}:deep")))}


# ---------------------------------------------------------------- HTTP
def client_ip(h) -> str:
    for k in ("CF-Connecting-IP", "True-Client-IP"):
        if h.headers.get(k):
            return h.headers[k].strip()
    xff = [x.strip() for x in h.headers.get("X-Forwarded-For", "").split(",") if x.strip()]
    return xff[-1] if xff else h.client_address[0]


def _cors(h) -> dict:
    o = (h.headers.get("Origin") or "").rstrip("/")
    if o and o in ORIGINS:
        return {"Access-Control-Allow-Origin": o, "Vary": "Origin",
                "Access-Control-Allow-Headers": "Content-Type, X-Access-Code",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Max-Age": "600"}
    return {}


def _sach(x):
    """NaN/Infinity không phải JSON hợp lệ (trình duyệt không đọc được): đổi thành null."""
    if isinstance(x, float) and (x != x or x in (float("inf"), float("-inf"))):
        return None
    if isinstance(x, dict):
        return {k: _sach(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sach(v) for v in x]
    return x


def _send(h, code: int, body: dict, extra: dict | None = None):
    raw = json.dumps(_sach(body), ensure_ascii=False, separators=(",", ":"), default=str).encode()
    h.send_response(code)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Cache-Control", "no-store")
    for k, v in {**_cors(h), **(extra or {})}.items():
        h.send_header(k, v)
    h.send_header("Content-Length", str(len(raw)))
    h.end_headers()
    h.wfile.write(raw)


def _static(h, rel: str) -> bool:
    p = (DIR / rel).resolve()
    if DIR not in p.parents or not p.is_file():
        return False
    raw = p.read_bytes()
    h.send_response(200)
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    h.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or
                                           ctype.endswith("javascript") else ""))
    h.send_header("Cache-Control", "no-cache")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Referrer-Policy", "no-referrer")
    if p.suffix == ".html":
        h.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; img-src 'self' data:; "
                                                 "connect-src 'self'; frame-ancestors 'none'")
    h.send_header("Content-Length", str(len(raw)))
    h.end_headers()
    h.wfile.write(raw)
    return True


def _user(h) -> str | None:
    code = (h.headers.get("X-Access-Code") or "").strip()
    for c, name in CODES.items():
        if code and hmac.compare_digest(code, c):
            return name
    return None


def handle_get(h, path: str) -> bool:
    """True nếu đã trả lời."""
    if path in ("/", "/app", "/index.html"):
        return _static(h, "index.html")
    if path.startswith("/web/api/"):
        if path == "/web/api/config":
            _send(h, 200, {"ok": True, "enabled": enabled(), "user_per_day": USER_PER_DAY,
                           "deep_per_day": DEEP_PER_DAY, "disclaimer": DISCLAIMER, "data_note": DATA_NOTE})
            return True
        if path == "/web/api/me":
            user = _user(h)
            if not user:
                _send(h, 401, {"ok": False, "error": "BAD_CODE", "message": "Mã truy cập không đúng."})
            else:
                _send(h, 200, {"ok": True, "user": user, **quota_left(user)})
            return True
        if path == "/web/api/stats":
            key = os.getenv("DATA_API_KEY", "")
            if not key or not hmac.compare_digest(h.headers.get("X-API-Key", ""), key):
                _send(h, 401, {"ok": False, "error": "UNAUTHORIZED"})
                return True
            wd, wm = store.spend("web")
            td, tm = store.spend("telegram")
            _send(h, 200, {"ok": True, "store": store.backend_name(),
                           "web_usd": {"day": round(wd, 4), "month": round(wm, 4)},
                           "telegram_usd": {"day": round(td, 4), "month": round(tm, 4)},
                           "budget_usd": {"day": BUDGET_DAY, "month": BUDGET_MONTH},
                           "users": {n: quota_left(n) for n in CODES.values()}})
            return True
        _send(h, 404, {"ok": False, "error": "NOT_FOUND"})
        return True
    if path.startswith("/web/"):
        rel = path[len("/web/"):]
        if re.fullmatch(r"[\w.\-]+\.(css|js|svg|png|ico|webmanifest)", rel) and _static(h, rel):
            return True
    return False


def handle_options(h, path: str) -> bool:
    if not path.startswith("/web/api/"):
        return False
    h.send_response(204)
    for k, v in _cors(h).items():
        h.send_header(k, v)
    h.send_header("Content-Length", "0")
    h.end_headers()
    return True


def handle_post(h, path: str) -> bool:
    if path == "/web/api/client_error":
        # Lỗi hiển thị phía trình duyệt: ghi vào log Render để biết nguyên nhân (chỉ người có mã truy cập)
        if enabled() and _user(h):
            try:
                n = int(h.headers.get("Content-Length", "0"))
                b = json.loads(h.rfile.read(min(n, 4000)) or b"{}")
                print("Web lỗi trình duyệt " + json.dumps({k: str(b.get(k, ""))[:600] for k in ("sym", "mode", "msg", "stack")},
                                                         ensure_ascii=False), flush=True)
            except ValueError:
                pass
        _send(h, 200, {"ok": True})
        return True
    if path != "/web/api/report":
        return False
    ip = client_ip(h)
    if not enabled():
        _send(h, 503, {"ok": False, "error": "WEB_OFF", "message": "Webapp chưa được bật."})
        return True
    d0 = store.today()
    bad_k = f"bad:{d0}:{_ip_key(ip)}"
    if store.get_num(bad_k) >= BAD_CODE_PER_DAY:
        _send(h, 429, {"ok": False, "error": "LOCKED", "message": "Nhập sai mã quá nhiều lần. Mai thử lại."})
        return True
    user = _user(h)
    if not user:
        store.incr(bad_k, 1, 2 * 86400)
        _send(h, 401, {"ok": False, "error": "BAD_CODE", "message": "Mã truy cập không đúng."})
        return True
    try:
        n = int(h.headers.get("Content-Length", "0"))
        body = json.loads(h.rfile.read(min(n, 2000)) or b"{}")
    except ValueError:
        _send(h, 400, {"ok": False, "error": "BAD_JSON"})
        return True
    sym = str(body.get("symbol", "")).strip().upper().lstrip("$")
    mode = "deep" if body.get("mode") == "deep" else "short"
    if not SYMBOL_RE.match(sym):
        _send(h, 400, {"ok": False, "error": "INVALID_SYMBOL", "message": "Mã cổ phiếu gồm 3 ký tự, VD: FPT."})
        return True
    try:
        rep = report(sym, mode, user, ip)
        _send(h, 200, {**rep, "disclaimer": DISCLAIMER, "data_note": DATA_NOTE, "quota": quota_left(user)})
    except Deny as e:
        _send(h, e.code, {"ok": False, "error": e.err, "message": e.msg, "quota": quota_left(user)})
    except Exception as e:  # noqa: BLE001
        print(f"Web lỗi {sym}: {type(e).__name__}: {e}", flush=True)
        _send(h, 500, {"ok": False, "error": "INTERNAL",
                       "message": "Lỗi không mong muốn: " + html.escape(str(e)[:100])})
    return True
