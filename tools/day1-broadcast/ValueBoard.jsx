import React from 'react';
import {Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import './value-board.css';
import '../../vortex/day1_hero_card.css';
import {heroMarkup} from '../../vortex/day1_hero_card';

const positions = [
  ['GK', 'Goalkeepers', 'M8 17V8a2 2 0 0 1 4 0v6-9a2 2 0 0 1 4 0v9-7a2 2 0 0 1 4 0v8-4a2 2 0 0 1 4 0v9c0 5-3 8-8 8-4 0-7-2-9-5l-3-5a2 2 0 0 1 3-2l4 4'],
  ['DEF', 'Defenders', 'M16 3 5 7v8c0 6 5 10 11 14 6-4 11-8 11-14V7L16 3Zm0 0v26'],
  ['MID', 'Midfielders', 'M3 6h26v20H3zM16 6v20M3 11h5v10H3m26-10h-5v10h5M20 16a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z'],
  ['FWD', 'Strikers', 'M29 16a13 13 0 1 1-26 0 13 13 0 0 1 26 0ZM16 10l6 4-2 7h-8l-2-7Zm0 0V3m6 11 6-4m-8 11 5 5m-13-5-5 5m3-12-6-4'],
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
        const delay = index * 0.045;
        const reveal = interpolate(progress, [delay, 1], [0, 1], {extrapolateLeft: 'clamp'});
        const height = 47 * (Math.abs(value) / max) * reveal;
        const top = value >= 0 ? 50 - height : 50;
        const label = mode === 'actual' ? Math.round(value) : value.toFixed(1);
        return <div className="vb-trend-item" key={row.gameweek + '-' + index}
          aria-label={'Gameweek ' + row.gameweek + ': ' + label + ' ' + (mode === 'actual' ? 'actual points' : 'projected points')}>
          <div className="vb-trend-track"><i style={{height: `${height}%`, top: `${top}%`, background: value < 0 ? "#ff887d" : undefined}}/></div>
          <b>{label}</b><small>GW{row.gameweek}</small>
        </div>;
      })}
    </div> : <p className="vb-no-trend">No verified recent match sample</p>}
  </section>;
}

function HeroCard({player, opacity, lift, elapsed, cue, seconds}) {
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
  const art = url => url?.startsWith('/') ? staticFile(url.slice(1)) : '';
  const identity = heroMarkup({
    name:player.name, club:player.clubSpeechName || player.clubShortName, position:positionName[player.position],
    kicker:"VALUE BOARD FORECAST", portrait:art(player.portrait), crest:art(player.clubLogo),
    price:`£${player.price.toFixed(1)}m`, ownership:player.ownership != null ? `${player.ownership.toFixed(1)}%` : null,
    stats:stats.map(([label,value]) => ({label,value:typeof value === 'number' && !Number.isInteger(value) ? value.toFixed(2) : value})),
    fixtures:player.fixtures, weekly:player.weekly
  });
  const readout = (cue?.readouts || []).findLast(row => seconds >= row.start);
  const show = Boolean(readout && seconds < readout.end);
  const progress = show ? interpolate(seconds-readout.start, [0,.22], [0,1],
    {easing:revealEasing,extrapolateLeft:'clamp',extrapolateRight:'clamp'}) : 0;
  return <article className="vb-hero" style={{opacity, transform:'translateY('+lift+'px)'}} aria-label={player.name}>
    <div className="vxh-host" dangerouslySetInnerHTML={{__html:identity}}/>
    <div className="vb-hero-stats">
      <div className="vb-hero-price"><span>NEXT GAMEWEEK</span><b>{player.nextGwXpts.toFixed(1)} XPts</b></div>
      <div className="vb-hero-quality">
        <span>SAMPLE COVERAGE <b>{player.modelSignal || 'LIMITED'}</b></span>
        <span>EXPECTED MINUTES <b>{player.expectedMinutesNextGW == null ? '—' : Math.round(player.expectedMinutesNextGW)}</b></span>
        <span>xPts / £m <b>{player.xPtsPerMillion == null ? '—' : Number(player.xPtsPerMillion).toFixed(2)}</b></span>
      </div>
      <div className="vb-hero-trends">
        <TrendBars title="RECENT POINTS" rows={recent} mode="actual" progress={trendProgress} maxValue={trendMax}/>
        <TrendBars title="PROJECTED xPts" rows={projected} mode="model" progress={trendProgress} maxValue={trendMax}/>
      </div>
      <div className="vxh-readout" data-active={String(show)} data-topic={show ? readout.topic : ''}
           style={{'--vxh-enter':progress}} aria-hidden="true">
        <small>{show ? readout.label : ''}</small><b>{show ? readout.text : ''}</b>
      </div>
    </div>
  </article>;
}

