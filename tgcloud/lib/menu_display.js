const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
// menu_pro_studio.py:416–445, with an injected snapshot for deterministic rendering.
export function formatProMenuText(owner, snap) {
  const greet = snap.ist.hour < 12 ? 'Good Morning' : snap.ist.hour < 17 ? 'Good Afternoon' : 'Good Evening';
  const lines = [
    '╭━━━━━━━━━━━━━━━━━━━━━━╮',
    '   👑 <b>ELISHA ULTRA PRO HUB</b>   ',
    '╰━━━━━━━━━━━━━━━━━━━━━━╯',
    `✨ <i>${greet}, ${owner ? 'Musaddik 👑' : 'Scholar'}</i>  •  <code>${snap.ist.prettyIst}</code>`,
    '',
    '<blockquote>' +
    `🏘️ <b>Approved Groups:</b> <code>${snap.approvedGroupsCount}</code>  |  👥 <b>DM Scholars:</b> <code>${snap.scholarsDmCount}</code>\n` +
    `📝 <b>Saved Quizzes:</b> <code>${snap.quizzesSaved}</code>  |  🚀 <b>Live / Sched:</b> <code>${snap.runsActive} / ${snap.runsScheduled}</code>\n` +
    `📣 <b>Promo Campaigns:</b> <code>${snap.promoActive} active / ${snap.promoTotal}</code>  |  👆 <b>Taps:</b> <code>${snap.promoTaps}</code>\n` +
    `⚡ <b>AI Keys:</b> <code>${snap.aiKeys}</code>  |  🤖 <b>Userbot:</b> ${snap.telethonLive ? '🟢 Live' : '⚪ Standby'}  |  ⏱️ <b>Up:</b> <code>${snap.uptime}</code></blockquote>`,
  ];
  if (snap.upcomingRuns?.length) lines.push(`🔔 <b>Next Scheduled Quiz:</b> ${escape(Array.from(snap.upcomingRuns[0].title).slice(0,36).join(''))}`);
  lines.push('\n<i>Select a studio or control deck below:</i>');
  return lines.join('\n');
}
export function formatMenuUptime(seconds) {
  const value = Math.max(0, Math.trunc(seconds)), days = Math.floor(value/86400), hours = Math.floor(value%86400/3600), minutes = Math.floor(value%3600/60);
  return days ? `${days}d ${hours}h ${minutes}m` : hours ? `${hours}h ${minutes}m` : `${minutes}m`;
}
