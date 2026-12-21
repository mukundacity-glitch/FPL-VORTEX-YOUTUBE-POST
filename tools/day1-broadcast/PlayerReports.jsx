import React from 'react';
import {Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {heroMarkup} from '../../vortex/day1_hero_card';
import './player-reports.css';

export const reportTitle = {
  defcon: 'Defensive Contribution Leaders',
  xg: 'Player Expected Goals Leaders',
  xpts: 'Next Gameweek xPts Leaders',
};

const metric = {defcon: 'DEFCON hit rate', xg: 'Expected goals / 90', xpts: 'Projected FPL points'};
const role = {GK: 'Goalkeeper', DEF: 'Defender', MID: 'Midfielder', FWD: 'Forward'};
const chartNote = {
  defcon: 'At least 5 appearances · 2 FPL points at 10 actions for defenders or 12 for midfielders and forwards',
  xg: 'At least 5 appearances · 75+ average minutes per appearance',
  xpts: 'Check expected minutes for captaincy. Compare the fixture run before spending a transfer.',
};

const art = url => url?.startsWith('/') ? staticFile(url.slice(1)) : '';
const format = (value, key) => key === 'defcon' ? `${value.toFixed(1)}%` : value.toFixed(2);
const reveal = (seconds, duration) => interpolate(seconds, [0, duration], [0, 1], {
  extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic),
});

function playerStats(player, key) {
  const stats = player.details;
  const head = [metric[key], format(player.value, key)];
  const secondary = {
    defcon: [
      ['Threshold hits', `${stats.defcon_threshold_hits} / ${stats.matches_played}`],
      ['Defensive actions / 90', stats.defensive_contribution_per90?.toFixed(2)],
      ['FPL points from DEFCON', stats.defcon_points],
    ],
    xg: [
      ['Minutes / appearance', stats.average_minutes?.toFixed(0)],
      ['xA / 90', stats.expected_assists_per90?.toFixed(2)],
      ['Goals / 90', stats.goals_per90?.toFixed(2)],
    ],
    xpts: [
      ['Expected minutes', stats.expected_minutes?.toFixed(0)],
      ['Fixture', player.matchups],
    ],
  };
  return [head, ...secondary[key]].map(([label, value]) => ({label, value}));
}

function comparisonScale(key, players) {
  if (key === 'defcon') return [0, 100];
  const values = players.map(player => player.value);
  const step = key === 'xg' ? .5 : 2;
  return [
    Math.floor(Math.min(0, ...values) / step) * step,
    Math.max(step, Math.ceil(Math.max(...values) / step) * step),
  ];
}

function Leaderboard({report, active, elapsed}) {
  const key = report.key;
  const [lo, hi] = comparisonScale(key, report.players);
  const pct = value => (value - lo) / (hi - lo) * 100;
  const zero = pct(0);
  const ticks = lo < 0 ? [lo, 0, hi] : [0, hi / 2, hi];

  return <section className="day1-report-ranking" aria-label={`Leaderboard by ${metric[key]}`}>
    <div className="day1-player-report-column">
      <span>{metric[key]}</span><span>{key === 'xpts' ? 'Forecast' : 'Observed'}</span>
    </div>
    <ol>
      {report.players.map((player, index) => {
        const progress = reveal(elapsed - index * .12, .72);
        const width = Math.abs(pct(player.value) - zero) * progress;
        const selected = player.id === active.id;
        return <li key={player.id} data-player={player.id} data-active={String(selected)}>
          <div className="day1-report-row">
            <span className="day1-player-report-rank">{index + 1}</span>
            {art(player.clubLogo) && <Img src={art(player.clubLogo)} alt=""/>}
            <div className="day1-report-name"><strong>{player.name}</strong><small>{player.club}</small></div>
            <b>{format(player.value, key)}</b>
          </div>
          <div className="day1-report-bar-track" aria-hidden="true">
            <span className="day1-report-origin" style={{left: `${zero}%`}}/>
            <i data-negative={String(player.value < 0)}
               style={{left: `${player.value < 0 ? zero - width : zero}%`, width: `${width}%`}}/>
          </div>
        </li>;
      })}
    </ol>
    <div className="day1-report-axis" aria-hidden="true">
      {ticks.map((tick, i) => <span key={tick} style={{left: `${pct(tick)}%`}}
        data-edge={i === 0 ? 'start' : i === 2 ? 'end' : 'middle'}>
        {key === 'defcon' ? `${tick}%` : tick}
      </span>)}
    </div>
  </section>;
}

function ForecastRun({player, players, elapsed}) {
  const columns = player.forecastRun || [];
  if (!columns.length) return null;
  const values = players.flatMap(row => row.forecastRun || [])
    .map(row => row.value).filter(Number.isFinite);
  const lo = Math.min(0, ...values);
  const hi = Math.max(1, ...values);
  const baseline = 100 * hi / (hi - lo);
  return <section className="day1-report-run" aria-label={`${player.name} projected points by Gameweek`}>
    <h2>Projected points by Gameweek</h2>
    <ol>
      {columns.map((row, index) => {
        const known = Number.isFinite(row.value);
        const height = known ? Math.abs(row.value) / (hi - lo) * 100 * reveal(elapsed - index * .08, .55) : 0;
        const value = row.coverage === 'blank' ? 'Blank' : known ? row.value.toFixed(1) : '—';
        return <li key={row.gameweek} data-coverage={row.coverage} aria-label={`Gameweek ${row.gameweek}, ${known ? value : 'unavailable'}`}>
          <b>{value}</b>
          <div className="day1-report-run-track" aria-hidden="true">
            <span style={{top: `${baseline}%`}}/>
            <i data-negative={String(row.value < 0)}
               style={{top: `${row.value < 0 ? baseline : baseline - height}%`, height: `${height}%`}}/>
          </div>
          <small>GW{row.gameweek}</small>
        </li>;
      })}
    </ol>
  </section>;
}

export default function PlayerReports({report}) {
  const {fps} = useVideoConfig();
  const second = useCurrentFrame() / fps;
  const elapsed = second - report.start;
  const cue = report.cues.findLast(row => second >= row.start);
  const active = report.players.find(player => player.id === cue?.playerId) || report.players[0];
  const focusTime = second - (cue?.start ?? report.start);
  const focus = reveal(focusTime, .36);
  const key = report.key;
  const card = heroMarkup({
    name: active.name, kicker: metric[key], club: active.club, position: role[active.position],
    price: `£${active.price.toFixed(1)}m`, portrait: art(active.portrait),
    crest: art(active.clubLogo), stats: playerStats(active, key),
  });

  return <main className="day1-player-report" aria-label={reportTitle[key]}>
    <div className="day1-player-report-layout">
      <Leaderboard report={report} active={active} elapsed={elapsed}/>
      <div className="day1-report-focus" style={{opacity: .75 + .25 * focus, transform: `translateY(${(1 - focus) * 10}px)`}}>
        <div className="vxh-host" dangerouslySetInnerHTML={{__html: card}}/>
        {key === 'xpts' && <ForecastRun player={active} players={report.players} elapsed={focusTime}/>}
      </div>
    </div>
    <p>{chartNote[key]}</p>
  </main>;
}
