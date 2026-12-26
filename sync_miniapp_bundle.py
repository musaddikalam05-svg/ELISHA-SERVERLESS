#!/usr/bin/env python3
"""Compile ELISHA Academy Pro Mini App for Telegram Serverless:
  1. Copies all app/miniapp/* assets from ~/ELISHA BOT -> ~/elisha-serverless/miniapp/
  2. Builds the exact 41-file `bundle.css` (in exact miniapp_server.py _BUNDLE_CSS_ORDER!)
  3. Injects the dual-mode Telegram Serverless fetch shim (tg.Serverless.call + POST /api/api fallback)
     and rewrites /assets/ -> ./ inside index.html
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

CSS_ORDER = [
  "styles.css",
  "qotd_who.css",
  "practice_pro_v8.css",
  "v9_master.css",
  "recent_activity_v10.css",
  "v11_master.css",
  "v13_sessions.css",
  "splash_v14.css",
  "applock_v15.css",
  "checkout_v17.css",
  "animated_lock_v18_1.css",
  "lock_contrast_v18_3.css",
  "profile_pro_v18_5.css",
  "mock_syllabus_v19.css",
  "studio_v20_pro.css",
  "cbt_nta_v21.css",
  "syllabus_pdf_v22.css",
  "web_auth_v23.css",
  "autopay_support_v24.css",
  "neet_jee_math_v26.css",
  "smart_guard_math_v27.css",
  "practice_studio_v28.css",
  "ultra_ui_v29.css",
  "rich_qformat_v32.css",
  "chat_history_v34.css",
  "ai_10type_v37.css",
  "tunnel_switcher_v38.css",
  "shine_profile_v49.css",
  "font_studio_v51.css",
  "ultra_v52.css",
  "notif_hub_v53.css",
  "prep_vault_v56.css",
  "fullscreen.css",
  "extra_v2.css",
  "support_pro_v61.css",
  "qotd_pro_v62.css",
  "owner_studio_v62.css",
  "cbt_pro_ui_v63.css",
  "studio_polish_v64.css",
  "home_hero_motion_v67.css",
  "universal_fx_v60.css"
]

FETCH_SHIM = """<script>
/* ELISHA_TGCLOUD_FETCH_SHIM_V8: Bulletproof Serverless Bridge + Zero-404 Avatar Guard */
(function(){
  var origFetch = window.fetch ? window.fetch.bind(window) : null;
  if (!origFetch) return;

  // Global fallback so no /api/avatar/* <img> ever renders broken!
  document.addEventListener('error', function(ev) {
    var el = ev && ev.target;
    if (el && el.tagName === 'IMG' && el.src && el.src.indexOf('/api/avatar/') >= 0 && !el.dataset.elFb) {
      el.dataset.elFb = '1';
      el.src = './elisha_bot_avatar.svg';
    }
  }, true);

  window.fetch = function(input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var origin = (window.location && window.location.origin) || '';
    if (origin && url.indexOf(origin + '/api/') === 0) {
      url = url.slice(origin.length);
    }
    if (url.indexOf('/api/v56/vault/catalog') === 0) {
      return origFetch('./vault_catalog.json');
    }
    if (url.indexOf('/api/avatar/') === 0) {
      return origFetch('./elisha_bot_avatar.svg');
    }
    if (url.indexOf('/api/') === 0 && url.indexOf('/api/api') !== 0) {
      var qIdx = url.indexOf('?');
      var route = qIdx >= 0 ? url.slice(0, qIdx) : url;
      var query = {};
      if (qIdx >= 0) {
        try { new URLSearchParams(url.slice(qIdx + 1)).forEach(function(v, k){ query[k] = v; }); } catch(_) {}
      }
      var body = {};
      if (init && init.body && typeof init.body === 'string') {
        try { body = JSON.parse(init.body); } catch(_) {}
      }
      var tg = window.Telegram && window.Telegram.WebApp;
      var payloadObj = { route: route, method: (init && init.method) || 'GET', query: query, body: body };

      if (tg && tg.Serverless && typeof tg.Serverless.call === 'function') {
        return new Promise(function(resolve) {
          tg.Serverless.call('api', payloadObj, function(err, res) {
            if (err) {
              resolve(new Response(JSON.stringify({ ok: false, error: err.message || 'Serverless call failed' }), {
                status: 400, headers: { 'Content-Type': 'application/json' }
              }));
              return;
            }
            var data = res || { ok: true };
            if (data && data.ok === true && data.result && typeof data.result === 'object' && data.user === undefined && data.subjects === undefined && data.tests === undefined) {
              data = data.result;
            }
            resolve(new Response(JSON.stringify(data), {
              status: 200, headers: { 'Content-Type': 'application/json' }
            }));
          });
        });
      }

      var initData = (tg && tg.initData) || '';
      return origFetch('/api/api', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Telegram-Init-Data': initData
        },
        body: JSON.stringify(payloadObj)
      }).then(function(resp) {
        return resp.text().then(function(txt) {
          var parsed = {};
          try { parsed = txt ? JSON.parse(txt) : {}; } catch(_) { parsed = { ok: false, error: txt }; }
          if (parsed && parsed.ok === true && parsed.result && typeof parsed.result === 'object') {
            parsed = parsed.result;
          }
          return new Response(JSON.stringify(parsed), {
            status: resp.status,
            headers: { 'Content-Type': 'application/json' }
          });
        });
      });
    }
    return origFetch(input, init);
  };
})();
</script>
"""


def main() -> int:
    src = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else (Path.home() / "ELISHA BOT")
    src_ma = src / "app" / "miniapp"
    dst_ma = Path.cwd() / "miniapp"
    if not src_ma.is_dir():
        print(f"❌ Source miniapp folder not found: {src_ma}")
        return 1
    dst_ma.mkdir(parents=True, exist_ok=True)

    copied = 0
    for fp in src_ma.rglob("*"):
        if fp.is_file():
            rel = fp.relative_to(src_ma)
            outp = dst_ma / rel
            outp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fp, outp)
            copied += 1

    # Compile exact bundle.css from _BUNDLE_CSS_ORDER
    css_parts = []
    included = 0
    for name in CSS_ORDER:
        fp = src_ma / name
        if fp.is_file():
            css_parts.append(f"/* === {name} === */\n" + fp.read_text(encoding="utf-8", errors="ignore"))
            included += 1
    (dst_ma / "bundle.css").write_text("\n\n".join(css_parts), encoding="utf-8")

    # Patch index.html to use ./ paths + V4 fetch shim
    idx = dst_ma / "index.html"
    html_txt = idx.read_text(encoding="utf-8", errors="ignore")
    html_txt = html_txt.replace('"/assets/', '"./').replace("'/assets/", "'./").replace('"/api/avatar/bot"', '"./elisha_bot_avatar.svg"')
    if "ELISHA_TGCLOUD_FETCH_SHIM_V8" not in html_txt:
        html_txt = html_txt.replace("<head>", "<head>\n" + FETCH_SHIM, 1) if "<head>" in html_txt else (FETCH_SHIM + html_txt)
    idx.write_text(html_txt, encoding="utf-8")

    # Export 100% Local Pre-Compiled 4X NCERT Prep Vault -> miniapp/vault_catalog.json (Zero AI API Latency!)
    vault_msg = "skipped"
    try:
        import json as _json
        sys.path.insert(0, str(src))
        from app.services import miniapp_prep_vault_v56 as _pv56
        cat = dict(_pv56.get_vault_catalog(force=True))
        cat["ok"] = True
        cat["is_owner"] = True
        vout = dst_ma / "vault_catalog.json"
        vout.write_text(_json.dumps(cat, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        vkb = vout.stat().st_size / 1024
        vault_msg = f"vault_catalog.json ({vkb:.1f} KB, formulas={(cat.get('counts') or {}).get('formulas', 0)}, flashcards={len(cat.get('flashcards') or [])}, elements={len(cat.get('elements') or [])})"
    except Exception as _exc:
        vault_msg = f"note: {_exc}"

    kb = (dst_ma / "bundle.css").stat().st_size / 1024
    print(f"✅ Synced {copied} Mini App files + bundle.css ({included} CSS, {kb:.1f} KB) + {vault_msg} + V8 Fetch Shim + Bot SVG Avatar!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
