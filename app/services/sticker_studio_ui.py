# -*- coding: utf-8 -*-
"""app/services/sticker_studio_ui.py — Flagship Aurora Glass UI + Mouse Cursor FX for ELISHA Sticker Studio Pro (v74)."""
from __future__ import annotations

STICKER_STUDIO_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no" />
<title>ELISHA Sticker Studio Pro</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  :root{
    --bg:#050814; --card:rgba(15,23,42,.82); --card2:rgba(30,41,59,.72);
    --line:rgba(148,163,184,.18); --line-hi:rgba(129,140,248,.48);
    --text:#f8fafc; --muted:#94a3b8;
    --pri:#6366f1; --pri2:#a855f7; --pink:#ec4899; --cyan:#22d3ee; --ok:#10b981; --warn:#f59e0b; --err:#f43f5e;
  }
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent;font-family:-apple-system,BlinkMacSystemFont,'Inter','Segoe UI',Roboto,sans-serif}
  body{
    margin:0;padding:0 0 92px 0;min-height:100vh;color:var(--text);
    background:var(--bg);overflow-x:hidden;position:relative;
  }

  /* Animated Cosmic Aurora Mesh Background */
  .aurora-bg{
    position:fixed;inset:0;z-index:0;pointer-events:none;overflow:hidden;
    background:radial-gradient(circle at 12% 0%,rgba(79,70,229,.28) 0%,transparent 48%),
               radial-gradient(circle at 88% 18%,rgba(236,72,153,.20) 0%,transparent 45%),
               radial-gradient(circle at 50% 100%,rgba(34,211,238,.16) 0%,transparent 52%),
               #050814;
  }
  .orb{
    position:absolute;border-radius:50%;filter:blur(70px);opacity:.38;
    animation:orbDrift 16s ease-in-out infinite alternate;
  }
  .orb.o1{width:280px;height:280px;top:-60px;left:-60px;background:#6366f1}
  .orb.o2{width:240px;height:240px;top:35%;right:-80px;background:#ec4899;animation-delay:-5s}
  .orb.o3{width:260px;height:260px;bottom:-70px;left:22%;background:#06b6d4;animation-delay:-9s}
  @keyframes orbDrift{
    0%{transform:translate3d(0,0,0) scale(1)}
    100%{transform:translate3d(28px,22px,0) scale(1.12)}
  }

  /* Interactive Mouse Cursor Halo + Particle Sparkle Canvas */
  #fx-canvas{position:fixed;inset:0;z-index:90;pointer-events:none}
  #cursor-glow{
    position:fixed;top:0;left:0;width:240px;height:240px;border-radius:50%;
    pointer-events:none;z-index:2;opacity:0;transition:opacity .25s ease;
    background:radial-gradient(circle,rgba(34,211,238,.20) 0%,rgba(168,85,247,.12) 42%,transparent 72%);
    transform:translate3d(-999px,-999px,0);will-change:transform;
  }
  #cursor-ring{
    position:fixed;top:0;left:0;width:26px;height:26px;border-radius:50%;
    border:1.5px solid rgba(34,211,238,.75);box-shadow:0 0 14px rgba(34,211,238,.55);
    pointer-events:none;z-index:95;opacity:0;transition:opacity .2s,width .15s,height .15s,border-color .15s;
    transform:translate3d(-999px,-999px,0);will-change:transform;
  }
  #cursor-ring.hot{width:38px;height:38px;border-color:rgba(236,72,153,.95);box-shadow:0 0 18px rgba(236,72,153,.65)}
  body.fx-off #fx-canvas,body.fx-off #cursor-glow,body.fx-off #cursor-ring{display:none !important}

  .topbar{
    position:sticky;top:0;z-index:45;padding:11px 13px;
    background:rgba(5,8,20,.82);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);
    border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:8px;
  }
  .brand{display:flex;align-items:center;gap:10px;min-width:0}
  .logo{
    width:38px;height:38px;border-radius:13px;display:grid;place-items:center;font-size:19px;flex-shrink:0;
    background:linear-gradient(135deg,var(--pri),var(--pink),var(--cyan));
    box-shadow:0 6px 22px rgba(99,102,241,.48);
  }
  .btitle{
    font-size:14.5px;font-weight:900;letter-spacing:.25px;line-height:1.15;
    background:linear-gradient(90deg,#fff,#c7d2fe,#67e8f9);-webkit-background-clip:text;-webkit-text-fill-color:transparent;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
  }
  .bsub{font-size:11px;color:var(--muted);font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .top-actions{display:flex;align-items:center;gap:6px;flex-shrink:0}
  .icon-pill{
    padding:6px 9px;border-radius:999px;font-size:11px;font-weight:800;cursor:pointer;
    background:rgba(30,41,59,.85);color:#e2e8f0;border:1px solid var(--line);transition:.15s;
  }
  .icon-pill.on{background:rgba(99,102,241,.28);border-color:rgba(129,140,248,.6);color:#fff;box-shadow:0 0 12px rgba(99,102,241,.35)}
  .icon-pill:hover{border-color:var(--cyan);transform:translateY(-1px)}

  .wrap{position:relative;z-index:5;max-width:560px;margin:0 auto;padding:12px}
  .tab{display:none;animation:tabRise .22s cubic-bezier(.2,.8,.2,1)}
  .tab.active{display:block}
  @keyframes tabRise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}

  /* Glassmorphic Magnetic Spotlight Card */
  .card{
    position:relative;overflow:hidden;
    background:var(--card);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);
    border:1px solid var(--line);border-radius:22px;padding:15px;margin-bottom:13px;
    box-shadow:0 14px 36px rgba(0,0,0,.42);transition:border-color .2s,transform .18s,box-shadow .2s;
  }
  .card::before{
    content:"";position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity .25s;
    background:radial-gradient(280px circle at var(--mx,50%) var(--my,50%),rgba(34,211,238,.12),rgba(168,85,247,.06) 45%,transparent 75%);
  }
  .card:hover::before{opacity:1}
  .card:hover{border-color:rgba(129,140,248,.38)}

  .chdr{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}
  .ctitle{font-size:15px;font-weight:900;display:flex;align-items:center;gap:7px;letter-spacing:.15px}
  .csub{font-size:12px;color:var(--muted);line-height:1.45;margin:0 0 10px}
  .pill{
    padding:4px 10px;border-radius:999px;font-size:11px;font-weight:800;
    background:rgba(99,102,241,.2);color:#c7d2fe;border:1px solid rgba(129,140,248,.4);white-space:nowrap;
  }

  label{display:block;font-size:11.5px;font-weight:800;color:#cbd5e1;margin:9px 0 5px;letter-spacing:.2px}
  input[type=text],input[type=search],select,textarea{
    width:100%;padding:10px 12px;border-radius:13px;border:1px solid rgba(148,163,184,.24);
    background:rgba(10,16,32,.9);color:#fff;font-size:13.5px;outline:none;transition:.16s;
  }
  input:focus,select:focus,textarea:focus{border-color:var(--cyan);box-shadow:0 0 0 3px rgba(34,211,238,.16)}
  .row{display:flex;gap:8px;align-items:center}
  .row>*{flex:1}
  .row-auto{display:flex;gap:8px;align-items:center}

  .btn{
    position:relative;overflow:hidden;display:inline-flex;align-items:center;justify-content:center;gap:6px;
    padding:10px 14px;border-radius:14px;border:none;font-size:13px;font-weight:800;
    cursor:pointer;color:#fff;transition:.16s;text-decoration:none;
  }
  .btn:hover:not(:disabled){transform:translateY(-1.5px);filter:brightness(1.08)}
  .btn:active:not(:disabled){transform:scale(.97)}
  .btn:disabled{opacity:.5;cursor:not-allowed}
  .btn-pri{background:linear-gradient(135deg,#6366f1,#a855f7,#ec4899);box-shadow:0 8px 22px rgba(139,92,246,.38)}
  .btn-ok{background:linear-gradient(135deg,#059669,#10b981);box-shadow:0 6px 18px rgba(16,185,129,.32)}
  .btn-cyan{background:linear-gradient(135deg,#0284c7,#06b6d4);box-shadow:0 6px 18px rgba(6,182,212,.32)}
  .btn-err{background:linear-gradient(135deg,#be123c,#f43f5e)}
  .btn-ghost{background:rgba(30,41,59,.85);border:1px solid var(--line);color:#e2e8f0}
  .btn-sm{padding:7px 11px;font-size:11.5px;border-radius:11px}
  .w100{width:100%}

  /* Mode Action Grid (4 Big Visual Mode Cards) */
  .mode-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0 12px}
  .mcard{
    padding:11px 10px;border-radius:16px;background:rgba(15,23,42,.85);border:1.5px solid var(--line);
    cursor:pointer;transition:.18s;display:flex;flex-direction:column;gap:3px;text-align:left;
  }
  .mcard:hover{border-color:rgba(34,211,238,.55);transform:translateY(-2px)}
  .mcard.on{
    background:linear-gradient(135deg,rgba(99,102,241,.28),rgba(236,72,153,.18));
    border-color:var(--cyan);box-shadow:0 0 18px rgba(34,211,238,.22);
  }
  .mcard .mi{font-size:19px}
  .mcard .mt{font-size:12.5px;font-weight:900;color:#fff}
  .mcard .ms{font-size:10.5px;color:var(--muted);line-height:1.25}

  /* 5 Exact Visual Shape Picker Cards (Matching Reference!) */
  .shape-strip{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin:6px 0 8px}
  .sh-card{
    padding:7px 4px;border-radius:13px;background:rgba(15,23,42,.9);border:1.5px solid var(--line);
    display:flex;flex-direction:column;align-items:center;gap:5px;cursor:pointer;transition:.15s;
  }
  .sh-card:hover{border-color:rgba(34,211,238,.6);transform:translateY(-2px)}
  .sh-card.on{border-color:var(--cyan);background:rgba(34,211,238,.16);box-shadow:0 0 14px rgba(34,211,238,.28)}
  .sh-box{width:30px;height:30px;background:linear-gradient(135deg,#818cf8,#22d3ee);border:1.5px solid rgba(255,255,255,.55)}
  .sh-box.s-none{border-radius:6px;background:transparent;border:1.5px dashed #94a3b8}
  .sh-box.s-barely{border-radius:4px}
  .sh-box.s-rounded{border-radius:8px}
  .sh-box.s-very{border-radius:12px}
  .sh-box.s-square{border-radius:0px}
  .sh-box.s-circle{border-radius:50%}
  .sh-lbl{font-size:9.5px;font-weight:800;color:#cbd5e1;text-align:center;line-height:1.1}

  .chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
  .chip{
    padding:6px 11px;border-radius:999px;font-size:11.5px;font-weight:800;cursor:pointer;
    background:var(--card2);border:1px solid var(--line);color:#cbd5e1;transition:.14s;
  }
  .chip:hover{border-color:var(--cyan);color:#fff}
  .chip.on{background:linear-gradient(135deg,rgba(99,102,241,.42),rgba(168,85,247,.36));border-color:#a5b4fc;color:#fff}

  .sgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px}
  .sitem{
    position:relative;aspect-ratio:1;border-radius:15px;padding:6px;
    background:rgba(30,41,59,.72);border:1.5px solid rgba(148,163,184,.14);
    display:flex;align-items:center;justify-content:center;cursor:pointer;overflow:hidden;transition:.16s;
  }
  .sitem:hover{transform:translateY(-2px) scale(1.03);border-color:rgba(129,140,248,.65);box-shadow:0 8px 18px rgba(0,0,0,.35)}
  .sitem.sel{border-color:var(--cyan);background:rgba(34,211,238,.14);box-shadow:0 0 14px rgba(34,211,238,.24)}
  .sitem img{width:100%;height:100%;object-fit:contain;pointer-events:none}
  .sbadge{
    position:absolute;top:4px;left:4px;font-size:9px;font-weight:900;padding:2px 5px;
    border-radius:6px;background:rgba(2,6,23,.82);color:#e2e8f0;
  }
  .scheck{
    position:absolute;top:4px;right:4px;width:18px;height:18px;border-radius:6px;
    background:rgba(2,6,23,.75);border:1px solid rgba(255,255,255,.35);
    display:grid;place-items:center;font-size:11px;font-weight:900;color:#fff;
  }
  .sitem.sel .scheck{background:var(--cyan);color:#020617;border-color:var(--cyan)}
  .semoji{position:absolute;bottom:3px;right:4px;font-size:12px;filter:drop-shadow(0 1px 3px #000)}

  /* fStik-Style Interactive Emoji Picker */
  .em-bar{
    display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 10px;
    border-radius:14px;background:rgba(10,16,32,.9);border:1px solid var(--line);margin-bottom:8px;min-height:44px;
  }
  .em-tag{
    display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border-radius:10px;
    background:rgba(99,102,241,.28);border:1px solid rgba(129,140,248,.5);font-size:16px;
  }
  .em-tag button{
    background:none;border:none;color:#cbd5e1;font-size:12px;font-weight:900;cursor:pointer;padding:0;line-height:1;
  }
  .em-grid{display:grid;grid-template-columns:repeat(8,1fr);gap:5px}
  .em-btn{
    aspect-ratio:1;border-radius:11px;border:1.5px solid transparent;background:rgba(30,41,59,.72);
    font-size:19px;display:grid;place-items:center;cursor:pointer;transition:.13s;padding:0;
  }
  .em-btn:hover{transform:scale(1.14);background:rgba(99,102,241,.25);border-color:rgba(129,140,248,.6)}
  .em-btn.on{border-color:var(--cyan);background:rgba(34,211,238,.2)}
  .em-more{
    grid-column:span 2;border-radius:11px;border:1px solid var(--line);background:rgba(30,41,59,.85);
    color:#cbd5e1;font-size:11.5px;font-weight:800;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:4px;
  }

  /* Stage & Chat Preview */
  .stage-box{
    border-radius:18px;padding:14px;border:1px solid var(--line);
    display:flex;align-items:center;justify-content:center;min-height:208px;position:relative;transition:.2s;
  }
  .stage-box.bg-checker{background:repeating-conic-gradient(#1e293b 0% 25%,#0f172a 0% 50%) 50%/18px 18px}
  .stage-box.bg-dark{background:#090d16}
  .stage-box.bg-light{background:#f1f5f9}
  .stage-box img{max-width:190px;max-height:190px;object-fit:contain;filter:drop-shadow(0 8px 18px rgba(0,0,0,.45));transition:.18s}
  .swatch-row{display:flex;align-items:center;justify-content:space-between;margin-top:8px}
  .swatches{display:flex;gap:8px;align-items:center}
  .sw{
    width:20px;height:20px;border-radius:50%;border:2px solid rgba(255,255,255,.35);cursor:pointer;transition:.14s;
  }
  .sw.on{border-color:var(--cyan);transform:scale(1.18);box-shadow:0 0 10px rgba(34,211,238,.7)}
  .sw.s1{background:#090d16}
  .sw.s2{background:repeating-conic-gradient(#334155 0% 25%,#0f172a 0% 50%) 50%/8px 8px}
  .sw.s3{background:#f8fafc}
  .sw.s4{background:linear-gradient(135deg,#312e81,#0ea5e9)}

  .chat-sim{
    border-radius:18px;padding:12px;border:1px solid var(--line);overflow:hidden;
    transition:.2s;min-height:220px;display:flex;flex-direction:column;gap:8px;
  }
  .chat-sim.dark{background:linear-gradient(160deg,#0f172a,#17212b 60%,#0b141a);color:#f1f5f9}
  .chat-sim.light{background:linear-gradient(160deg,#dbeafe,#dcfce7 55%,#fef9c3);color:#0f172a}
  .chat-sim.midnight{background:radial-gradient(circle at top right,#312e81,#0f172a 65%,#020617);color:#f8fafc}
  .chat-hdr{display:flex;align-items:center;justify-content:space-between;font-size:11.5px;font-weight:800;padding-bottom:6px;border-bottom:1px solid rgba(148,163,184,.2)}
  .bub{max-width:82%;padding:8px 11px;border-radius:14px;font-size:12.5px;line-height:1.35}
  .bub.in{align-self:flex-start;background:rgba(30,41,59,.92);color:#f1f5f9;border-bottom-left-radius:4px}
  .chat-sim.light .bub.in{background:#fff;color:#0f172a;box-shadow:0 2px 6px rgba(0,0,0,.08)}
  .stk-msg{align-self:flex-end;display:flex;flex-direction:column;align-items:flex-end;gap:4px}
  .stk-msg img{width:154px;height:154px;object-fit:contain;cursor:pointer;transition:.16s}
  .stk-meta{font-size:10px;font-weight:700;padding:2px 7px;border-radius:999px;background:rgba(2,6,23,.65);color:#e2e8f0}
  .react-row{display:flex;gap:4px}
  .rpill{font-size:11px;padding:2px 7px;border-radius:999px;background:rgba(99,102,241,.28);border:1px solid rgba(129,140,248,.4);cursor:pointer;color:#fff}

  /* Merger Queue Row */
  .merge-item{
    display:flex;align-items:center;gap:10px;padding:9px 11px;border-radius:15px;
    background:rgba(30,41,59,.75);border:1px solid var(--line);margin-bottom:7px;transition:.15s;
  }
  .merge-item:hover{border-color:var(--cyan)}
  .merge-thumb{width:40px;height:40px;border-radius:10px;background:rgba(2,6,23,.6);object-fit:contain;padding:3px;flex-shrink:0}
  .merge-bar{height:9px;border-radius:999px;background:rgba(148,163,184,.2);overflow:hidden;margin:8px 0 4px}
  .merge-fill{height:100%;width:0%;background:linear-gradient(90deg,var(--pri),var(--pink),var(--cyan));transition:width .25s}

  .pack-row{
    display:flex;align-items:center;justify-content:space-between;gap:10px;
    padding:10px 12px;border-radius:15px;background:var(--card2);border:1px solid var(--line);margin-bottom:8px;transition:.15s;
  }
  .pack-row:hover{border-color:rgba(129,140,248,.5)}
  .pack-info{min-width:0;flex:1}
  .pack-t{font-size:13.5px;font-weight:900;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .pack-m{font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}

  .prog-wrap{margin-top:10px;display:none}
  .prog-bar{height:8px;border-radius:999px;background:rgba(148,163,184,.2);overflow:hidden}
  .prog-fill{height:100%;width:0%;background:linear-gradient(90deg,var(--pri),var(--pink),var(--cyan));transition:width .25s}
  .prog-txt{font-size:11.5px;color:#cbd5e1;margin-top:5px;font-weight:700}

  .slug-status{font-size:11.5px;font-weight:800;margin-top:4px;min-height:16px}
  .ok-txt{color:#34d399}.err-txt{color:#fb7185}.warn-txt{color:#fbbf24}

  /* Floating 5-Tab Bottom Dock */
  .bnav{
    position:fixed;bottom:0;left:0;right:0;z-index:50;
    background:rgba(5,8,20,.92);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);
    border-top:1px solid var(--line);display:grid;grid-template-columns:repeat(5,1fr);
    padding:6px 6px max(8px,env(safe-area-inset-bottom));gap:3px;
  }
  .nb{
    background:none;border:none;color:var(--muted);display:flex;flex-direction:column;
    align-items:center;gap:2px;font-size:10px;font-weight:800;padding:6px 2px;cursor:pointer;border-radius:13px;transition:.16s;
  }
  .nb .ni{font-size:18px;line-height:1}
  .nb.active{
    color:#fff;background:linear-gradient(135deg,rgba(99,102,241,.35),rgba(236,72,153,.24));
    box-shadow:inset 0 0 0 1px rgba(129,140,248,.45);
  }

  /* fStik-Style Inspector Modal */
  .modal-bg{
    position:fixed;inset:0;z-index:80;background:rgba(2,6,23,.82);backdrop-filter:blur(8px);
    display:none;align-items:flex-end;justify-content:center;padding:8px;
  }
  .modal-bg.open{display:flex}
  .modal{
    width:100%;max-width:520px;max-height:90vh;overflow-y:auto;
    background:#0c1324;border:1px solid rgba(129,140,248,.42);border-radius:24px;padding:15px;
    box-shadow:0 24px 60px rgba(0,0,0,.75);
  }
  .modal-top{
    display:flex;align-items:center;justify-content:space-between;gap:8px;
    padding-bottom:10px;border-bottom:1px solid var(--line);margin-bottom:10px;
  }
  .step-nav{display:flex;align-items:center;gap:6px}
  .step-btn{
    width:32px;height:32px;border-radius:10px;border:1px solid var(--line);background:var(--card2);
    color:#fff;font-size:15px;font-weight:900;cursor:pointer;display:grid;place-items:center;
  }
  .step-btn:hover{border-color:var(--cyan)}

  .toast{
    position:fixed;top:64px;left:50%;transform:translateX(-50%);z-index:99;
    background:rgba(15,23,42,.96);border:1px solid var(--cyan);color:#fff;padding:9px 16px;
    border-radius:999px;font-size:12.5px;font-weight:800;box-shadow:0 10px 30px rgba(0,0,0,.65);
    display:none;max-width:92%;text-align:center;
  }
  input[type=range]{width:100%;accent-color:var(--cyan)}
  .switch-row{display:flex;align-items:center;justify-content:space-between;padding:6px 0;font-size:12.5px;font-weight:700}
  details summary{cursor:pointer;font-size:12px;font-weight:800;color:#94a3b8;padding:6px 0;list-style:none;display:flex;justify-content:space-between}
</style>
</head>
<body>

<div class="aurora-bg">
  <div class="orb o1"></div><div class="orb o2"></div><div class="orb o3"></div>
</div>
<div id="cursor-glow"></div>
<div id="cursor-ring"></div>
<canvas id="fx-canvas"></canvas>

<div class="topbar">
  <div class="brand">
    <div class="logo">🎨</div>
    <div style="min-width:0">
      <div class="btitle">ELISHA STICKER STUDIO PRO</div>
      <div class="bsub" id="hdr-sub">Loading studio...</div>
    </div>
  </div>
  <div class="top-actions">
    <button class="icon-pill on" id="fx-btn" onclick="toggleCursorFX()" title="Mouse Cursor & Sparkle FX">✨ FX</button>
    <button class="icon-pill" id="fs-btn" onclick="toggleFullscreen()" title="Full / Half Screen">⛶</button>
    <span class="pill" id="hdr-pill">📦 0</span>
  </div>
</div>

<div class="toast" id="toast"></div>

<div class="wrap">

  <!-- ====================================================================== -->
  <!-- TAB 1: CLONE + STICKER<->EMOJI WHOLE PACK + PACK SHAPE CHANGER         -->
  <!-- ====================================================================== -->
  <div class="tab active" id="tab-clone">
    <div class="card">
      <div class="chdr">
        <div class="ctitle">⚡ Clone · Convert · Shape Pack</div>
        <span class="pill" id="clone-mode-badge">All-in-One</span>
      </div>

      <label>Paste Pack Link or Short Name</label>
      <div class="row-auto">
        <input type="text" id="cl-src" placeholder="t.me/addstickers/... ya t.me/addemoji/..." />
        <button class="btn btn-cyan" onclick="inspectSourcePack()">🔍 Load</button>
      </div>

      <div id="cl-loaded-area" style="display:none;margin-top:11px">
        <div class="pack-row">
          <div class="pack-info">
            <div class="pack-t" id="cl-src-title">-</div>
            <div class="pack-m" id="cl-src-meta">-</div>
          </div>
          <button class="btn btn-ghost btn-sm" onclick="toggleSelectAllClone()">☑️ All/None</button>
        </div>

        <div class="row" style="margin-top:6px">
          <button class="btn btn-ghost btn-sm" onclick="addLoadedPackToMerger()">🔗 Add to Merger</button>
          <button class="btn btn-ghost btn-sm" onclick="addSelectedToMashup()">🧩 To Mashup</button>
          <button class="btn btn-ghost btn-sm" onclick="exportPackZip(CL_PACK.name)">📦 ZIP</button>
        </div>

        <div class="sgrid" id="cl-grid"></div>
      </div>
    </div>

    <div class="card">
      <div class="ctitle" style="margin-bottom:6px">🎯 Choose Whole-Pack Action</div>
      <div class="mode-grid">
        <button class="mcard on" data-mode="clone" onclick="pickCloneMode('clone',this)">
          <span class="mi">🔄</span>
          <span class="mt">Clone &amp; Link Change</span>
          <span class="ms">Apna Name + New Custom Link</span>
        </button>
        <button class="mcard" data-mode="to_emoji" onclick="pickCloneMode('to_emoji',this)">
          <span class="mi">😀</span>
          <span class="mt">Sticker → Emoji Pack</span>
          <span class="ms">Whole Pack 512→100 (Static &amp; Video)</span>
        </button>
        <button class="mcard" data-mode="to_sticker" onclick="pickCloneMode('to_sticker',this)">
          <span class="mi">🖼️</span>
          <span class="mt">Emoji → Sticker Pack</span>
          <span class="ms">Whole Pack 100→512 Regular</span>
        </button>
        <button class="mcard" data-mode="shape_pack" onclick="pickCloneMode('shape_pack',this)">
          <span class="mi">🔷</span>
          <span class="mt">Whole Pack Shape</span>
          <span class="ms">Circle / Rounded / Square Cut</span>
        </button>
      </div>

      <label>🔷 Choose Sticker Shape (Applies to Whole Pack)</label>
      <div class="shape-strip" id="cl-shapes">
        <div class="sh-card on" data-sh="none" onclick="pickShape('cl','none',this)"><div class="sh-box s-none"></div><span class="sh-lbl">Original</span></div>
        <div class="sh-card" data-sh="barely_rounded" onclick="pickShape('cl','barely_rounded',this)"><div class="sh-box s-barely"></div><span class="sh-lbl">Barely</span></div>
        <div class="sh-card" data-sh="rounded" onclick="pickShape('cl','rounded',this)"><div class="sh-box s-rounded"></div><span class="sh-lbl">Rounded</span></div>
        <div class="sh-card" data-sh="very_rounded" onclick="pickShape('cl','very_rounded',this)"><div class="sh-box s-very"></div><span class="sh-lbl">Very Rnd</span></div>
        <div class="sh-card" data-sh="square" onclick="pickShape('cl','square',this)"><div class="sh-box s-square"></div><span class="sh-lbl">Square</span></div>
        <div class="sh-card" data-sh="circle" onclick="pickShape('cl','circle',this)"><div class="sh-box s-circle"></div><span class="sh-lbl">Circle</span></div>
      </div>

      <label>New Pack Name (Apna Brand Title)</label>
      <input type="text" id="cl-title" maxlength="64" placeholder="e.g. ✨ Musaddik VIP Pack · @Elisha_m_bot" />

      <label>New Custom Pack Link Slug</label>
      <div class="row-auto">
        <input type="text" id="cl-slug" maxlength="44" placeholder="e.g. musaddik_vip_pack" oninput="debouncedCheckSlug('cl-slug','cl-slug-st')" />
        <button class="btn btn-ghost btn-sm" onclick="checkSlugNow('cl-slug','cl-slug-st')">Check</button>
      </div>
      <div class="slug-status" id="cl-slug-st"></div>

      <div class="row">
        <div>
          <label>Output Pack Type</label>
          <select id="cl-type">
            <option value="regular">🖼️ Regular Stickers (512×512 · max 120)</option>
            <option value="custom_emoji">😀 Custom Emoji Pack (100×100 · max 200)</option>
          </select>
        </div>
        <div>
          <label>Override Emoji (Optional)</label>
          <input type="text" id="cl-ovem" maxlength="20" placeholder="Blank = keep original" />
        </div>
      </div>

      <label>Watermark Stamp (Optional · Static Only)</label>
      <input type="text" id="cl-wm" maxlength="24" placeholder="@yourhandle (leave blank for lossless speed)" />

      <div class="switch-row" id="cl-delold-wrap" style="display:none">
        <span>🗑️ Delete old pack after Link Change?</span>
        <input type="checkbox" id="cl-delold" />
      </div>

      <button class="btn btn-pri w100" style="margin-top:10px" id="cl-go-btn" onclick="startCloneJob()">
        🚀 Build Pack Now
      </button>

      <div class="prog-wrap" id="cl-prog">
        <div class="prog-bar"><div class="prog-fill" id="cl-prog-fill"></div></div>
        <div class="prog-txt" id="cl-prog-txt">Preparing...</div>
      </div>
      <div id="cl-done-box" style="margin-top:10px"></div>
    </div>
  </div>

  <!-- ====================================================================== -->
  <!-- TAB 2: MERGE 2, 3 ... UP TO 10 PACKS IN ONE!                           -->
  <!-- ====================================================================== -->
  <div class="tab" id="tab-merge">
    <div class="card">
      <div class="chdr">
        <div class="ctitle">🔗 Multi-Pack Merger (2 to 10 Packs)</div>
        <span class="pill" id="mg-count-pill">0 / 10 Packs</span>
      </div>
      <p class="csub">2, 3, 4 … ya <b>10 alag-alag sticker / emoji packs</b> ko jod kar <b>EK Single Super-Pack</b> banao! Duplicates automatically hat jayenge.</p>

      <label>Add Pack Link ya Short Name (Max 10 Packs)</label>
      <div class="row-auto">
        <input type="text" id="mg-input" placeholder="t.me/addstickers/Pack1 ..." onkeydown="if(event.key==='Enter')addPackToMerger()" />
        <button class="btn btn-cyan" onclick="addPackToMerger()">➕ Add</button>
      </div>

      <div id="mg-mypacks-quick" style="margin-top:8px"></div>

      <div id="mg-list" style="margin-top:10px"></div>

      <div class="merge-bar"><div class="merge-fill" id="mg-cap-fill"></div></div>
      <div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:800;color:#cbd5e1">
        <span id="mg-cap-txt">0 stickers queued</span>
        <button class="btn btn-ghost btn-sm" style="padding:3px 8px;font-size:10.5px" onclick="clearMerger()">🗑️ Clear All</button>
      </div>
    </div>

    <div class="card">
      <div class="ctitle" style="margin-bottom:6px">🚀 Combined Pack Settings</div>
      <label>Merged Pack Name</label>
      <input type="text" id="mg-title" maxlength="64" placeholder="e.g. 🔥 Mega 10-in-1 Pack · @Elisha_m_bot" />

      <label>Custom Link Slug</label>
      <div class="row-auto">
        <input type="text" id="mg-slug" maxlength="44" placeholder="e.g. mega_merged_pack" oninput="debouncedCheckSlug('mg-slug','mg-slug-st')" />
        <button class="btn btn-ghost btn-sm" onclick="checkSlugNow('mg-slug','mg-slug-st')">Check</button>
      </div>
      <div class="slug-status" id="mg-slug-st"></div>

      <label>Output Pack Type</label>
      <select id="mg-type" onchange="renderMergerList()">
        <option value="regular">🖼️ Regular Sticker Pack (max 120 stickers)</option>
        <option value="custom_emoji">😀 Custom Emoji Pack (max 200 emojis)</option>
      </select>

      <label>🔷 Uniform Shape (Optional)</label>
      <div class="shape-strip" id="mg-shapes">
        <div class="sh-card on" data-sh="none" onclick="pickShape('mg','none',this)"><div class="sh-box s-none"></div><span class="sh-lbl">Original</span></div>
        <div class="sh-card" data-sh="barely_rounded" onclick="pickShape('mg','barely_rounded',this)"><div class="sh-box s-barely"></div><span class="sh-lbl">Barely</span></div>
        <div class="sh-card" data-sh="rounded" onclick="pickShape('mg','rounded',this)"><div class="sh-box s-rounded"></div><span class="sh-lbl">Rounded</span></div>
        <div class="sh-card" data-sh="very_rounded" onclick="pickShape('mg','very_rounded',this)"><div class="sh-box s-very"></div><span class="sh-lbl">Very Rnd</span></div>
        <div class="sh-card" data-sh="square" onclick="pickShape('mg','square',this)"><div class="sh-box s-square"></div><span class="sh-lbl">Square</span></div>
        <div class="sh-card" data-sh="circle" onclick="pickShape('mg','circle',this)"><div class="sh-box s-circle"></div><span class="sh-lbl">Circle</span></div>
      </div>

      <div class="switch-row">
        <span>✨ Auto-Remove Duplicate Stickers</span>
        <input type="checkbox" id="mg-dedupe" checked />
      </div>

      <button class="btn btn-pri w100" style="margin-top:8px" id="mg-go-btn" onclick="startMergeJob()">
        🔥 Merge All Packs into ONE
      </button>

      <div class="prog-wrap" id="mg-prog">
        <div class="prog-bar"><div class="prog-fill" id="mg-prog-fill"></div></div>
        <div class="prog-txt" id="mg-prog-txt">Merging...</div>
      </div>
      <div id="mg-done-box" style="margin-top:10px"></div>
    </div>
  </div>

  <!-- ====================================================================== -->
  <!-- TAB 3: ADD STICKER STUDIO + 5 SHAPES + LIVE CHAT PREVIEW               -->
  <!-- ====================================================================== -->
  <div class="tab" id="tab-editor">
    <div class="card">
      <div class="chdr">
        <div class="ctitle">🎨 Add Sticker Studio</div>
        <div class="chips" style="margin:0">
          <span class="chip on" id="mode-img-chip" onclick="switchEditorMode('image')">🖼️ Photo</span>
          <span class="chip" id="mode-txt-chip" onclick="switchEditorMode('text')">✨ Text</span>
        </div>
      </div>

      <div id="ed-image-panel">
        <input type="file" id="ed-file" accept="image/*" style="display:none" onchange="onEditorFilePicked(this)" />
        <button class="btn btn-cyan w100" onclick="document.getElementById('ed-file').click()">📁 Pick Photo / PNG / Meme from Gallery</button>

        <label>🔷 Choose Sticker Shape (5 Studio Shapes)</label>
        <div class="shape-strip" id="ed-shapes">
          <div class="sh-card on" data-sh="none" onclick="pickShape('ed','none',this)"><div class="sh-box s-none"></div><span class="sh-lbl">Original</span></div>
          <div class="sh-card" data-sh="barely_rounded" onclick="pickShape('ed','barely_rounded',this)"><div class="sh-box s-barely"></div><span class="sh-lbl">Barely</span></div>
          <div class="sh-card" data-sh="rounded" onclick="pickShape('ed','rounded',this)"><div class="sh-box s-rounded"></div><span class="sh-lbl">Rounded</span></div>
          <div class="sh-card" data-sh="very_rounded" onclick="pickShape('ed','very_rounded',this)"><div class="sh-box s-very"></div><span class="sh-lbl">Very Rnd</span></div>
          <div class="sh-card" data-sh="square" onclick="pickShape('ed','square',this)"><div class="sh-box s-square"></div><span class="sh-lbl">Square</span></div>
          <div class="sh-card" data-sh="circle" onclick="pickShape('ed','circle',this)"><div class="sh-box s-circle"></div><span class="sh-lbl">Circle</span></div>
        </div>

        <label>Die-Cut Outline Color &amp; Width</label>
        <div class="row-auto">
          <input type="color" id="ed-bcol" value="#ffffff" onchange="renderEditorCanvas()" style="width:46px;height:36px;border:none;background:none;padding:0" />
          <input type="range" id="ed-bw" min="0" max="16" value="5" oninput="renderEditorCanvas()" />
        </div>

        <div class="switch-row"><span>🪄 Smart Magic BG Remover</span><input type="checkbox" id="ed-rmbg" onchange="renderEditorCanvas()" /></div>
        <div class="switch-row"><span>🌫️ 3D Drop Shadow</span><input type="checkbox" id="ed-shadow" checked onchange="renderEditorCanvas()" /></div>

        <div class="row">
          <div><label>Top Caption</label><input type="text" id="ed-top" maxlength="40" placeholder="PADHLE BHAI" oninput="renderEditorCanvas()" /></div>
          <div><label>Bottom Caption</label><input type="text" id="ed-bot" maxlength="40" placeholder="NEET 2027 🔥" oninput="renderEditorCanvas()" /></div>
        </div>
        <label>Watermark Badge (Optional)</label>
        <input type="text" id="ed-wm" maxlength="26" placeholder="@your_channel" oninput="renderEditorCanvas()" />
      </div>

      <div id="ed-text-panel" style="display:none">
        <label>Sticker Text</label>
        <textarea id="tx-text" rows="2" maxlength="140">Padhle Bhai 🔥</textarea>
        <label>Designer Theme</label>
        <div class="chips" id="tx-themes">
          <span class="chip on" data-th="carbon" onclick="pickTextTheme(this)">🖤 Carbon</span>
          <span class="chip" data-th="neon" onclick="pickTextTheme(this)">⚡ Neon</span>
          <span class="chip" data-th="comic" onclick="pickTextTheme(this)">💥 Comic</span>
          <span class="chip" data-th="gold" onclick="pickTextTheme(this)">👑 Gold</span>
          <span class="chip" data-th="pastel" onclick="pickTextTheme(this)">🎀 Pastel</span>
          <span class="chip" data-th="fire" onclick="pickTextTheme(this)">🔥 Fire</span>
          <span class="chip" data-th="minimal" onclick="pickTextTheme(this)">✨ Minimal</span>
          <span class="chip" data-th="cutout" onclick="pickTextTheme(this)">📰 Cutout</span>
        </div>
        <div class="row">
          <div><label>Footer Tag</label><input type="text" id="tx-foot" maxlength="28" placeholder="@Elisha_m_bot" /></div>
          <div style="padding-top:22px"><label style="display:flex;align-items:center;gap:6px;margin:0"><input type="checkbox" id="tx-hand" /> ✍️ Hand Font</label></div>
        </div>
        <button class="btn btn-cyan w100" style="margin-top:8px" onclick="renderServerTextPreview()">🎨 Render HD Text Preview</button>
      </div>
    </div>

    <div class="card">
      <div class="chdr">
        <div class="ctitle">👁️ Live Preview</div>
        <div class="chips" style="margin:0">
          <span class="chip on" id="pv-chat-btn" onclick="switchPreviewView('chat')">💬 Chat</span>
          <span class="chip" id="pv-raw-btn" onclick="switchPreviewView('raw')">🧩 Transparent</span>
        </div>
      </div>
      <div id="pv-chat-wrap">
        <div class="chips" style="margin:0 0 8px 0">
          <span class="chip on" onclick="setSimTheme('dark',this)">🌙 Dark</span>
          <span class="chip" onclick="setSimTheme('light',this)">☀️ Light</span>
          <span class="chip" onclick="setSimTheme('midnight',this)">🌌 Midnight</span>
        </div>
        <div class="chat-sim dark" id="ed-chat-sim">
          <div class="chat-hdr"><span>👤 Study Bestie</span><span>online</span></div>
          <div class="bub in">Naya sticker bhejo dekhein kaisa lagta hai 👀</div>
          <div class="stk-msg">
            <img id="ed-chat-img" src="" style="display:none" onclick="bounceSticker(this)" />
            <div id="ed-chat-empty" style="font-size:12px;color:var(--muted);padding:24px 8px">Pick a photo or render text above!</div>
            <div class="react-row"><span class="rpill">❤️ 2</span><span class="rpill">🔥 5</span><span class="stk-meta">1:28 PM ✓✓</span></div>
          </div>
        </div>
      </div>
      <div id="pv-raw-wrap" style="display:none">
        <div class="stage-box bg-checker">
          <img id="ed-raw-img" src="" style="display:none" />
          <div id="ed-raw-empty" style="font-size:12px;color:var(--muted)">No sticker rendered yet</div>
        </div>
      </div>
      <canvas id="ed-canvas" width="512" height="512" style="display:none"></canvas>
    </div>

    <div class="card">
      <div class="ctitle" style="margin-bottom:6px">➕ Publish Sticker to Pack</div>
      <label>Target Pack</label>
      <select id="ed-target-pack" onchange="onTargetPackChange()"><option value="__new__">➕ Create Brand New Pack</option></select>
      <div id="ed-new-pack-fields">
        <label>New Pack Title</label><input type="text" id="ed-new-title" maxlength="64" placeholder="🔥 My Custom Pack" />
        <label>New Pack Link Slug</label><input type="text" id="ed-new-slug" maxlength="44" placeholder="my_custom_pack" oninput="debouncedCheckSlug('ed-new-slug','ed-slug-st')" />
        <div class="slug-status" id="ed-slug-st"></div>
        <label>Pack Type</label>
        <select id="ed-new-type">
          <option value="regular">🖼️ Regular Stickers (512×512)</option>
          <option value="custom_emoji">😀 Custom Emoji Pack (100×100)</option>
        </select>
      </div>

      <label>EMOJI (Tap to Add / Remove)</label>
      <div class="em-bar" id="ed-em-bar"></div>
      <div class="em-grid" id="ed-em-grid"></div>
      <details style="margin-top:6px">
        <summary><span>🔍 Search words</span><span>Optional ▾</span></summary>
        <input type="text" id="ed-kw" placeholder="study, cute, funny, haa" />
      </details>

      <div class="row" style="margin-top:10px">
        <button class="btn btn-ghost" onclick="sendEditorPreviewToDM()">📤 Test in DM</button>
        <button class="btn btn-ok" id="ed-add-btn" onclick="publishEditorSticker()">✅ Add to Pack</button>
      </div>
      <div id="ed-result-box" style="margin-top:10px"></div>
    </div>
  </div>

  <!-- ====================================================================== -->
  <!-- TAB 4: MY PACKS VAULT + fStik VISUAL INSPECTOR + BULK EMOJI            -->
  <!-- ====================================================================== -->
  <div class="tab" id="tab-packs">
    <div class="card">
      <div class="chdr">
        <div class="ctitle">📦 My Sticker &amp; Emoji Packs</div>
        <button class="btn btn-ghost btn-sm" onclick="refreshMyPacks()">🔄 Refresh</button>
      </div>
      <div id="my-packs-list"></div>
    </div>

    <div class="card" id="mgr-card" style="display:none">
      <div class="chdr">
        <div class="ctitle" id="mgr-title">Manage Pack</div>
        <button class="btn btn-ghost btn-sm" onclick="document.getElementById('mgr-card').style.display='none'">✕</button>
      </div>
      <div class="csub" id="mgr-link-lbl"></div>

      <label>✏️ Rename Pack Title</label>
      <div class="row-auto">
        <input type="text" id="mgr-new-title" maxlength="64" />
        <button class="btn btn-ok btn-sm" onclick="renameManagedPack()">Save</button>
      </div>

      <div class="row" style="margin-top:10px">
        <button class="btn btn-cyan btn-sm" onclick="openPackInTelegram(MGR_PACK.name, MGR_PACK.sticker_type)">📲 Open</button>
        <button class="btn btn-pri btn-sm" onclick="launchConvertForManaged()">🔄 Convert/Link</button>
        <button class="btn btn-ghost btn-sm" onclick="exportPackZip(MGR_PACK.name)">📦 ZIP</button>
      </div>

      <!-- Bulk Emoji Changer for Whole Pack -->
      <div style="margin-top:10px;padding:10px;border-radius:14px;background:rgba(10,16,32,.75);border:1px solid var(--line)">
        <div style="font-size:12px;font-weight:900;margin-bottom:6px">✨ Bulk Change Emoji (Whole Pack)</div>
        <div class="row-auto">
          <input type="text" id="mgr-bulk-em" placeholder="e.g. ⚜️ ya 🔥 ✨" />
          <button class="btn btn-pri btn-sm" id="mgr-bulk-btn" onclick="runBulkEmoji()">Apply All</button>
        </div>
        <div class="prog-wrap" id="mgr-bulk-prog">
          <div class="prog-bar"><div class="prog-fill" id="mgr-bulk-fill"></div></div>
          <div class="prog-txt" id="mgr-bulk-txt">Updating...</div>
        </div>
      </div>

      <p class="csub" style="margin-top:10px;margin-bottom:4px">👇 Tap ANY sticker: Visual Emoji Picker (`1 of N`), Live Shape Change, Reorder, Thumbnail, Chat Preview, or Delete!</p>
      <div class="sgrid" id="mgr-grid"></div>

      <button class="btn btn-err btn-sm w100" style="margin-top:14px" onclick="deleteManagedPack()">🗑️ Delete Entire Pack Permanently</button>
    </div>
  </div>

  <!-- ====================================================================== -->
  <!-- TAB 5: HAND-PICKED MASHUP MIXER TRAY                                   -->
  <!-- ====================================================================== -->
  <div class="tab" id="tab-mashup">
    <div class="card">
      <div class="chdr">
        <div class="ctitle">🧩 Hand-Picked Mashup Tray</div>
        <span class="pill" id="mix-count-pill">0 Staged</span>
      </div>
      <p class="csub">Clone tab mein kisi bhi pack se chune hue individual stickers yahan jama hote hain — sabko mix karke custom pack banao!</p>
      <div id="mix-empty" style="text-align:center;padding:22px 8px;color:var(--muted);font-size:12.5px">
        Abhi Tray khali hai! Tab 1 mein pack load karke <b>🧩 To Mashup</b> dabao.
      </div>
      <div class="sgrid" id="mix-grid"></div>
      <button class="btn btn-ghost btn-sm w100" style="margin-top:10px;display:none" id="mix-clear-btn" onclick="clearMashupTray()">🗑️ Clear Tray</button>
    </div>

    <div class="card">
      <div class="ctitle" style="margin-bottom:6px">🚀 Publish Mashup Pack</div>
      <label>Pack Name</label><input type="text" id="mix-title" maxlength="64" placeholder="🔥 Ultimate Mix Pack" />
      <label>Custom Link Slug</label><input type="text" id="mix-slug" maxlength="44" placeholder="ultimate_mix_pack" oninput="debouncedCheckSlug('mix-slug','mix-slug-st')" />
      <div class="slug-status" id="mix-slug-st"></div>
      <label>Pack Type</label>
      <select id="mix-type">
        <option value="regular">🖼️ Regular Stickers (max 120)</option>
        <option value="custom_emoji">😀 Custom Emoji Pack (max 200)</option>
      </select>
      <button class="btn btn-pri w100" style="margin-top:10px" id="mix-go-btn" onclick="startMashupJob()">⚡ Build Mashup Pack</button>
      <div class="prog-wrap" id="mix-prog">
        <div class="prog-bar"><div class="prog-fill" id="mix-prog-fill"></div></div>
        <div class="prog-txt" id="mix-prog-txt">Building...</div>
      </div>
      <div id="mix-done-box" style="margin-top:10px"></div>
    </div>
  </div>

</div>

<!-- 5-TAB FLOATING BOTTOM DOCK -->
<div class="bnav">
  <button class="nb active" data-t="clone" onclick="switchTab('clone',this)"><span class="ni">🔄</span>Clone/Conv</button>
  <button class="nb" data-t="merge" onclick="switchTab('merge',this)"><span class="ni">🔗</span>Merge 2-10</button>
  <button class="nb" data-t="editor" onclick="switchTab('editor',this)"><span class="ni">🎨</span>Add/Edit</button>
  <button class="nb" data-t="packs" onclick="switchTab('packs',this)"><span class="ni">📦</span>My Packs</button>
  <button class="nb" data-t="mashup" onclick="switchTab('mashup',this)"><span class="ni">🧩</span>Mashup</button>
</div>

<!-- ====================================================================== -->
<!-- fStik-STYLE VISUAL STICKER INSPECTOR MODAL (1 of N + EMOJI + 5 SHAPES) -->
<!-- ====================================================================== -->
<div class="modal-bg" id="stk-modal" onclick="if(event.target===this)closeStkModal()">
  <div class="modal">
    <div class="modal-top">
      <span style="font-size:14px;font-weight:900" id="sm-counter">1 of 1</span>
      <div class="step-nav">
        <button class="step-btn" onclick="stepModal(-1)">‹</button>
        <button class="step-btn" onclick="stepModal(1)">›</button>
        <button class="btn btn-ghost btn-sm" onclick="closeStkModal()">Done</button>
      </div>
    </div>

    <!-- Stage OR Chat Preview -->
    <div id="sm-stage-wrap">
      <div class="stage-box bg-checker" id="sm-stage">
        <img id="sm-img" src="" onclick="bounceSticker(this)" />
      </div>
    </div>
    <div id="sm-chat-wrap" style="display:none">
      <div class="chat-sim dark">
        <div class="chat-hdr"><span>💬 Live Chat Preview</span><span id="sm-chat-fmt">WEBP</span></div>
        <div class="bub in">Ye sticker mast hai 😍</div>
        <div class="stk-msg">
          <img id="sm-chat-img" src="" onclick="bounceSticker(this)" />
          <div class="react-row"><span class="rpill">🔥 3</span><span class="rpill">❤️ 2</span><span class="stk-meta">1:28 PM ✓✓</span></div>
        </div>
      </div>
    </div>

    <div class="swatch-row">
      <span style="font-size:11.5px;font-weight:800;color:var(--muted)" id="sm-spec">Static 512×512</span>
      <div class="swatches">
        <div class="sw s1" onclick="setModalBg('dark',this)" title="Dark"></div>
        <div class="sw s2 on" onclick="setModalBg('checker',this)" title="Transparent"></div>
        <div class="sw s3" onclick="setModalBg('light',this)" title="Light"></div>
        <div class="sw s4" onclick="setModalBg('chat',this)" title="Live Chat Preview"></div>
      </div>
    </div>

    <!-- Visual Emoji Picker (fStik Style!) -->
    <div id="sm-mgr-actions" style="display:none;margin-top:10px">
      <label style="margin-top:2px">EMOJI</label>
      <div class="em-bar" id="sm-em-bar"></div>
      <div class="em-grid" id="sm-em-grid"></div>
      <div class="em-grid" id="sm-em-more-grid" style="display:none;margin-top:6px"></div>

      <details style="margin-top:6px">
        <summary><span>🔍 Search words</span><span>Optional ▾</span></summary>
        <input type="text" id="sm-edit-kw" placeholder="e.g. haa, cute, yes, cat" />
      </details>

      <button class="btn btn-ok w100" style="margin-top:8px" onclick="saveModalStickerMeta()">💾 Save Emoji &amp; Search Words</button>

      <!-- Live 5-Shape Changer for this Sticker! -->
      <label style="margin-top:12px">🔷 Change This Sticker Shape Live</label>
      <div class="shape-strip" id="sm-shapes">
        <div class="sh-card" data-sh="barely_rounded" onclick="applyModalShape('barely_rounded')"><div class="sh-box s-barely"></div><span class="sh-lbl">Barely</span></div>
        <div class="sh-card" data-sh="rounded" onclick="applyModalShape('rounded')"><div class="sh-box s-rounded"></div><span class="sh-lbl">Rounded</span></div>
        <div class="sh-card" data-sh="very_rounded" onclick="applyModalShape('very_rounded')"><div class="sh-box s-very"></div><span class="sh-lbl">Very Rnd</span></div>
        <div class="sh-card" data-sh="square" onclick="applyModalShape('square')"><div class="sh-box s-square"></div><span class="sh-lbl">Square</span></div>
        <div class="sh-card" data-sh="circle" onclick="applyModalShape('circle')"><div class="sh-box s-circle"></div><span class="sh-lbl">Circle</span></div>
        <div class="sh-card" onclick="setModalAsThumb()"><div style="font-size:20px;line-height:30px">🖼️</div><span class="sh-lbl">Thumb</span></div>
      </div>

      <div class="row" style="margin-top:10px">
        <button class="btn btn-ghost btn-sm" onclick="reorderModalSticker(0)">⭐ First</button>
        <button class="btn btn-ghost btn-sm" onclick="reorderModalSticker(Math.max(0, MODAL_IDX-1))">◀ Left</button>
        <button class="btn btn-ghost btn-sm" onclick="reorderModalSticker(MODAL_IDX+1)">▶ Right</button>
        <button class="btn btn-ghost btn-sm" onclick="sendModalStickerDM()">📤 DM</button>
        <button class="btn btn-err btn-sm" onclick="deleteModalSticker()">🗑️</button>
      </div>
    </div>

    <div id="sm-readonly-actions" style="display:none;margin-top:10px">
      <div class="row">
        <button class="btn btn-cyan btn-sm" onclick="sendModalStickerDM()">📤 Send to My DM</button>
        <button class="btn btn-pri btn-sm" onclick="addModalToMashup()">🧩 Add to Mashup</button>
      </div>
    </div>
  </div>
</div>

<script>
const tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
if (tg) { tg.ready(); tg.expand(); }
const INIT_DATA = tg ? (tg.initData || "") : "";
const QS = new URLSearchParams(location.search);

let BOT_UN = "Elisha_m_bot";
let MY_PACKS = [];
let CL_PACK = null;
let CL_SELECTED = new Set();
let CL_MODE = "clone";
let SHAPES = { cl: "none", mg: "none", ed: "none" };
let MERGE_PACKS = [];
let MASHUP_ITEMS = [];
let MGR_PACK = null;
let MODAL_LIST = [];
let MODAL_IDX = 0;
let MODAL_CAN_MGR = false;
let MODAL_EMOJIS = ["✨"];
let ED_EMOJIS = ["✨"];
let ED_MODE = "image";
let ED_IMG_OBJ = null;
let ED_CURRENT_DATA_URL = "";
let TX_THEME = "carbon";
let SLUG_TIMERS = {};
let IS_FULLSCREEN = false;
let FX_ON = true;

const QUICK_EMOJIS = ["❤️","😢","😂","😍","😊","👍","🔥","😮","⚜️","🥰","🥺","🤗","😻","😃"];
const MORE_EMOJIS = [
  "✨","👑","💀","😭","😎","🤩","🥳","😡","🤯","😴","💯","🚀","💎","⚡","🎉","🫶",
  "🙏","👏","💔","😈","👻","🤡","🐱","🐶","🦋","🌸","🌙","☀️","📚","🏆","🎯","🎵"
];

function toast(msg, ms=2600){
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.display = "block";
  clearTimeout(window._tTmr);
  window._tTmr = setTimeout(() => { el.style.display = "none"; }, ms);
}

// =============================================================================
// FULLSCREEN / HALF-SCREEN TOGGLE & INTERACTIVE MOUSE CURSOR SPARKLE FX
// =============================================================================
function toggleFullscreen(){
  IS_FULLSCREEN = !IS_FULLSCREEN;
  const btn = document.getElementById("fs-btn");
  btn.classList.toggle("on", IS_FULLSCREEN);
  if (tg) {
    try {
      if (IS_FULLSCREEN && tg.requestFullscreen) tg.requestFullscreen();
      else if (!IS_FULLSCREEN && tg.exitFullscreen) tg.exitFullscreen();
      else tg.expand();
    } catch(e) { tg.expand(); }
  }
  toast(IS_FULLSCREEN ? "⛶ Full-Screen Mode" : "⊟ Half-Screen Mode", 1400);
}

function toggleCursorFX(){
  FX_ON = !FX_ON;
  document.body.classList.toggle("fx-off", !FX_ON);
  document.getElementById("fx-btn").classList.toggle("on", FX_ON);
  toast(FX_ON ? "✨ Cursor & Sparkle FX ON" : "Cursor FX OFF", 1400);
}

(function initCursorAndSparkleFX(){
  const canvas = document.getElementById("fx-canvas");
  const ctx = canvas.getContext("2d");
  const glow = document.getElementById("cursor-glow");
  const ring = document.getElementById("cursor-ring");
  const colors = ["#22d3ee","#a855f7","#ec4899","#818cf8","#fde047"];
  let particles = [];
  let mx = -999, my = -999, rx = -999, ry = -999, lastSpawn = 0;

  function resize(){ canvas.width = window.innerWidth; canvas.height = window.innerHeight; }
  resize();
  window.addEventListener("resize", resize);

  function spawn(x, y, count, speed){
    if (!FX_ON) return;
    for (let i = 0; i < count; i++) {
      if (particles.length > 75) particles.shift();
      const ang = Math.random() * Math.PI * 2;
      const spd = (0.4 + Math.random() * speed);
      particles.push({
        x, y,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 0.35,
        size: 1.8 + Math.random() * 2.8,
        alpha: 1,
        decay: 0.024 + Math.random() * 0.022,
        col: colors[(Math.random() * colors.length) | 0]
      });
    }
  }

  function onPointer(x, y, isTouch){
    if (!FX_ON) return;
    mx = x; my = y;
    if (!isTouch) {
      glow.style.opacity = "1";
      ring.style.opacity = "1";
    }
    const now = performance.now();
    if (now - lastSpawn > 24) {
      lastSpawn = now;
      spawn(x, y, isTouch ? 2 : 1, 1.3);
    }
    // Magnetic spotlight tracking on hovered card!
    const el = document.elementFromPoint(x, y);
    const card = el && el.closest ? el.closest(".card") : null;
    if (card) {
      const r = card.getBoundingClientRect();
      card.style.setProperty("--mx", (x - r.left) + "px");
      card.style.setProperty("--my", (y - r.top) + "px");
    }
    const hot = el && el.closest && el.closest("button,.sitem,.mcard,.sh-card,.em-btn");
    ring.classList.toggle("hot", Boolean(hot));
  }

  window.addEventListener("mousemove", e => onPointer(e.clientX, e.clientY, false), {passive:true});
  window.addEventListener("touchmove", e => {
    if (e.touches && e.touches[0]) onPointer(e.touches[0].clientX, e.touches[0].clientY, true);
  }, {passive:true});
  window.addEventListener("mousedown", e => spawn(e.clientX, e.clientY, 10, 3.0), {passive:true});
  window.addEventListener("touchstart", e => {
    if (e.touches && e.touches[0]) spawn(e.touches[0].clientX, e.touches[0].clientY, 8, 2.6);
  }, {passive:true});
  window.addEventListener("mouseleave", () => { glow.style.opacity = "0"; ring.style.opacity = "0"; });

  function loop(){
    if (FX_ON) {
      if (mx > -500) {
        if (rx < -500) { rx = mx; ry = my; }
        rx += (mx - rx) * 0.22;
        ry += (my - ry) * 0.22;
        glow.style.transform = `translate3d(${rx - 120}px,${ry - 120}px,0)`;
        ring.style.transform = `translate3d(${rx - (ring.classList.contains("hot")?19:13)}px,${ry - (ring.classList.contains("hot")?19:13)}px,0)`;
      }
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        p.x += p.vx; p.y += p.vy; p.alpha -= p.decay;
        if (p.alpha <= 0) { particles.splice(i, 1); continue; }
        ctx.globalAlpha = p.alpha;
        ctx.fillStyle = p.col;
        ctx.shadowColor = p.col;
        ctx.shadowBlur = 8;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
      ctx.shadowBlur = 0;
    }
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
})();

// =============================================================================
// API & NAVIGATION HELPERS
// =============================================================================
async function api(path, opts={}){
  const headers = Object.assign({"X-Telegram-Init-Data": INIT_DATA}, opts.headers || {});
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.json);
    delete opts.json;
  }
  const r = await fetch(`/sticker-studio${path}`, Object.assign({cache:"no-store", headers}, opts));
  const d = await r.json().catch(() => ({ok:false, error:"Invalid server response"}));
  if (!r.ok && d.ok !== false) d.ok = false;
  return d;
}

function switchTab(name, btn){
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  document.getElementById("tab-"+name).classList.add("active");
  document.querySelectorAll(".nb").forEach(b => b.classList.remove("active"));
  const targetBtn = btn || document.querySelector(`.nb[data-t="${name}"]`);
  if (targetBtn) targetBtn.classList.add("active");
  if (name === "packs") refreshMyPacks();
  if (name === "merge") renderMergerQuickPicks();
  if (name === "mashup") renderMashupTray();
}

function bounceSticker(el){
  el.style.transform = "scale(1.14) rotate(-4deg)";
  setTimeout(() => { el.style.transform = ""; }, 220);
}

function openPackInTelegram(packName, stype){
  const path = stype === "custom_emoji" ? "addemoji" : "addstickers";
  const url = `https://t.me/${path}/${packName}`;
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank");
}

function stickerImgUrl(stk){
  const fid = stk.preview_file_id || stk.file_id;
  return `/sticker-studio/api/file/${encodeURIComponent(fid)}`;
}

function pickShape(scope, sh, el){
  SHAPES[scope] = sh;
  el.parentElement.querySelectorAll(".sh-card").forEach(c => c.classList.remove("on"));
  el.classList.add("on");
  if (scope === "ed") renderEditorCanvas();
}

// =============================================================================
// VISUAL EMOJI PICKER BUILDER (SHARED BY ADD EDITOR & INSPECTOR MODAL)
// =============================================================================
function renderEmojiPicker(barId, gridId, moreGridId, listRef, onChange){
  const bar = document.getElementById(barId);
  bar.innerHTML = "";
  if (!listRef.length) listRef.push("✨");
  listRef.forEach((em, idx) => {
    const tag = document.createElement("span");
    tag.className = "em-tag";
    tag.innerHTML = `<span>${em}</span><button title="Remove">×</button>`;
    tag.querySelector("button").onclick = () => {
      listRef.splice(idx, 1);
      if (!listRef.length) listRef.push("✨");
      onChange();
    };
    bar.appendChild(tag);
  });

  const grid = document.getElementById(gridId);
  grid.innerHTML = "";
  QUICK_EMOJIS.forEach(em => {
    const b = document.createElement("button");
    b.className = "em-btn" + (listRef.includes(em) ? " on" : "");
    b.textContent = em;
    b.onclick = () => {
      const i = listRef.indexOf(em);
      if (i >= 0) { if (listRef.length > 1) listRef.splice(i, 1); }
      else { if (listRef.length >= 6) listRef.shift(); listRef.push(em); }
      onChange();
    };
    grid.appendChild(b);
  });

  if (moreGridId) {
    const mb = document.createElement("button");
    mb.className = "em-more";
    mb.textContent = "☺ More";
    mb.onclick = () => {
      const mg = document.getElementById(moreGridId);
      mg.style.display = mg.style.display === "none" ? "grid" : "none";
    };
    grid.appendChild(mb);

    const mg = document.getElementById(moreGridId);
    mg.innerHTML = "";
    MORE_EMOJIS.forEach(em => {
      const b = document.createElement("button");
      b.className = "em-btn" + (listRef.includes(em) ? " on" : "");
      b.textContent = em;
      b.onclick = () => {
        const i = listRef.indexOf(em);
        if (i >= 0) { if (listRef.length > 1) listRef.splice(i, 1); }
        else { if (listRef.length >= 6) listRef.shift(); listRef.push(em); }
        onChange();
      };
      mg.appendChild(b);
    });
  }
}

function refreshEditorEmojiPicker(){
  renderEmojiPicker("ed-em-bar", "ed-em-grid", null, ED_EMOJIS, refreshEditorEmojiPicker);
}

function refreshModalEmojiPicker(){
  renderEmojiPicker("sm-em-bar", "sm-em-grid", "sm-em-more-grid", MODAL_EMOJIS, refreshModalEmojiPicker);
}

// =============================================================================
// BOOT & MY PACKS
// =============================================================================
async function boot(){
  refreshEditorEmojiPicker();
  const d = await api("/api/me");
  if (!d.ok) {
    document.getElementById("hdr-sub").textContent = d.error || "Open via /Stickerstudio in DM";
    toast(d.error || "Open via /Stickerstudio in Telegram DM", 4500);
    return;
  }
  BOT_UN = d.bot_username || BOT_UN;
  MY_PACKS = d.packs || [];
  document.getElementById("hdr-sub").textContent = `${d.user_name} · @${BOT_UN}`;
  document.getElementById("hdr-pill").textContent = `📦 ${MY_PACKS.length}`;
  populateTargetPackSelect();
  renderMyPacksList();
  renderMergerQuickPicks();

  const imp = QS.get("import_pack");
  if (imp) {
    document.getElementById("cl-src").value = imp;
    inspectSourcePack();
  }
}

async function refreshMyPacks(){
  const d = await api("/api/me");
  if (d.ok) {
    MY_PACKS = d.packs || [];
    document.getElementById("hdr-pill").textContent = `📦 ${MY_PACKS.length}`;
    populateTargetPackSelect();
    renderMyPacksList();
    renderMergerQuickPicks();
  }
}

function populateTargetPackSelect(){
  const sel = document.getElementById("ed-target-pack");
  const prev = sel.value;
  sel.innerHTML = `<option value="__new__">➕ Create Brand New Pack</option>`;
  MY_PACKS.forEach(p => {
    const opt = document.createElement("option");
    opt.value = p.pack_name;
    opt.textContent = `${p.sticker_type === "custom_emoji" ? "😀" : "🖼️"} ${p.title} (${p.sticker_count || 0})`;
    sel.appendChild(opt);
  });
  if (prev && Array.from(sel.options).some(o => o.value === prev)) sel.value = prev;
  onTargetPackChange();
}

function onTargetPackChange(){
  document.getElementById("ed-new-pack-fields").style.display =
    document.getElementById("ed-target-pack").value === "__new__" ? "block" : "none";
}

function debouncedCheckSlug(inputId, statusId){
  clearTimeout(SLUG_TIMERS[inputId]);
  SLUG_TIMERS[inputId] = setTimeout(() => checkSlugNow(inputId, statusId), 420);
}

async function checkSlugNow(inputId, statusId){
  const slug = (document.getElementById(inputId).value || "").trim();
  const st = document.getElementById(statusId);
  if (!slug) { st.textContent = ""; return; }
  st.className = "slug-status warn-txt";
  st.textContent = "⏳ Checking availability...";
  const d = await api(`/api/pack/check_slug?slug=${encodeURIComponent(slug)}`);
  if (!d.ok) { st.className = "slug-status err-txt"; st.textContent = "❌ " + (d.error || "Invalid slug"); return; }
  if (d.available) {
    st.className = "slug-status ok-txt";
    st.textContent = `🟢 Available! Link: t.me/addstickers/${d.full_name}`;
  } else {
    st.className = "slug-status err-txt";
    st.textContent = `🔴 Already taken: ${d.full_name}`;
  }
}

// =============================================================================
// TAB 1: CLONE / STICKER<->EMOJI WHOLE PACK / WHOLE PACK SHAPE
// =============================================================================
function pickCloneMode(mode, el){
  CL_MODE = mode;
  document.querySelectorAll(".mcard").forEach(c => c.classList.remove("on"));
  el.classList.add("on");
  const typeSel = document.getElementById("cl-type");
  const btn = document.getElementById("cl-go-btn");
  if (mode === "to_emoji") {
    typeSel.value = "custom_emoji";
    btn.textContent = "😀 Convert Whole Pack → Custom Emoji";
    if (CL_PACK) document.getElementById("cl-title").value = `${CL_PACK.title.slice(0,40)} Emoji ✨`;
  } else if (mode === "to_sticker") {
    typeSel.value = "regular";
    btn.textContent = "🖼️ Convert Whole Pack → Regular Stickers";
    if (CL_PACK) document.getElementById("cl-title").value = `${CL_PACK.title.slice(0,38)} Stickers ✨`;
  } else if (mode === "shape_pack") {
    if (SHAPES.cl === "none") {
      const rndCard = document.querySelector('#cl-shapes .sh-card[data-sh="rounded"]');
      if (rndCard) pickShape("cl", "rounded", rndCard);
    }
    btn.textContent = "🔷 Apply Shape to Whole Pack";
  } else {
    btn.textContent = "🚀 Create Rebranded Pack Now";
  }
}

async function inspectSourcePack(){
  const raw = (document.getElementById("cl-src").value || "").trim();
  if (!raw) { toast("Pack link ya short name paste karo!"); return; }
  toast("🔍 Loading pack...");
  const d = await api(`/api/pack/inspect?name=${encodeURIComponent(raw)}`);
  if (!d.ok) { toast("❌ " + (d.error || "Pack not found"), 3500); return; }

  CL_PACK = d.pack;
  CL_SELECTED = new Set(CL_PACK.stickers.map((_, idx) => idx));
  document.getElementById("cl-loaded-area").style.display = "block";
  document.getElementById("cl-src-title").textContent = CL_PACK.title;
  document.getElementById("cl-src-meta").textContent = `${CL_PACK.name} · ${CL_PACK.stickers.length} items · ${CL_PACK.sticker_type}`;

  if (!document.getElementById("cl-title").value) {
    document.getElementById("cl-title").value = `${CL_PACK.title.slice(0, 44)} ✨`;
  }
  if (CL_MODE === "clone") {
    document.getElementById("cl-type").value = CL_PACK.sticker_type === "custom_emoji" ? "custom_emoji" : "regular";
  }
  document.getElementById("cl-delold-wrap").style.display = CL_PACK.is_owned_by_bot ? "flex" : "none";
  renderCloneGrid();
  toast(`✅ Loaded ${CL_PACK.stickers.length} items!`);
}

function renderCloneGrid(){
  const grid = document.getElementById("cl-grid");
  grid.innerHTML = "";
  (CL_PACK ? CL_PACK.stickers : []).forEach((stk, idx) => {
    const div = document.createElement("div");
    div.className = "sitem" + (CL_SELECTED.has(idx) ? " sel" : "");
    div.innerHTML = `
      <img loading="lazy" src="${stickerImgUrl(stk)}" />
      <span class="sbadge">${stk.format === 'video' ? 'VID' : (stk.format === 'animated' ? 'TGS' : '#'+(idx+1))}</span>
      <span class="scheck">${CL_SELECTED.has(idx) ? '✓' : ''}</span>
      <span class="semoji">${stk.emoji || '✨'}</span>
    `;
    div.onclick = (e) => {
      if (CL_SELECTED.has(idx)) CL_SELECTED.delete(idx); else CL_SELECTED.add(idx);
      renderCloneGrid();
    };
    div.oncontextmenu = (e) => { e.preventDefault(); openStickerModal(CL_PACK.stickers, idx, false); };
    grid.appendChild(div);
  });
}

function toggleSelectAllClone(){
  if (!CL_PACK) return;
  if (CL_SELECTED.size === CL_PACK.stickers.length) CL_SELECTED.clear();
  else CL_PACK.stickers.forEach((_, i) => CL_SELECTED.add(i));
  renderCloneGrid();
}

async function startCloneJob(){
  if (!CL_PACK) { toast("Pehle koi pack load karo!"); return; }
  const indices = Array.from(CL_SELECTED).sort((a,b)=>a-b);
  if (!indices.length) { toast("Kam se kam 1 item select karo!"); return; }
  const title = (document.getElementById("cl-title").value || "").trim();
  const slug = (document.getElementById("cl-slug").value || "").trim();
  if (!title) { toast("New Pack Name likho!"); return; }

  const btn = document.getElementById("cl-go-btn");
  btn.disabled = true;
  document.getElementById("cl-done-box").innerHTML = "";
  document.getElementById("cl-prog").style.display = "block";

  const d = await api("/api/pack/convert", {
    method: "POST",
    json: {
      source_pack: CL_PACK.name,
      indices,
      new_title: title,
      new_slug: slug,
      sticker_type: document.getElementById("cl-type").value,
      shape: SHAPES.cl,
      override_emoji: (document.getElementById("cl-ovem").value || "").trim(),
      watermark: (document.getElementById("cl-wm").value || "").trim(),
      delete_old: document.getElementById("cl-delold").checked,
    }
  });
  if (!d.ok) {
    btn.disabled = false;
    document.getElementById("cl-prog").style.display = "none";
    toast("❌ " + (d.error || "Failed"), 4000);
    return;
  }
  pollJob(d.job_id, "cl-prog-fill", "cl-prog-txt", "cl-done-box", btn);
}

// =============================================================================
// TAB 2: MERGE 2, 3 ... 10 PACKS IN ONE!
// =============================================================================
async function addPackToMerger(explicitName){
  if (MERGE_PACKS.length >= 10) { toast("Maximum 10 packs allowed!"); return; }
  const raw = explicitName || (document.getElementById("mg-input").value || "").trim();
  if (!raw) { toast("Pack link ya short name likho!"); return; }
  toast("🔍 Adding pack...");
  const d = await api(`/api/pack/inspect?name=${encodeURIComponent(raw)}`);
  if (!d.ok) { toast("❌ " + (d.error || "Pack not found"), 3500); return; }
  const p = d.pack;
  if (MERGE_PACKS.some(x => x.name.toLowerCase() === p.name.toLowerCase())) {
    toast("Already added in merge list!");
    return;
  }
  MERGE_PACKS.push({
    name: p.name,
    title: p.title,
    sticker_type: p.sticker_type,
    count: p.stickers.length,
    thumb: p.stickers[0] ? stickerImgUrl(p.stickers[0]) : "",
  });
  if (!explicitName) document.getElementById("mg-input").value = "";
  renderMergerList();
  toast(`✅ Added "${p.title}" (${p.stickers.length} items)`);
}

function addLoadedPackToMerger(){
  if (!CL_PACK) return;
  if (MERGE_PACKS.length >= 10) { toast("Max 10 packs!"); return; }
  if (!MERGE_PACKS.some(x => x.name.toLowerCase() === CL_PACK.name.toLowerCase())) {
    MERGE_PACKS.push({
      name: CL_PACK.name,
      title: CL_PACK.title,
      sticker_type: CL_PACK.sticker_type,
      count: CL_PACK.stickers.length,
      thumb: CL_PACK.stickers[0] ? stickerImgUrl(CL_PACK.stickers[0]) : "",
    });
  }
  renderMergerList();
  switchTab("merge");
  toast(`🔗 Added to Merger (${MERGE_PACKS.length}/10)!`);
}

function renderMergerQuickPicks(){
  const box = document.getElementById("mg-mypacks-quick");
  if (!MY_PACKS.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div style="font-size:11px;font-weight:800;color:var(--muted);margin-bottom:5px">⚡ 1-Tap Add from My Packs:</div>`;
  const wrap = document.createElement("div");
  wrap.className = "chips";
  MY_PACKS.slice(0, 8).forEach(p => {
    const ch = document.createElement("span");
    ch.className = "chip";
    ch.textContent = `+ ${p.title.slice(0, 18)}`;
    ch.onclick = () => addPackToMerger(p.pack_name);
    wrap.appendChild(ch);
  });
  box.appendChild(wrap);
}

function renderMergerList(){
  document.getElementById("mg-count-pill").textContent = `${MERGE_PACKS.length} / 10 Packs`;
  const list = document.getElementById("mg-list");
  list.innerHTML = "";
  let totalCnt = 0;
  MERGE_PACKS.forEach((p, idx) => {
    totalCnt += p.count;
    const row = document.createElement("div");
    row.className = "merge-item";
    row.innerHTML = `
      <img class="merge-thumb" src="${p.thumb}" />
      <div class="pack-info">
        <div class="pack-t">#${idx+1} · ${p.title}</div>
        <div class="pack-m">${p.name} · <b>${p.count}</b> items (${p.sticker_type})</div>
      </div>
      <button class="btn btn-err btn-sm" onclick="MERGE_PACKS.splice(${idx},1);renderMergerList()">✕</button>
    `;
    list.appendChild(row);
  });
  const cap = document.getElementById("mg-type").value === "custom_emoji" ? 200 : 120;
  const pct = Math.min(100, Math.round((totalCnt / cap) * 100));
  document.getElementById("mg-cap-fill").style.width = pct + "%";
  document.getElementById("mg-cap-txt").textContent =
    totalCnt > cap ? `${totalCnt} total (first ${cap} will merge)` : `${totalCnt} / ${cap} items queued`;
}

function clearMerger(){ MERGE_PACKS = []; renderMergerList(); toast("Merge list cleared"); }

async function startMergeJob(){
  if (MERGE_PACKS.length < 2) { toast("Kam se kam 2 packs add karo merge karne ke liye!"); return; }
  const title = (document.getElementById("mg-title").value || "").trim();
  const slug = (document.getElementById("mg-slug").value || "").trim();
  if (!title) { toast("Merged Pack Name likho!"); return; }

  const btn = document.getElementById("mg-go-btn");
  btn.disabled = true;
  document.getElementById("mg-done-box").innerHTML = "";
  document.getElementById("mg-prog").style.display = "block";

  const d = await api("/api/pack/merge", {
    method: "POST",
    json: {
      packs: MERGE_PACKS.map(p => p.name),
      new_title: title,
      new_slug: slug,
      sticker_type: document.getElementById("mg-type").value,
      shape: SHAPES.mg,
      dedupe: document.getElementById("mg-dedupe").checked,
    }
  });
  if (!d.ok) {
    btn.disabled = false;
    document.getElementById("mg-prog").style.display = "none";
    toast("❌ " + (d.error || "Merge failed"), 4000);
    return;
  }
  pollJob(d.job_id, "mg-prog-fill", "mg-prog-txt", "mg-done-box", btn);
}

// =============================================================================
// JOB POLLER
// =============================================================================
async function pollJob(jobId, fillId, txtId, doneId, btnEl, onDoneCb){
  const tick = async () => {
    const d = await api(`/api/job/${encodeURIComponent(jobId)}`);
    if (!d.ok || !d.job) { btnEl.disabled = false; return; }
    const j = d.job;
    const pct = Math.min(100, Math.round((j.done / Math.max(1, j.total)) * 100));
    document.getElementById(fillId).style.width = pct + "%";
    document.getElementById(txtId).textContent = `${j.message} (${pct}%)`;

    if (j.status === "done") {
      btnEl.disabled = false;
      if (doneId) {
        document.getElementById(doneId).innerHTML = `
          <div class="pack-row" style="border-color:var(--ok);background:rgba(16,185,129,.12)">
            <div class="pack-info">
              <div class="pack-t">✅ ${j.title}</div>
              <div class="pack-m">${j.pack_url} (${j.done} items)</div>
            </div>
            <button class="btn btn-ok btn-sm" onclick="openPackInTelegram('${j.pack_name}','${j.sticker_type}')">📲 Open</button>
          </div>
        `;
      }
      toast("🎉 Done! Live on Telegram!");
      refreshMyPacks();
      if (onDoneCb) onDoneCb();
      return;
    }
    if (j.status === "error") {
      btnEl.disabled = false;
      document.getElementById(txtId).textContent = "❌ " + (j.error || "Failed");
      toast("❌ " + (j.error || "Job failed"), 4000);
      return;
    }
    setTimeout(tick, 850);
  };
  tick();
}

// =============================================================================
// TAB 3: ADD STICKER STUDIO & CANVAS EDITOR
// =============================================================================
function switchEditorMode(mode){
  ED_MODE = mode;
  document.getElementById("mode-img-chip").classList.toggle("on", mode === "image");
  document.getElementById("mode-txt-chip").classList.toggle("on", mode === "text");
  document.getElementById("ed-image-panel").style.display = mode === "image" ? "block" : "none";
  document.getElementById("ed-text-panel").style.display = mode === "text" ? "block" : "none";
  if (mode === "text" && !ED_CURRENT_DATA_URL) renderServerTextPreview();
}

function switchPreviewView(v){
  document.getElementById("pv-chat-btn").classList.toggle("on", v === "chat");
  document.getElementById("pv-raw-btn").classList.toggle("on", v === "raw");
  document.getElementById("pv-chat-wrap").style.display = v === "chat" ? "block" : "none";
  document.getElementById("pv-raw-wrap").style.display = v === "raw" ? "block" : "none";
}

function setSimTheme(th, el){
  document.getElementById("ed-chat-sim").className = "chat-sim " + th;
  el.parentElement.querySelectorAll(".chip").forEach(c => c.classList.remove("on"));
  el.classList.add("on");
}

function setEditorPreviewSrc(dataUrl){
  ED_CURRENT_DATA_URL = dataUrl;
  ["ed-chat-img", "ed-raw-img"].forEach(id => {
    const im = document.getElementById(id);
    im.src = dataUrl; im.style.display = "block";
  });
  document.getElementById("ed-chat-empty").style.display = "none";
  document.getElementById("ed-raw-empty").style.display = "none";
}

function onEditorFilePicked(inp){
  const f = inp.files && inp.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    const img = new Image();
    img.onload = () => { ED_IMG_OBJ = img; renderEditorCanvas(); toast("✅ Photo loaded!"); };
    img.src = reader.result;
  };
  reader.readAsDataURL(f);
}

function renderEditorCanvas(){
  if (!ED_IMG_OBJ) return;
  const c = document.getElementById("ed-canvas");
  const ctx = c.getContext("2d");
  ctx.clearRect(0, 0, 512, 512);

  const shape = SHAPES.ed || "none";
  const bw = parseInt(document.getElementById("ed-bw").value || "0", 10);
  const bcol = document.getElementById("ed-bcol").value || "#ffffff";
  const shadow = document.getElementById("ed-shadow").checked;

  const pad = 26 + bw;
  const maxS = 512 - pad * 2;
  const scale = Math.min(maxS / ED_IMG_OBJ.width, maxS / ED_IMG_OBJ.height);
  const dw = ED_IMG_OBJ.width * scale, dh = ED_IMG_OBJ.height * scale;
  const dx = (512 - dw) / 2, dy = (512 - dh) / 2;

  const off = document.createElement("canvas");
  off.width = 512; off.height = 512;
  const octx = off.getContext("2d");
  octx.save();
  if (shape !== "none") {
    const side = Math.min(dw, dh);
    const sx = (512 - side) / 2, sy = (512 - side) / 2;
    octx.beginPath();
    if (shape === "circle") octx.arc(256, 256, side / 2, 0, Math.PI * 2);
    else if (shape === "square") octx.rect(sx, sy, side, side);
    else {
      const rMap = {barely_rounded:0.095, rounded:0.195, very_rounded:0.315};
      octx.roundRect(sx, sy, side, side, side * (rMap[shape] || 0.195));
    }
    octx.clip();
  }
  octx.drawImage(ED_IMG_OBJ, dx, dy, dw, dh);
  octx.restore();

  if (shadow) { ctx.shadowColor = "rgba(0,0,0,0.5)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 6; }
  if (bw > 0) {
    for (let a = 0; a < 16; a++) {
      const ang = (a / 16) * Math.PI * 2;
      ctx.drawImage(off, Math.cos(ang) * bw, Math.sin(ang) * bw);
    }
    ctx.globalCompositeOperation = "source-in";
    ctx.fillStyle = bcol;
    ctx.fillRect(0, 0, 512, 512);
    ctx.globalCompositeOperation = "source-over";
    ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;
  }
  ctx.drawImage(off, 0, 0);

  const topT = (document.getElementById("ed-top").value || "").trim();
  const botT = (document.getElementById("ed-bot").value || "").trim();
  ctx.font = "900 44px sans-serif"; ctx.textAlign = "center"; ctx.lineJoin = "round";
  ctx.lineWidth = 8; ctx.strokeStyle = "#0a0c12"; ctx.fillStyle = "#ffffff";
  if (topT) { ctx.strokeText(topT, 256, 56, 480); ctx.fillText(topT, 256, 56, 480); }
  if (botT) { ctx.strokeText(botT, 256, 484, 480); ctx.fillText(botT, 256, 484, 480); }

  const wm = (document.getElementById("ed-wm").value || "").trim();
  if (wm) {
    ctx.font = "800 20px sans-serif";
    const tw = ctx.measureText(wm).width;
    ctx.fillStyle = "rgba(12,16,28,0.82)";
    ctx.beginPath(); ctx.roundRect(256 - tw/2 - 12, 466, tw + 24, 30, 15); ctx.fill();
    ctx.fillStyle = "#f8fafc"; ctx.fillText(wm, 256, 487);
  }
  setEditorPreviewSrc(c.toDataURL("image/png"));
}

function pickTextTheme(el){
  TX_THEME = el.dataset.th;
  document.querySelectorAll("#tx-themes .chip").forEach(c => c.classList.remove("on"));
  el.classList.add("on");
  renderServerTextPreview();
}

async function renderServerTextPreview(){
  const txt = (document.getElementById("tx-text").value || "").trim();
  if (!txt) return;
  const d = await api("/api/sticker/render_text", {
    method:"POST",
    json:{
      text:txt, theme:TX_THEME, footer:(document.getElementById("tx-foot").value||"").trim(),
      handwritten:document.getElementById("tx-hand").checked,
      sticker_type:document.getElementById("ed-new-type").value,
    }
  });
  if (d.ok) setEditorPreviewSrc(d.data_url);
}

function buildEditorPayload(){
  if (ED_MODE === "text") {
    return {
      mode:"text", text:(document.getElementById("tx-text").value||"").trim(),
      theme:TX_THEME, footer:(document.getElementById("tx-foot").value||"").trim(),
      handwritten:document.getElementById("tx-hand").checked,
    };
  }
  if (!ED_IMG_OBJ) return null;
  const rawCanvas = document.createElement("canvas");
  const sc = Math.min(1, 768 / Math.max(ED_IMG_OBJ.width, ED_IMG_OBJ.height));
  rawCanvas.width = Math.round(ED_IMG_OBJ.width * sc);
  rawCanvas.height = Math.round(ED_IMG_OBJ.height * sc);
  rawCanvas.getContext("2d").drawImage(ED_IMG_OBJ, 0, 0, rawCanvas.width, rawCanvas.height);
  return {
    mode:"image", image_b64:rawCanvas.toDataURL("image/png"),
    remove_bg:document.getElementById("ed-rmbg").checked,
    shape:SHAPES.ed || "none",
    border_width:parseInt(document.getElementById("ed-bw").value||"0",10),
    border_color:document.getElementById("ed-bcol").value,
    shadow:document.getElementById("ed-shadow").checked,
    top_text:(document.getElementById("ed-top").value||"").trim(),
    bottom_text:(document.getElementById("ed-bot").value||"").trim(),
    watermark:(document.getElementById("ed-wm").value||"").trim(),
  };
}

async function sendEditorPreviewToDM(){
  const p = buildEditorPayload();
  if (!p) { toast("Pick a photo or render text first!"); return; }
  const d = await api("/api/sticker/preview_dm", {method:"POST", json:p});
  if (d.ok) toast("📤 Preview sticker sent to your DM!");
  else toast("❌ " + (d.error || "Failed"));
}

async function publishEditorSticker(){
  const p = buildEditorPayload();
  if (!p) { toast("Pick a photo or render text first!"); return; }
  const target = document.getElementById("ed-target-pack").value;
  if (target === "__new__" && !(document.getElementById("ed-new-title").value||"").trim()) {
    toast("New Pack Title likho!"); return;
  }
  const btn = document.getElementById("ed-add-btn");
  btn.disabled = true;
  const d = await api("/api/sticker/add", {
    method:"POST",
    json:Object.assign(p, {
      target_pack:target,
      new_title:(document.getElementById("ed-new-title").value||"").trim(),
      new_slug:(document.getElementById("ed-new-slug").value||"").trim(),
      sticker_type:document.getElementById("ed-new-type").value,
      emojis:ED_EMOJIS,
      keywords:(document.getElementById("ed-kw").value||"").trim(),
    })
  });
  btn.disabled = false;
  if (!d.ok) { toast("❌ " + (d.error || "Failed"), 4000); return; }
  document.getElementById("ed-result-box").innerHTML = `
    <div class="pack-row" style="border-color:var(--ok);background:rgba(16,185,129,.12)">
      <div class="pack-info"><div class="pack-t">✅ Added to ${d.title}</div><div class="pack-m">${d.pack_url}</div></div>
      <button class="btn btn-ok btn-sm" onclick="openPackInTelegram('${d.pack_name}','${d.sticker_type}')">📲 Open</button>
    </div>
  `;
  toast("🎉 Sticker added!");
  refreshMyPacks();
}

// =============================================================================
// TAB 4: MY PACKS VAULT + fStik VISUAL INSPECTOR + LIVE SHAPE & EMOJI EDIT
// =============================================================================
function renderMyPacksList(){
  const box = document.getElementById("my-packs-list");
  if (!MY_PACKS.length) {
    box.innerHTML = `<div style="text-align:center;padding:24px 8px;color:var(--muted);font-size:12.5px">Abhi koi pack nahi hai — Clone, Merge ya Add tab se apna pehla pack banao!</div>`;
    return;
  }
  box.innerHTML = "";
  MY_PACKS.forEach(p => {
    const row = document.createElement("div");
    row.className = "pack-row";
    row.innerHTML = `
      <div class="pack-info">
        <div class="pack-t">${p.sticker_type === "custom_emoji" ? "😀" : "🖼️"} ${p.title}</div>
        <div class="pack-m">${p.pack_name} · ${p.sticker_count || 0} items</div>
      </div>
      <div class="row-auto">
        <button class="btn btn-pri btn-sm" onclick="openPackManager('${p.pack_name}')">⚙️ Edit</button>
        <button class="btn btn-ok btn-sm" onclick="openPackInTelegram('${p.pack_name}','${p.sticker_type}')">📲</button>
      </div>
    `;
    box.appendChild(row);
  });
}

async function openPackManager(packName){
  toast("⚙️ Loading pack...");
  const d = await api(`/api/pack/inspect?name=${encodeURIComponent(packName)}`);
  if (!d.ok) { toast("❌ " + (d.error || "Could not load")); return; }
  MGR_PACK = d.pack;
  document.getElementById("mgr-card").style.display = "block";
  document.getElementById("mgr-title").textContent = `⚙️ ${MGR_PACK.title}`;
  document.getElementById("mgr-link-lbl").textContent = `t.me/${MGR_PACK.sticker_type==='custom_emoji'?'addemoji':'addstickers'}/${MGR_PACK.name} · ${MGR_PACK.stickers.length} items`;
  document.getElementById("mgr-new-title").value = MGR_PACK.title;

  const grid = document.getElementById("mgr-grid");
  grid.innerHTML = "";
  MGR_PACK.stickers.forEach((stk, idx) => {
    const div = document.createElement("div");
    div.className = "sitem";
    div.innerHTML = `
      <img loading="lazy" src="${stickerImgUrl(stk)}" />
      <span class="sbadge">#${idx+1}</span>
      <span class="semoji">${stk.emoji || '✨'}</span>
    `;
    div.onclick = () => openStickerModal(MGR_PACK.stickers, idx, true);
    grid.appendChild(div);
  });
  document.getElementById("mgr-card").scrollIntoView({behavior:"smooth"});
}

async function renameManagedPack(){
  if (!MGR_PACK) return;
  const nt = (document.getElementById("mgr-new-title").value||"").trim();
  if (!nt) return;
  const d = await api("/api/pack/rename", {method:"POST", json:{pack_name:MGR_PACK.name, new_title:nt}});
  if (d.ok) { toast("✅ Pack renamed!"); openPackManager(MGR_PACK.name); refreshMyPacks(); }
  else toast("❌ " + (d.error || "Failed"));
}

function launchConvertForManaged(){
  if (!MGR_PACK) return;
  document.getElementById("cl-src").value = MGR_PACK.name;
  document.getElementById("cl-title").value = MGR_PACK.title;
  document.getElementById("cl-slug").value = "";
  switchTab("clone");
  inspectSourcePack();
}

async function runBulkEmoji(){
  if (!MGR_PACK) return;
  const em = (document.getElementById("mgr-bulk-em").value || "").trim();
  if (!em) { toast("Emoji daalo (e.g. ⚜️ ya 🔥)!"); return; }
  const btn = document.getElementById("mgr-bulk-btn");
  btn.disabled = true;
  document.getElementById("mgr-bulk-prog").style.display = "block";
  const d = await api("/api/pack/bulk_emoji", {method:"POST", json:{pack_name:MGR_PACK.name, emojis:em}});
  if (!d.ok) { btn.disabled = false; toast("❌ " + (d.error || "Failed")); return; }
  pollJob(d.job_id, "mgr-bulk-fill", "mgr-bulk-txt", null, btn, () => openPackManager(MGR_PACK.name));
}

async function deleteManagedPack(){
  if (!MGR_PACK) return;
  if (!confirm(`Delete "${MGR_PACK.title}" permanently from Telegram?`)) return;
  const d = await api("/api/pack/delete", {method:"POST", json:{pack_name:MGR_PACK.name}});
  if (d.ok) {
    toast("🗑️ Pack deleted!");
    document.getElementById("mgr-card").style.display = "none";
    MGR_PACK = null;
    refreshMyPacks();
  } else toast("❌ " + (d.error || "Failed"));
}

function exportPackZip(packName){
  window.open(`/sticker-studio/api/pack/export_zip?name=${encodeURIComponent(packName)}&init_data=${encodeURIComponent(INIT_DATA)}`, "_blank");
  toast("📦 Downloading ZIP...");
}

// =============================================================================
// fStik-STYLE INSPECTOR MODAL (1 of N + EMOJI PICKER + LIVE 5-SHAPE CHANGER)
// =============================================================================
function openStickerModal(list, idx, canManage){
  MODAL_LIST = list || [];
  MODAL_IDX = Math.max(0, Math.min(MODAL_LIST.length - 1, idx));
  MODAL_CAN_MGR = canManage;
  renderModalCurrent();
  document.getElementById("stk-modal").classList.add("open");
}

function stepModal(delta){
  if (!MODAL_LIST.length) return;
  MODAL_IDX = (MODAL_IDX + delta + MODAL_LIST.length) % MODAL_LIST.length;
  renderModalCurrent();
}

function renderModalCurrent(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!stk) return;
  document.getElementById("sm-counter").textContent = `${MODAL_IDX + 1} of ${MODAL_LIST.length}`;
  const url = stickerImgUrl(stk);
  document.getElementById("sm-img").src = url;
  document.getElementById("sm-chat-img").src = url;
  const fmtLbl = stk.format === "video" ? "Video WebM" : (stk.format === "animated" ? "Animated TGS" : "Static");
  document.getElementById("sm-spec").textContent = `${fmtLbl} ${stk.width || 512}×${stk.height || 512}`;
  document.getElementById("sm-chat-fmt").textContent = fmtLbl.toUpperCase();
  document.getElementById("sm-edit-kw").value = "";

  MODAL_EMOJIS = (stk.emoji || "✨").split(/\s+/).filter(Boolean);
  if (!MODAL_EMOJIS.length) MODAL_EMOJIS = ["✨"];
  refreshModalEmojiPicker();

  document.getElementById("sm-mgr-actions").style.display = MODAL_CAN_MGR ? "block" : "none";
  document.getElementById("sm-readonly-actions").style.display = MODAL_CAN_MGR ? "none" : "block";
}

function setModalBg(mode, el){
  el.parentElement.querySelectorAll(".sw").forEach(s => s.classList.remove("on"));
  el.classList.add("on");
  const isChat = mode === "chat";
  document.getElementById("sm-stage-wrap").style.display = isChat ? "none" : "block";
  document.getElementById("sm-chat-wrap").style.display = isChat ? "block" : "none";
  if (!isChat) document.getElementById("sm-stage").className = "stage-box bg-" + mode;
}

function closeStkModal(){ document.getElementById("stk-modal").classList.remove("open"); }

async function saveModalStickerMeta(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!MGR_PACK || !stk) return;
  const d = await api("/api/pack/edit_meta", {
    method:"POST",
    json:{pack_name:MGR_PACK.name, sticker:stk.file_id, emojis:MODAL_EMOJIS, keywords:document.getElementById("sm-edit-kw").value}
  });
  if (d.ok) {
    stk.emoji = MODAL_EMOJIS[0] || "✨";
    toast("✅ Emoji & search words saved!");
    openPackManager(MGR_PACK.name);
  } else toast("❌ " + (d.error || "Update failed"));
}

async function applyModalShape(shape){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!MGR_PACK || !stk) return;
  if (stk.format !== "static") { toast("Single live reshape works on Static stickers!"); return; }
  toast(`🔷 Applying ${shape.replace('_',' ')} shape...`);
  const d = await api("/api/pack/replace_shape", {
    method:"POST",
    json:{pack_name:MGR_PACK.name, sticker:stk.file_id, shape, emojis:MODAL_EMOJIS, position:MODAL_IDX}
  });
  if (d.ok) { toast("✅ Shape updated live on Telegram!"); closeStkModal(); openPackManager(MGR_PACK.name); }
  else toast("❌ " + (d.error || "Reshape failed"), 3800);
}

async function reorderModalSticker(newPos){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!MGR_PACK || !stk) return;
  const clamped = Math.max(0, Math.min(MGR_PACK.stickers.length - 1, newPos));
  const d = await api("/api/pack/reorder", {method:"POST", json:{pack_name:MGR_PACK.name, sticker:stk.file_id, position:clamped}});
  if (d.ok) { toast(`✅ Moved to #${clamped+1}`); closeStkModal(); openPackManager(MGR_PACK.name); }
  else toast("❌ " + (d.error || "Reorder failed"));
}

async function setModalAsThumb(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!MGR_PACK || !stk) return;
  const d = await api("/api/pack/set_thumb", {method:"POST", json:{pack_name:MGR_PACK.name, file_id:stk.preview_file_id || stk.file_id}});
  if (d.ok) toast("🖼️ Pack thumbnail updated!");
  else toast("❌ " + (d.error || "Failed"));
}

async function deleteModalSticker(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!MGR_PACK || !stk) return;
  if (!confirm("Delete this sticker?")) return;
  const d = await api("/api/pack/delete_sticker", {method:"POST", json:{pack_name:MGR_PACK.name, sticker:stk.file_id}});
  if (d.ok) { toast("🗑️ Removed!"); closeStkModal(); openPackManager(MGR_PACK.name); refreshMyPacks(); }
  else toast("❌ " + (d.error || "Failed"));
}

async function sendModalStickerDM(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!stk) return;
  const d = await api("/api/sticker/preview_dm", {method:"POST", json:{mode:"file_id", file_id:stk.file_id}});
  if (d.ok) toast("📤 Sent to your DM!");
  else toast("❌ " + (d.error || "Failed"));
}

function addModalToMashup(){
  const stk = MODAL_LIST[MODAL_IDX];
  if (!stk) return;
  if (!MASHUP_ITEMS.some(x => x.file_unique_id === stk.file_unique_id)) { MASHUP_ITEMS.push(stk); renderMashupTray(); }
  closeStkModal();
  toast(`🧩 Added to Mashup (${MASHUP_ITEMS.length})`);
}

// =============================================================================
// TAB 5: HAND-PICKED MASHUP TRAY
// =============================================================================
function addSelectedToMashup(){
  if (!CL_PACK) return;
  let added = 0;
  Array.from(CL_SELECTED).sort((a,b)=>a-b).forEach(idx => {
    const s = CL_PACK.stickers[idx];
    if (!s || MASHUP_ITEMS.length >= 200) return;
    if (!MASHUP_ITEMS.some(x => x.file_unique_id === s.file_unique_id)) { MASHUP_ITEMS.push(s); added++; }
  });
  renderMashupTray();
  toast(`🧩 Added ${added} to Mashup Tray!`);
}

function renderMashupTray(){
  document.getElementById("mix-count-pill").textContent = `${MASHUP_ITEMS.length} Staged`;
  document.getElementById("mix-empty").style.display = MASHUP_ITEMS.length ? "none" : "block";
  document.getElementById("mix-clear-btn").style.display = MASHUP_ITEMS.length ? "block" : "none";
  const grid = document.getElementById("mix-grid");
  grid.innerHTML = "";
  MASHUP_ITEMS.forEach((stk, idx) => {
    const div = document.createElement("div");
    div.className = "sitem sel";
    div.innerHTML = `<img loading="lazy" src="${stickerImgUrl(stk)}" /><span class="sbadge">#${idx+1}</span><span class="scheck" style="background:var(--err);color:#fff;border:none">✕</span>`;
    div.onclick = () => { MASHUP_ITEMS.splice(idx, 1); renderMashupTray(); };
    grid.appendChild(div);
  });
}

function clearMashupTray(){ MASHUP_ITEMS = []; renderMashupTray(); }

async function startMashupJob(){
  if (!MASHUP_ITEMS.length) { toast("Mashup tray khali hai!"); return; }
  const title = (document.getElementById("mix-title").value||"").trim();
  const slug = (document.getElementById("mix-slug").value||"").trim();
  if (!title) { toast("Pack Name likho!"); return; }
  const btn = document.getElementById("mix-go-btn");
  btn.disabled = true;
  document.getElementById("mix-prog").style.display = "block";
  document.getElementById("mix-done-box").innerHTML = "";
  const d = await api("/api/pack/mashup", {
    method:"POST",
    json:{stickers:MASHUP_ITEMS, new_title:title, new_slug:slug, sticker_type:document.getElementById("mix-type").value}
  });
  if (!d.ok) { btn.disabled = false; toast("❌ " + (d.error || "Failed"), 4000); return; }
  pollJob(d.job_id, "mix-prog-fill", "mix-prog-txt", "mix-done-box", btn);
}

boot();
</script>
</body>
</html>"""
