"""CPI từ Cục Thống kê (nso.gov.vn): bài công bố hằng tháng kèm file Excel số liệu.

Đã dò 09/12/2026 từ máy chủ Mỹ: WordPress REST /wp-json/wp/v2/posts trả JSON (ngày đăng, nội dung có link .xlsx).
File Excel sheet "Cả nước": hàng "CHỈ SỐ GIÁ TIÊU DÙNG" và 11 nhóm (I..XI), các cột so với kỳ gốc, cùng kỳ,
tháng 12 năm trước, tháng trước, bình quân lũy kế; giá trị dạng chỉ số (103,14 = tăng 3,14%).
Sheet "Lạm phát cơ bản": đã là % thay đổi. Năm gốc ghi trong tiêu đề cột ("Kỳ gốc năm 2024").
NSDP (nsdp.nso.gov.vn) chỉ dùng đối chiếu: Excel chậm 1 tháng, SDMX còn năm gốc 2019 và dừng 10/2025.
"""
from __future__ import annotations

import html as H
import json
import re
from urllib.parse import quote

from . import mo_hinh as M
from . import xlsx

WP = ("https://www.nso.gov.vn/wp-json/wp/v2/posts?search=" + quote("chỉ số giá tiêu dùng")
      + "&per_page=10&_fields=id,date,modified,link,title")
THANG_CHU = {"Một": 1, "Hai": 2, "Ba": 3, "Tư": 4, "Năm": 5, "Sáu": 6, "Bảy": 7, "Tám": 8, "Chín": 9,
             "Mười": 10, "Mười Một": 11, "Mười Hai": 12}
LA_MA = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11}
# cột -> (hậu tố mã chỉ tiêu, diễn giải)
LOAI_COT = {"mom": "so với tháng trước", "yoy": "so với cùng kỳ năm trước", "vs_dec": "so với tháng 12 năm trước",
            "ytd_avg": "bình quân từ đầu năm so với cùng kỳ", "index": "chỉ số so với kỳ gốc"}


def _s(x) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()


def tim_bai(posts: list[dict]) -> list[dict]:
    """Bài CPI hằng tháng (tiêu đề bắt đầu "Chỉ số giá tiêu dùng"), mới nhất trước, kèm link Excel số liệu."""
    out = []
    for p in posts:
        t = H.unescape(re.sub(r"<[^>]+>", "", (p.get("title") or {}).get("rendered", "")))
        if not t.lower().startswith("chỉ số giá tiêu dùng"):
            continue
        c = (p.get("content") or {}).get("rendered", "")  # thường không có link file
        out.append({"tieu_de": t, "url": p.get("link"), "published_at": p.get("date"),
                    "modified": p.get("modified"), "xlsx": link_excel(c)})
    return sorted(out, key=lambda x: x["published_at"] or "", reverse=True)


def link_excel(html: str) -> str | None:
    xl = re.findall(r'href="([^"]+\.xlsx)"', html)
    xl = sorted(dict.fromkeys(xl), key=lambda u: "so-lieu" not in u.lower())
    return xl[0] if xl else None


def _ky(rows) -> tuple[int, int] | None:
    for r in rows[:12]:
        for x in r or []:
            m = re.search(r"Tháng\s+(\d{1,2})\s+năm\s+(\d{4})", _s(x))
            if m and len(_s(x)) < 30:
                return int(m.group(2)), int(m.group(1))
    return None


def _phan_loai_cot(text: str, nam: int, thang: int) -> list[str]:
    t = _s(text).lower()
    if "kỳ gốc" in t:
        return ["index"]
    if "bình quân" in t:
        return ["ytd_avg"]
    m = re.search(r"tháng\s+(\d{1,2})\s+năm\s+(\d{4})", t)
    if not m:
        return []
    th, n = int(m.group(1)), int(m.group(2))
    loai = []
    if (n, th) == (nam - 1, thang):
        loai.append("yoy")
    if (n, th) == (nam - 1, 12):
        loai.append("vs_dec")
    pn, pt = (nam, thang - 1) if thang > 1 else (nam - 1, 12)
    if (n, th) == (pn, pt):
        loai.append("mom")
    return loai


def _tieu_de_cot(rows, i_dau: int, nam: int, thang: int) -> dict[int, list[str]]:
    """Dò các hàng tiêu đề phía trên hàng số liệu đầu tiên, gán loại cho từng cột."""
    cot = {}
    for r in rows[max(0, i_dau - 4):i_dau]:
        for j, x in enumerate(r or []):
            if x is None or j == 0:
                continue
            loai = _phan_loai_cot(x, nam, thang)
            if loai:
                cot.setdefault(j, [])
                cot[j] += [l for l in loai if l not in cot[j]]
    return cot


def _nam_goc(rows) -> str | None:
    for r in rows[:12]:
        for x in r or []:
            m = re.search(r"[Kk]ỳ gốc\s*(?:năm)?\s*(\d{4})", _s(x))
            if m:
                return m.group(1)
    return None


