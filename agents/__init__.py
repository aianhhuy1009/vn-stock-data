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


def _dq(kq: dict | None) -> dict | None:
    return {"data_quality": kq["data_quality"], "canh_bao": kq["canh_bao"][:3],
            "khong_cham": kq["khong_cham"]} if kq else None


def build_inputs(sym: str, d: dict, today: str, kq: dict | None = None,
                 fa_code: dict | None = None) -> dict[str, dict]:
    """Từ dữ liệu api.analyze dựng đầu vào 3 agent. v4.1: agent FA chỉ nhận chỉ số tổng hợp
    (chi_so), các quý bất thường và điểm Python đã chấm; không nhận quý thô."""
    if kq is None:
        kq = kiem_soat.kiem_tra(d, today)
    if fa_code is None:
        fa_code = cham_fa.cham(d, kq)
    meta = {"ma": sym, "san": d.get("exchange"), "ten": d.get("name"), "nganh": d.get("icb"),
            "loai": d.get("sector_type"), "gia": d.get("price")}
    fa_ = d.get("fa") or {}
    cham = {k: fa_code.get(k) for k in ("diem_bctc", "dinh_gia", "dinh_gia_so_lieu", "chat_luong_loi_nhuan",
                                        "tieu_chi", "diem_nhom", "co_do_nang_ly_do", "khong_cham",
                                        "sat_nguong", "tham_khao", "du_du_lieu", "nhom_thieu",
                                        "phien_ban_fa", "diem_tam", "na_nganh")}
    return {
        "fa": {**meta, "chi_so": fa_.get("chi_so") or {}, "bat_thuong": fa_.get("bat_thuong") or [],
               "dinh_gia": {**(fa_.get("ratios") or {}), **(d.get("valuation") or {})},
               "cham_code": cham, "data_quality": _dq(kq)},
        "macro": {**meta, "ngay": today, "dac_thu_dn": dac_thu_dn(d)},
        "ta": {**meta, "ky_thuat": {k: v for k, v in (d.get("ta") or {}).items() if k != "vsa"},
               "code": ky_thuat_code(d)},
    }


def dac_thu_dn(d: dict) -> dict:
    """Đặc thù tài chính để Agent Vĩ mô xét tác động lên CHÍNH doanh nghiệp (v4.2, Anh duyệt 09/12/2026).
    Chỉ số Python có; thứ không có (nợ ngoại tệ, doanh thu xuất khẩu) ghi rõ là không có, AI không được đoán."""
    cs = (d.get("fa") or {}).get("chi_so") or {}
    out = {"loai_dn": d.get("sector_type"), "nganh": d.get("icb"),
           "no_vay_tren_von_chu": cs.get("no_vay_vcsh"), "no_vay_thay_doi_4_quy_pct": cs.get("no_vay_4q_pct"),
           "khong_co_du_lieu": ["nợ vay ngoại tệ", "tỷ trọng doanh thu xuất khẩu", "chi phí nhập khẩu"]}
    return {k: v for k, v in out.items() if v is not None}


def ky_thuat_code(d: dict) -> dict:
    """Engine kỹ thuật Python: xu hướng, dòng tiền, ứng viên VSA và các phương án Entry/SL đã kiểm.
    Chỉ phương án đạt SL tối đa 7%, R:R từ 2, vùng rộng tối đa 2% mới hợp lệ; Python chọn theo thứ tự cố định."""
    import ta_engine
    kt = d.get("ta") or {}
    if "close" not in kt:
        return {"loi": "không có giá"}
    hop_le, loai = [], []
    vsa = kt.get("vsa") or {"ung_vien": [], "goi_y": "Chưa đủ dữ liệu", "xac_nhan": False}
    # VSA do Python đọc. Chỉ khi phân phối ĐÃ XÁC NHẬN thì Python loại phương án mua; AI không loại.
    phan_phoi = vsa.get("goi_y") == ta_engine.VSA_GIAM and vsa.get("xac_nhan")
    for pa in ta_engine.phuong_an(kt):
        t, chk = rules.ke_hoach({"entry": pa["entry"], "sl": pa["sl"]}, kt)
        if phan_phoi:
            loai.append({"id": pa["id"], "loai": pa["loai"], "ly_do": "VSA phân phối đã xác nhận (Python)"})
        elif chk and chk["dat_sl"] and chk["dat_rr"] and chk["dat_entry"]:
            hop_le.append({**pa, "tp": t.get("tp"), "rr": t.get("rr"), "sl_pct": chk["sl_pct"]})
        else:
            loai.append({"id": pa["id"], "loai": pa["loai"],
                         "ly_do": "không có kháng cự phía trên làm TP" if not chk else
                         f"SL {chk['sl_pct']}%, R:R {chk['rr']}, vùng {chk['entry_rong_pct']}%"})
    close = float(kt["close"])
    hop_le.sort(key=lambda x: thu_tu_phuong_an(x, close))
    for i, p in enumerate(hop_le, 1):
        p["uu_tien"] = i
    return {"phuong_an_chon": hop_le[0]["id"] if hop_le else None,
            "xu_huong": ta_engine.xu_huong(kt), "dong_tien": ta_engine.dong_tien(kt), "rsi": kt.get("rsi14"),
            "vsa": {**vsa, "vi_tri": ta_engine.vi_tri(kt)},
            "phuong_an": hop_le, "phuong_an_bi_loai": loai, **ta_engine.vung_cho(kt)}


