/* The one featured identity card used by Day 1 HTML and Remotion. */
const safeHero = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const heroNumber = value => {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
};
const heroImage = (url, type) => {
  if (typeof url !== 'string' ||
      !/^(?:data:image\/(?:png|jpeg|webp);base64,|https?:\/\/|\/[^/])/i.test(url)) return '';
  return '<img class="vxh-' + type + '" src="' + safeHero(url) + '" alt="">';
};
function heroFixtures(fixtures = [], weekly = {}) {
  const byWeek = new Map();
  for (const f of fixtures || []) {
    if (!f || typeof f !== "object") continue;
    const gw = heroNumber(f.gw);
    if (!Number.isInteger(gw) || gw < 1 || gw > 38) continue;
    const opponents = String(f.opponent ?? f.opponentShortName ?? '—').split('+');
    const venues = String(f.venue ?? '').split('+');
    const match = opponents.map((team,i) => team.trim() +
      (/^[HA]$/.test(venues[i]) ? '[' + venues[i] + ']' : '')).join(' + ');
    const rating = heroNumber(f.rating ?? f.fdr ?? f.difficulty ?? f.fdr_value);
    const cls = String(f.fdr_class ?? '').match(/^fdr-([1-5])$/);
    const bucket = cls ? Number(cls[1]) : rating >= 1 && rating <= 5 ? Math.round(rating) : null;
    if (!byWeek.has(gw)) byWeek.set(gw, []);
    byWeek.get(gw).push({match, rating:rating >= 1 && rating <= 5 ? rating : null, bucket});
  }
  return [...byWeek.entries()].sort((a,b)=>a[0]-b[0]).slice(0,6).map(([gw, matches]) => {
    const scores = matches.map(m => m.rating);
    const xp = heroNumber(weekly?.[gw]);
    return {gw, opponent:matches.map(m => m.match).join(' + '),
      rating: scores.every(n=>n!==null) ? scores.join(' / ') : '—',
      bucket: matches.length===1 ? matches[0].bucket : scores.every(n=>n!==null) ? Math.round(scores.reduce((a,b)=>a+b,0)/scores.length) : null,
      xpts: xp === null ? '—' : xp.toFixed(1)};
  });
}
function heroMarkup(data) {
  const fx = heroFixtures(data.fixtures, data.weekly);
  const stats = (data.stats || []).filter(row => row?.label && row.value !== null && row.value !== undefined).slice(0,6);
  return '<section class="vxh-card" aria-label="' + safeHero(data.name) + '">' +
    '<header class="vxh-header"><small>' + safeHero(data.kicker || 'PLAYER IN FOCUS') + '</small>' +
    '<h2>' + safeHero(data.name) + '</h2></header>' +
    '<div class="vxh-meta">' + heroImage(data.crest, 'crest') + '<div><b>' +
    safeHero([data.club, data.position].filter(Boolean).join(' / ')) + '</b><div class="vxh-market">' +
    (data.price ? '<span>PRICE <strong>' + safeHero(data.price) + '</strong></span>' : '') +
    (data.ownership ? '<span>OWNERSHIP <strong>' + safeHero(data.ownership) + '</strong></span>' : '') +
    '</div></div></div><div class="vxh-body">' +
    '<dl>' + stats.map(row => '<div><dt>' + safeHero(row.label) + '</dt><dd>' +
      safeHero(row.value) + '</dd></div>').join('') + '</dl>' +
    (heroImage(data.portrait, 'portrait') || '<div class="vxh-avatar">' +
      safeHero((String(data.name || '').match(/\b\w/g) || []).slice(0,2).join('')) + '</div>') +
    '</div><section class="vxh-fixtures" aria-label="Fixtures, difficulty and projected points">' +
    (fx.length ? fx.map(f => '<div class="vxh-fixture" data-fdr="' + (f.bucket || '') + '"><small>GW' +
      f.gw + '</small><b>' + safeHero(f.opponent) + '</b><strong>' + f.rating +
      '</strong><span>XPts <b>' + f.xpts + '</b></span></div>').join('') :
      '<p>Fixture ratings and XPts unavailable</p>') + '</section></section>';
}
function heroReadoutMarkup() {
  return '<div class="vxh-readout" aria-hidden="true"><small></small><b></b></div>';
}
function syncHeroReadout(host, cues, t, start = 0, end = Infinity) {
  const el = host?.querySelector('.vxh-readout');
  if (!el) return;
  const cue = (cues || []).findLast(c => c.start >= start && c.start < end && t >= c.start);
  if (!cue || t >= Math.min(end, cue.end)) {
    el.dataset.active = 'false';
    el.dataset.topic = '';
    return;
  }
  el.dataset.active = 'true';
  el.dataset.topic = cue.topic;
  const label = cue.label;
  // Do not attach an unrelated fixture row to a spoken rating; the actual
  // measured words are the readout. The verified numeric tiles remain on the left.
  el.firstElementChild.textContent = label;
  el.lastElementChild.textContent = cue.text;
  el.style.setProperty('--vxh-enter', String(1 - Math.max(0, 1 - (t - cue.start)/.22)**3));
}
function mountHero(host, data) {
  const doc = new DOMParser().parseFromString(heroMarkup(data),'text/html');
  host.replaceChildren(doc.body.firstElementChild);
}
function hydrateHeroCards(root = document) {
  for (const node of root.querySelectorAll('[data-vxh]')) {
    mountHero(node,JSON.parse(node.dataset.vxh));
    node.removeAttribute('data-vxh');
  }
}

export {heroFixtures, heroMarkup, heroReadoutMarkup, hydrateHeroCards, syncHeroReadout};
