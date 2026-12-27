(() => {
  "use strict";
  const pending = new Map();
  const ready = new Set();
  function load(src) {
    if (pending.has(src)) return pending.get(src);
    const promise = new Promise((resolve,reject) => {
      const script = document.createElement("script");
      script.src = "./"+src;
      script.onload = resolve;
      script.onerror = () => { pending.delete(src); script.remove(); reject(new Error("Unable to load this workspace. Please retry.")); };
      document.head.appendChild(script);
    });
    pending.set(src,promise);
    return promise;
  }
  const groups = {
    owner:["owner_reports.js?v=18.1","owner_bot_center_v11.js?v=18.1","studio_v20_pro.js?v=50.0","ai_10type_v37.js?v=37.1","syllabus_pdf_v22.js?v=22.1","owner_studio_v62.js?v=64.0","studio_polish_v64.js?v=64.0"],
    vault:["prep_vault_v56.js?v=66.0"],
    syllabus:["syllabus_pdf_v22.js?v=22.1"],
    profile:["profile_pro_v18_5.js?v=18.5","shine_profile_v49.js?v=58.0"]
  };
  window.__ELISHA_LOAD_FEATURE__ = async name => {
    if (!groups[name]) return;
    for (const src of groups[name]) await load(src);
    ready.add(name);
  };
  const openVault = async (...args) => {
    await window.__ELISHA_LOAD_FEATURE__("vault");
    return window.__ELISHA_OPEN_PREP_VAULT__(...args);
  };
  window.__ELISHA_OPEN_PREP_VAULT__ = openVault;
  window.__ELISHA_OPEN_OWNER_STUDIO_V62__ = async (...args) => {
    await window.__ELISHA_LOAD_FEATURE__("owner");
    return window.__ELISHA_OPEN_OWNER_STUDIO_V62__(...args);
  };
  document.addEventListener("click", event => {
    const el = event.target.closest?.("#side-owner-btn,#top-owner-btn,[data-tab='owner'],.pv56-home-launch,[data-pv-open],#pv56-nav-side,#pv56-nav-bottom,[data-tab='profile'],#top-profile-tap");
    if (!el) return;
    const profile = el.matches("[data-tab='profile'],#top-profile-tap");
    if (profile) {
      if (ready.has("profile")) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      window.__ELISHA_LOAD_FEATURE__("profile").then(() => el.click()).catch(error => window.alert(error.message));
      return;
    }
    const owner = el.matches("#side-owner-btn,#top-owner-btn,[data-tab='owner']");
    event.preventDefault();
    event.stopImmediatePropagation();
    (owner ? window.__ELISHA_OPEN_OWNER_STUDIO_V62__("overview") : window.__ELISHA_OPEN_PREP_VAULT__("hub"))
      .catch(error => window.alert(error.message));
  },true);
})();
