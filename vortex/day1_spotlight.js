(() => {
  'use strict';
  const originalSeek = window.__seek;
  const review = window.VX;
  const stage = document.querySelector('#stage');
  if (!stage || !review || typeof originalSeek !== 'function') return;
  const board = document.createElement('div');
  board.id = 'vxApprovedSpotlight';
  stage.append(board);
  const players = new Map([...review.starters, ...review.bench].map(p => [Number(p.id), p]));
  const segments = review.segments.filter(s => s.spotlight_player_id ||
    (s.player_id && ['starter', 'bench'].includes(s.kind)));
  const clamp = n => Math.min(1, Math.max(0, n));
  const start = s => Number(s.hero_on ?? s.reveal_at ?? s.t0);
  const end = s => Number(s.card_end_at ?? s.speech_end_at ?? s.t1);
  const el = (tag, content, cls) => {
    const node = document.createElement(tag);
    if (content !== null) node.textContent = content;
    if (cls) node.className = cls;
    return node;
  };
  function renderCard(p, action) {
    const c = p.card || {};
    const host = el('div', null, 'vxh-host vxsp-card');
    window.VXHero.mountHero(host,{
      name: c.full_name || c.name || p.name, kicker: action ? action + ' WATCHLIST' : 'GAMEWEEK SPOTLIGHT',
      club: c.club, position: c.position_label || c.position, price: c.price, ownership: c.ownership,
      portrait: c.player_image, crest: c.club_badge, stats: c.spotlight_stats || c.display_stats,
      fixtures: c.fixtures, weekly: c.hero_weekly
    });
    return host;
  }
  function marketChart(p) {
    const panel = el('section', null, 'vxsp-chart vxsp-market-chart');
    panel.append(el('h2', 'TRANSFER WATCH'), el('p','OFFICIAL CURRENT-GAMEWEEK MOVEMENT'));
    const rows = (p.card.display_stats || []).slice(0,2);
    const values = rows.map(r=>Number(String(r.value).replaceAll(',','')));
    const max = Math.max(1,...values.filter(Number.isFinite));
    rows.forEach((r,i)=>{
      const line = el('div',null,'vxsp-market-line');
      line.append(el('span',r.label),el('b',r.value));
      const track=el('div',null,'vxsp-market-track');
      const fill=el('i',null);
      fill.style.width=(Number.isFinite(values[i]) ? 100*values[i]/max : 0)+'%';
      track.append(fill); line.append(track); panel.append(line);
    });
    return {panel, marks:[],note:''};
  }

  const svgNS = 'http://www.w3.org/2000/svg';
  function shape(root, tag, attrs, value) {
    const node = document.createElementNS(svgNS, tag);
    Object.entries(attrs).forEach(([key, val]) => node.setAttribute(key, val));
    if (value !== undefined) node.textContent = value;
    root.append(node);
    return node;
  }
  function chartFor(p) {
    const panel = el('section', null, 'vxsp-chart');
    const matches = p.card?.recent_matches || [];
    panel.append(el('h2', matches.length === 6 ? 'LAST 6 MATCHES' : 'RECENT MATCHES'));
    panel.append(el('p', 'ACTUAL FPL POINTS · SETTLED RESULTS'));
    const marks = [];
    if (!matches.length) {
      panel.append(el('p', 'No verified fixture results available.'));
      return {panel, marks, note: ''};
    }
    const total = matches.reduce((sum,r)=>sum+r.points,0);
    panel.append(el('strong', total + ' PTS TOTAL', 'vxsp-total'));
    const svg = shape(panel, 'svg', {viewBox:'0 0 620 465', role:'img',
      'aria-label': matches.map(r => `GW ${r.gw} ${r.opponent} ${r.venue}: ${r.points} points${r.dnp ? ', did not play' : ''}`).join('; ')});
    const hi = Math.max(12, 3 * Math.ceil((Math.max(...matches.map(r => r.points)) + 1) / 3));
    const lo = Math.min(0, 3 * Math.floor(Math.min(...matches.map(r => r.points)) / 3));
    const y = n => 345 - (n - lo) * 308 / (hi - lo);
    const zero = y(0);
    for (let n=lo; n<=hi; n+=3) {
      shape(svg,'line',{x1:40,x2:615,y1:y(n),y2:y(n),stroke:n ? '#3c507b' : '#8cabc7','stroke-width':n ? 1 : 2});
      shape(svg,'text',{x:34,y:y(n)+6,'text-anchor':'end','font-size':21,fill:'#c2d7ef'},n);
    }
    matches.forEach((r,i) => {
      const x = 40 + (i+.5) * 575 / matches.length;
      const fill = r.points<0 ? '#ff99a5' : i===matches.length-1 ? '#f4ce81' : '#83d9cf';
      const bar = shape(svg,'rect',{x:x-23,y:zero,width:46,height:0,rx:5,fill});
      const zeroMark = shape(svg,'line',{x1:x-18,x2:x+18,y1:zero,y2:zero,stroke:fill,'stroke-width':3,visibility:'hidden'});
      const value = shape(svg,'text',{x,y:r.points<0 ? zero-10 : y(r.points)-10,
        'text-anchor':'middle','font-size':33,fill,visibility:'hidden'},r.points);
      for (const [j,s] of [`GW ${r.gw}`, `${r.opponent} ${r.venue}`, r.dnp?'DNP':''].entries()) {
        shape(svg,'text',{x,y:381+j*24,'text-anchor':'middle','font-size':j===1?23:21,fill:'#e4f2ff'},s);
      }
      marks.push({bar,zeroMark,value,points:r.points,y,zero});
    });

    const best = matches.filter(r => !r.dnp).reduce((a,b) => !a || b.points>a.points ? b : a,null);
    return {panel,marks,note:best && best.points>0 && matches.length>1 ?
      `${best.points} points ${best.venue==='H'?'vs':'at'} ${best.opponent} · best return shown` : ''};
  }

  let mounted = null;
  let chart = null;
  let note = null;
  let previousFocus = null;
  let settledHoldTime = null;
  window.__seek = function(t) {
    // The final hold is a single settled composition, not a continuation of
    // metric pulses, card exits or any other time-dependent scene motion.
    const requested = Math.min(Number(review.total), Math.max(0, Number(t) || 0));
    const holdStart = Number(review.narration_end);
    const finalHold = Number.isFinite(holdStart) && holdStart < Number(review.total)
      && requested >= holdStart;
    // The canonical hold is immutable until the next non-hold seek. Replaying
    // originalSeek repeatedly clears and reapplies composited styles even
    // though its clock is identical; avoid repainting a settled composition.
    const terminal = Number(review.total);
    if (finalHold && settledHoldTime === terminal &&
        document.documentElement.dataset.vxFinalHold === 'true') return terminal;
    settledHoldTime = null;
    document.documentElement.dataset.vxFinalHold = String(finalHold);
    const now = originalSeek(finalHold ? terminal : requested);
    const desk = (review.market_cards || []).find(item => item.card &&
      review.segments.some(s => s.id===item.segment_id && now>=s.t0 && now<s.t1));
    const pitchVisible = now > Number(review.timeline?.pitch_at ?? 0);
    for (const p of review.starters) {
      const node = document.getElementById('vxp_'+p.id);
      if (node && !desk) {
        node.style.opacity = pitchVisible ? '1' : '0';
        node.style.transform = 'translate(-50%,-50%)';
        node.style.filter = '';
      }
    }
    const active = desk ? review.segments.find(s=>s.id===desk.segment_id) :
      segments.filter(s => now>=start(s) && now<end(s)).sort((a,b) => start(b)-start(a))[0];
    const upcoming = !active && !desk && segments.find(s => s.kind==='starter' &&
      now >= start(s)-.48 && now < start(s));
    if (previousFocus) previousFocus.classList.remove('vx-focus');
    previousFocus = upcoming ? document.getElementById('vxp_'+upcoming.player_id) : null;
    if (previousFocus) previousFocus.classList.add('vx-focus');
    const p = desk ? {id:desk.card.id, card:desk.card} : active && players.get(Number(active.spotlight_player_id ?? active.player_id));
    board.dataset.market = String(Boolean(desk));
    board.dataset.open = String(Boolean(p));
    board.dataset.playerId = String(p?.id ?? 0);
    board.dataset.segmentId = p ? active.id : "";
    board.dataset.matchCount = String(p?.card?.recent_matches?.length ?? 0);
    if (!p) {
      if (finalHold) settledHoldTime = terminal;
      return now;
    }
    if (mounted !== active.id) {
      chart = desk ? marketChart(p) : chartFor(p);
      note = el('aside',chart.note,'vxsp-note');
      const right = el('div',null,'vxsp-evidence');
      const readout = el('aside',null,'vxh-readout');
      readout.append(el('small',''),el('b',''));
      right.append(chart.panel,readout,note);
      board.replaceChildren(renderCard(p,desk?.action),right);
      mounted = active.id;
    }
    window.VXHero.syncHeroReadout(board,review.hero_readouts?.[active.id],now,start(active),end(active));
    const elapsed = now-start(active);
    // Use the same clock as the bars so random seeks reproduce every frame.
    const lift = 24 * Math.pow(1-clamp(elapsed/.32), 3);
    board.firstElementChild.style.transform = `translateY(${lift}px)`;
    chart.panel.style.transform = `translateY(${lift * .6}px)`;
    board.firstElementChild.style.setProperty('--reveal', clamp(elapsed/.42));
    chart.marks.forEach(({bar,zeroMark,value,points,y,zero},i) => {
      const progress = clamp((elapsed-.32-i*.23)/.44);
      const yy = y(points * (1-Math.pow(1-progress,3)));
      bar.setAttribute('y',Math.min(yy,zero));
      bar.setAttribute('height',Math.abs(yy-zero));
      zeroMark.setAttribute('visibility',!points && progress>.5?'visible':'hidden');
      value.setAttribute('visibility',progress>.93?'visible':'hidden');
    });
    const entry = clamp((elapsed - 2.35) / .25);
    note.style.transform = `translateX(${-28*(1-entry)**3}px)`;
    note.style.opacity = 1-(1-entry)**3;
    note.style.visibility = chart.note && elapsed>=2.35 ? 'visible' : 'hidden';
    return now;
  };

  // Only hold captures need to wait for the settled compositor. Ordinary
  // narration-driven frames keep their original seek and capture cadence.
  window.__vxSeekFrame = async function(t) {
    const now = window.__seek(t);
    if (document.documentElement.dataset.vxFinalHold === 'true') {
      await document.fonts.ready;
      // Decode loaded artwork before the compositor settles. Broken visible
      // player assets remain subject to the production asset validation.
      await Promise.allSettled(Array.from(document.images, img => img.decode()));
      document.documentElement.getBoundingClientRect();
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }
    return now;
  };
})();