# Python chọn phương án theo thứ tự cố định (vòng duyệt 3): 1) chất lượng vùng hỗ trợ,
# 2) R:R cao hơn, 3) entry gần giá hiện tại hơn, 4) phá hòa theo id. AI không chọn, không bỏ chọn.
CHAT_LUONG_HO_TRO = {"hỗ trợ": 0, "WMA45": 1, "EMA9": 2}  # bứt phá (B) xếp sau cùng = 3


def thu_tu_phuong_an(p: dict, close: float) -> tuple:
    loai = p.get("loai") or ""
    hang = next((v for k, v in CHAT_LUONG_HO_TRO.items() if loai.endswith(k)), 3)
    rr = float(str(p.get("rr") or 0).split(":")[-1])
    hi = float(p["entry"][1])
    return (hang, -round(rr, 2), round(abs(close - hi) / close * 100, 2), p["id"])


def gop_ta(ta: dict, code: dict | None) -> dict:
    """Ghép: nhãn, mức giá VÀ phương án đều do Python. AI chỉ giải thích (tin_hieu, nhãn VSA diễn giải).
    AI ghi phuong_an gì (null, id lạ, id khác) cũng không đổi kết quả; AI lỗi cũng ra đúng phương án đó."""
    if not code or "loi" in code:
        return ta
    ai_loi = "loi" in ta
    out = {} if ai_loi else dict(ta)
    out.pop("phuong_an", None)
    out.update(xu_huong=code["xu_huong"], dong_tien=code["dong_tien"], rsi=code["rsi"],
               vung_cho=code.get("vung_cho"), moc_ky_thuat=code.get("moc_ky_thuat"))
    pa = next((p for p in code["phuong_an"] if p["id"] == code.get("phuong_an_chon")), None)
    if not ai_loi and ta.get("vsa"):
        out["vsa_ai"] = ta.get("vsa")  # chỉ để diễn giải
    if not ai_loi and ta.get("phuong_an") not in (None, code.get("phuong_an_chon")):
        out["ai_de_xuat_khac"] = ta.get("phuong_an")  # chỉ ghi lại, không dùng
    out["vsa"] = code["vsa"].get("goi_y")
    uv = code["vsa"].get("ung_vien") or []
    out["vsa_gan_nhat"] = uv[0] if uv else None  # phiên khớp mẫu gần nhất (ung_vien mới nhất trước)
    if pa:
        out.update(entry=pa["entry"], sl=pa["sl"], tp=pa["tp"], rr=pa["rr"], phuong_an=pa["id"],
                   phuong_an_loai=pa["loai"])
    else:
        out.update(entry=None, sl=code.get("moc_ky_thuat"), tp=None, rr=None, phuong_an=None)
    if ai_loi:
        out["tin_hieu"] = f"{code['xu_huong']}, dòng tiền {code['dong_tien']}, VSA: {code['vsa'].get('goi_y')}"
        out["loi_ai"] = ta["loi"]
    return out


from . import bien_so_nganh, cham_fa, kiem_soat, rules, xac_minh  # noqa: E402


def them_bien_so_nganh(mac: dict, d: dict, qd: dict) -> dict:
    """Vĩ mô chưa đủ bằng chứng: gắn biến số ngành do Python giữ (không số, không đổi nhãn)."""
    if ((qd or {}).get("vi_mo_kiem_tra") or {}).get("hien_thi") != "Chưa đủ bằng chứng":
        return mac
    bs = bien_so_nganh.tra(d.get("icb"), d.get("name"))
    return {**(mac or {}), "bien_so_nganh": bs, "bien_so_nganh_ghi_chu": bien_so_nganh.GHI_CHU} if bs else mac

FETCH = xac_minh.tai  # test thay bằng hàm giả để không gọi mạng