def doc_cpi(b: bytes, bai: dict, retrieved_at=None) -> list[dict]:
    """File Excel CPI -> danh sách quan sát (CPI chung, 11 nhóm, lạm phát cơ bản). Lỗi cấu trúc -> INVALID."""
    retrieved_at = retrieved_at or M.bay_gio()
    try:
        bang = xlsx.doc(b)
    except Exception as e:  # noqa: BLE001
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, f"không đọc được file Excel ({str(e)[:60]})", retrieved_at)]
    ten_sheet = next((k for k in bang if "cả nước" in k.lower()), None)
    if not ten_sheet:
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, "file Excel không có sheet Cả nước", retrieved_at)]
    rows = bang[ten_sheet]
    ky = _ky(rows)
    if not ky:
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, "không xác định được tháng số liệu", retrieved_at)]
    nam, thang = ky
    ref = f"{nam}-{thang:02d}"
    goc = _nam_goc(rows)
    i_dau = next((i for i, r in enumerate(rows) if r and _s(r[0]).upper().startswith("CHỈ SỐ GIÁ TIÊU DÙNG")
                  and any(isinstance(x, float) for x in r)), None)
    if i_dau is None:
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, "không thấy hàng CHỈ SỐ GIÁ TIÊU DÙNG", retrieved_at)]
    cot = _tieu_de_cot(rows, i_dau, nam, thang)
    chung = dict(published_at=bai.get("published_at"), retrieved_at=retrieved_at, source_name=M.CTK,
                 source_url=bai.get("xlsx") or bai.get("url"), base_period=goc, trang_bai=bai.get("url"))
    out = []

    def them(ma: str, ten: str, r: list, cot: dict, la_chi_so: bool = True):
        for j, loais in cot.items():
            v = r[j] if j < len(r) else None
            if not isinstance(v, float):
                continue
            for loai in loais:
                if loai == "index":
                    val, unit = round(v, 4), f"chỉ số (gốc {goc} = 100)"
                else:
                    val, unit = (round(v - 100, 2) if la_chi_so else round(v, 2)), "%"
                st, gc = M.AVAILABLE, None
                if loai != "index" and abs(val) > 30:
                    st, gc = M.INVALID, f"mức thay đổi {val}% bất thường"
                o = M.quan_sat(f"{ma}_{loai}", val, unit, ref, chung["published_at"], retrieved_at, M.CTK,
                               chung["source_url"], status=st, base_period=goc, trang_bai=chung["trang_bai"],
                               ten=f"{ten} {LOAI_COT[loai]}", ghi_chu=gc)
                if st == M.INVALID:
                    o["value"] = None
                out.append(o)

    them("cpi", "CPI", rows[i_dau], cot)
    nhom = 0
    for r in rows[i_dau + 1:]:
        if not r or not r[0]:
            continue
        m = re.match(r"\s*([IVX]+)\.\s*(.+)", _s(r[0]))
        if m and m.group(1) in LA_MA:
            nhom += 1
            them(f"cpi_g{LA_MA[m.group(1)]:02d}", f"CPI nhóm {m.group(2)}", r, cot)
        if "VÀNG" in _s(r[0]).upper():
            break
    if nhom != 11:
        out.append(M.thieu("cpi_groups", "%", M.INVALID, M.CTK, f"đọc được {nhom}/11 nhóm hàng", retrieved_at))

    # Lạm phát cơ bản: số đã là %
    lp = next((k for k in bang if "lạm phát" in k.lower()), None)
    if lp:
        rr = bang[lp]
        i_lp = next((i for i, r in enumerate(rr) if r and "lạm phát cơ bản theo" in _s(r[0]).lower()), None)
        if i_lp is not None:
            them("core_inflation", "Lạm phát cơ bản", rr[i_lp], _tieu_de_cot(rr, i_lp, nam, thang), la_chi_so=False)
    if not any(o["indicator"].startswith("core_inflation") for o in out):
        out.append(M.thieu("core_inflation_yoy", "%", M.INVALID, M.CTK, "không đọc được sheet Lạm phát cơ bản",
                           retrieved_at))
    return out


def lay_cpi(get) -> tuple[list[dict], dict | None]:
    """Trả (quan sát của bài mới nhất, thông tin bài). Lỗi mạng -> SOURCE_UNAVAILABLE."""
    t = M.bay_gio()
    try:
        posts = json.loads(get(WP))
    except Exception as e:  # noqa: BLE001
        return [M.thieu("cpi_yoy", "%", M.SOURCE_UNAVAILABLE, M.CTK,
                        f"không truy cập được Cục Thống kê ({str(e)[:80]})", t, "CPI so với cùng kỳ năm trước")], None
    ds = tim_bai(posts)
    if not ds:
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, "không tìm thấy bài CPI hằng tháng", t)], None
    bai = ds[0]
    if not bai["xlsx"]:  # link file nằm ngoài phần nội dung bài: đọc trang bài
        try:
            trang = get(bai["url"]).decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            return [M.thieu("cpi_yoy", "%", M.SOURCE_UNAVAILABLE, M.CTK,
                            f"không mở được bài CPI ({str(e)[:80]})", t)], bai
        bai["xlsx"] = link_excel(trang)
    if not bai["xlsx"]:
        return [M.thieu("cpi_yoy", "%", M.INVALID, M.CTK, "bài CPI mới nhất không có file Excel số liệu", t)], bai
    try:
        b = get(bai["xlsx"])
    except Exception as e:  # noqa: BLE001
        return [M.thieu("cpi_yoy", "%", M.SOURCE_UNAVAILABLE, M.CTK,
                        f"không tải được file Excel CPI ({str(e)[:80]})", t)], bai
    return doc_cpi(b, bai, t), bai
