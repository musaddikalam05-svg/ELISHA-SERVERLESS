/* ✨ELISHA ACADEMY v49 Pro — Cursor-Tracking Luminous Shine + Edit Profile (Name & DP) + Website Login (Link my Gmail) */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const isTelegramMiniApp = !!(tg && tg.initData && String(tg.initData).length > 10);

  let _gmailStatus = null;
  let _activeLinkCode = null;
  let _statusFetching = false;

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 220);
    }, 2600);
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
    try {
      data = txt ? JSON.parse(txt) : {};
    } catch (_) {
      data = { error: txt };
    }
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  // ============================================================================
  // 1) 60FPS CURSOR-TRACKING LUMINOUS SHINE ENGINE
  // ============================================================================
  const SHINE_SELECTOR = [
    ".card",
    ".p185-hero",
    ".p185-lj-card",
    ".p185-kpi-box",
    ".cbt-test-card",
    ".stat-box",
    ".sub-card",
    ".v49-web-card",
    ".btn-primary",
    ".v49-btn-primary",
    ".v49-btn-soft",
    ".v49-edit-pill",
    ".pill-btn",
    ".nav-item",
    // ELISHA_GLOBAL_SHINE_V58
    ".jump-card", ".v29-store-hero", ".v29-goal-polish", ".v29-pastel-card", ".v29-custom-mix-tile",
    ".v31-row-card", ".v31-subj-card", ".v31-rec-card", ".v31-ch-row", ".v31-track-btn", ".v31-back-pill", ".v31-continue-btn",
    ".prac-row-card", ".mode-card", ".book-card", ".opt-btn", ".btn-soft", ".btn-ghost", ".btn-accent", ".chip", ".seg-btn", ".bnav-item",
    ".v53-test-card", ".v53-spotlight", ".v53-news-card", ".v53-syl-sub", ".v53-pv-promo", ".v53-syl-btn", ".v53-tab", ".v53-chip", ".v58-filter-btn", ".v58-syl-back",
  ].join(",");

  let _litEl = null;
  let _shineRaf = 0;
  let _lastPt = null;

  function applyShinePoint() {
    _shineRaf = 0;
    const pt = _lastPt;
    if (!pt || !pt.target || typeof pt.target.closest !== "function") return;
    const hit = pt.target.closest(SHINE_SELECTOR);
    if (_litEl && _litEl !== hit) {
      _litEl.classList.remove("v49-hover-lit");
    }
    _litEl = hit;
    if (!hit) return;
    const r = hit.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const x = pt.clientX - r.left;
    const y = pt.clientY - r.top;
    hit.style.setProperty("--mx", `${x.toFixed(1)}px`);
    hit.style.setProperty("--my", `${y.toFixed(1)}px`);
    hit.classList.add("v49-hover-lit");
  }

  document.addEventListener(
    "pointermove",
    (ev) => {
      _lastPt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
      if (!_shineRaf) _shineRaf = requestAnimationFrame(applyShinePoint);
    },
    { passive: true }
  );

  document.addEventListener(
    "pointerdown",
    (ev) => {
      _lastPt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
      applyShinePoint();
    },
    { passive: true }
  );

  document.addEventListener("pointerleave", () => {
    if (_litEl) {
      _litEl.classList.remove("v49-hover-lit");
      _litEl = null;
    }
  });

  // ============================================================================
  // 2) CLIENT-SIDE SQUARE AVATAR CROP & COMPRESS (INSTANT FAST UPLOAD!)
  // ============================================================================
  function cropImageFileToDataUrl(file, size = 360) {
    return new Promise((resolve, reject) => {
      if (!file || !file.type || !file.type.startsWith("image/")) {
        reject(new Error("Please pick a valid image file (JPG, PNG, or WEBP)."));
        return;
      }
      if (file.size > 8 * 1024 * 1024) {
        reject(new Error("Image is too large (max 8 MB)."));
        return;
      }
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Failed to read selected image."));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("Could not decode image."));
        img.onload = () => {
          const canvas = document.createElement("canvas");
          canvas.width = size;
          canvas.height = size;
          const ctx = canvas.getContext("2d");
          const side = Math.min(img.width, img.height);
          const sx = Math.floor((img.width - side) / 2);
          const sy = Math.floor((img.height - side) / 2);
          ctx.fillStyle = "#111827";
          ctx.fillRect(0, 0, size, size);
          ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size);
          resolve(canvas.toDataURL("image/jpeg", 0.88));
        };
        img.src = String(reader.result || "");
      };
      reader.readAsDataURL(file);
    });
  }

  function applyLiveProfileToPage(newName, newPhotoUrl) {
    if (newName) {
      const tn = $("top-name");
      if (tn) tn.textContent = newName;
      document.querySelectorAll(".p185-name").forEach((el) => {
        el.textContent = newName;
      });
    }
    if (newPhotoUrl) {
      const bust = newPhotoUrl.includes("?") ? `${newPhotoUrl}&t=${Date.now()}` : `${newPhotoUrl}?t=${Date.now()}`;
      const ta = $("top-avatar");
      if (ta) {
        const img = ta.querySelector("img");
        if (img) img.src = bust;
        else ta.innerHTML = `<img src="${esc(bust)}" alt="" style="width:100%;height:100%;object-fit:cover;border-radius:50%" />`;
      }
      document.querySelectorAll(".p185-av-ring img").forEach((img) => {
        img.src = bust;
      });
    }
    // Update cached bootstrap state if exposed
    try {
      const b = window.__ELISHA_LAST_BOOT__ || (window.S && window.S.boot);
      if (b && b.user) {
        if (newName) {
          b.user.first_name = newName;
          b.user.custom_display_name = newName;
        }
        if (newPhotoUrl) {
          b.user.photo_url = newPhotoUrl;
        }
      }
    } catch (_) {}
  }

  // ============================================================================
  // 3) EDIT PROFILE MODAL (NAME + CHANGE PICTURE + LIVE PREVIEW)
  // ============================================================================
  function openEditProfileModal() {
    $("v49-edit-modal")?.remove();

    const b = window.__ELISHA_LAST_BOOT__ || (window.S && window.S.boot) || {};
    const u = b.user || {};
    const lvl = b.level || { icon: "⚡", name: "Aspirant", level: 1 };

    const curName =
      (document.querySelector(".p185-name")?.textContent || u.custom_display_name || u.first_name || "Scholar").trim();
    const curAvatar =
      document.querySelector(".p185-av-ring img")?.getAttribute("src") ||
      u.photo_url ||
      `/api/avatar/user/${u.user_id || 0}`;

    let pendingAvatarDataUrl = "";
    let pendingRemoveAvatar = false;

    const backdrop = document.createElement("div");
    backdrop.id = "v49-edit-modal";
    backdrop.className = "v49-modal-backdrop";
    backdrop.innerHTML = `
      <div class="v49-modal-card" role="dialog" aria-modal="true" aria-label="Edit profile">
        <div class="v49-modal-hdr">
          <div>
            <div class="v49-modal-title">Edit profile</div>
            <div class="v49-modal-sub">Your name and picture, as other students see them</div>
          </div>
          <button type="button" class="v49-close-btn" id="v49-ep-close" aria-label="Close">✕</button>
        </div>

        <div class="v49-av-stage">
          <div class="v49-av-big-ring" id="v49-ep-av-tap" title="Tap to pick photo">
            <img id="v49-ep-av-img" src="${esc(curAvatar)}" alt="" />
          </div>
          <input type="file" id="v49-ep-file" accept="image/jpeg,image/png,image/webp" style="display:none" />
          <div class="v49-av-actions">
            <button type="button" class="v49-btn-soft" id="v49-ep-chg-btn" style="width:auto;padding:9px 18px">
              Change picture
            </button>
            <button type="button" class="v49-btn-ghost" id="v49-ep-presets-btn" title="Open ELISHA Avatar Studio">
              ✨ Avatars
            </button>
            <button type="button" class="v49-btn-ghost" id="v49-ep-reset-dp" title="Reset to original DP">
              Reset DP
            </button>
          </div>
        </div>

        <div class="v49-field">
          <label for="v49-ep-name">Name</label>
          <input type="text" id="v49-ep-name" class="v49-input" maxlength="48" placeholder="Enter your display name" value="${esc(curName)}" autocomplete="off" />
          <div class="v49-field-meta">
            <span>Any style works — 𝓢𝓬𝓻𝓲𝓹𝓽 letters, symbols, emoji, any language.</span>
            <span id="v49-ep-count">${curName.length}/48</span>
          </div>
        </div>

        <div class="v49-preview-card">
          <div class="v49-preview-lbl">PREVIEW</div>
          <div class="v49-preview-row">
            <img id="v49-ep-prev-img" src="${esc(curAvatar)}" alt="" />
            <div style="min-width:0">
              <div class="v49-preview-name" id="v49-ep-prev-name">${esc(curName)}</div>
              <div class="v49-preview-sub">${esc(lvl.icon || "⚡")} ${esc(lvl.name || "Aspirant")} · Level ${lvl.level || 1}</div>
            </div>
          </div>
        </div>

        <div id="v49-ep-err" class="v49-err-banner" style="display:none"></div>

        <button type="button" class="v49-btn-primary" id="v49-ep-save">Save</button>
      </div>`;

    document.body.appendChild(backdrop);

    const closeModal = () => backdrop.remove();
    $("v49-ep-close").onclick = closeModal;
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal();
    });

    const nameIn = $("v49-ep-name");
    const countEl = $("v49-ep-count");
    const prevName = $("v49-ep-prev-name");
    const avImg = $("v49-ep-av-img");
    const prevImg = $("v49-ep-prev-img");
    const fileIn = $("v49-ep-file");
    const errEl = $("v49-ep-err");
    const saveBtn = $("v49-ep-save");

    function showErr(msg) {
      errEl.textContent = msg;
      errEl.style.display = msg ? "block" : "none";
    }

    nameIn.addEventListener("input", () => {
      const v = nameIn.value;
      countEl.textContent = `${v.length}/48`;
      prevName.textContent = v.trim() || "Scholar";
      showErr("");
    });

    const openPicker = () => fileIn.click();
    $("v49-ep-chg-btn").onclick = openPicker;
    $("v49-ep-av-tap").onclick = openPicker;

    fileIn.addEventListener("change", async () => {
      const f = fileIn.files && fileIn.files[0];
      if (!f) return;
      showErr("");
      try {
        const dataUrl = await cropImageFileToDataUrl(f, 360);
        pendingAvatarDataUrl = dataUrl;
        pendingRemoveAvatar = false;
        avImg.src = dataUrl;
        prevImg.src = dataUrl;
        toast("Photo ready — tap Save to apply!");
      } catch (err) {
        showErr(err.message || "Could not load photo.");
      }
      fileIn.value = "";
    });

    $("v49-ep-reset-dp").onclick = () => {
      pendingAvatarDataUrl = "";
      pendingRemoveAvatar = true;
      const origUrl = u.original_photo_url || `/api/avatar/user/${u.user_id || 0}?original=1&t=${Date.now()}`;
      avImg.src = origUrl;
      prevImg.src = origUrl;
      toast("Will reset to original DP when you Save.");
    };

    $("v49-ep-presets-btn").onclick = () => {
      closeModal();
      $("prof-av-btn")?.click();
    };

    saveBtn.onclick = async () => {
      const nextName = (nameIn.value || "").trim();
      if (!nextName) {
        showErr("Please enter a valid name.");
        nameIn.focus();
        return;
      }
      showErr("");
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
      try {
        const payload = { display_name: nextName };
        if (pendingAvatarDataUrl) payload.avatar_base64 = pendingAvatarDataUrl;
        else if (pendingRemoveAvatar) payload.remove_avatar = true;

        const res = await api("/api/v49/profile/update", { method: "POST", body: payload });
        applyLiveProfileToPage(res.display_name || nextName, res.photo_url || "");
        toast("✨ Profile updated!");
        closeModal();
      } catch (err) {
        showErr(err.message || "Failed to save profile.");
        saveBtn.disabled = false;
        saveBtn.textContent = "Save";
      }
    };
  }

  // ============================================================================
  // 4) WEBSITE LOGIN — LINK MY GMAIL CARD ON PROFILE PAGE
  // ============================================================================
  async function ensureGmailStatus(force = false) {
    if (_gmailStatus && !force) return _gmailStatus;
    if (_statusFetching) return _gmailStatus;
    _statusFetching = true;
    try {
      _gmailStatus = await api("/api/v49/gmail/status");
    } catch (_) {
      _gmailStatus = { ok: false, linked: false, gmail: "", public_url: window.location.origin };
    } finally {
      _statusFetching = false;
    }
    return _gmailStatus;
  }

  function renderWebsiteLoginCard(cardEl) {
    const st = _gmailStatus || { linked: false, gmail: "", public_url: window.location.origin };
    if (st.available === false) {
      cardEl.textContent = "Signed in with Telegram · Website linking unavailable";
      return;
    }
    const codeData = _activeLinkCode;

    let bodyHtml = "";
    if (st.linked && !codeData) {
      bodyHtml = `
        <div class="v49-linked-pill">✅ Linked: ${esc(st.gmail)}</div>
        <div class="v49-row-btns">
          <button type="button" class="v49-btn-primary" id="v49-gm-open-site">🌐 Open Website</button>
          <button type="button" class="v49-btn-soft" id="v49-gm-new-code">🔗 New Link Code</button>
        </div>
        <button type="button" class="v49-btn-ghost" id="v49-gm-unlink">Unlink Gmail</button>`;
    } else if (codeData) {
      bodyHtml = `
        <button type="button" class="v49-btn-soft" id="v49-gm-link-btn" style="opacity:0.75">Link my Gmail</button>
        <div class="v49-code-panel">
          <div class="v49-web-desc">
            Open this link in your browser, then log in with the Gmail you want to use.
            It works once and expires in ${codeData.expires_minutes || 10} minutes. Do not share it.
          </div>
          <div class="v49-code-box" id="v49-gm-code-val">${esc(codeData.spaced_code)}</div>
          <button type="button" class="v49-btn-primary" id="v49-gm-open-browser">Open in browser</button>
          <button type="button" class="v49-btn-soft" id="v49-gm-copy-link">Copy link</button>
          <button type="button" class="v49-btn-ghost" id="v49-gm-done">Done</button>
        </div>`;
    } else {
      bodyHtml = `<button type="button" class="v49-btn-soft" id="v49-gm-link-btn">Link my Gmail</button>`;
    }

    cardEl.innerHTML = `
      <div class="v49-web-head">
        <div class="v49-web-title">Website login</div>
        ${st.linked ? `<span style="font-size:11.5px;font-weight:800;color:#10b981">Synced</span>` : ""}
      </div>
      <div class="v49-web-desc">
        Link your Gmail to open this same account on the website: same profile, points, rank, pass and history.
      </div>
      ${bodyHtml}`;

    const genCode = async (btn) => {
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Generating link...";
      }
      try {
        _activeLinkCode = await api("/api/v49/gmail/code", { method: "POST", body: {} });
        renderWebsiteLoginCard(cardEl);
      } catch (err) {
        toast(err.message || "Could not generate link code.");
        renderWebsiteLoginCard(cardEl);
      }
    };

    $("v49-gm-link-btn")?.addEventListener("click", (e) => genCode(e.currentTarget));
    $("v49-gm-new-code")?.addEventListener("click", (e) => genCode(e.currentTarget));

    $("v49-gm-open-browser")?.addEventListener("click", () => {
      if (!codeData || !codeData.url) return;
      if (tg && typeof tg.openLink === "function") {
        tg.openLink(codeData.url);
      } else {
        window.open(codeData.url, "_blank", "noopener");
      }
    });

    $("v49-gm-open-site")?.addEventListener("click", () => {
      const u = st.public_url || window.location.origin;
      if (tg && typeof tg.openLink === "function") tg.openLink(u);
      else window.open(u, "_blank", "noopener");
    });

    $("v49-gm-copy-link")?.addEventListener("click", async () => {
      if (!codeData || !codeData.url) return;
      try {
        await navigator.clipboard.writeText(codeData.url);
        toast("📋 Magic link copied! Open in Chrome/Safari.");
      } catch (_) {
        const ta = document.createElement("textarea");
        ta.value = codeData.url;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
        toast("📋 Magic link copied!");
      }
    });

    $("v49-gm-done")?.addEventListener("click", async () => {
      _activeLinkCode = null;
      await ensureGmailStatus(true);
      renderWebsiteLoginCard(cardEl);
    });

    $("v49-gm-unlink")?.addEventListener("click", async () => {
      if (!confirm("Unlink Gmail from this account? Active website sessions will be signed out.")) return;
      try {
        await api("/api/v49/gmail/unlink", { method: "POST", body: {} });
        _gmailStatus = Object.assign({}, st, { linked: false, gmail: "" });
        _activeLinkCode = null;
        renderWebsiteLoginCard(cardEl);
        toast("Gmail unlinked.");
      } catch (err) {
        toast(err.message || "Unlink failed.");
      }
    });
  }

  // ============================================================================
  // 5) MOUNT ON PROFILE PAGE (INJECTS EDIT PROFILE PILL + WEBSITE LOGIN CARD)
  // ============================================================================
  function mountProfileEnhancements() {
    const vr = $("view-root");
    if (!vr) return;

    const hero = vr.querySelector(".p185-hero");
    if (!hero) return;

    // A) Inject sleek "✏️ Edit profile" pill inside profile hero name column
    const pillsRow = hero.querySelector(".p185-pills");
    if (pillsRow && !$("v49-edit-profile-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v49-edit-profile-btn";
      btn.className = "v49-edit-pill";
      btn.innerHTML = `✏️ <span>Edit profile</span>`;
      btn.onclick = (ev) => {
        ev.stopPropagation();
        openEditProfileModal();
      };
      pillsRow.appendChild(btn);
    }

    // Also route avatar tap on profile hero to our new Edit Profile modal!
    const avBtn = $("p185-av-btn");
    if (avBtn && !avBtn.dataset.v49Bound) {
      avBtn.dataset.v49Bound = "1";
      avBtn.addEventListener(
        "click",
        (ev) => {
          ev.preventDefault();
          ev.stopImmediatePropagation();
          openEditProfileModal();
        },
        true
      );
    }

    // B) Inject "Website login / Link my Gmail" card right below hero!
    if (!$("v49-website-login-card")) {
      const card = document.createElement("div");
      card.id = "v49-website-login-card";
      card.className = "v49-web-card";
      hero.insertAdjacentElement("afterend", card);
      renderWebsiteLoginCard(card);
      ensureGmailStatus(false).then(() => {
        if ($("v49-website-login-card")) {
          renderWebsiteLoginCard($("v49-website-login-card"));
        }
      });
    }
  }

  // ============================================================================
  // 6) BROWSER RECEIVER FOR ?link_code=XXXXXXXX (CONNECT GMAIL TO TELEGRAM ACCOUNT!)
  // ============================================================================
  async function handleBrowserMagicLinkIfPresent() {
    if (isTelegramMiniApp) return;
    const qs = new URLSearchParams(window.location.search);
    const rawCode = (qs.get("link_code") || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
    if (rawCode.length !== 8) return;

    // Fetch public Google OAuth config if available
    let gCfg = { google_enabled: false, google_client_id: "" };
    try {
      gCfg = await api("/api/web_auth/config");
    } catch (_) {}

    $("v49-link-receiver")?.remove();
    const modal = document.createElement("div");
    modal.id = "v49-link-receiver";
    modal.className = "v49-modal-backdrop";
    modal.style.zIndex = "100050";
    modal.innerHTML = `
      <div class="v49-modal-card">
        <div class="v49-modal-hdr">
          <div>
            <div class="v49-modal-title">🔗 Connect Your Gmail</div>
            <div class="v49-modal-sub">Opens your exact Telegram ELISHA account (same profile, points, pass &amp; history)</div>
          </div>
          <button type="button" class="v49-close-btn" id="v49-lr-close">✕</button>
        </div>

        <div class="v49-code-box">${esc(rawCode.split("").join(" "))}</div>

        ${gCfg.google_enabled ? `<div id="v49-gsi-btn-wrap" style="display:flex;justify-content:center;min-height:44px"></div>` : ""}

        <div class="v49-field">
          <label for="v49-lr-gmail">Your Gmail address</label>
          <input type="email" id="v49-lr-gmail" class="v49-input" placeholder="yourname@gmail.com" autocomplete="email" />
        </div>

        <div id="v49-lr-err" class="v49-err-banner" style="display:none"></div>

        <button type="button" class="v49-btn-primary" id="v49-lr-submit">Connect Gmail &amp; Open Account</button>
      </div>`;
    document.body.appendChild(modal);

    const errEl = $("v49-lr-err");
    const btn = $("v49-lr-submit");
    const gmailIn = $("v49-lr-gmail");

    $("v49-lr-close").onclick = () => {
      modal.remove();
      const url = new URL(window.location.href);
      url.searchParams.delete("link_code");
      window.history.replaceState({}, "", url.toString());
    };

    async function completeWithPayload(payload) {
      errEl.style.display = "none";
      btn.disabled = true;
      btn.textContent = "Connecting account...";
      try {
        await api("/api/v49/gmail/complete", { method: "POST", body: Object.assign({ code: rawCode }, payload) });
        toast("✅ Gmail linked! Opening your ELISHA account...");
        const url = new URL(window.location.href);
        url.searchParams.delete("link_code");
        window.location.replace(url.toString());
      } catch (err) {
        errEl.textContent = err.message || "Could not link Gmail.";
        errEl.style.display = "block";
        btn.disabled = false;
        btn.textContent = "Connect Gmail & Open Account";
      }
    }

    btn.onclick = () => {
      const em = (gmailIn.value || "").trim();
      if (!em || !em.includes("@")) {
        errEl.textContent = "Please enter your Gmail address (e.g. name@gmail.com).";
        errEl.style.display = "block";
        return;
      }
      completeWithPayload({ gmail: em });
    };

    // If Google OAuth Client ID is enabled, also render official Google Sign-In button!
    if (gCfg.google_enabled && gCfg.google_client_id) {
      const mountGsi = () => {
        if (!window.google || !window.google.accounts || !$("v49-gsi-btn-wrap")) return;
        window.google.accounts.id.initialize({
          client_id: gCfg.google_client_id,
          callback: (resp) => {
            if (resp && resp.credential) completeWithPayload({ credential: resp.credential });
          },
        });
        window.google.accounts.id.renderButton($("v49-gsi-btn-wrap"), {
          theme: "filled_blue",
          size: "large",
          shape: "pill",
          text: "continue_with",
          width: 320,
        });
      };
      if (window.google && window.google.accounts) {
        mountGsi();
      } else {
        const sc = document.createElement("script");
        sc.src = "https://accounts.google.com/gsi/client";
        sc.async = true;
        sc.onload = mountGsi;
        document.head.appendChild(sc);
      }
    }
  }

  // Also add "Sign in with Linked Gmail" shortcut button inside existing web login overlay!
  function enhanceWebLoginOverlayWithLinkedGmail() {
    if (window.__ELISHA_V52_ACTIVE__) return;
    if (isTelegramMiniApp) return;
    const ov = $("v23-web-auth-overlay");
    if (!ov || $("v49-linked-gmail-entry")) return;
    const card = ov.querySelector(".v23-auth-card") || ov;
    const box = document.createElement("div");
    box.id = "v49-linked-gmail-entry";
    box.style.cssText = "margin-top:12px;padding-top:12px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px";
    box.innerHTML = `
      <div style="font-size:12px;font-weight:700;color:var(--muted);text-align:center">Already linked your Telegram account?</div>
      <div style="display:flex;gap:8px">
        <input type="email" id="v49-wl-gmail" class="v49-input" placeholder="Linked Gmail address" style="padding:9px 12px;font-size:13.5px" />
        <button type="button" class="v49-btn-primary" id="v49-wl-go" style="width:auto;padding:9px 14px;font-size:13px;white-space:nowrap">Open</button>
      </div>`;
    card.appendChild(box);

    $("v49-wl-go").onclick = async () => {
      const em = ($("v49-wl-gmail").value || "").trim();
      if (!em || !em.includes("@")) {
        toast("Enter your linked Gmail address.");
        return;
      }
      const goBtn = $("v49-wl-go");
      goBtn.disabled = true;
      goBtn.textContent = "...";
      try {
        await api("/api/v49/gmail/login", { method: "POST", body: { gmail: em } });
        toast("✅ Signed in to your linked ELISHA account!");
        window.location.reload();
      } catch (err) {
        toast(err.message || "Gmail not linked yet.");
        goBtn.disabled = false;
        goBtn.textContent = "Open";
      }
    };
  }

  // ============================================================================
  // 7) OBSERVE DOM CHANGES CLEANLY
  // ============================================================================
  let _domRaf = false;
  function onDomTick() {
    if (_domRaf) return;
    _domRaf = true;
    requestAnimationFrame(() => {
      _domRaf = false;
      mountProfileEnhancements();
      enhanceWebLoginOverlayWithLinkedGmail();
    });
  }

  const vr = $("view-root");
  if (vr) {
    new MutationObserver(onDomTick).observe(vr, { childList: true, subtree: true });
  }
  new MutationObserver(onDomTick).observe(document.body, { childList: true });

  onDomTick();
  handleBrowserMagicLinkIfPresent();
})();
