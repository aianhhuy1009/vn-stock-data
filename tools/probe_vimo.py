"""Dò vòng 8: kỳ mới nhất CPI gốc 2024 trên NSDP; tệp dữ liệu NHNN trên cổng mới (documents/d/sbv_portal/<id>). Chỉ đọc."""
import re, io, time, zipfile, urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, to=45):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=to) as r:
            b = r.read()
            cd = r.headers.get("Content-Disposition", "")
            print(f"OK  {r.status} {len(b):>8}B {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:35]} {cd[:90]} {url[:110]}")
            return b
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url[:150]} :: {e}")
    return b""


def last_cols(rows, n=4):
    hdr = None
    for r in rows:
        vals = [x for x in r if x not in (None, "")]
        if not vals:
            continue
        if any(re.fullmatch(r"\d{4}-(\d{2}|Q\d)", str(x) or "") for x in r):
            hdr = r
            idx = [i for i, x in enumerate(r) if x not in (None, "")][-n:]
            print("     HDR", [str(r[i]) for i in idx])
            continue
        if hdr is not None:
            idx = [i for i, x in enumerate(hdr) if x not in (None, "")][-n:]
            print("     ", str(vals[0])[:30], "|", str(r[2] if len(r) > 2 else "")[:30], "|", [str(r[i])[:10] if i < len(r) else "" for i in idx])


def xlsx(b, sheets=None, maxrows=40):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True, read_only=True)
    for ws in wb.worksheets:
        if sheets and ws.title not in sheets:
            continue
        rows = list(ws.iter_rows(values_only=True))
        print("   sheet", ws.title, len(rows))
        last_cols(rows[:maxrows])


def anyfile(b):
    if b[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(b))
        names = z.namelist()
        print("   zip:", names[:8])
        if any(n.startswith("xl/") for n in names):
            try:
                xlsx(b, maxrows=30)
            except Exception as e:  # noqa: BLE001
                print("   openpyxl lỗi", e)
                for n in names:
                    if "sharedStrings" in n:
                        s = z.read(n).decode("utf-8", "ignore")
                        print("   strings:", re.sub(r"<[^>]+>", "|", s)[:900])
        elif any(n.startswith("word/") for n in names):
            s = z.read("word/document.xml").decode("utf-8", "ignore")
            print("   docx:", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))[:500])
    elif b[:4] == b"\xd0\xcf\x11\xe0":
        import xlrd
        wb = xlrd.open_workbook(file_contents=b)
        for ws in wb.sheets()[:2]:
            print("   xls", ws.name, ws.nrows, ws.ncols)
            last_cols([ws.row_values(r) for r in range(min(40, ws.nrows))])
    elif b[:4] == b"%PDF":
        print("   PDF")
    else:
        s = b.decode("utf-8", "ignore")
        if "<Obs" in s or "Series" in s:
            for attrs, body in re.findall(r"<Series\b([^>]*)>(.*?)</Series>", s, re.S)[:8]:
                obs = re.findall(r'TIME_PERIOD="([^"]+)"[^>]*OBS_VALUE="([^"]*)"', body)
                print("    ", re.sub(r"\s+", " ", attrs)[:160], "| n=", len(obs), "| cuối", obs[-2:])
        else:
            print("   text:", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))[:300])


b = get("https://nsdp.nso.gov.vn/GSO-chung/Tu%E1%BA%A5n%20Anh/excel%20chung/CPI_VNM.xlsx")
if b:
    xlsx(b, sheets=("Dataset base 2024",), maxrows=45)

for i in (580116, 600095, 612044, 527697, 598253, 612299, 599472, 599264, 597446, 611899, 596838, 591509):
    print(f"\n###### sbv_portal/{i}")
    b = get(f"https://sbv.gov.vn/documents/d/sbv_portal/{i}")
    if b:
        try:
            anyfile(b)
        except Exception as e:  # noqa: BLE001
            print("   lỗi", e)
