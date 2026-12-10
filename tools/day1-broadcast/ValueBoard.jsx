import React from 'react';
import {Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import './value-board.css';

const positions = [
  ['GK', 'Goalkeepers'],
  ['DEF', 'Defenders'],
  ['MID', 'Midfielders'],
  ['FWD', 'Strikers'],
];
const revealEasing = Easing.out(Easing.cubic);
const positionName = {GK:'Goalkeeper', DEF:'Defender', MID:'Midfielder', FWD:'Forward'};

function TrendBars({title, rows, mode, progress, maxValue}) {
  const values = rows.map(row => Number(row.value) || 0);
  const max = Math.max(1, Number(maxValue) || 0, ...values.map(value => Math.abs(value)));
  return <section className="vb-trend-group" aria-label={title}>
    <strong>{title}</strong>
    {rows.length ? <div className="vb-trend-bars">
      {rows.map((row, index) => {
        const value = Number(row.value) || 0;
        const height = Math.max(3, 27 * (Math.abs(value) / max) * progress);
        const top = value >= 0 ? 29 - height : 29;
        const label = mode === 'actual' ? Math.round(value) : value.toFixed(1);
        return <div className="vb-trend-item" key={row.gameweek + '-' + index}
          aria-label={'Gameweek ' + row.gameweek + ': ' + label + ' ' + (mode === 'actual' ? 'actual points' : 'projected points')}>
          <div className="vb-trend-track"><i style={{height, top}}/></div>
          <b>{label}</b><small>GW{row.gameweek}</small>
        </div>;
      })}
    </div> : <p className="vb-no-trend">No verified recent match sample</p>}
  </section>;
}

function HeroCard({player, opacity, lift, elapsed}) {
  const stat = player.heroStats || {};
  const actions = [['Defensive actions / 90', stat.defensiveActions90],
    ['Matches reaching DefCon', stat.defconAppearances ? stat.defconHits + ' / ' + stat.defconAppearances : null]];
  const stats = [
    ...(player.position === 'DEF' ? actions : []),
    ...(player.position === 'GK' ? [['Saves / 90', stat.saves90]] : [
      ['xG / 90', stat.xg90], ['xA / 90', stat.xa90],
      ...(player.position === 'DEF' ? [] : [['Goals / 90', stat.goals90], ['Assists / 90', stat.assists90]]),
    ]),
    ['Minutes per start', stat.minutesPerStart],
  ].filter(([, value]) => value !== null && value !== undefined);
  const projected = Object.entries(player.weekly || {})
    .map(([gameweek, value]) => ({gameweek:Number(gameweek), value:Number(value)}))
    .sort((a,b) => a.gameweek-b.gameweek);
  const recent = (player.recentForm || [])
    .map(item => ({gameweek:Number(item.gameweek), value:Number(item.points)}))
    .sort((a,b) => a.gameweek-b.gameweek);
  const trendMax = Math.max(1,
    ...recent.map(row => Math.abs(row.value)),
    ...projected.map(row => Math.abs(row.value)));
  const trendProgress = interpolate(elapsed, [0, .55], [0, 1],
    {easing: revealEasing, extrapolateLeft:'clamp', extrapolateRight:'clamp'});
  return <article className={`vb-hero${player.portrait ? ' vb-hero--portrait' : ''}`}
    style={{opacity, transform: 'translateY(' + lift + 'px)'}} aria-label={player.name}>
    {player.portrait && <Img className="vb-hero-photo" src={staticFile(player.portrait.slice(1))} alt=""/>}
    <header className="vb-hero-title">
      {player.clubLogo && <Img src={staticFile(player.clubLogo.slice(1))} alt=""/>}
      <div><h2>{player.name}</h2><p>{player.clubSpeechName || player.clubShortName} · {positionName[player.position]}</p></div>
    </header>
    <div className="vb-hero-stats">
      <div className="vb-hero-price"><b>£{player.price.toFixed(1)}m</b><b>{player.nextGwXpts.toFixed(1)} xPts</b>
        {player.ownership != null && <b>{player.ownership.toFixed(1)}% owned</b>}</div>
      <div className="vb-hero-quality">
        <span>SAMPLE COVERAGE <b>{player.modelSignal || 'LIMITED'}</b></span>
        <span>EXPECTED MINUTES <b>{player.expectedMinutesNextGW == null ? '—' : Math.round(player.expectedMinutesNextGW)}</b></span>
        <span>xPts / £m <b>{player.xPtsPerMillion == null ? '—' : Number(player.xPtsPerMillion).toFixed(2)}</b></span>
      </div>
      <dl>{stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{typeof value === 'number' && !Number.isInteger(value) ? value.toFixed(2) : value}</dd></div>)}</dl>
      <div className="vb-hero-trends">
        <TrendBars title="RECENT POINTS" rows={recent} mode="actual" progress={trendProgress} maxValue={trendMax}/>
        <TrendBars title="PROJECTED xPts" rows={projected} mode="model" progress={trendProgress} maxValue={trendMax}/>
      </div>
    </div>
    {player.fixtures?.length > 0 && <ul className="vb-hero-fixtures" aria-label="Upcoming fixtures">
      {player.fixtures.slice(0, 6).map(fixture => <li key={fixture.id} data-band={fixture.fdrBand || 'missing'}>
        <span>{fixture.opponentShortName} ({fixture.venue})</span><small>GW {fixture.gw}</small></li>)}
    </ul>}
  </article>;
}