def gop_fa(fa: dict, fa_code: dict | None) -> dict:
    """Điểm, định giá, chất lượng lợi nhuận, cờ đỏ nặng do Python chấm thì ghi đè lên bản của AI,
    để CIO, Telegram và webapp cùng đọc một con số."""
    if not fa_code:
        return fa
    out = {} if "loi" in fa else dict(fa)
    out.update({k: fa_code[k] for k in ("diem_bctc", "dinh_gia", "chat_luong_loi_nhuan", "co_do_nang")})
    out["nganh"] = out.get("nganh") or fa_code["nhom"]
    out["tieu_chi"] = fa_code["tieu_chi"]
    out["dinh_gia_so_lieu"] = fa_code.get("dinh_gia_so_lieu")
    for k in ("phien_ban_fa", "diem_tam", "so_nhom_cham", "diem_bctc_cu", "na_nganh", "no_vay_vcsh"):  # bản vá CTCK
        if k in fa_code:
            out[k] = fa_code[k]
    # Vòng 5: tách 3 khái niệm (Python), báo cáo in riêng:
    #   co_do (= cờ đỏ nặng): chỉ điều kiện giới hạn điểm/phủ quyết (lỗ quý, LNST giảm mạnh, nợ tăng mạnh...);
    #   tieu_chi_bi_tru: tiêu chí FA bị trừ điểm (ví dụ biên gộp co lại), không phải cờ đỏ nặng;
    #   luu_y_sat_nguong: chỉ tiêu sát ngưỡng, không cộng không trừ (ví dụ LNST TTM 14,8% / ngưỡng 15%).
    # Ý AI FA tự nêu chuyển sang luu_y, không gọi là cờ đỏ.
    if out.get("co_do"):
        out["luu_y"] = list(out["co_do"])
    # 11/12 (kiểm trường hợp xấu nhất): giữ đủ mọi cờ đỏ nặng, không cắt còn 3, để báo cáo không giấu rủi ro
    out["co_do"] = list(fa_code["co_do_nang_ly_do"])
    out["tieu_chi_bi_tru"] = [f"{t['ten']}: {t['so_lieu']}" for t in fa_code["tieu_chi"] if (t.get("diem") or 0) < 0]
    out["luu_y_sat_nguong"] = [f"{x['chi_tieu']} {x['gia_tri']:g} / ngưỡng {x['nguong']:g}"
                               for x in fa_code.get("sat_nguong") or []]
    out["dinh_gia_quy_tac"] = fa_code.get("dinh_gia_quy_tac")
    if "loi" in fa:
        out["loi_ai"] = fa["loi"]  # AI lỗi nhưng điểm vẫn có vì Python chấm
    return out


def tong_hop(d: dict, fa: dict, mac: dict, ta: dict, kq: dict | None = None,
             fa_code: dict | None = None, today=None) -> tuple[dict, dict | None, dict]:
    """Phần tính bằng code giữa 3 agent và CIO: chọn TP, kiểm tra SL/R:R/độ rộng entry,
    áp ma trận, trả hai kết luận ngắn hạn và trung-dài hạn."""
    chk = None
    if "loi" not in ta:
        ta, chk = rules.ke_hoach(ta, d.get("ta"))
    # Tin DN nghiêm trọng: Python tải và đối chiếu văn bản gốc trước khi cho phép phủ quyết
    mac = xac_minh.xac_minh(mac, d.get("symbol") or "", (d.get("company") or {}).get("website"), fetch=FETCH)
    return ta, chk, rules.quyet_dinh(fa, mac, ta, chk, d.get("ta"), kq=kq, fa_code=fa_code, today=today)


def cio_input(sym: str, d: dict, fa: dict, mac: dict, ta: dict, chk: dict | None,
              qd: dict | None = None, kq: dict | None = None) -> dict:
    # bớt token: CIO chỉ cần các tiêu chí đã cộng trừ, dạng ngắn, để giải thích đúng vì sao có điểm đó
    tc = [f"{t['ten']} ({t['diem']:+d}): {t['so_lieu']}" for t in fa.get("tieu_chi") or []]
    fa = {k: v for k, v in fa.items() if k not in ("tieu_chi",)}
    if tc:
        fa["diem_vi_sao"] = tc
    vmk = (qd or {}).get("vi_mo_kiem_tra") or {}
    if vmk.get("hien_thi") == "Chưa đủ bằng chứng" and "loi" not in mac:
        # thiếu bằng chứng: CIO phải viết "Chưa đủ bằng chứng", không viết Trung tính
        mac = {**mac, "tac_dong": "Chưa đủ bằng chứng"}
    if vmk.get("rui_ro_dn_chua_xac_nhan"):
        mac = {**mac, "tin_dn_chua_xac_nhan": vmk["rui_ro_dn_chua_xac_nhan"]}
    qd = {k: v for k, v in (qd or {}).items() if k not in ("vi_mo_kiem_tra", "nguoi_dang_giu")} or None
    return {"ma": sym, "ten": d.get("name"), "san": d.get("exchange"), "gia": d.get("price"),
            "data_quality": _dq(kq), "quyet_dinh": qd, "fa": fa, "vi_mo": mac, "ky_thuat": ta, "kiem_tra_ta": chk}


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
