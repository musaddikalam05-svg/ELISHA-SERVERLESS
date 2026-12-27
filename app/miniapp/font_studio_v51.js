/* ✨ELISHA ACADEMY v51 Pro — 100-Font & Symbol Studio (20 Per Page · Instant 0ms Live Render + Profile Apply) */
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
  const ALPHA_UP = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  const ALPHA_LO = "abcdefghijklmnopqrstuvwxyz";
  const DIGITS = "0123456789";
  const FAV_KEY = "elisha_v51_font_favs";
  const PER_PAGE = 20;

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
    }, 2400);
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

  function rangeMap(upStart, loStart, digStart, overrides) {
    const m = {};
    if (upStart != null) for (let i = 0; i < 26; i++) m[ALPHA_UP[i]] = String.fromCodePoint(upStart + i);
    if (loStart != null) for (let i = 0; i < 26; i++) m[ALPHA_LO[i]] = String.fromCodePoint(loStart + i);
    if (digStart != null) for (let i = 0; i < 10; i++) m[DIGITS[i]] = String.fromCodePoint(digStart + i);
    if (overrides) Object.assign(m, overrides);
    return m;
  }

  function strMap(upStr, loStr, digStr) {
    const m = {};
    if (upStr) {
      const arr = Array.from(upStr);
      for (let i = 0; i < 26 && i < arr.length; i++) m[ALPHA_UP[i]] = arr[i];
    }
    if (loStr) {
      const arr = Array.from(loStr);
      for (let i = 0; i < 26 && i < arr.length; i++) m[ALPHA_LO[i]] = arr[i];
    }
    if (digStr) {
      const arr = Array.from(digStr);
      for (let i = 0; i < 10 && i < arr.length; i++) m[DIGITS[i]] = arr[i];
    }
    return m;
  }

  const M_BOLD_SERIF = rangeMap(0x1D400, 0x1D41A, 0x1D7CE);
  const M_ITALIC_SERIF = rangeMap(0x1D434, 0x1D44E, null, { h: "\u210E" });
  const M_BOLD_ITALIC_SERIF = rangeMap(0x1D468, 0x1D482, 0x1D7CE);
  const M_SCRIPT = rangeMap(0x1D49C, 0x1D4B6, null, {
    B: "\u212C", E: "\u2130", F: "\u2131", H: "\u210B", I: "\u2110",
    L: "\u2112", M: "\u2133", R: "\u211B", e: "\u212F", g: "\u210A", o: "\u2134",
  });
  const M_BOLD_SCRIPT = rangeMap(0x1D4D0, 0x1D4EA, 0x1D7CE);
  const M_FRAKTUR = rangeMap(0x1D504, 0x1D51E, null, {
    C: "\u212D", H: "\u210C", I: "\u2111", R: "\u211C", Z: "\u2128",
  });
  const M_BOLD_FRAKTUR = rangeMap(0x1D56C, 0x1D586, 0x1D7CE);
  const M_DOUBLE_STRUCK = rangeMap(0x1D538, 0x1D552, 0x1D7D8, {
    C: "\u2102", H: "\u210D", N: "\u2115", P: "\u2119", Q: "\u211A", R: "\u211D", Z: "\u2124",
  });
  const M_SANS = rangeMap(0x1D5A0, 0x1D5BA, 0x1D7E2);
  const M_SANS_BOLD = rangeMap(0x1D5D4, 0x1D5EE, 0x1D7EC);
  const M_SANS_ITALIC = rangeMap(0x1D608, 0x1D622, 0x1D7E2);
  const M_SANS_BI = rangeMap(0x1D63C, 0x1D656, 0x1D7EC);
  const M_MONO = rangeMap(0x1D670, 0x1D68A, 0x1D7F6);
  const M_FULLWIDTH = rangeMap(0xFF21, 0xFF41, 0xFF10);
  const M_CIRCLED = rangeMap(0x24B6, 0x24D0, null, {
    "0": "⓪", "1": "①", "2": "②", "3": "③", "4": "④", "5": "⑤", "6": "⑥", "7": "⑦", "8": "⑧", "9": "⑨",
  });
  const M_CIRCLED_DARK = rangeMap(0x1F150, 0x1F150, null, {
    "0": "⓿", "1": "❶", "2": "❷", "3": "❸", "4": "❹", "5": "❺", "6": "❻", "7": "❼", "8": "❽", "9": "❾",
  });
  const M_SQUARED = rangeMap(0x1F130, 0x1F130);
  const M_SQUARED_DARK = rangeMap(0x1F170, 0x1F170);
  const M_PAREN = rangeMap(0x1F110, 0x249C, null, {
    "1": "⑴", "2": "⑵", "3": "⑶", "4": "⑷", "5": "⑸", "6": "⑹", "7": "⑺", "8": "⑻", "9": "⑼",
  });
  const M_SMALL_CAPS = strMap("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ", "⁰¹²³⁴⁵⁶⁷⁸⁹");
  const M_SUPERSCRIPT = strMap("ᴬᴮᶜᴰᴱᶠᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾQᴿˢᵀᵁⱽᵂˣʸᶻ", "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖqʳˢᵗᵘᵛʷˣʸᶻ", "⁰¹²³⁴⁵⁶⁷⁸⁹");
  const M_SUBSCRIPT = strMap("ₐBCDₑFGₕᵢⱼₖₗₘₙₒₚQᵣₛₜᵤᵥWₓYZ", "ₐbcdₑfgₕᵢⱼₖₗₘₙₒₚqᵣₛₜᵤᵥwₓyz", "₀₁₂₃₄₅₆₇₈₉");
  const M_FLIPPED = strMap("∀qƆpƎℲפHIſʞ˥WNOԀQɹS┴∩ΛMX⅄Z", "ɐqɔpǝɟƃɥᴉɾʞlɯuodbɹsʇnʌʍxʎz", "0ƖᄅƐㄣϛ9ㄥ86");
  const M_MIRROR = strMap("AᙠƆᗡƎꟻGHIႱʞLMИOꟼϘЯƧTUVWXYZ", "ɒdɔbɘʇǫʜiꞁʞlmnoqpɿƨtuvwxyz", "0123456789");
  const M_CURVY = strMap("ค๒ς๔єŦﻮђเןкl๓ภ๏קợгรՇยשฬאץչ", "ค๒ς๔єŦﻮђเןкl๓ภ๏קợгรՇยשฬאץչ", "０１２３４５６７８９");
  const M_FANCY_MIX = strMap("₳฿₵ĐɆ₣₲ⱧłJ₭Ⱡ₥₦Ø₱QⱤ₴₮ɄV₩ӾɎⱫ", "₳฿₵đɇ₣₲ⱨłɉ₭ⱡ₥₦ø₱qɽ₴₮ʉv₩ӿɏⱬ", "0123456789");
  const M_RUNIC = strMap("ꪖꪉᥴᦔꫀᠻᧁꫝ𝓲𝓳𝘬ꪶꪑꪀꪮρ𝘲𝘳𝘴𝓽ꪊꪜ᭙᥊ꪗɀ", "ꪖꪉᥴᦔꫀᠻᧁꫝ𝓲𝓳𝘬ꪶꪑꪀꪮρ𝘲𝘳𝘴𝓽ꪊꪜ᭙᥊ꪗɀ", "０１２３４５６７８９");
  const M_CUTE = strMap("ǟɮƈɖɛʄɢɦɨʝӄʟʍռօքզʀֆȶʊʋաӼʏʐ", "ǟɮƈɖɛʄɢɦɨʝӄʟʍռօքզʀֆȶʊʋաӼʏʐ", "0123456789");
  const M_GREEK = strMap("ΔβĆĐ€₣ǤĦΞĴҜŁΜŇØƤΩŘŞŦỮVŴЖ¥Ž", "αв¢∂єfgнιנкℓмησρqяѕтυνωχуz", "0123456789");
  const M_SHARP = strMap("ΛBᄃDΣFGΉIJKᄂMПӨPQЯƧƬЦVЩXYZ", "αb¢dєfghíjklmnσpqrstuvwхчz", "0123456789");
  const M_STYLISH = strMap("ȺƀȻđɆfǤħƗɈꝀłM₦Ø₱Ɋɍ$ŦɄvWӾɎƵ", "ąɓƈɗęƒɠɦįʝƙłɱŋøƥǫɾʂƭųʋωӽყȥ", "0123456789");
  const M_EXOTIC = strMap("ǞßÇĎĒƑĞĤĪĴĶŁMŇŌPQRŚŤŪVWXŸŹ", "äβçďēƒğĥīĵķłmňōpqŕśťūvwxÿź", "0123456789");
  const M_WIDE_CAPS = strMap("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "０１２３４５６７８９");
  const M_BUBBLE_CAPS = strMap("ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ", "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ", "⓪①②③④⑤⑥⑦⑧⑨");
  const M_MONO_CAPS = strMap("𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉", "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉", "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿");
  const M_BOLD_CAPS = strMap("𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙", "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙", "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗");
  const M_SANS_BOLD_CAPS = strMap("𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭", "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭", "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵");
  const M_DOUBLE_CAPS = strMap("𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ", "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ", "𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡");

  function tx(text, cmap, opts = {}) {
    let chars = Array.from(String(text || ""));
    if (opts.altCase) {
      chars = chars.map((c, i) => (i % 2 === 0 ? c.toUpperCase() : c.toLowerCase()));
    }
    if (opts.reverse) chars = chars.reverse();
    const out = chars.map((ch) => {
      let m = cmap && cmap[ch] ? cmap[ch] : ch;
      if (opts.combine && m.trim()) m = m + opts.combine;
      return m;
    });
    const body = opts.joiner ? out.join(opts.joiner) : out.join("");
    return `${opts.prefix || ""}${body}${opts.suffix || ""}`;
  }

  const QUICK_SYMBOLS = [
    "✨", "👑", "𓆩", "𓆪", "꧁", "꧂", "⚡", "❖", "✦", "★",
    "♛", "♡", "✿", "🔥", "🦋", "🩺", "🎓", "◈", "∞", "☾", "☽", "『", "』",
  ];

  const SYMBOL_FRAMES = [
    { id: "none", label: "None", prefix: "", suffix: "" },
    { id: "wings", label: "𓆩 𓆪 Wings", prefix: "𓆩", suffix: "𓆪" },
    { id: "royal", label: "꧁ ꧂ Royal", prefix: "꧁", suffix: "꧂" },
    { id: "sparkle", label: "✨ Sparkle", prefix: "✨ ", suffix: " ✨" },
    { id: "crown", label: "👑 Crown", prefix: "👑 ", suffix: " 👑" },
    { id: "brackets", label: "『 』 Frame", prefix: "『 ", suffix: " 』" },
    { id: "diamond", label: "❖ Diamond", prefix: "❖ ", suffix: " ❖" },
    { id: "bolt", label: "⚡ Bolt", prefix: "⚡ ", suffix: " ⚡" },
    { id: "star", label: "★ Star", prefix: "★ ", suffix: " ★" },
    { id: "heart", label: "♡ Heart", prefix: "♡ ", suffix: " ♡" },
    { id: "flower", label: "✿ Blossom", prefix: "✿ ", suffix: " ✿" },
    { id: "star4", label: "✦ Orbit", prefix: "✦ ", suffix: " ✦" },
    { id: "queen", label: "♛ Sovereign", prefix: "♛ ", suffix: " ♛" },
    { id: "flame", label: "🔥 Flame", prefix: "🔥 ", suffix: " 🔥" },
    { id: "butterfly", label: "🦋 Dream", prefix: "🦋 ", suffix: " 🦋" },
    { id: "lentic", label: "【 】 Box", prefix: "【", suffix: "】" },
    { id: "celestial", label: "•° °• Aura", prefix: "•° ", suffix: " °•" },
    { id: "angel", label: "༺ ༻ Angel", prefix: "༺ ", suffix: " ༻" },
    { id: "moon", label: "☾ ☽ Moon", prefix: "☾ ", suffix: " ☽" },
    { id: "chevron", label: "« » Classic", prefix: "« ", suffix: " »" },
    { id: "cyber", label: "◤ ◥ Cyber", prefix: "◤ ", suffix: " ◥" },
    { id: "prism", label: "◈ Prism", prefix: "◈ ", suffix: " ◈" },
    { id: "doctor", label: "🩺 Doctor", prefix: "🩺 Dr. ", suffix: " ✨" },
    { id: "scholar", label: "🎓 Scholar", prefix: "🎓 ", suffix: " ✨" },
  ];

  // EXACTLY 100 Distinct Styles (20 Per Page x 5 Pages!)
  const STYLES_100 = [
    // Page 1 (1-20): Classic
    { id: 1, name: "Royal Bold Script", cat: "Classic", fn: (t) => tx(t, M_BOLD_SCRIPT) },
    { id: 2, name: "Elegant Cursive", cat: "Classic", fn: (t) => tx(t, M_SCRIPT) },
    { id: 3, name: "Classic Bold Serif", cat: "Classic", fn: (t) => tx(t, M_BOLD_SERIF) },
    { id: 4, name: "Italic Serif", cat: "Classic", fn: (t) => tx(t, M_ITALIC_SERIF) },
    { id: 5, name: "Bold Italic Serif", cat: "Classic", fn: (t) => tx(t, M_BOLD_ITALIC_SERIF) },
    { id: 6, name: "Clean Sans", cat: "Classic", fn: (t) => tx(t, M_SANS) },
    { id: 7, name: "Heavy Sans Bold", cat: "Classic", fn: (t) => tx(t, M_SANS_BOLD) },
    { id: 8, name: "Slanted Sans", cat: "Classic", fn: (t) => tx(t, M_SANS_ITALIC) },
    { id: 9, name: "Dynamic Sans BI", cat: "Classic", fn: (t) => tx(t, M_SANS_BI) },
    { id: 10, name: "Royal Fraktur", cat: "Classic", fn: (t) => tx(t, M_FRAKTUR) },
    { id: 11, name: "Gothic Bold Fraktur", cat: "Classic", fn: (t) => tx(t, M_BOLD_FRAKTUR) },
    { id: 12, name: "Double Struck", cat: "Classic", fn: (t) => tx(t, M_DOUBLE_STRUCK) },
    { id: 13, name: "Cyber Monospace", cat: "Classic", fn: (t) => tx(t, M_MONO) },
    { id: 14, name: "Small Caps", cat: "Classic", fn: (t) => tx(t, M_SMALL_CAPS) },
    { id: 15, name: "Vaporwave Fullwidth", cat: "Classic", fn: (t) => tx(t, M_FULLWIDTH) },
    { id: 16, name: "Circled Bubbles", cat: "Classic", fn: (t) => tx(t, M_CIRCLED) },
    { id: 17, name: "Dark Bubbles", cat: "Classic", fn: (t) => tx(t, M_CIRCLED_DARK) },
    { id: 18, name: "Squared Outline", cat: "Classic", fn: (t) => tx(t, M_SQUARED) },
    { id: 19, name: "Squared Filled", cat: "Classic", fn: (t) => tx(t, M_SQUARED_DARK) },
    { id: 20, name: "Parenthesized", cat: "Classic", fn: (t) => tx(t, M_PAREN) },

    // Page 2 (21-40): Aesthetic
    { id: 21, name: "Tiny Superscript", cat: "Aesthetic", fn: (t) => tx(t, M_SUPERSCRIPT) },
    { id: 22, name: "Mini Subscript", cat: "Aesthetic", fn: (t) => tx(t, M_SUBSCRIPT) },
    { id: 23, name: "Aesthetic Curve", cat: "Aesthetic", fn: (t) => tx(t, M_CURVY) },
    { id: 24, name: "Currency Cyber", cat: "Aesthetic", fn: (t) => tx(t, M_FANCY_MIX) },
    { id: 25, name: "Soft Fairy Script", cat: "Aesthetic", fn: (t) => tx(t, M_RUNIC) },
    { id: 26, name: "Cute Rounded", cat: "Aesthetic", fn: (t) => tx(t, M_CUTE) },
    { id: 27, name: "Greek Accent", cat: "Aesthetic", fn: (t) => tx(t, M_GREEK) },
    { id: 28, name: "Sharp Futuristic", cat: "Aesthetic", fn: (t) => tx(t, M_SHARP) },
    { id: 29, name: "Stylish Swash", cat: "Aesthetic", fn: (t) => tx(t, M_STYLISH) },
    { id: 30, name: "Exotic Diacritic", cat: "Aesthetic", fn: (t) => tx(t, M_EXOTIC) },
    { id: 31, name: "Spaced Small Caps", cat: "Aesthetic", fn: (t) => tx(t, M_SMALL_CAPS, { joiner: " " }) },
    { id: 32, name: "Spaced Bold Serif", cat: "Aesthetic", fn: (t) => tx(t, M_BOLD_SERIF, { joiner: " " }) },
    { id: 33, name: "Spaced Monospace", cat: "Aesthetic", fn: (t) => tx(t, M_MONO, { joiner: " " }) },
    { id: 34, name: "Spaced Sans Bold", cat: "Aesthetic", fn: (t) => tx(t, M_SANS_BOLD, { joiner: " " }) },
    { id: 35, name: "Spaced Double Struck", cat: "Aesthetic", fn: (t) => tx(t, M_DOUBLE_STRUCK, { joiner: " " }) },
    { id: 36, name: "Wide Vapor Caps", cat: "Aesthetic", fn: (t) => tx(t, M_WIDE_CAPS) },
    { id: 37, name: "Bubble All Caps", cat: "Aesthetic", fn: (t) => tx(t, M_BUBBLE_CAPS) },
    { id: 38, name: "Mono All Caps", cat: "Aesthetic", fn: (t) => tx(t, M_MONO_CAPS) },
    { id: 39, name: "Bold Serif Caps", cat: "Aesthetic", fn: (t) => tx(t, M_BOLD_CAPS) },
    { id: 40, name: "Sans Bold Caps", cat: "Aesthetic", fn: (t) => tx(t, M_SANS_BOLD_CAPS) },

    // Page 3 (41-60): Decorated
    { id: 41, name: "Underlined Clean", cat: "Decorated", fn: (t) => tx(t, M_SANS, { combine: "\u0332" }) },
    { id: 42, name: "Underlined Bold", cat: "Decorated", fn: (t) => tx(t, M_BOLD_SERIF, { combine: "\u0332" }) },
    { id: 43, name: "Double Underlined", cat: "Decorated", fn: (t) => tx(t, M_SANS_BOLD, { combine: "\u0333" }) },
    { id: 44, name: "Overlined Royal", cat: "Decorated", fn: (t) => tx(t, M_BOLD_SCRIPT, { combine: "\u0305" }) },
    { id: 45, name: "Boxed Top & Bottom", cat: "Decorated", fn: (t) => tx(t, M_SMALL_CAPS, { combine: "\u0305\u0332" }) },
    { id: 46, name: "Strikethrough Bold", cat: "Decorated", fn: (t) => tx(t, M_SANS_BOLD, { combine: "\u0336" }) },
    { id: 47, name: "Slashed Cyber", cat: "Decorated", fn: (t) => tx(t, M_MONO, { combine: "\u0338" }) },
    { id: 48, name: "Wave Accent", cat: "Decorated", fn: (t) => tx(t, M_SANS_BI, { combine: "\u0330" }) },
    { id: 49, name: "Sparkle Dots Above", cat: "Decorated", fn: (t) => tx(t, M_SMALL_CAPS, { combine: "\u0307" }) },
    { id: 50, name: "Crown Caret Style", cat: "Decorated", fn: (t) => tx(t, M_SANS_BOLD, { combine: "\u0302" }) },
    { id: 51, name: "Halo Ring Above", cat: "Decorated", fn: (t) => tx(t, M_SANS, { combine: "\u030A" }) },
    { id: 52, name: "Lightning Zigzag", cat: "Decorated", fn: (t) => tx(t, M_MONO, { combine: "\u035B" }) },
    { id: 53, name: "Double Dot Accent", cat: "Decorated", fn: (t) => tx(t, M_BOLD_SERIF, { combine: "\u0308" }) },
    { id: 54, name: "Bridge Accent", cat: "Decorated", fn: (t) => tx(t, M_SMALL_CAPS, { combine: "\u032A" }) },
    { id: 55, name: "Seagull Beneath", cat: "Decorated", fn: (t) => tx(t, M_SANS_BOLD, { combine: "\u033C" }) },
    { id: 56, name: "Arrow Below", cat: "Decorated", fn: (t) => tx(t, M_SMALL_CAPS, { combine: "\u034E" }) },
    { id: 57, name: "Dot Separated", cat: "Decorated", fn: (t) => tx(t, M_SMALL_CAPS, { joiner: "·" }) },
    { id: 58, name: "Star Separated", cat: "Decorated", fn: (t) => tx(t, M_SANS_BOLD, { joiner: "✦" }) },
    { id: 59, name: "Diamond Separated", cat: "Decorated", fn: (t) => tx(t, M_BOLD_SERIF, { joiner: "◈" }) },
    { id: 60, name: "Bullet Separated", cat: "Decorated", fn: (t) => tx(t, M_MONO, { joiner: "•" }) },

    // Page 4 (61-80): Royal
    { id: 61, name: "Royal Script Wings", cat: "Royal", fn: (t) => tx(t, M_BOLD_SCRIPT, { prefix: "𓆩", suffix: "𓆪" }) },
    { id: 62, name: "Royal Fraktur Wings", cat: "Royal", fn: (t) => tx(t, M_BOLD_FRAKTUR, { prefix: "꧁", suffix: "꧂" }) },
    { id: 63, name: "Golden Sparkle Script", cat: "Royal", fn: (t) => tx(t, M_BOLD_SCRIPT, { prefix: "✨ ", suffix: " ✨" }) },
    { id: 64, name: "Crown Sovereign", cat: "Royal", fn: (t) => tx(t, M_BOLD_SERIF, { prefix: "👑 ", suffix: " 👑" }) },
    { id: 65, name: "Diamond Elite", cat: "Royal", fn: (t) => tx(t, M_SANS_BOLD, { prefix: "❖ ", suffix: " ❖" }) },
    { id: 66, name: "Japanese Brackets", cat: "Royal", fn: (t) => tx(t, M_SMALL_CAPS, { prefix: "『 ", suffix: " 』" }) },
    { id: 67, name: "Bold Lenticular", cat: "Royal", fn: (t) => tx(t, M_SANS_BOLD, { prefix: "【", suffix: "】" }) },
    { id: 68, name: "Electric Bolt", cat: "Royal", fn: (t) => tx(t, M_SANS_BI, { prefix: "⚡ ", suffix: " ⚡" }) },
    { id: 69, name: "Starlight Crest", cat: "Royal", fn: (t) => tx(t, M_DOUBLE_STRUCK, { prefix: "★彡 ", suffix: " 彡★" }) },
    { id: 70, name: "Aesthetic Blossom", cat: "Royal", fn: (t) => tx(t, M_SCRIPT, { prefix: "✿ ", suffix: " ✿" }) },
    { id: 71, name: "Celestial Moon", cat: "Royal", fn: (t) => tx(t, M_BOLD_SCRIPT, { prefix: "☾ ", suffix: " ☽" }) },
    { id: 72, name: "Royal Queen Crown", cat: "Royal", fn: (t) => tx(t, M_BOLD_ITALIC_SERIF, { prefix: "♛ ", suffix: " ♛" }) },
    { id: 73, name: "Angel Wings", cat: "Royal", fn: (t) => tx(t, M_BOLD_SCRIPT, { prefix: "༺ ", suffix: " ༻" }) },
    { id: 74, name: "Flame Legend", cat: "Royal", fn: (t) => tx(t, M_SANS_BOLD_CAPS, { prefix: "🔥 ", suffix: " 🔥" }) },
    { id: 75, name: "Soft Heart Aura", cat: "Royal", fn: (t) => tx(t, M_SCRIPT, { prefix: "♡ ", suffix: " ♡" }) },
    { id: 76, name: "Double Chevron", cat: "Royal", fn: (t) => tx(t, M_MONO_CAPS, { prefix: "« ", suffix: " »" }) },
    { id: 77, name: "Sparkle Orbit", cat: "Royal", fn: (t) => tx(t, M_SMALL_CAPS, { prefix: "•°✦ ", suffix: " ✦°•" }) },
    { id: 78, name: "Butterfly Dream", cat: "Royal", fn: (t) => tx(t, M_RUNIC, { prefix: "🦋 ", suffix: " 🦋" }) },
    { id: 79, name: "Infinity Scholar", cat: "Royal", fn: (t) => tx(t, M_DOUBLE_CAPS, { prefix: "∞ ", suffix: " ∞" }) },
    { id: 80, name: "Crystal Prism", cat: "Royal", fn: (t) => tx(t, M_SANS_BOLD, { prefix: "◈ ✦ ", suffix: " ✦ ◈" }) },

    // Page 5 (81-100): Pro & Art
    { id: 81, name: "Doctor Stethoscope", cat: "Pro & Art", fn: (t) => tx(t, M_BOLD_SERIF, { prefix: "🩺 Dr. ", suffix: " ✨" }) },
    { id: 82, name: "NEET Topper Crest", cat: "Pro & Art", fn: (t) => tx(t, M_SANS_BOLD, { prefix: "🎓 ", suffix: " • 720" }) },
    { id: 83, name: "Cyber Glitch Bracket", cat: "Pro & Art", fn: (t) => tx(t, M_MONO, { prefix: "◤ ", suffix: " ◥" }) },
    { id: 84, name: "Sniper Scope", cat: "Pro & Art", fn: (t) => tx(t, M_SANS_BOLD_CAPS, { prefix: "⌖ ", suffix: " ⌖" }) },
    { id: 85, name: "Sword Champion", cat: "Pro & Art", fn: (t) => tx(t, M_BOLD_FRAKTUR, { prefix: "⚔️ ", suffix: " ⚔️" }) },
    { id: 86, name: "Shield Guardian", cat: "Pro & Art", fn: (t) => tx(t, M_BOLD_CAPS, { prefix: "🛡️ ", suffix: " 🛡️" }) },
    { id: 87, name: "Neon Arrow Flow", cat: "Pro & Art", fn: (t) => tx(t, M_SANS_BI, { prefix: "➤ ", suffix: " ◄" }) },
    { id: 88, name: "Minimal Dash Frame", cat: "Pro & Art", fn: (t) => tx(t, M_SMALL_CAPS, { prefix: "— ", suffix: " —" }) },
    { id: 89, name: "Square Bracket Code", cat: "Pro & Art", fn: (t) => tx(t, M_MONO, { prefix: "[ ", suffix: " ]" }) },
    { id: 90, name: "Angle Tag Hacker", cat: "Pro & Art", fn: (t) => tx(t, M_MONO, { prefix: "<", suffix: "/>" }) },
    { id: 91, name: "Starry Night", cat: "Pro & Art", fn: (t) => tx(t, M_ITALIC_SERIF, { prefix: "☆.｡.:* ", suffix: " *:.｡.☆" }) },
    { id: 92, name: "Ribbon Bow Cute", cat: "Pro & Art", fn: (t) => tx(t, M_CUTE, { prefix: "🎀 ", suffix: " 🎀" }) },
    { id: 93, name: "Music Vibe", cat: "Pro & Art", fn: (t) => tx(t, M_CURVY, { prefix: "♪ ", suffix: " ♫" }) },
    { id: 94, name: "Lightning Slash", cat: "Pro & Art", fn: (t) => tx(t, M_SHARP, { prefix: "⚡// ", suffix: " //⚡" }) },
    { id: 95, name: "AltCase Bold", cat: "Pro & Art", fn: (t) => tx(t, M_SANS_BOLD, { altCase: true }) },
    { id: 96, name: "AltCase Script", cat: "Pro & Art", fn: (t) => tx(t, M_BOLD_SCRIPT, { altCase: true }) },
    { id: 97, name: "Upside Down", cat: "Pro & Art", fn: (t) => tx(t, M_FLIPPED, { reverse: true }) },
    { id: 98, name: "Mirrored Text", cat: "Pro & Art", fn: (t) => tx(t, M_MIRROR, { reverse: true }) },
    { id: 99, name: "Royal Boxed Emblem", cat: "Pro & Art", fn: (t) => tx(t, M_SQUARED, { prefix: "✦ ", suffix: " ✦" }) },
    { id: 100, name: "Ultimate Legend Aura", cat: "Pro & Art", fn: (t) => tx(t, M_BOLD_SCRIPT, { prefix: "꧁𓆩✨ ", suffix: " ✨𓆪꧂" }) },
  ];

  function loadFavs() {
    try {
      const arr = JSON.parse(localStorage.getItem(FAV_KEY) || "[]");
      return new Set(Array.isArray(arr) ? arr.map(Number) : []);
    } catch (_) {
      return new Set();
    }
  }

  function saveFavs(setObj) {
    try {
      localStorage.setItem(FAV_KEY, JSON.stringify(Array.from(setObj)));
    } catch (_) {}
  }

  async function copyText(str) {
    try {
      await navigator.clipboard.writeText(str);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = str;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast("📋 Copied styled font!");
  }

  function applyLiveNameToDom(newName) {
    if (!newName) return;
    const tn = $("top-name");
    if (tn) tn.textContent = newName;
    document.querySelectorAll(".p185-name").forEach((el) => {
      el.textContent = newName;
    });
    const epIn = $("v49-ep-name");
    if (epIn) {
      epIn.value = newName;
      epIn.dispatchEvent(new Event("input", { bubbles: true }));
    }
    try {
      const b = window.__ELISHA_LAST_BOOT__ || (window.S && window.S.boot);
      if (b && b.user) {
        b.user.first_name = newName;
        b.user.custom_display_name = newName;
      }
    } catch (_) {}
  }

  function openFontStudioModal(opts = {}) {
    $("v51-font-studio-modal")?.remove();

    const b = window.__ELISHA_LAST_BOOT__ || (window.S && window.S.boot) || {};
    const u = b.user || {};
    const seedText = String(
      opts.initialText ||
      ($("v49-ep-name") && $("v49-ep-name").value) ||
      document.querySelector(".p185-name")?.textContent ||
      u.custom_display_name ||
      u.first_name ||
      "Musaddik"
    ).trim();

    const state = {
      text: seedText || "Musaddik",
      frameId: "none",
      cat: "All",
      q: "",
      page: 1,
      favs: loadFavs(),
      onPickCallback: typeof opts.onPick === "function" ? opts.onPick : null,
    };

    const backdrop = document.createElement("div");
    backdrop.id = "v51-font-studio-modal";
    backdrop.className = "v51-studio-backdrop";
    backdrop.innerHTML = `
      <div class="v51-studio-card" role="dialog" aria-modal="true" aria-label="Font & Symbol Studio">
        <div class="v51-studio-head">
          <div class="v51-head-top">
            <div>
              <div class="v51-title">✨ 100-Font &amp; Symbol Studio</div>
              <div class="v51-sub">100 unique styles · 20 per page · 24 symbol frames · 1-tap Copy or Apply to Profile</div>
            </div>
            <button type="button" class="v49-close-btn" id="v51-close" aria-label="Close">✕</button>
          </div>

          <div class="v51-input-row">
            <input type="text" id="v51-text-in" class="v51-text-input" maxlength="40" placeholder="Type your name or text..." value="${esc(state.text)}" autocomplete="off" />
            <button type="button" class="v51-rand-btn" id="v51-rand-btn" title="Random Aesthetic Style">🎲 Random</button>
          </div>

          <div class="v51-strip" id="v51-sym-strip">
            <span class="v51-strip-lbl">Symbols:</span>
            ${QUICK_SYMBOLS.map((sym) => `<button type="button" class="v51-sym-chip" data-v51-sym="${esc(sym)}">${esc(sym)}</button>`).join("")}
          </div>

          <div class="v51-strip" id="v51-frame-strip">
            <span class="v51-strip-lbl">Frames:</span>
            ${SYMBOL_FRAMES.map((fr) => `<button type="button" class="v51-frame-chip ${fr.id === state.frameId ? "active" : ""}" data-v51-fr="${esc(fr.id)}">${esc(fr.label)}</button>`).join("")}
          </div>

          <div class="v51-filter-row">
            <div class="v51-cat-tabs" id="v51-cat-tabs">
              ${["All", "Classic", "Aesthetic", "Decorated", "Royal", "Pro & Art", "Saved"].map((c) => `
                <button type="button" class="v51-cat-btn ${c === state.cat ? "active" : ""}" data-v51-cat="${esc(c)}">${c === "Saved" ? "⭐ Saved" : (c === "All" ? "All (100)" : esc(c))}</button>
              `).join("")}
            </div>
            <input type="search" id="v51-search-in" class="v51-search-sm" placeholder="Filter style..." />
          </div>
        </div>

        <div class="v51-grid-wrap" id="v51-grid"></div>

        <div class="v51-footer">
          <div class="v51-page-info" id="v51-page-info">Showing 1–20 of 100</div>
          <div class="v51-pager" id="v51-pager"></div>
        </div>
      </div>`;

    document.body.appendChild(backdrop);

    const closeModal = () => backdrop.remove();
    $("v51-close").onclick = closeModal;
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal();
    });

    const textIn = $("v51-text-in");
    const gridEl = $("v51-grid");
    const infoEl = $("v51-page-info");
    const pagerEl = $("v51-pager");

    function getFilteredList() {
      const qLow = state.q.trim().toLowerCase();
      return STYLES_100.filter((st) => {
        if (state.cat === "Saved" && !state.favs.has(st.id)) return false;
        if (state.cat !== "All" && state.cat !== "Saved" && st.cat !== state.cat) return false;
        if (qLow && !st.name.toLowerCase().includes(qLow) && !st.cat.toLowerCase().includes(qLow) && String(st.id) !== qLow) {
          return false;
        }
        return true;
      });
    }

    function renderGrid() {
      const curText = (state.text || "").trim() || "ELISHA";
      const frameObj = SYMBOL_FRAMES.find((f) => f.id === state.frameId) || SYMBOL_FRAMES[0];
      const list = getFilteredList();
      const total = list.length;
      const totalPages = Math.max(1, Math.ceil(total / PER_PAGE));
      if (state.page > totalPages) state.page = totalPages;
      if (state.page < 1) state.page = 1;

      const startIdx = (state.page - 1) * PER_PAGE;
      const pageItems = list.slice(startIdx, startIdx + PER_PAGE);

      if (!pageItems.length) {
        gridEl.innerHTML = `<div style="grid-column:1/-1;text-align:center;padding:34px 12px;color:var(--muted);font-size:13.5px">No matching fonts found. Try clearing search or saving favourites with ⭐.</div>`;
      } else {
        gridEl.innerHTML = pageItems
          .map((st) => {
            const rawStyled = st.fn(curText);
            const finalStyled = frameObj.id === "none" ? rawStyled : `${frameObj.prefix}${rawStyled}${frameObj.suffix}`;
            const isFav = state.favs.has(st.id);
            const numStr = String(st.id).padStart(2, "0");
            return `
              <div class="v51-font-card" data-v51-id="${st.id}">
                <div class="v51-fc-top">
                  <div class="v51-fc-meta">
                    <span class="v51-fc-num">#${numStr}</span>
                    <span>${esc(st.name)}</span>
                  </div>
                  <button type="button" class="v51-fc-fav ${isFav ? "saved" : ""}" data-v51-fav="${st.id}" title="Save favourite">${isFav ? "★" : "☆"}</button>
                </div>
                <div class="v51-fc-output">${esc(finalStyled)}</div>
                <div class="v51-fc-actions">
                  <button type="button" class="v51-fc-btn" data-v51-copy="${st.id}">📋 Copy</button>
                  <button type="button" class="v51-fc-btn apply" data-v51-apply="${st.id}">${state.onPickCallback ? "✓ Use Style" : "✅ Apply Profile"}</button>
                </div>
              </div>`;
          })
          .join("");
      }

      const showFrom = total ? startIdx + 1 : 0;
      const showTo = Math.min(total, startIdx + pageItems.length);
      infoEl.textContent = `Page ${state.page}/${totalPages} · Showing ${showFrom}–${showTo} of ${total} fonts`;

      // Render numbered pager (1..5 + Prev/Next)
      let pHtml = `<button type="button" class="v51-pg-btn" data-v51-pg="${state.page - 1}" ${state.page <= 1 ? "disabled" : ""}>◀</button>`;
      for (let p = 1; p <= totalPages; p++) {
        pHtml += `<button type="button" class="v51-pg-btn ${p === state.page ? "active" : ""}" data-v51-pg="${p}">${p}</button>`;
      }
      pHtml += `<button type="button" class="v51-pg-btn" data-v51-pg="${state.page + 1}" ${state.page >= totalPages ? "disabled" : ""}>▶</button>`;
      pagerEl.innerHTML = pHtml;

      // Wire card hover shine + buttons
      gridEl.querySelectorAll(".v51-font-card").forEach((card) => {
        card.addEventListener("pointermove", (ev) => {
          const r = card.getBoundingClientRect();
          card.style.setProperty("--mx", `${(ev.clientX - r.left).toFixed(1)}px`);
          card.style.setProperty("--my", `${(ev.clientY - r.top).toFixed(1)}px`);
        }, { passive: true });
      });

      gridEl.querySelectorAll("[data-v51-fav]").forEach((btn) => {
        btn.onclick = () => {
          const id = Number(btn.dataset.v51Fav);
          if (state.favs.has(id)) state.favs.delete(id);
          else state.favs.add(id);
          saveFavs(state.favs);
          renderGrid();
        };
      });

      const getStyledById = (id) => {
        const stObj = STYLES_100.find((x) => x.id === Number(id));
        if (!stObj) return curText;
        const r = stObj.fn(curText);
        return frameObj.id === "none" ? r : `${frameObj.prefix}${r}${frameObj.suffix}`;
      };

      gridEl.querySelectorAll("[data-v51-copy]").forEach((btn) => {
        btn.onclick = () => copyText(getStyledById(btn.dataset.v51Copy));
      });

      gridEl.querySelectorAll("[data-v51-apply]").forEach((btn) => {
        btn.onclick = async () => {
          const styledVal = getStyledById(btn.dataset.v51Apply).slice(0, 48);
          if (state.onPickCallback) {
            state.onPickCallback(styledVal);
            closeModal();
            toast("✨ Style inserted into Edit Profile!");
            return;
          }
          btn.disabled = true;
          btn.textContent = "Saving...";
          try {
            const res = await api("/api/v49/profile/update", {
              method: "POST",
              body: { display_name: styledVal },
            });
            applyLiveNameToDom(res.display_name || styledVal);
            toast("✨ Profile name updated with new font!");
            closeModal();
          } catch (err) {
            toast("❌ " + (err.message || "Could not update profile"));
            btn.disabled = false;
            btn.textContent = "✅ Apply Profile";
          }
        };
      });

      pagerEl.querySelectorAll("[data-v51-pg]").forEach((btn) => {
        btn.onclick = () => {
          const targetP = Number(btn.dataset.v51Pg);
          if (!targetP || targetP < 1 || targetP > totalPages) return;
          state.page = targetP;
          renderGrid();
          gridEl.scrollTop = 0;
        };
      });
    }

    textIn.addEventListener("input", () => {
      state.text = textIn.value;
      renderGrid();
    });

    $("v51-search-in").addEventListener("input", (e) => {
      state.q = e.target.value || "";
      state.page = 1;
      renderGrid();
    });

    $("v51-sym-strip").querySelectorAll("[data-v51-sym]").forEach((btn) => {
      btn.onclick = () => {
        const sym = btn.dataset.v51Sym || "";
        const pos = textIn.selectionStart != null ? textIn.selectionStart : textIn.value.length;
        const end = textIn.selectionEnd != null ? textIn.selectionEnd : textIn.value.length;
        const nextVal = (textIn.value.slice(0, pos) + sym + textIn.value.slice(end)).slice(0, 40);
        textIn.value = nextVal;
        state.text = nextVal;
        textIn.focus();
        const np = Math.min(nextVal.length, pos + sym.length);
        try { textIn.setSelectionRange(np, np); } catch (_) {}
        renderGrid();
      };
    });

    $("v51-frame-strip").querySelectorAll("[data-v51-fr]").forEach((btn) => {
      btn.onclick = () => {
        state.frameId = btn.dataset.v51Fr || "none";
        $("v51-frame-strip").querySelectorAll(".v51-frame-chip").forEach((c) => {
          c.classList.toggle("active", c.dataset.v51Fr === state.frameId);
        });
        renderGrid();
      };
    });

    $("v51-cat-tabs").querySelectorAll("[data-v51-cat]").forEach((btn) => {
      btn.onclick = () => {
        state.cat = btn.dataset.v51Cat || "All";
        state.page = 1;
        $("v51-cat-tabs").querySelectorAll(".v51-cat-btn").forEach((c) => {
          c.classList.toggle("active", c.dataset.v51Cat === state.cat);
        });
        renderGrid();
        gridEl.scrollTop = 0;
      };
    });

    $("v51-rand-btn").onclick = () => {
      const randSt = STYLES_100[Math.floor(Math.random() * 60)];
      const randFr = SYMBOL_FRAMES[1 + Math.floor(Math.random() * (SYMBOL_FRAMES.length - 1))];
      state.frameId = randFr.id;
      state.cat = "All";
      state.q = "";
      state.page = Math.ceil(randSt.id / PER_PAGE);
      $("v51-search-in").value = "";
      $("v51-frame-strip").querySelectorAll(".v51-frame-chip").forEach((c) => {
        c.classList.toggle("active", c.dataset.v51Fr === state.frameId);
      });
      $("v51-cat-tabs").querySelectorAll(".v51-cat-btn").forEach((c) => {
        c.classList.toggle("active", c.dataset.v51Cat === "All");
      });
      renderGrid();
      toast(`🎲 Random Combo: #${randSt.id} ${randSt.name} + ${randFr.label}`);
    };

    renderGrid();
  }

  window.__ELISHA_OPEN_FONT_STUDIO__ = openFontStudioModal;

  // Mount Font Studio triggers inside Profile Hero & inside Edit Profile Modal!
  function mountFontTriggers() {
    // 1) Profile Hero pill button
    const vr = $("view-root");
    if (vr) {
      const hero = vr.querySelector(".p185-hero");
      const pills = hero && hero.querySelector(".p185-pills");
      if (pills && !$("v51-open-fonts-btn")) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.id = "v51-open-fonts-btn";
        btn.className = "v51-font-pill";
        btn.innerHTML = `🔤 <span>100 Fonts</span>`;
        btn.onclick = (ev) => {
          ev.stopPropagation();
          openFontStudioModal({});
        };
        pills.appendChild(btn);
      }
    }

    // 2) Inside v49 Edit Profile modal (right beside Name label!)
    const epModal = $("v49-edit-modal");
    const epNameIn = $("v49-ep-name");
    if (epModal && epNameIn && !$("v51-ep-font-btn")) {
      const field = epNameIn.closest(".v49-field");
      const lbl = field && field.querySelector("label");
      if (lbl) {
        const row = document.createElement("div");
        row.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px";
        lbl.parentNode.insertBefore(row, lbl);
        row.appendChild(lbl);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.id = "v51-ep-font-btn";
        btn.className = "v51-ep-font-trigger";
        btn.innerHTML = `🔤 100 Fonts &amp; Symbols`;
        btn.onclick = () => {
          openFontStudioModal({
            initialText: epNameIn.value || "Musaddik",
            onPick: (styledVal) => {
              epNameIn.value = styledVal;
              epNameIn.dispatchEvent(new Event("input", { bubbles: true }));
            },
          });
        };
        row.appendChild(btn);
      }
    }
  }

  let _raf = false;
  function tick() {
    if (_raf) return;
    _raf = true;
    requestAnimationFrame(() => {
      _raf = false;
      mountFontTriggers();
    });
  }

  const vr = $("view-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  new MutationObserver(tick).observe(document.body, { childList: true, subtree: false });
  tick();
})();