function PitchMarkings() {
  return <svg className="vb-pitch-lines" viewBox="0 0 1920 610" preserveAspectRatio="none" fill="none" aria-hidden="true">
    <path d="M248 44h1424l225 566H23L248 44Z M600 44l-60 124h840l-60-124
      M765 44l-21 44h432l-21-44 M850 44V15h220v29 M795 168q165 96 330 0 M54 535h1812"/>
    <ellipse cx="960" cy="535" rx="186" ry="65"/>
  </svg>;
}

function PlayerCard({player, active, gameweek, reserve = false}) {
  const fixtures = player.fixtures?.filter(fixture => fixture.gw === gameweek) || [];
  const venueLabel = fixtures.map(fixture => `${fixture.opponentShortName} (${fixture.venue})`).join(' / ');
  const band = fixtures.length === 1 ? fixtures[0].fdrBand : 'missing';
  return <article className={`vb-player${active ? ' vb-player--active' : ''}`} aria-label={player.name}>
    {reserve && <span className="vb-reserve-position">{player.position}</span>}
    <div className="vb-card-outline"/>
    <div className="vb-photo">
      {player.portrait && <Img src={staticFile(player.portrait.slice(1))} alt=""/>}
    </div>
    {(player.captain || player.viceCaptain) && <span className="vb-captain"
      aria-label={player.captain ? 'Captain' : 'Vice captain'}>{player.captain ? 'C' : 'V'}</span>}
    <span className="vb-points">{player.nextGwXpts.toFixed(1)} xPts</span>
    <div className="vb-player-copy">
      <strong className="vb-name" style={{fontSize: Math.min(27, 214 / Math.max(1, player.name.length * .64))}}>
        {player.name}
      </strong>
      <div className="vb-opponent" data-band={band || 'missing'}>{venueLabel || '—'}</div>
    </div>
  </article>;
}

export default function ValueBoard({board}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const squad = [...board.starters, ...board.bench];
  const rows = positions.map(([position]) => board.starters.filter(player => player.position === position));
  if (board.starters.length !== 11 || board.bench.length !== 4 ||
      new Set(squad.map(player => player.id)).size !== 15 ||
      rows.reduce((count, row) => count + row.length, 0) !== 11) {
    throw new Error('Scene 05 requires 11 verified starters and four distinct bench players');
  }
  const seconds = frame / fps;
  const cue = (board.narrationCues || []).find(c => seconds >= c.start && seconds < c.end);
  const featured = squad.find(player => player.id === cue?.playerId);
  const fade = featured ? interpolate(seconds - cue.start, [0, .23], [0, 1],
    {easing: revealEasing, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 0;
  return <main className="vb-pitch" aria-label={`Recommended Gameweek ${board.nextGameweek} squad`}>
    <div className="vb-lineup" style={{opacity: 1 - fade}}>
      <PitchMarkings/>
      <div className="vb-total" aria-label="Squad value, bank and projected points">
        <div><span>Squad value</span><strong>£{board.totalCost.toFixed(1)}m</strong></div>
        <div><span>Bank left</span><strong>£{board.bank.toFixed(1)}m</strong></div>
        <div><span>{board.forecastHorizonWeeks}-GW xPts</span><strong>{board.fiveGwXpts.toFixed(1)}</strong></div>
      </div>
      {positions.map(([position, label], index) => {
        const progress = interpolate(seconds, [index * .045, .38 + index * .045], [0, 1],
          {easing: revealEasing, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
        return <section className="vb-line" key={position} aria-label={label}
          style={{opacity: .68 + .32 * progress, transform: `translateY(${(1 - progress) * 9}px)`}}>
          {rows[index].map(player => <PlayerCard key={player.id} player={player}
            gameweek={board.nextGameweek} active={player.id === cue?.playerId}/>)}
        </section>;
      })}
      <section className="vb-line vb-bench" aria-label="Bench">
        <strong className="vb-bench-label">Bench</strong>
        {board.bench.map(player => <PlayerCard key={player.id} player={player}
          reserve gameweek={board.nextGameweek} active={player.id === cue?.playerId}/>)}
      </section>
    </div>
    {featured && <HeroCard player={featured} opacity={fade} lift={(1 - fade) * 12} elapsed={seconds - cue.start}/>}
  </main>;
}