function PitchMarkings() {
  return <svg className="vb-pitch-lines" viewBox="0 0 1920 885" fill="none" aria-hidden="true">
    <path d="M64 4h1792l64 302v575H0V306L64 4Z"/>
    <path d="M460 32h1000l299 840H221L460 32Z M423 140h977l-27-67H566l-22 67
      M576 32l-39 148h846l-40-148 M445 68q40-3 54-36 M1421 32q13 35 52 36
      M847 180q113 137 226 0 M439 872l18-92h1006l18 92 M586 780q60-95 374-95t374 95
      M225 850q36 1 39 22 M1656 872q3-21 39-22"/>
  </svg>;
}

function PlayerCard({player, active, benchRole}) {
  const badge = player.captain ? "C" : player.viceCaptain ? "VC" : benchRole;
  const role = player.captain ? "Captain" : player.viceCaptain ? "Vice captain" : benchRole;
  return <article className={`vb-player${active ? ' vb-player--active' : ''}`} aria-label={role ? `${player.name}, ${role}` : player.name}>
    <div className="vb-card-outline"/>
    {badge && <span className="vb-squad-role" data-bench={String(Boolean(benchRole))}>{badge}</span>}
    <div className="vb-photo">
      {player.portrait && <Img src={staticFile(player.portrait.slice(1))} alt=""/>}
    </div>
    {player.clubLogo && <Img className="vb-crest" src={staticFile(player.clubLogo.slice(1))} alt=""/>}
    <div className="vb-player-copy">
      <strong className="vb-name" style={{fontSize: Math.min(31, 220 / Math.max(1, player.name.length * .56))}}>
        {player.name}
      </strong>
      <div className="vb-player-info"><span>£{player.price.toFixed(1)}m</span><b>{player.nextGwXpts.toFixed(2)} xPts</b></div>
    </div>
  </article>;
}

export default function ValueBoard({board}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const squad = [...board.starters, ...board.bench];
  const subOrder = new Map(board.bench.filter(player => player.position !== 'GK')
    .map((player, index) => [player.id, `Sub ${index + 1}`]));
  const reserveKeeperId = board.bench.find(player => player.position === 'GK')?.id;
  const rows = positions.map(([position]) => squad.filter(player => player.position === position));
  if (new Set(squad.map(player => player.id)).size !== 15 ||
      rows.some((row, index) => row.length !== [2, 5, 5, 3][index])) {
    throw new Error('Scene 05 requires 15 verified players in the four official FPL position groups');
  }
  const seconds = frame / fps;
  const cue = (board.narrationCues || []).find(c => seconds >= c.start && seconds < c.end);
  const featured = squad.find(player => player.id === cue?.playerId);
  const remaining = featured ? cue.end - seconds : 0;
  const fade = featured ? interpolate(Math.min(seconds - cue.start, remaining * 2), [0, .20], [0, 1],
    {easing: revealEasing, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 0;
  return <main className="vb-pitch" aria-label={`Recommended Gameweek ${board.nextGameweek} squad`}>
    <PitchMarkings/>
    {positions.map(([position, label, icon], index) => {
      const progress = interpolate(seconds, [index * .045, .38 + index * .045], [0, 1],
        {easing: revealEasing, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
      return <section className={`vb-line vb-line--${position.toLowerCase()}`} key={position}
        style={{opacity: .68 + .32 * progress, transform: `translateY(${(1 - progress) * 9}px)`}}>
        <h2 className="vb-position"><span><svg viewBox="0 0 32 32" aria-hidden="true"><path d={icon}/></svg></span>
          {label} <b>({rows[index].length})</b></h2>
        <div className="vb-players">
          {rows[index].map(player => <PlayerCard key={player.id} player={player}
            active={player.id === cue?.playerId}
            benchRole={player.id === reserveKeeperId ? 'GK cover' : subOrder.get(player.id)}/>)}
        </div>
      </section>;
    })}
    {featured && <HeroCard player={featured} opacity={fade} lift={(1 - fade) * 12} elapsed={seconds - cue.start} cue={cue} seconds={seconds}/>}
  </main>;
}
