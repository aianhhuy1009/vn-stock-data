"""Dò số cổ phiếu tại ngày khóa sổ cho P/B tự tính (góp ý Anh 09/12): nos360 (CP đang lưu hành), nos361 (CP quỹ),
bsa80 (vốn góp), số CP VCI dùng tính vốn hóa, giá đóng cửa ngày cuối quý (gap-chart), sự kiện phát hành.
Chỉ để dò. Mỗi mã một dòng 'JSON {...}'."""
import json, sys
sys.path.insert(0, ".")
import pandas as pd  # noqa: E402
import vci_client  # noqa: E402

IQ = vci_client.IQ
for sym in sys.argv[1:] or ["SSI", "VND", "HCM", "VCI", "MBS", "SHS", "VIX", "FTS", "BSI", "ORS"]:
    b = vci_client.VCIBackend(sym)
    out = {"sym": sym}
    note = (vci_client._req(f"{IQ}/company/{sym}/financial-statement?section=NOTE") or {}).get("data") or {}
    bs = (vci_client._req(f"{IQ}/company/{sym}/financial-statement?section=BALANCE_SHEET") or {}).get("data") or {}
    isq = (vci_client._req(f"{IQ}/company/{sym}/financial-statement?section=INCOME_STATEMENT") or {}).get("data") or {}
    key = lambda x: (x.get("yearReport") or 0, x.get("lengthReport") or 0)
    out["note"] = [{"ky": f"{x['yearReport']}Q{x['lengthReport']}", "nos360": x.get("nos360"), "nos361": x.get("nos361")}
                   for x in sorted(note.get("quarters") or [], key=key)]
    out["bs"] = [{"ky": f"{x['yearReport']}Q{x['lengthReport']}", "bsa80": x.get("bsa80"), "bsa78": x.get("bsa78"),
                  "bsa83": x.get("bsa83"), "bsa210": x.get("bsa210")} for x in sorted(bs.get("quarters") or [], key=key)]
    out["is"] = [{"ky": f"{x['yearReport']}Q{x['lengthReport']}", "isa22": x.get("isa22"), "isa20": x.get("isa20"),
                  "isa16": x.get("isa16"), "iss115": x.get("iss115"), "iss124": x.get("iss124"), "iss117": x.get("iss117"),
                  "iss126": x.get("iss126"), "isa1": x.get("isa1")} for x in sorted(isq.get("quarters") or [], key=key)]
    try:
        px = b.ohlcv("2017-12-01", "2026-12-08")
        qe = {}
        out["gia_moi_nhat"] = [str(px.iloc[-1]["time"].date()), float(px.iloc[-1]["close"])]
        out["gia_dau_tien"] = str(px.iloc[0]["time"].date())
        for d in [f"{y}-{m}" for y in range(2018, 2027) for m in ("03-31", "06-30", "09-30", "12-31")]:
            s = px[px["time"] <= pd.Timestamp(d)]
            if len(s):
                qe[d] = [str(s.iloc[-1]["time"].date()), float(s.iloc[-1]["close"])]
        out["gia_cuoi_quy_dieu_chinh"] = qe
    except Exception as e:  # noqa: BLE001
        out["gia_loi"] = str(e)
    try:
        ev = b.events("2018-01-01", "2026-12-08")
        out["su_kien"] = ev.astype(str).to_dict("records") if len(ev) else []
    except Exception as e:  # noqa: BLE001
        out["su_kien_loi"] = str(e)
    print("JSON " + json.dumps(out, ensure_ascii=False, default=str))
