/* ✨ELISHA ACADEMY v25.0 — Dynamic Per-Order QR Payment Studio + 60fps Auto-Unlock Animation + AI Help & Support */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _apCfg = null;
  let _activeOrder = null;
  let _pollTimer = null;
  let _ttlTimer = null;
  let _rzpScriptLoaded = false;
  let _celebratingOrderId = "";

  let _supOpen = false;
  let _supCategory = "General";
  let _supTicket = null;
  let _supMsgs = [];
  let _supBusy = false;

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 3000);
  }

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (tg && tg.initData) {
      headers["X-Telegram-Init-Data"] = tg.initData;
    } else {
      const qs = new URLSearchParams(window.location.search);
      if (qs.get("dev_uid")) headers["X-Dev-User-Id"] = qs.get("dev_uid");
      if (qs.get("owner_key")) headers["X-Owner-Key"] = qs.get("owner_key");
    }
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers,
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function loadRazorpaySdk() {
    return new Promise((resolve) => {
      if (_rzpScriptLoaded && window.Razorpay) { resolve(true); return; }
      const s = document.createElement("script");
      s.src = "https://checkout.razorpay.com/v1/checkout.js";
      s.async = true;
      s.onload = () => { _rzpScriptLoaded = true; resolve(true); };
      s.onerror = () => resolve(false);
      document.head.appendChild(s);
    });
  }

  function stopTimers() {
    if (_pollTimer) { clearInterval(_pollTimer); _pollTimer = null; }
    if (_ttlTimer) { clearInterval(_ttlTimer); _ttlTimer = null; }
  }

  function formatMMSS(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }

  function parseCheckoutContextFromModal(modalCard) {
    const txt = modalCard.textContent || "";
    const mAmt = txt.match(/₹\s*(\d+(?:\.\d{1,2})?)/);
    const amount = mAmt ? parseFloat(mAmt[1]) : 49;
    const low = txt.toLowerCase();
    let targetType = "practice_pass", targetId = "practice_pass", title = "Practice Pass (30 Days)";
    const h = modalCard.querySelector("h2, h3, .section-title, .bold");
    const htxt = h ? (h.textContent || "").trim() : "";

    if (low.includes("pdf") || low.includes("notes") || low.includes("store")) {
      targetType = "pdf"; title = htxt || "Study PDF";
      targetId = title.toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 40) || "pdf";
    } else if (low.includes("mock") || low.includes("test") || low.includes("aits")) {
      targetType = "test"; title = htxt || "NEET Mock Test";
      targetId = title.toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 40) || "test";
    } else if (low.includes("avatar") || low.includes("scholar") || low.includes("doctor") || low.includes("phoenix") || low.includes("owl") || low.includes("samurai")) {
      targetType = "avatar"; title = htxt || "Exclusive Avatar";
      targetId = title.toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 40) || "avatar";
    }
    return { amount, targetType, targetId, title };
  }

  function saveQrSvgAsPng(qrSrc, orderId) {
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement("canvas");
      cv.width = 640; cv.height = 640;
      const ctx = cv.getContext("2d");
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, 640, 640);
      ctx.drawImage(img, 0, 0, 640, 640);
      const a = document.createElement("a");
      a.href = cv.toDataURL("image/png");
      a.download = `ELISHA_QR_${orderId}.png`;
      document.body.appendChild(a); a.click(); a.remove();
      toast("⬇️ QR Image saved! Scan from GPay / PhonePe / Paytm.");
    };
    img.onerror = () => toast("Could not save QR image.");
    img.src = qrSrc;
  }

  function launchAutoUnlockCelebration(order) {
    const oid = (order && order.order_id) || "done";
    if (_celebratingOrderId === oid) return;
    _celebratingOrderId = oid;
    stopTimers();

    const m = $("modal-root");
    if (m) { m.classList.add("hidden"); m.innerHTML = ""; }

    $("v25-unlock-celebration")?.remove();
    const cel = document.createElement("div");
    cel.id = "v25-unlock-celebration";

    const colors = ["#10b981", "#06b6d4", "#6366f1", "#f59e0b", "#ec4899", "#fde047"];
    let confettiHtml = "";
    for (let i = 0; i < 42; i++) {
      const left = Math.round(Math.random() * 100);
      const dx = Math.round((Math.random() - 0.5) * 220);
      const dur = (1.6 + Math.random() * 1.1).toFixed(2);
      const delay = (Math.random() * 0.35).toFixed(2);
      confettiHtml += `<span class="v25-confetti" style="left:${left}%;background:${colors[i % colors.length]};--dx:${dx}px;--dur:${dur}s;--delay:${delay}s"></span>`;
    }

    const itemTitle = (order && order.item_title) || "Practice Pass";
    cel.innerHTML = `
      ${confettiHtml}
      <div class="v25-cel-card">
        <div class="v25-check-ring">
          <svg class="v25-check-svg" viewBox="0 0 52 52">
            <circle class="v25-check-circle" cx="26" cy="26" r="24"/>
            <path class="v25-check-mark" d="M14 27 l8 8 l16 -16"/>
          </svg>
        </div>
        <div style="font-size:11.5px;font-weight:900;letter-spacing:1.1px;color:#34d399;text-transform:uppercase">✨ PAYMENT VERIFIED</div>
        <div style="font-size:22px;font-weight:900;line-height:1.2">Access Unlocked!</div>
        <div style="font-size:13.5px;color:#cbd5e1;line-height:1.45">
          <b>${esc(itemTitle)}</b> is now active on your account.<br/>
          <span style="font-size:11.5px;color:#94a3b8">Order ${esc(oid)} · Entering unlocked app automatically...</span>
        </div>
        <div class="v25-cel-prog"><div class="v25-cel-prog-fill"></div></div>
      </div>`;

    document.body.appendChild(cel);
    try { if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred("success"); } catch (_) {}

    if (typeof window.__ELISHA_GET_BOOT__ === "function") {
      window.__ELISHA_GET_BOOT__(true).catch(() => {});
    }
    setTimeout(() => {
      cel.classList.add("leaving");
      setTimeout(() => { cel.remove(); window.location.reload(); }, 340);
    }, 2250);
  }

  function hideLegacyQrAndUtrControls(modalCard) {
    Array.from(modalCard.querySelectorAll("button")).forEach((b) => {
      if (b.closest("#v25-dyn-wrap")) return;
      const t = (b.textContent || "").trim();
      if (/^verify\s*→?$|submit\s*utr|verify\s*utr|save\s*qr\s*image/i.test(t)) {
        b.style.display = "none";
      }
    });

    Array.from(modalCard.querySelectorAll("input")).forEach((inp) => {
      if (inp.closest("#v25-dyn-wrap")) return;
      const ph = (inp.placeholder || "").toLowerCase();
      const id = (inp.id || "").toLowerCase();
      if (ph.includes("utr") || ph.includes("12-digit") || ph.includes("transaction") || id.includes("utr")) {
        const parent = inp.parentElement;
        if (parent && parent !== modalCard && !parent.querySelector("details") && parent.querySelectorAll("input").length === 1) {
          parent.style.display = "none";
        } else {
          inp.style.display = "none";
        }
      }
    });

    Array.from(modalCard.querySelectorAll("img, canvas, svg")).forEach((el) => {
      if (el.closest("#v25-dyn-wrap")) return;
      const rect = el.getBoundingClientRect();
      if (rect.width >= 100 && rect.height >= 100) {
        const box = el.closest(".ck-qr-wrap, .ck-qr-box, .qr-box, .card, div");
        if (box && box !== modalCard && !box.querySelector("#v25-dyn-wrap") && !box.querySelector("details")) {
          box.style.display = "none";
        } else {
          el.style.display = "none";
        }
      }
    });

    Array.from(modalCard.querySelectorAll("div, p, span, small, section")).forEach((el) => {
      if (el.closest("#v25-dyn-wrap") || el.querySelector("#v25-dyn-wrap") || el.closest("details")) return;
      const t = (el.textContent || "").trim();
      if (el.children.length === 0 && (/scan\s*&\s*pay|amount\s*₹.*auto-locked|12-digit\s*utr|enter.*utr|bhim\s*upi|^gpay$|^phonepe$|^paytm$/i.test(t))) {
        const outerCard = el.closest(".card, .ck-box, .upi-box, .qr-card");
        if (outerCard && outerCard !== modalCard && !outerCard.querySelector("#v25-dyn-wrap") && !outerCard.querySelector("details") && !/stars/i.test(outerCard.textContent || "")) {
          outerCard.style.display = "none";
        } else {
          el.style.display = "none";
        }
      }
    });
  }

  async function enhancePaymentModalToZeroUtr() {
    const m = $("modal-root");
    if (!m || m.classList.contains("hidden")) {
      stopTimers();
      return;
    }
    const modalCard = m.querySelector(".modal-card") || m;
    if (modalCard.querySelector("#v25-dyn-wrap")) {
      hideLegacyQrAndUtrControls(modalCard);
      return;
    }

    const hasLegacyCheckout =
      !!Array.from(modalCard.querySelectorAll("input")).find((i) => /utr|12-digit|transaction/i.test((i.placeholder || "") + (i.id || ""))) ||
      /scan\s*&\s*pay|auto-locked/i.test(modalCard.textContent || "");
    if (!hasLegacyCheckout) return;

    const ctx = parseCheckoutContextFromModal(modalCard);
    hideLegacyQrAndUtrControls(modalCard);

    const wrap = document.createElement("div");
    wrap.id = "v25-dyn-wrap";
    wrap.className = "v25-dyn-wrap";

    const couponDetails = modalCard.querySelector("details");
    if (couponDetails && couponDetails.parentElement) {
      couponDetails.parentElement.insertBefore(wrap, couponDetails);
    } else {
      modalCard.appendChild(wrap);
    }

    async function spawnFreshDynamicOrder() {
      stopTimers();
      wrap.innerHTML = `
        <div class="v25-qr-card">
          <div class="spinner" style="margin:26px auto 6px"></div>
          <div class="bold small">Generating Fresh Unique Payment QR...</div>
          <div class="xs muted">Locking unique order reference &amp; exact amount</div>
        </div>`;

      try {
        if (!_apCfg) _apCfg = await api("/api/v24/pay/config");
        const order = await api("/api/v24/pay/create_order", {
          method: "POST",
          body: {
            target_type: ctx.targetType,
            target_id: ctx.targetId,
            item_title: ctx.title,
            amount_inr: ctx.amount,
          },
        });
        _activeOrder = order;
        if (!$("v25-dyn-wrap")) return;

        const isRzp = order.gateway === "razorpay" && order.razorpay_key_id && order.razorpay_order_id;
        const amtDisp = order.payable_display || `₹${order.payable_amount_inr}`;
        let remSec = Number(order.expires_in_seconds || 300);

        if (isRzp) {
          wrap.innerHTML = `
            <div class="v24-autopay-box" style="margin-top:0">
              <div class="v24-ap-head">
                <div class="bold small">🏦 Instant Bank-Verified Checkout</div>
                <span class="v24-ap-pill">RAZORPAY AUTO</span>
              </div>
              <div class="xs muted" style="line-height:1.5">
                Pay <b>${esc(amtDisp)}</b> via GPay, PhonePe, Paytm or any UPI app — access unlocks automatically with animation in 1 second!
              </div>
              <button type="button" class="v24-ap-btn rzp" id="v25-pay-go">⚡ Pay ${esc(amtDisp)} Instantly</button>
              <div class="v24-ap-status" id="v25-st-msg">Order <b>${esc(order.order_id)}</b> · Zero UTR Required</div>
            </div>`;
        } else {
          const qrSrc = order.qr_data_url || order.qr_url || "";
          wrap.innerHTML = `
            <div class="v25-qr-card">
              <div class="v25-qr-top">
                <span class="v25-amt-badge">💳 Scan &amp; Pay ${esc(amtDisp)}</span>
                <span class="v25-ttl-pill" id="v25-ttl-pill">⏱ ${formatMMSS(remSec)}</span>
              </div>

              ${qrSrc ? `
                <div class="v25-qr-frame">
                  <div class="v25-qr-frame-inner" id="v25-qr-box">
                    <img src="${esc(qrSrc)}" alt="UPI Payment QR" id="v25-qr-img" />
                  </div>
                </div>
                <div class="v25-qr-btns">
                  <button type="button" class="v25-qr-subbtn" id="v25-save-qr">⬇️ Save QR</button>
                  <button type="button" class="v25-qr-subbtn" id="v25-new-qr">🔄 New QR</button>
                </div>
              ` : `
                <div class="v24-ap-status warn" style="padding:12px">
                  ⚠️ UPI ID set nahi hai. Owner Studio → Payments me apna UPI ID save karein.
                </div>
              `}

              <button type="button" class="v24-ap-btn" id="v25-pay-go">✅ I Have Paid ${esc(amtDisp)} — Unlock Now</button>
              <div class="v24-ap-status" id="v25-st-msg">
                GPay · PhonePe · Paytm · BHIM · Order <b>${esc(order.order_id)}</b>
              </div>
            </div>`;
        }

        $("v25-save-qr")?.addEventListener("click", () => saveQrSvgAsPng(order.qr_data_url || order.qr_url, order.order_id));
        $("v25-new-qr")?.addEventListener("click", () => { toast("🔄 Generating fresh dynamic QR..."); spawnFreshDynamicOrder(); });

        if (!isRzp) {
          _ttlTimer = setInterval(() => {
            if (!$("v25-dyn-wrap") || !_activeOrder || _activeOrder.order_id !== order.order_id) { clearInterval(_ttlTimer); return; }
            remSec = Math.max(0, remSec - 1);
            const pill = $("v25-ttl-pill");
            if (pill) { pill.textContent = `⏱ ${formatMMSS(remSec)}`; pill.classList.toggle("urgent", remSec <= 60); }
            if (remSec <= 0) {
              stopTimers();
              const qbox = $("v25-qr-box");
              if (qbox && !qbox.querySelector(".v25-qr-expired-mask")) {
                const mask = document.createElement("div");
                mask.className = "v25-qr-expired-mask";
                mask.innerHTML = `<div style="font-size:24px">⏱️</div><div class="bold small">QR Expired</div><button type="button" class="v25-qr-subbtn" id="v25-exp-regen" style="background:#06b6d4;color:#fff;border:none">🔄 Generate New QR</button>`;
                qbox.appendChild(mask);
                $("v25-exp-regen").onclick = spawnFreshDynamicOrder;
              }
            }
          }, 1000);

          _pollTimer = setInterval(async () => {
            if (!$("v25-dyn-wrap") || !_activeOrder || _activeOrder.order_id !== order.order_id) { stopTimers(); return; }
            try {
              const st = await api(`/api/v24/pay/status/${encodeURIComponent(order.order_id)}`);
              const o = st && st.order;
              if (!o) return;
              if (o.status === "approved") {
                launchAutoUnlockCelebration(o);
              } else if (o.status === "rejected") {
                stopTimers();
                const sm = $("v25-st-msg");
                if (sm) { sm.className = "v24-ap-status warn"; sm.innerHTML = "❌ Payment receive nahi hua. Please valid payment karke <b>🔄 New QR</b> try karein."; }
              }
            } catch (_) {}
          }, 2000);
        }

        $("v25-pay-go").onclick = async () => {
          const btn = $("v25-pay-go");
          const sm = $("v25-st-msg");
          btn.disabled = true;

          if (isRzp) {
            btn.textContent = "⏳ Opening Razorpay UPI...";
            const ok = await loadRazorpaySdk();
            if (!ok || !window.Razorpay) { toast("❌ Could not load Razorpay SDK."); btn.disabled = false; btn.textContent = `⚡ Pay ${amtDisp} Instantly`; return; }
            const rzp = new window.Razorpay({
              key: order.razorpay_key_id,
              amount: Math.round(Number(order.payable_amount_inr) * 100),
              currency: "INR",
              name: "✨ ELISHA ACADEMY",
              description: ctx.title,
              order_id: order.razorpay_order_id,
              handler: async (resp) => {
                if (sm) sm.textContent = "⏳ Verifying bank signature...";
                try {
                  const v = await api("/api/v24/pay/razorpay_verify", {
                    method: "POST",
                    body: { order_id: order.order_id, razorpay_order_id: resp.razorpay_order_id, razorpay_payment_id: resp.razorpay_payment_id, razorpay_signature: resp.razorpay_signature },
                  });
                  launchAutoUnlockCelebration(v.order);
                } catch (err) { toast("❌ " + err.message); btn.disabled = false; btn.textContent = `⚡ Retry Pay ${amtDisp}`; }
              },
              modal: { ondismiss: () => { btn.disabled = false; btn.textContent = `⚡ Pay ${amtDisp} Instantly`; } },
              theme: { color: "#4f46e5" },
            });
            rzp.open();
            return;
          }

          btn.textContent = "🔍 Verifying Real Payment...";
          try {
            const res = await api("/api/v24/pay/auto_confirm", { method: "POST", body: { order_id: order.order_id } });
            if (res.status === "approved") { launchAutoUnlockCelebration(res.order); return; }
            if (res.status === "expired") { toast("⏱️ QR expired — generating a fresh QR!"); spawnFreshDynamicOrder(); return; }
            if (sm) { sm.className = "v24-ap-status warn"; sm.textContent = res.message || "🔍 Checking live UPI credit — screen will unlock automatically!"; }
            btn.disabled = false;
            btn.textContent = `🔄 Re-Check Payment (${amtDisp})`;
          } catch (err) {
            toast("❌ " + err.message);
            btn.disabled = false;
            btn.textContent = `⚡ I Have Paid ${amtDisp} — Verify & Unlock`;
          }
        };
      } catch (err) {
        wrap.innerHTML = `<div class="v24-ap-status warn">⚠️ ${esc(err.message)}</div>`;
      }
    }

    spawnFreshDynamicOrder();
  }

  // ============================================================================
  // PART 2: MEMBER AI-FIRST HELP & SUPPORT DESK (ALL MEMBERS — TG + WEBSITE!)
  // ============================================================================
  function shouldHideHelpFab() {
    const cbt = $("cbt-v21-portal");
    if (cbt && !cbt.classList.contains("hidden")) return true;
    const ov = $("overlay-root");
    if (ov && !ov.classList.contains("hidden")) return true;
    const auth = $("v23-web-auth-overlay");
    if (auth && !auth.classList.contains("hidden")) return true;
    return false;
  }

  function ensureHelpFab() {
    if (window.__ELISHA_SUPPORT_PRO_V61__) return;
    let fab = $("v24-help-fab");
    if (!fab) {
      fab = document.createElement("button");
      fab.id = "v24-help-fab";
      fab.type = "button";
      fab.innerHTML = `<span>💬</span><span>Help &amp; Support</span>`;
      fab.onclick = openSupportModal;
      document.body.appendChild(fab);
    }
    fab.classList.toggle("hidden", shouldHideHelpFab());
  }

  function injectProfileHelpCard() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Subject Mastery")) return;
    if ($("v24-prof-help-card")) return;
    const stack = vr.querySelector(":scope > .stack") || vr.firstElementChild;
    if (!stack) return;

    const card = document.createElement("div");
    card.id = "v24-prof-help-card";
    card.className = "card row-between";
    card.style.flexWrap = "wrap";
    card.style.gap = "10px";
    card.innerHTML = `
      <div>
        <div class="bold small">💬 Help &amp; Support (AI Assistant → Owner)</div>
        <div class="muted xs">Pehle ELISHA AI turant help karega — agar issue important hua toh Owner ko inform kar diya jayega.</div>
      </div>
      <button type="button" class="btn btn-primary btn-sm" id="v24-prof-open-help">💬 Open Help</button>`;
    stack.appendChild(card);
    $("v24-prof-open-help").onclick = openSupportModal;
  }

  async function openSupportModal() {
    // ELISHA_SUPPORT_PRO_V61_DELEGATE
    if (typeof window.__ELISHA_OPEN_SUPPORT_V61__ === "function") { window.__ELISHA_OPEN_SUPPORT_V61__("ai"); return; }
    _supOpen = true;
    drawSupportModal(true);
    try {
      const data = await api("/api/v24/support/session");
      _supTicket = data.ticket || null;
      _supMsgs = data.messages || [];
      if (_supTicket && _supTicket.category) _supCategory = _supTicket.category;
    } catch (_) {}
    drawSupportModal(false);
  }

  function closeSupportModal() {
    _supOpen = false;
    $("v24-support-backdrop")?.classList.add("hidden");
  }

  function drawSupportModal(loading = false) {
    let bd = $("v24-support-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v24-support-backdrop";
      bd.onclick = (e) => { if (e.target === bd) closeSupportModal(); };
      document.body.appendChild(bd);
    }
    bd.classList.remove("hidden");

    const topics = ["General", "Payment / Pass", "Mock Test / CBT", "PDF / Library", "Account / DP", "Bug Report"];
    const isEscalated = !!(_supTicket && Number(_supTicket.escalated_to_owner || 0) === 1);
    const hasUserChatted = _supMsgs.some((m) => m.sender === "user");

    bd.innerHTML = `
      <div class="v24-sup-modal">
        <div class="v24-sup-hdr">
          <div>
            <div class="bold" style="font-size:15px">🤖 ELISHA Help &amp; Support</div>
            <div style="font-size:11px;opacity:0.82">
              ${isEscalated ? "🟠 Escalated to Owner · Priority Support" : "Tier 1: Instant AI Assistant · Escalates to Owner if Important"}
            </div>
          </div>
          <button type="button" id="v24-sup-x" style="border:none;background:rgba(255,255,255,0.14);color:#fff;width:30px;height:30px;border-radius:8px;font-size:15px;cursor:pointer">✕</button>
        </div>

        <div class="v24-sup-topics">
          ${topics.map((tp) => `<button type="button" class="v24-topic-chip ${_supCategory === tp ? "active" : ""}" data-sup-tp="${esc(tp)}">${esc(tp)}</button>`).join("")}
        </div>

        <div class="v24-sup-chat" id="v24-sup-chat">
          ${loading ? `<div class="muted small" style="text-align:center;padding:20px">⏳ Connecting to ELISHA AI Support...</div>` : `
            ${!_supMsgs.length ? `
              <div class="v24-msg ai">
                <div class="v24-msg-who">🤖 ELISHA AI Support</div>
                Namaste! 👋 Main <b>ELISHA AI Support</b> hoon. Aap apna doubt ya issue neeche likhein — main turant solve karunga. Agar koi important ya urgent problem hui (jaise payment/bug), toh main seedha <b>Owner</b> ko inform kar dunga!
              </div>` : ""}
            ${_supMsgs.map((m) => {
              const who = m.sender === "user" ? "You" : (m.sender === "owner" ? "👑 Owner Reply" : (m.sender === "system" ? "" : "🤖 ELISHA AI"));
              return `
                <div class="v24-msg ${esc(m.sender)}">
                  ${who ? `<div class="v24-msg-who">${who}</div>` : ""}
                  ${esc(m.message)}
                </div>`;
            }).join("")}
            ${_supBusy ? `<div class="v24-msg ai"><div class="v24-msg-who">🤖 ELISHA AI</div>Thinking...</div>` : ""}
          `}
        </div>

        ${hasUserChatted && _supTicket && !isEscalated ? `
          <div class="v24-sup-esc-bar">
            <span class="muted">AI se solve nahi hua / bahut urgent hai?</span>
            <button type="button" class="v24-esc-btn" id="v24-sup-esc">🚨 Inform Owner</button>
          </div>` : ""}

        <form class="v24-sup-input-bar" id="v24-sup-form">
          <input type="text" class="v24-sup-input" id="v24-sup-inp" placeholder="Type your question or issue..." autocomplete="off" ${_supBusy ? "disabled" : ""} />
          <button type="submit" class="btn btn-primary btn-sm" ${_supBusy ? "disabled" : ""}>Send</button>
        </form>
      </div>`;

    const chatEl = $("v24-sup-chat");
    if (chatEl) chatEl.scrollTop = chatEl.scrollHeight;

    $("v24-sup-x").onclick = closeSupportModal;
    bd.querySelectorAll("[data-sup-tp]").forEach((b) => {
      b.onclick = () => { _supCategory = b.dataset.supTp; drawSupportModal(false); };
    });

    $("v24-sup-esc")?.addEventListener("click", async () => {
      if (!_supTicket) return;
      const btn = $("v24-sup-esc");
      btn.disabled = true; btn.textContent = "⏳ Informing Owner...";
      try {
        const res = await api("/api/v24/support/escalate", {
          method: "POST",
          body: { ticket_id: _supTicket.id },
        });
        _supTicket = res.ticket;
        _supMsgs = res.messages || [];
        toast("🚨 Owner ko inform kar diya gaya hai!");
        drawSupportModal(false);
      } catch (err) {
        toast("❌ " + err.message);
        drawSupportModal(false);
      }
    });

    $("v24-sup-form").onsubmit = async (e) => {
      e.preventDefault();
      const inp = $("v24-sup-inp");
      const msg = (inp?.value || "").trim();
      if (!msg || _supBusy) return;
      _supMsgs.push({ sender: "user", message: msg });
      _supBusy = true;
      drawSupportModal(false);
      try {
        const res = await api("/api/v24/support/send", {
          method: "POST",
          body: { message: msg, category: _supCategory },
        });
        _supTicket = res.ticket;
        _supMsgs = res.messages || [];
        if (res.just_escalated) toast("🚨 Important issue detected — Owner has been notified!");
      } catch (err) {
        toast("❌ " + err.message);
      } finally {
        _supBusy = false;
        drawSupportModal(false);
        $("v24-sup-inp")?.focus();
      }
    };
  }

  // ============================================================================
  // PART 3: OWNER STUDIO — AUTO-PAY SETTINGS + SUPPORT TICKETS INBOX
  // ============================================================================
  async function mountOwnerAutoPayAndSupportCards() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;

    const btns = Array.from(vr.querySelectorAll("button, .pill, .tab-pill"));
    const isTabSelected = (name) => {
      const b = btns.find((x) => (x.textContent || "").includes(name));
      if (!b) return false;
      if (b.classList.contains("active") || b.classList.contains("btn-primary") || b.getAttribute("aria-selected") === "true") return true;
      const cs = getComputedStyle(b);
      return (cs.color || "").includes("255, 255, 255") && cs.backgroundColor && !cs.backgroundColor.includes("255, 255, 255");
    };

    const stack = vr.querySelector(".stack") || vr;

    // 1) Mount Auto-Pay Control Studio inside Owner Studio -> Payments tab
    if (isTabSelected("Payments") && !$("v24-owner-autopay-card")) {
      const card = document.createElement("div");
      card.id = "v24-owner-autopay-card";
      card.className = "v24-own-card";
      card.innerHTML = `<div class="muted xs">⏳ Loading Automatic Zero-UTR Payment settings...</div>`;
      const firstCard = Array.from(stack.children).find((el) => el.classList && el.classList.contains("card"));
      if (firstCard) stack.insertBefore(card, firstCard);
      else stack.appendChild(card);

      async function drawAutoPayOwner() {
        try {
          const [cfg, ordRes] = await Promise.all([
            api("/api/owner/v24/autopay/config"),
            api("/api/owner/v24/autopay/orders"),
          ]);
          const orders = (ordRes && ordRes.orders) || [];
          if (!$("v24-owner-autopay-card")) return;

          card.innerHTML = `
            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <div>
                <div class="bold" style="font-size:15px">⚡ Automatic Zero-UTR Payment Studio</div>
                <div class="muted xs">Active Mode: <b>${esc(cfg.mode_label)}</b> · Owner gets instant Telegram DM on every auto-approval</div>
              </div>
              <button type="button" class="btn btn-soft btn-sm" id="v24-ap-own-ref">🔄 Refresh</button>
            </div>

            <div class="grid-2">
              <label class="stack" style="gap:4px">
                <span class="xs bold muted">MERCHANT UPI ID FOR DYNAMIC QR ${cfg.upi_id_configured ? `(✓ ${esc(cfg.upi_id_masked)})` : "(Required for New QR)"}</span>
                <input class="input" id="v24-upi-id" placeholder="Leave blank to keep saved · e.g. name@okaxis" />
              </label>
              <label class="stack" style="gap:4px">
                <span class="xs bold muted">PAYEE DISPLAY NAME</span>
                <input class="input" id="v24-upi-name" value="${esc(cfg.upi_payee_name || "ELISHA ACADEMY")}" placeholder="ELISHA ACADEMY" />
              </label>
            </div>

            <div class="grid-2">
              <label class="stack" style="gap:4px">
                <span class="xs bold muted">RAZORPAY KEY ID (Optional — 100% Bank Auto-Verify)</span>
                <input class="input" id="v24-rzp-id" value="${esc(cfg.razorpay_key_id || "")}" placeholder="rzp_live_..." />
              </label>
              <label class="stack" style="gap:4px">
                <span class="xs bold muted">RAZORPAY KEY SECRET ${cfg.razorpay_key_secret_set ? "(✓ Saved)" : ""}</span>
                <input class="input" type="password" id="v24-rzp-sec" placeholder="Leave blank to keep existing" />
              </label>
            </div>

            <div class="row-wrap" style="gap:14px">
              <label class="row-wrap xs bold" style="cursor:pointer;gap:6px">
                <input type="checkbox" id="v24-chk-paise" ${cfg.unique_paise_mode === true ? "checked" : ""} />
                <span>🎯 Unique Paise Per QR (e.g. ₹1.07 / ₹49.13 for 100% Exact Auto-Match)</span>
              </label>
              <label class="row-wrap xs bold" style="cursor:pointer;gap:6px">
                <input type="checkbox" id="v24-chk-watch" ${cfg.upi_watcher_enabled ? "checked" : ""} />
                <span>📱 Android UPI Auto-Watcher Enabled</span>
              </label>
            </div>

            <div class="v24-own-item" style="font-size:11.5px">
              <div><b>Android UPI Webhook URL:</b> <code>${esc(window.location.origin)}/api/v24/pay/upi_webhook</code></div>
              <div><b>Webhook Key (Header X-UPI-Webhook-Key):</b> <code>${esc(cfg.upi_webhook_key || "")}</code></div>
            </div>

            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <span class="xs muted">${orders.length} recent auto-pay orders</span>
              <button type="button" class="btn btn-primary btn-sm" id="v24-ap-own-save">💾 Save Auto-Pay Settings</button>
            </div>

            ${orders.length ? `
              <div class="stack" style="gap:7px;max-height:240px;overflow-y:auto">
                ${orders.slice(0, 12).map((o) => `
                  <div class="v24-own-item">
                    <div class="row-between" style="flex-wrap:wrap;gap:6px">
                      <div class="bold xs">${esc(o.user_name)} · ₹${o.payable_amount_inr} · ${esc(o.item_title)}</div>
                      <div class="row-wrap" style="gap:6px">
                        <span class="badge ${o.status === "approved" ? "badge-pass" : ""}">${esc(o.status).toUpperCase()}</span>
                        ${o.status === "approved" ? `<button type="button" class="btn btn-ghost btn-sm" style="padding:2px 8px;font-size:11px;color:#e11d48" data-v24-rev="${esc(o.order_id)}">🚫 Revoke</button>` : (o.status === "pending" ? `<button type="button" class="btn btn-soft btn-sm" style="padding:2px 8px;font-size:11px;color:#059669" data-v24-apr="${esc(o.order_id)}">✅ Approve</button>` : "")}
                      </div>
                    </div>
                    <div class="muted xs">Order ${esc(o.order_id)} · ${esc(o.gateway)} · ID ${o.user_id} (${esc(o.platform)})</div>
                  </div>`).join("")}
              </div>` : ""}`;

          $("v24-ap-own-ref").onclick = drawAutoPayOwner;
          $("v24-ap-own-save").onclick = async () => {
            try {
              await api("/api/owner/v24/autopay/config", {
                method: "POST",
                body: {
                  upi_id: $("v24-upi-id").value.trim(),
                  upi_payee_name: $("v24-upi-name").value.trim(),
                  razorpay_key_id: $("v24-rzp-id").value.trim(),
                  razorpay_key_secret: $("v24-rzp-sec").value.trim(),
                  unique_paise_mode: $("v24-chk-paise").checked,
                  upi_watcher_enabled: $("v24-chk-watch").checked,
                },
              });
              _apCfg = null;
              toast("✅ Auto-Pay settings saved live!");
              drawAutoPayOwner();
            } catch (err) { toast("❌ " + err.message); }
          };
          card.querySelectorAll("[data-v24-apr]").forEach((b) => {
            b.onclick = async () => {
              try {
                await api("/api/owner/v24/autopay/approve", { method: "POST", body: { order_id: b.dataset.v24Apr } });
                toast("✅ Order approved & unlocked!");
                drawAutoPayOwner();
              } catch (err) { toast("❌ " + err.message); }
            };
          });
          card.querySelectorAll("[data-v24-rev]").forEach((b) => {
            b.onclick = async () => {
              if (!confirm(`Revoke access for order ${b.dataset.v24Rev}?`)) return;
              try {
                await api("/api/owner/v24/autopay/revoke", { method: "POST", body: { order_id: b.dataset.v24Rev } });
                toast("🚫 Access revoked.");
                drawAutoPayOwner();
              } catch (err) { toast("❌ " + err.message); }
            };
          });
        } catch (err) {
          if ($("v24-owner-autopay-card")) $("v24-owner-autopay-card").innerHTML = `<div class="muted xs">❌ ${esc(err.message)}</div>`;
        }
      }
      drawAutoPayOwner();
    }

    // 2) Mount Escalated Member Help & Support Inbox inside Owner Studio -> Dashboard tab
    if (!window.__ELISHA_SUPPORT_PRO_V61__ && isTabSelected("Dashboard") && !$("v24-owner-support-card")) {
      const card = document.createElement("div");
      card.id = "v24-owner-support-card";
      card.className = "v24-own-card sup";
      card.innerHTML = `<div class="muted xs">⏳ Loading Member Support Desk...</div>`;
      stack.appendChild(card);

      async function drawOwnerSupport() {
        try {
          const res = await api("/api/owner/v24/support/tickets");
          const tickets = (res && res.tickets) || [];
          if (!$("v24-owner-support-card")) return;

          card.innerHTML = `
            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <div>
                <div class="bold" style="font-size:15px">🎧 Member Help &amp; Support Inbox</div>
                <div class="muted xs">AI handles normal queries · <b>${res.escalated_count || 0} important/escalated</b> ticket(s) waiting</div>
              </div>
              <button type="button" class="btn btn-soft btn-sm" id="v24-sup-own-ref">🔄 Refresh</button>
            </div>
            ${tickets.length ? `
              <div class="stack" style="gap:9px;max-height:340px;overflow-y:auto">
                ${tickets.slice(0, 15).map((t) => {
                  const lastMsgs = (t.messages || []).slice(-3);
                  return `
                    <div class="v24-own-item">
                      <div class="row-between" style="flex-wrap:wrap;gap:6px">
                        <div class="bold xs">#${t.id} · ${esc(t.user_name)} (${esc(t.platform)}) · ${esc(t.category)}</div>
                        <span class="badge ${t.status === "escalated" ? "" : "badge-pass"}" style="${t.status === "escalated" ? "background:rgba(244,63,94,0.16);color:#e11d48" : ""}">
                          ${esc(t.status).toUpperCase()} · ${esc(t.priority)}
                        </span>
                      </div>
                      ${t.ai_summary ? `<div class="xs muted"><b>AI Summary:</b> ${esc(t.ai_summary)}</div>` : ""}
                      <div class="stack" style="gap:3px;font-size:11.5px;padding:6px 8px;border-radius:8px;background:var(--card)">
                        ${lastMsgs.map((m) => `<div><b>${m.sender === "user" ? "Member" : (m.sender === "owner" ? "👑 You" : "🤖 AI")}:</b> ${esc(m.message.slice(0, 180))}</div>`).join("")}
                      </div>
                      <div class="row-wrap" style="gap:6px">
                        <input type="text" class="input" style="flex:1;min-width:160px;padding:6px 9px;font-size:12px" id="v24-rep-${t.id}" placeholder="Type reply to member..." />
                        <button type="button" class="btn btn-primary btn-sm" data-v24-rep="${t.id}">Send</button>
                        ${t.status !== "resolved" ? `<button type="button" class="btn btn-soft btn-sm" data-v24-res="${t.id}">✅ Resolve</button>` : ""}
                      </div>
                    </div>`;
                }).join("")}
              </div>` : `<div class="muted xs">No member support tickets yet. AI Assistant is live for all members!</div>`}`;

          $("v24-sup-own-ref").onclick = drawOwnerSupport;
          card.querySelectorAll("[data-v24-rep]").forEach((b) => {
            b.onclick = async () => {
              const tid = Number(b.dataset.v24Rep);
              const val = ($("v24-rep-" + tid)?.value || "").trim();
              if (!val) return;
              try {
                await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: false } });
                toast("💬 Reply sent to member's Help chat!");
                drawOwnerSupport();
              } catch (err) { toast("❌ " + err.message); }
            };
          });
          card.querySelectorAll("[data-v24-res]").forEach((b) => {
            b.onclick = async () => {
              const tid = Number(b.dataset.v24Res);
              const val = ($("v24-rep-" + tid)?.value || "").trim();
              try {
                await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: true } });
                toast("✅ Ticket #" + tid + " resolved!");
                drawOwnerSupport();
              } catch (err) { toast("❌ " + err.message); }
            };
          });
        } catch (err) {
          if ($("v24-owner-support-card")) $("v24-owner-support-card").innerHTML = `<div class="muted xs">❌ ${esc(err.message)}</div>`;
        }
      }
      drawOwnerSupport();
    }
  }

  // ============================================================================
  // MASTER OBSERVER LOOP
  // ============================================================================
  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      ensureHelpFab();
      injectProfileHelpCard();
      enhancePaymentModalToZeroUtr();
      mountOwnerAutoPayAndSupportCards();
    });
  }

  const obs = new MutationObserver(tick);
  if ($("view-root")) obs.observe($("view-root"), { childList: true, subtree: true });
  if ($("modal-root")) obs.observe($("modal-root"), { childList: true, subtree: true, attributes: true });
  if ($("overlay-root")) obs.observe($("overlay-root"), { childList: true, subtree: true, attributes: true });
  obs.observe(document.body, { childList: true });
  tick();
})();
