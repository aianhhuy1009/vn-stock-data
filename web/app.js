"use strict";
// Webapp phân tích cổ phiếu VN (bản thử nhóm nhỏ). Không có khóa AI nào ở đây: mọi lượt gọi AI chạy trên máy chủ.
(() => {
  const API = (document.documentElement.dataset.api || "").replace(/\/$/, "");
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d = 2) => (v === null || v === undefined || isNaN(v) ? "–" : Number(v).toLocaleString("vi-VN", { maximumFractionDigits: d }));
  const LABEL = { xanh: "Tốt", vang: "Theo dõi", do: "Cảnh báo", xam: "Tham khảo" };
  const ICON = { xanh: "✓", vang: "!", do: "✕", xam: "·" };
  let code = localStorage.getItem("vn_code") || "";

  async function call(path, opt = {}) {
    const r = await fetch(API + path, { ...opt, headers: { "Content-Type": "application/json", "X-Access-Code": code, ...(opt.headers || {}) } });
    let body = {};
    try { body = await r.json(); } catch (e) { body = { ok: false, message: "Máy chủ trả lời lạ (HTTP " + r.status + ")." }; }
    return { status: r.status, body };
  }

  // ------------------------------------------------------------ cổng mã truy cập
  async function showGate(msg) {
    $("gate").hidden = false; $("app").hidden = true; $("btn-logout").hidden = true;
    $("gate-msg").textContent = msg || "";
  }
  async function enter() {
    const { status, body } = await call("/web/api/me");
    if (status !== 200) { localStorage.removeItem("vn_code"); return showGate(body.message); }
    $("gate").hidden = true; $("app").hidden = false; $("btn-logout").hidden = false;
    quota(body);
    const last = new URLSearchParams(location.hash.slice(1)).get("ma");
    if (last) { $("sym").value = last; }
  }
  function quota(q) {
    if (!q || q.new_left === undefined) return;
    $("quota").textContent = `Hôm nay bạn còn ${q.new_left} báo cáo mới (tối đa ${q.deep_left} chuyên sâu). Mã người khác đã xem trong ngày mở lại miễn phí.`;
  }
  $("gate-form").addEventListener("submit", (e) => {
    e.preventDefault(); code = $("code").value.trim(); localStorage.setItem("vn_code", code); enter();
  });
  $("btn-logout").addEventListener("click", () => { localStorage.removeItem("vn_code"); code = ""; showGate(""); });

  // ------------------------------------------------------------ tải báo cáo
  const STEPS = { short: ["Lấy giá, BCTC, chỉ báo kỹ thuật", "3 chuyên gia AI: Cơ bản, Vĩ mô + tin tức, Kỹ thuật", "Áp luật quyết định (cắt lỗ ≤7%, R:R ≥2)", "CIO tổng hợp báo cáo"],
                  deep: ["Lấy giá, BCTC, chỉ báo kỹ thuật", "3 chuyên gia AI: Cơ bản, Vĩ mô + tin tức, Kỹ thuật", "Áp luật quyết định (cắt lỗ ≤7%, R:R ≥2)", "CIO tổng hợp báo cáo", "Viết diễn giải cho người mới"] };
  const AT = [0, 3, 12, 15, 21];
  let timer = null;
  function loading(mode) {
    const list = STEPS[mode]; const t0 = Date.now();
    $("loading").hidden = false; $("result").hidden = true; $("error").hidden = true;
    const draw = () => {
      const s = (Date.now() - t0) / 1000;
      const cur = AT.filter((a, i) => i < list.length && s >= a).length - 1;
      $("steps").innerHTML = list.map((t, i) => `<li class="${i < cur ? "done" : i === cur ? "now" : "todo"}">${esc(t)}</li>`).join("");
      $("wake").textContent = s > 25 ? "Máy chủ miễn phí có thể đang thức dậy sau giờ nghỉ, lần đầu mất tới 1 phút. Cứ để màn hình mở nhé." : "Thường mất 15-30 giây.";
    };
    draw(); timer = setInterval(draw, 500);
  }
  function stop() { clearInterval(timer); $("loading").hidden = true; }

  let busy = false;
  $("search").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (busy) return;
    const mode = (e.submitter && e.submitter.dataset.mode) || "short";
    const sym = $("sym").value.trim().toUpperCase();
    if (!/^[A-Z][A-Z0-9]{2}$/.test(sym)) { return err("Mã cổ phiếu gồm 3 ký tự, VD: FPT, VCB, HPG."); }
    busy = true; document.querySelectorAll("#search button").forEach((b) => (b.disabled = true));
    $("sym").blur(); loading(mode);
    try {
      const req = { method: "POST", body: JSON.stringify({ symbol: sym, mode }) };
      let res;
      try { res = await call("/web/api/report", req); }
      catch (x1) {
        // mất kết nối giữa chừng: máy chủ vẫn làm xong và lưu đệm, hỏi lại 1 lần không tốn thêm AI
        await new Promise((ok) => setTimeout(ok, 2000));
        res = await call("/web/api/report", req);
      }
      const { status, body } = res;
      stop(); quota(body.quota);
      if (status === 401) { localStorage.removeItem("vn_code"); return showGate(body.message); }
      if (!body.ok) return err(body.message || "Có lỗi, thử lại sau.");
      history.replaceState(null, "", "#ma=" + sym);
      try { render(body); }
      catch (x) {
        err("Lỗi hiển thị báo cáo (" + (x && x.message ? x.message : x) + "). Đã gửi lỗi cho quản trị, thử lại sau.");
        call("/web/api/client_error", { method: "POST", body: JSON.stringify({ sym, mode, msg: String(x && x.message || x), stack: String(x && x.stack || "") }) }).catch(() => {});
      }
    } catch (x) {
      stop(); err("Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.");
    } finally {
      busy = false; document.querySelectorAll("#search button").forEach((b) => (b.disabled = false));
    }
  });
  function err(m) { $("error").textContent = "⚠️ " + m; $("error").hidden = false; }
  $("sym").addEventListener("input", (e) => { e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""); });

  // ------------------------------------------------------------ vẽ báo cáo
  const lightCard = (l) => `<div class="light ${l.muc}"><span class="dot" aria-hidden="true"></span>
      <span class="t">${esc(l.ten)}</span><span class="gv">${esc(l.gia_tri)}</span>
      <span class="sub">${esc(l.y_nghia)}${l.nguong ? " · Ngưỡng: " + esc(l.nguong) : ""}</span>
      <span class="lb">${ICON[l.muc]} ${LABEL[l.muc]}</span></div>`;
  const lightsOf = (r, g) => `<div class="lights">${r.lights.filter((l) => l.nhom === g).map(lightCard).join("")}</div>`;
  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? esc(u) : "");
  const item = (x) => {
    if (!x || typeof x !== "object") return esc(x);
    if (x.bien_so) return `<b>${esc(x.bien_so)}</b>${x.so_lieu ? ": " + esc(x.so_lieu) : ""}${x.huong ? ` <span class="muted small">(${esc(x.huong)})</span>` : ""}`;
    if (x.tieu_de) {
      const u = safeUrl(x.url); const t = esc(x.tieu_de);
      return `<span class="muted small">${esc(x.ngay || "")} · ${esc(x.nguon || x.loai || "")}</span> ${u ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${t}</a>` : t}${x.tom_tat ? "<br>" + esc(x.tom_tat) : ""}`;
    }
    if (x.dieu_kien) return `${x.da_xay_ra ? "🔴 <b>Đã xảy ra:</b> " : ""}${esc(x.dieu_kien)}${x.so_lieu ? ` <span class="muted">(${esc(x.so_lieu)})</span>` : ""}`;
    if (x.ky && x.ket_luan) return `<b>${esc(x.ky)}</b> ${esc(x.ly_do || "")} <span class="muted small">(${esc(x.ket_luan)})</span>`;
    return esc(JSON.stringify(x));
  };
  // Số vĩ mô chính thức (Python lấy từ Ngân hàng Nhà nước, Cục Thống kê): giá trị, kỳ, ngày, nguồn, trạng thái
  const soLieuDong = (x) => {
    const u = safeUrl(x.url);
    const moc = [x.ky && x.ky !== x.ngay_ap_dung ? "kỳ " + x.ky : "", x.ngay_ap_dung ? "áp dụng " + x.ngay_ap_dung : "",
      x.ngay_cong_bo ? "công bố " + x.ngay_cong_bo : "", x.van_ban || "", x.doanh_so ? "doanh số " + x.doanh_so : "",
      x.doi_chieu_nhnn || "", x.ghi_chu_doi_chieu || ""].filter(Boolean).join(" · ");
    const nguon = x.nguon ? (u ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${esc(x.nguon)}</a>` : esc(x.nguon)) : "";
    const tt = x.trang_thai === "AVAILABLE" ? "" : ` <span class="muted small">[${esc(x.trang_thai_chu || "")}${x.ghi_chu ? ": " + esc(x.ghi_chu) : ""}]</span>`;
    return `<li><b>${esc(x.ten)}</b>: ${esc(x.gia_tri)}${tt}<br><span class="muted small">${esc(moc)}${moc && nguon ? " · " : ""}${nguon}</span></li>`;
  };
  const soLieu = (a) => {
    if (!a || !a.length) return "";
    const chinh = a.filter((x) => !/^cpi_g\d/.test(x.ma) && !/_index$/.test(x.ma));
    const nhom = a.filter((x) => /^cpi_g\d+_yoy$/.test(x.ma));
    return `<h3>Số liệu chính thức</h3><p class="note">Python lấy trực tiếp từ Ngân hàng Nhà nước và Cục Thống kê, không qua AI. Lãi suất liên ngân hàng là lãi suất bình quân các ngân hàng vay nhau, NHNN đăng chậm khoảng 1 ngày làm việc. Chưa có số thì ghi rõ, không thay bằng 0.</p><ul>${chinh.map(soLieuDong).join("")}</ul>${nhom.length ? `<details><summary>CPI 11 nhóm hàng so với cùng kỳ</summary><ul>${nhom.map(soLieuDong).join("")}</ul></details>` : ""}`;
  };
  // v4.2: bảng đánh giá tác động vĩ mô lên doanh nghiệp (hỗ trợ, không đổi điểm hay khuyến nghị)
  const danhGia = (g) => {
    if (!g) return "";
    const li = (a) => (a || []).map((x) => `<li>${esc(x)}</li>`).join("");
    const hang = (t, v) => (v ? `<tr><th>${esc(t)}</th><td>${v}</td></tr>` : "");
    const kenh = (g.kenh || []).map((k) => `<li><b>${esc(k.chi_tieu)}</b>: ${esc(k.so_lieu)} (${esc(k.ky || "")}, ${esc(k.nguon || "")}${k.so_cu ? ", số cũ" : ""}) · kênh ${esc(k.kenh || "")}${k.ngan_han ? " · ngắn hạn " + esc(k.ngan_han) : ""}${k.trung_dai_han ? " · trung-dài hạn " + esc(k.trung_dai_han) : ""}${k.dien_giai ? `<br><span class="muted small">${esc(k.dien_giai)}</span>` : ""}</li>`).join("");
    const bc = g.bang_chung || {};
    return `<h3>Đánh giá tác động vĩ mô lên doanh nghiệp</h3><p class="note">Phần hỗ trợ đánh giá, không đổi điểm cơ bản hay khuyến nghị. Mức độ ảnh hưởng là tác động lớn hay nhỏ; độ tin cậy là nhận định chắc đến đâu.</p>
      <table class="kv">${hang("Ngắn hạn (1-3 tháng)", esc(g.ngan_han))}${hang("Trung-dài hạn (6-24 tháng)", esc(g.trung_dai_han))}${hang("Mức độ ảnh hưởng", esc(g.muc_do || ""))}${hang("Độ tin cậy", esc(g.do_tin_cay))}
      ${hang("Yếu tố tích cực", li(g.tich_cuc) ? `<ul>${li(g.tich_cuc)}</ul>` : "")}${hang("Yếu tố bất lợi", li(g.bat_loi) ? `<ul>${li(g.bat_loi)}</ul>` : "")}${hang("Điều cần theo dõi", li(g.theo_doi) ? `<ul>${li(g.theo_doi)}</ul>` : "")}
      ${hang("Bằng chứng", esc(`${bc.du_lieu_chinh_thuc || 0} chỉ tiêu chính thức · ${bc.tin_tuc || 0} tin hợp lệ`))}</table>
      ${kenh ? `<h4>Kênh tác động (số do Python lấy từ nguồn chính thức)</h4><ul>${kenh}</ul>` : ""}
      ${g.ket_luan ? `<p><b>Kết luận:</b> ${esc(g.ket_luan)}</p>` : ""}${(g.ghi_chu || []).length ? `<p class="muted small">${esc(g.ghi_chu.join("; "))}</p>` : ""}`;
  };
  const list = (a) => (a && a.length ? `<ul>${a.map((x) => `<li>${item(x)}</li>`).join("")}</ul>` : "");
  const explain = (r, k, title = "Giải thích cho người mới") => (r.explain && r.explain[k] ? `<div class="explain"><div class="h">${title}</div><p>${esc(r.explain[k])}</p></div>` : "");
  const missing = (part) => `<p class="muted">Chưa có dữ liệu phần này (${esc(part)}).</p>`;

  // Dấu hiệu báo trước từ BCTC (thử nghiệm, chưa kiểm chứng): Python tính, chỉ hiển thị, không vào điểm
  const TT_ICON = { Signal: "🔴", Watch: "🟡" };
  function dhBlock(r) {
    const d = r.dau_hieu;
    if (!d) return `<h3>🔎 Dấu hiệu báo trước từ BCTC</h3><p class="muted small">Chưa tính được cho báo cáo này.</p>`;
    const tn = Object.fromEntries((d.thuat_ngu || []).map((g) => [g.ma, g]));
    const kyVn = /^\d{4}Q[1-4]$/.test(d.ky || "") ? `Q${d.ky.slice(-1)}/${d.ky.slice(0, 4)}` : (d.ky || "");
    const row = (x) => `<li><b>${TT_ICON[x.trang_thai] || ""} ${esc(x.ma)} · ${esc(x.ten)}</b> <span class="muted small">(${esc(x.trang_thai)}${x.muc ? ", mức " + esc(x.muc) : ""})</span>
      ${tn[x.ma] ? `<div class="small muted">${esc(x.ma)} là gì: ${esc(tn[x.ma].la_gi)} Cách tính: ${esc(tn[x.ma].cach_tinh)}</div>` : ""}
      ${(x.vi_sao || []).length ? `<ul>${x.vi_sao.map((v) => `<li class="small">${esc(v)}</li>`).join("")}</ul>` : ""}
      ${x.pham_vi ? `<div class="muted small">Phạm vi: ${esc(x.pham_vi)}</div>` : ""}</li>`;
    const bat = d.bat || [];
    return `<h3>🔎 Dấu hiệu báo trước từ BCTC ${esc(kyVn)}</h3>
      <p class="note">${esc(d.nhan)}. ${esc(d.khong_anh_huong || "")} Nhóm ${esc(d.ten_nhom || "")}: đã xét ${esc(d.so_dau_hieu_da_xet)} dấu hiệu${d.ghi_chu_nhom ? ". " + esc(d.ghi_chu_nhom.replace(/\.+$/, "")) : ""}.</p>
      ${bat.length ? `<ul class="dh">${bat.map(row).join("")}</ul>` : '<p class="muted">Không có dấu hiệu nào bật ở kỳ này.</p>'}
      ${(d.theo_doi_rieng || []).length ? `<h4>Theo dõi riêng (không bật dấu hiệu)</h4><ul>${d.theo_doi_rieng.map((t) => `<li class="small">${esc(t)}</li>`).join("")}</ul>` : ""}
      ${(d.ghi_chu || []).length ? `<h4>Ghi chú biến động lớn</h4><ul>${d.ghi_chu.map((g) => `<li class="small">${esc((g.vi_sao || []).join("; "))}</li>`).join("")}</ul>` : ""}
      ${(d.du_lieu_lech || []).length ? `<p class="note">⚙️ Kiểm dữ liệu chưa khớp: ${esc(d.du_lieu_lech.join("; "))}</p>` : ""}
      ${(d.thuat_ngu || []).length ? `<details><summary>Thuật ngữ: mỗi mã là gì, tính thế nào</summary><dl class="gloss">${d.thuat_ngu.map((g) => `<dt>${esc(g.ma)}</dt><dd>${esc(g.la_gi)}<br><span class="muted small">Cách tính: ${esc(g.cach_tinh)}</span></dd>`).join("")}</dl></details>` : ""}
      <p class="muted small">Công thức ${esc(d.phien_ban_cong_thuc || "")} · cấu hình ${esc(d.phien_ban_cau_hinh || "")}</p>`;
  }

  // Diễn giải từ viết tắt có trong tab đang xem (Anh yêu cầu 09/12: ký hiệu nào cũng phải có diễn giải)
  function vtBox(r, _p, html) {
    const tmp = document.createElement("div"); tmp.innerHTML = html;
    const txt = tmp.textContent || "";
    const re_ = (k) => new RegExp("(^|[^\\p{L}\\p{N}/])" + k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?![\\p{L}\\p{N}/])", "u");
    const co = (r.viet_tat || []).filter((v) => re_(v.tu).test(txt));
    if (!co.length) return "";
    return `<details class="vt" open><summary>Giải thích từ viết tắt trong mục này</summary><dl class="gloss">${co.map((v) => `<dt>${esc(v.tu)}</dt><dd>${esc(v.ten)}${v.nghia ? `: ${esc(v.nghia)}` : ""}</dd>`).join("")}</dl></details>`;
  }

  function render(r) {
    const p = r.price || {}; const rec = r.recommendation; const pl = r.plan;
    const ch = p.change_pct; const cls = ch > 0 ? "up" : ch < 0 ? "down" : "";
    const counts = ["xanh", "vang", "do"].map((m) => `<span>${ICON[m]} ${r.lights.filter((l) => l.muc === m).length} ${LABEL[m]}</span>`).join("");
    const entry = Array.isArray(pl.entry) ? pl.entry.map((x) => fmt(x)).join(" – ") : "–";
    const tp = Array.isArray(pl.tp) ? pl.tp.map((x) => fmt(x)).join(" / ") : fmt(pl.tp);
    const plan = pl.co_diem_mua
      ? `<div class="tiles"><div class="tile"><div class="k">🟢 Vùng mua</div><div class="v">${entry}</div></div>
         <div class="tile"><div class="k">🔴 Cắt lỗ</div><div class="v">${fmt(pl.sl)}${pl.sl_pct ? ` <span class="small muted">-${fmt(pl.sl_pct, 1)}%</span>` : ""}</div></div>
         <div class="tile"><div class="k">🟡 Chốt lời</div><div class="v">${tp}</div></div>
         <div class="tile"><div class="k">Lãi/Lỗ kỳ vọng</div><div class="v">${pl.rr ? "1:" + fmt(pl.rr, 1) : "–"}</div></div></div>`
      : `<div class="tiles"><div class="tile"><div class="k">⏸ Điểm mua</div><div class="v">Chưa có</div></div>
         <div class="tile"><div class="k">Mốc kỹ thuật (SL tham khảo)</div><div class="v">${fmt(pl.sl)}</div></div></div>
         <p class="note">Hệ thống chỉ cho mua khi cắt lỗ ≤7% và lãi kỳ vọng gấp ≥2 lần lỗ.</p>`;
    const dh = rec.trung_dai_han;
    const tabs = [["tom_tat", "Tóm tắt"], ["co_ban", "Cơ bản"], ["vi_mo", "Vĩ mô"], ["ky_thuat", "Kỹ thuật"], ["dien_giai", r.explain ? "Kế hoạch & rủi ro" : "Chuyên sâu"]];
    $("result").innerHTML = `
      <section class="card">
        <div class="hero"><div><div class="sym">${esc(r.symbol)}</div><div class="muted small">${esc(r.name || "")}</div>
          <div class="muted small">${esc(r.exchange || "")} · ${esc(r.nganh || "")}</div></div>
          <div class="price"><div class="v">${fmt(p.close)}</div><div class="${cls}">${ch > 0 ? "▲" : ch < 0 ? "▼" : ""} ${fmt(ch)}%</div>
          <div class="muted small">nghìn đồng · ${esc(p.date || "")}</div></div></div>
        <div class="rec ${rec.muc}"><div class="small muted">⚡ Ngắn hạn (vài tuần đến 3 tháng) · kỹ thuật, dòng tiền</div>
          <div class="act">${ICON[rec.muc]} ${esc(rec.hanh_dong)} <span class="small muted">tỷ trọng ${esc(rec.ty_trong)}</span></div>
          ${list(rec.ly_do)}${rec.ngan_han && rec.ngan_han.lo_ghi_chu ? `<p class="note">💰 ${esc(rec.ngan_han.lo_ghi_chu)}</p>` : ""}</div>
        ${dh ? `<div class="rec ${dh.muc}"><div class="small muted">🏛 Trung-dài hạn (${esc(dh.ky_han || "6-24 tháng")}) · FA, định giá, ngành</div>
          <div class="act">${ICON[dh.muc]} ${esc(dh.hanh_dong)}</div>${list(dh.ly_do)}
          ${(dh.dieu_kien_ra_soat || dh.dieu_kien_thoat || []).length ? `<div class="small muted">Rà soát luận điểm nếu sau này xảy ra (mục 🔴 là đang có; kỹ thuật chỉ là cảnh báo):</div>${list(dh.dieu_kien_ra_soat || dh.dieu_kien_thoat)}` : ""}
          ${(dh.ghi_chu || []).length ? `<div class="small muted">Ghi chú:</div>${list(dh.ghi_chu)}` : ""}</div>` : ""}
        ${plan}
        ${rec.nguoi_dang_giu ? `<p class="note">👤 ${esc(rec.nguoi_dang_giu)}</p>` : ""}
        <div class="counts">${counts}</div>
        <div class="warnbar">⚠️ <b>Không phải khuyến nghị đầu tư.</b> Chỉ để tham khảo, học cách đọc cổ phiếu.</div>
        <div class="meta"><span class="chip">${r.mode === "deep" ? "Chuyên sâu" : "Báo cáo nhanh"}</span>
          <span class="chip">Lúc ${esc(r.generated_at || "")}</span>${r.cached ? '<span class="chip">Đã có sẵn trong ngày</span>' : ""}${r.price && r.price.date ? `<span class="chip">Giá phiên ${esc(r.price.date)}</span>` : ""}
          ${r.cost_usd !== undefined ? `<span class="chip">Chi phí AI ~${fmt(r.cost_usd, 3)} USD</span>` : ""}</div>
        ${r.outdated ? `<p class="note">⚠️ ${esc(r.outdated_note || "Báo cáo làm trên dữ liệu phiên trước.")}</p>` : ""}
        ${r.missing && r.missing.length ? `<p class="note">Thiếu: ${esc(r.missing.join("; "))}</p>` : ""}
      </section>
      <nav class="tabs" role="tablist">${tabs.map(([k, t], i) => `<button role="tab" data-tab="${k}" aria-selected="${i === 0}">${t}</button>`).join("")}</nav>
      <section class="panel" id="panel"></section>`;
    const panels = {
      tom_tat: () => `${explain(r, "tong_quan", "Vì sao ra khuyến nghị này")}<h2>Báo cáo CIO</h2><div class="summary">${r.summary_html}</div>`,
      co_ban: () => {
        const fa = r.fa || {};
        return `${explain(r, "co_ban")}<h2>Sức khỏe tài chính & định giá</h2>${lightsOf(r, "co_ban")}
          ${fa.loi && !fa.diem_bctc ? missing(fa.loi) : `${(fa.tieu_chi || []).length ? `<h3>Python chấm (${esc(fa.diem_bctc)}/10 · ${esc(fa.dinh_gia || "")} · lợi nhuận ${esc(fa.chat_luong_loi_nhuan || "")})</h3><ul>${fa.tieu_chi.map((t) => `<li>${t.diem > 0 ? "➕" : "➖"} ${esc(t.ten)}: ${esc(t.so_lieu)}</li>`).join("")}</ul>` : ""}${(fa.bat_thuong || []).length ? `<h3>Quý bất thường</h3>${list(fa.bat_thuong)}` : ""}<h3>Điểm mạnh</h3>${list(fa.diem_manh) || '<p class="muted">Không có</p>'}<h3>Cờ đỏ nặng</h3>${list(fa.co_do) || '<p class="muted">Không có</p>'}${(fa.tieu_chi_bi_tru || []).length ? `<h3>Điểm trừ</h3>${list(fa.tieu_chi_bi_tru)}` : ""}${(fa.luu_y_sat_nguong || []).length ? `<h3>Sát ngưỡng</h3>${list(fa.luu_y_sat_nguong)}` : ""}<p class="note">${esc(fa.tom_tat || "")}</p>`}
          ${dhBlock(r)}
          <h3>Lợi nhuận sau thuế theo quý (tỷ đồng)</h3><div class="chart" id="ch-npat"></div>
          <h3>Doanh thu theo quý (tỷ đồng)</h3><div class="chart" id="ch-rev"></div>
          <details><summary>Xem bảng số liệu</summary><div class="tablewrap">${qTable(r.quarters)}</div></details>`;
      },
      vi_mo: () => {
        const m = r.macro || {};
        return `${explain(r, "vi_mo")}<h2>Vĩ mô & ngành</h2>${lightsOf(r, "vi_mo")}
          ${m.loi ? missing(m.loi) : `${danhGia(m.danh_gia_tac_dong)}${soLieu(m.so_lieu_chinh_thuc)}<h3>Yếu tố chính</h3>${list(m.yeu_to) || '<p class="muted">Chưa có yếu tố có bằng chứng.</p>'}${(m.bien_so_nganh || []).length ? `<h3>Biến số ngành cần theo dõi</h3><p class="note">${esc(m.bien_so_nganh_ghi_chu || "chưa có tin kiểm chứng")}</p>${list(m.bien_so_nganh)}` : ""}${m.do_tin_cay ? `<p class="note">Độ tin cậy: ${esc(m.do_tin_cay)}</p>` : ""}<h3>Tin đáng chú ý</h3>${list(m.tin_chinh) || '<p class="muted">Không tìm được tin mới có ngày rõ ràng.</p>'}${(m.tin_dn || []).length ? `<h3>Tin doanh nghiệp</h3>${list(m.tin_dn)}` : ""}<h3>Rủi ro</h3><p>${esc(m.rui_ro || "")}</p>`}`;
      },
      ky_thuat: () => {
        const t = r.ta || {};
        return `${explain(r, "ky_thuat")}<h2>Kỹ thuật</h2><div class="chart" id="ch-price"></div>
          <div class="legend"><span><i class="c1"></i>Giá đóng cửa</span><span><i class="c2"></i>EMA9</span><span><i class="c3"></i>WMA45</span>
          ${pl.co_diem_mua ? '<span><i class="ent"></i>Vùng mua</span><span><i class="tp"></i>Chốt lời</span>' : ""}<span><i class="sl"></i>Cắt lỗ</span><span><i class="sr"></i>Hỗ trợ/kháng cự</span></div>
          ${lightsOf(r, "ky_thuat")}${t.loi ? missing(t.loi) : `<p>${esc(t.tin_hieu || "")}</p>`}`;
      },
      dien_giai: () => r.explain
        ? `${explain(r, "ke_hoach", "Kế hoạch hành động")}${explain(r, "rui_ro", "Rủi ro và dấu hiệu nhận định sai")}
           ${(r.explain.thuat_ngu || []).length ? `<h3>Thuật ngữ</h3><dl class="gloss">${r.explain.thuat_ngu.map((g) => `<dt>${esc(g.tu)}</dt><dd>${esc(g.nghia)}</dd>`).join("")}</dl>` : ""}`
        : `<div class="upsell"><p>Bản chuyên sâu thêm phần diễn giải dễ hiểu cho từng tab, kế hoạch hành động, rủi ro và thuật ngữ.</p>
           <button class="primary" id="go-deep">🔎 Xem bản chuyên sâu ${esc(r.symbol)}</button></div>`,
    };
    const show = (k) => {
      document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === k)));
      $("panel").innerHTML = panels[k]() + vtBox(r, $("panel"), panels[k]());
      if (k === "co_ban") { bars($("ch-npat"), r.quarters, "net_profit"); bars($("ch-rev"), r.quarters, "revenue"); }
      if (k === "ky_thuat") priceChart($("ch-price"), r);
      const gd = $("go-deep");
      if (gd) gd.addEventListener("click", () => { $("sym").value = r.symbol; document.querySelector('#search button[data-mode="deep"]').click(); window.scrollTo({ top: 0, behavior: "smooth" }); });
    };
    document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
    const card = document.querySelector("#result section.card");
    if (card) card.insertAdjacentHTML("beforeend", vtBox(r, null, card.innerHTML));
    show("tom_tat");
    $("result").hidden = false;
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function qTable(q) {
    if (!q || !q.length) return '<p class="muted">Không có dữ liệu.</p>';
    return `<table><thead><tr><th>Quý</th><th>Doanh thu</th><th>LNST</th><th>LNST YoY</th><th>Biên gộp</th><th>CFO</th></tr></thead><tbody>
      ${q.map((x) => `<tr><td>${esc(x.q)}</td><td>${fmt(x.revenue, 0)}</td><td>${fmt(x.net_profit, 0)}</td><td>${x.npat_yoy == null ? "–" : fmt(x.npat_yoy, 1) + "%"}</td><td>${x.gm_pct == null ? "–" : fmt(x.gm_pct, 1) + "%"}</td><td>${fmt(x.cfo, 0)}</td></tr>`).join("")}</tbody></table>`;
  }

  // ------------------------------------------------------------ biểu đồ SVG (không thư viện ngoài)
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
  function tipAt(box, x, y, html) {
    let t = box.querySelector(".tip"); if (!t) { t = document.createElement("div"); t.className = "tip"; box.appendChild(t); }
    t.innerHTML = html; t.hidden = false;
    const w = box.clientWidth; t.style.left = Math.min(Math.max(x, 70), w - 70) + "px"; t.style.top = y + "px";
  }
  const hideTip = (box) => { const t = box.querySelector(".tip"); if (t) t.hidden = true; };

  function bars(box, rows, key) {
    const data = (rows || []).filter((x) => x[key] !== null && x[key] !== undefined);
    if (!data.length) { box.innerHTML = '<p class="muted small">Không có dữ liệu.</p>'; return; }
    const W = 340, H = 150, L = 6, R = 6, T = 16, B = 22;
    const vals = data.map((x) => x[key]); const mx = Math.max(0, ...vals), mn = Math.min(0, ...vals);
    const y = (v) => T + (mx - v) / (mx - mn || 1) * (H - T - B);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": key === "revenue" ? "Doanh thu theo quý" : "Lợi nhuận theo quý" }, null);
    const bw = (W - L - R) / data.length;
    el("line", { x1: L, x2: W - R, y1: y(0), y2: y(0), class: "gridline" }, svg);
    data.forEach((d, i) => {
      const v = d[key]; const x = L + i * bw + bw * 0.18; const w = bw * 0.64;
      const top = Math.min(y(v), y(0)), h = Math.max(1, Math.abs(y(v) - y(0)));
      el("rect", { x, y: top, width: w, height: h, rx: 4, class: "bar " + (v < 0 ? "fneg" : "f1") }, svg);
      if (i === data.length - 1 || i === 0) { const t = el("text", { x: x + w / 2, y: v < 0 ? top + h + 11 : top - 4, "text-anchor": "middle", class: "lbl" }, svg); t.textContent = fmt(v, 0); }
      const a = el("text", { x: x + w / 2, y: H - 6, "text-anchor": "middle", class: "axis" }, svg); a.textContent = d.q.replace(/^20/, "");
      const hit = el("rect", { x: L + i * bw, y: 0, width: bw, height: H, class: "hit" }, svg);
      const on = () => tipAt(box, (x + w / 2) / W * box.clientWidth, top / H * box.clientWidth * H / W,
        `<b>${esc(d.q)}</b><br>${key === "revenue" ? "Doanh thu" : "LNST"}: ${fmt(v, 0)} tỷ${key === "net_profit" && d.npat_yoy != null ? `<br>So cùng kỳ: ${fmt(d.npat_yoy, 1)}%` : ""}`);
      hit.addEventListener("pointerenter", on); hit.addEventListener("click", on);
    });
    svg.addEventListener("pointerleave", (ev) => { if (ev.pointerType !== "touch") hideTip(box); });
    box.innerHTML = ""; box.appendChild(svg);
  }

  function priceChart(box, r) {
    const s = (r.chart && r.chart.series) || [];
    if (s.length < 5) { box.innerHTML = '<p class="muted small">Chưa có chuỗi giá để vẽ (sẽ có ở báo cáo mới).</p>'; return; }
    const W = 340, H = 220, L = 4, R = 40, T = 10, B = 20;
    const pl = r.plan; const lv = [];
    const ent = pl.co_diem_mua && Array.isArray(pl.entry) ? pl.entry : null;
    const vals = s.flatMap((p) => [p[1], p[2], p[3]]).filter((v) => v != null);
    let mn = Math.min(...vals), mx = Math.max(...vals);
    const near = (v) => v != null && v > mn * 0.85 && v < mx * 1.15;
    if (near(pl.sl)) lv.push(pl.sl); if (ent) lv.push(...ent);
    if (pl.co_diem_mua && Array.isArray(pl.tp)) lv.push(...pl.tp.filter(near));
    mn = Math.min(mn, ...lv); mx = Math.max(mx, ...lv); const pad = (mx - mn) * 0.06; mn -= pad; mx += pad;
    const x = (i) => L + i / (s.length - 1) * (W - L - R); const y = (v) => T + (mx - v) / (mx - mn) * (H - T - B);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Biểu đồ giá 120 phiên với EMA9, WMA45" }, null);
    for (let k = 0; k <= 3; k++) { const v = mn + (mx - mn) * k / 3; el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "gridline" }, svg); const t = el("text", { x: W - R + 4, y: y(v) + 3, class: "axis" }, svg); t.textContent = fmt(v, 1); }
    [0, Math.floor(s.length / 2), s.length - 1].forEach((i) => { const t = el("text", { x: x(i), y: H - 5, "text-anchor": i === 0 ? "start" : i === s.length - 1 ? "end" : "middle", class: "axis" }, svg); t.textContent = s[i][0].slice(5).split("-").reverse().join("/"); });
    if (ent) el("rect", { x: L, width: W - L - R, y: y(Math.max(...ent)), height: Math.max(2, y(Math.min(...ent)) - y(Math.max(...ent))), class: "band" }, svg);
    const hline = (v, cls, tcls, label) => { if (v == null || v < mn || v > mx) return; el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: cls }, svg); const t = el("text", { x: L + 2, y: y(v) - 3, class: "lbl " + tcls }, svg); t.textContent = label + " " + fmt(v); };
    ((r.chart.support || []).slice(0, 2)).forEach((v) => hline(v, "ln-sr", "tx-sr", "HT"));
    ((r.chart.resistance || []).slice(0, 2)).forEach((v) => hline(v, "ln-sr", "tx-sr", "KC"));
    hline(pl.sl, "ln-sl", "tx-sl", "Cắt lỗ");
    if (pl.co_diem_mua && Array.isArray(pl.tp)) pl.tp.forEach((v, i) => hline(v, "ln-tp", "tx-tp", "TP" + (i + 1)));
    const path = (col, cls) => { let d = ""; s.forEach((p, i) => { if (p[col] == null) return; d += (d ? "L" : "M") + x(i).toFixed(1) + " " + y(p[col]).toFixed(1); }); el("path", { d, fill: "none", "stroke-width": col === 1 ? 2 : 1.5, "stroke-linejoin": "round", class: cls }, svg); };
    path(3, "c3"); path(2, "c2"); path(1, "c1");
    const lastY = y(s[s.length - 1][1]); const lt = el("text", { x: W - R + 4, y: lastY + 3, class: "lbl t1" }, svg); lt.textContent = fmt(s[s.length - 1][1]);
    // lớp di tay: đường dọc + chấm + chú thích
    const cross = el("line", { y1: T, y2: H - B, class: "cross", visibility: "hidden" }, svg);
    const dots = [1, 2, 3].map((c) => el("circle", { r: 4, class: "hdot c" + c, visibility: "hidden" }, svg));
    const hit = el("rect", { x: L, y: 0, width: W - L - R, height: H, class: "hit" }, svg);
    const move = (ev) => {
      const b = svg.getBoundingClientRect(); const px = (ev.clientX - b.left) / b.width * W;
      const i = Math.max(0, Math.min(s.length - 1, Math.round((px - L) / (W - L - R) * (s.length - 1)))); const p = s[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      dots.forEach((dt, k) => { const v = p[k + 1]; if (v == null) { dt.setAttribute("visibility", "hidden"); return; } dt.setAttribute("cx", x(i)); dt.setAttribute("cy", y(v)); dt.setAttribute("visibility", "visible"); });
      tipAt(box, x(i) / W * b.width, y(p[1]) / H * b.height, `<b>${esc(p[0].split("-").reverse().join("/"))}</b><br>Giá: ${fmt(p[1])}<br>EMA9: ${fmt(p[2])} · WMA45: ${fmt(p[3])}<br>KL: ${fmt(p[4], 0)}`);
    };
    hit.addEventListener("pointermove", move); hit.addEventListener("pointerdown", move);
    svg.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "touch") return; hideTip(box); cross.setAttribute("visibility", "hidden"); dots.forEach((d) => d.setAttribute("visibility", "hidden")); });
    box.innerHTML = ""; box.appendChild(svg);
  }

  // ------------------------------------------------------------ khởi động
  call("/web/api/config").then(({ body }) => {
    if (body.disclaimer) $("disc").textContent = body.disclaimer;
    if (body.data_note) $("datanote").textContent = body.data_note;
    if (!body.enabled) { $("gate").hidden = false; $("gate-msg").textContent = "Webapp chưa được bật trên máy chủ."; return; }
    if (code) enter(); else showGate("");
  }).catch(() => showGate("Không kết nối được máy chủ, thử tải lại trang."));
})();
