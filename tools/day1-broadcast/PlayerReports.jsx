import React from 'react';
import {Img, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {heroMarkup} from '../../vortex/day1_hero_card';
import './player-reports.css';

export const reportTitle = {
  defcon: 'Defensive Contribution Leaders',
  xg: 'Player Expected Goals Leaders',
  xpts: 'Next Gameweek xPts Leaders',
};

const metric = {defcon: 'Hit rate', xg: 'xG / 90', xpts: 'Projected points'};
const role = {GK: 'Goalkeeper', DEF: 'Defender', MID: 'Midfielder', FWD: 'Forward'};

function score(player, key) {
  if (key === 'defcon') return `${player.value.toFixed(1)}%`;
  return player.value.toFixed(2);
}

function playerStats(player, key) {
  const stats = player.details;
  const head = [metric[key], score(player, key)];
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

const art = url => url?.startsWith('/') ? staticFile(url.slice(1)) : '';

export default function PlayerReports({report, edition}) {
  const {fps} = useVideoConfig();
  const second = useCurrentFrame() / fps;
  const cue = report.cues.findLast(row => second >= row.start);
  const active = report.players.find(player => player.id === cue?.playerId) || report.players[0];
  const key = report.key;
  const detail = {
    defcon: 'At least 5 appearances · 2 FPL points at 10 actions for defenders or 12 for midfielders and forwards',
    xg: 'At least 5 appearances · 75+ average minutes per appearance',
    xpts: `GW${edition.gameweek} only · Model estimates for players with complete fixture projections`,
  };
  const card = heroMarkup({
    name: active.name, kicker: metric[key], club: active.club, position: role[active.position],
    price: `£${active.price.toFixed(1)}m`, portrait: art(active.portrait),
    crest: art(active.clubLogo), stats: playerStats(active, key),
  });
  return <main className="day1-player-report" aria-label={reportTitle[key]}>
    <div className="day1-player-report-layout">
      <section aria-label="Leaderboard">
        <div className="day1-player-report-column"><span>Player</span><span>{metric[key]}</span></div>
        <ol>
          {report.players.map((player, index) => <li key={player.id}
            className={player.id === active.id ? 'day1-report-active' : undefined}>
            <span className="day1-player-report-rank">{index + 1}</span>
            {art(player.clubLogo) && <Img src={art(player.clubLogo)} alt=""/>}
            <div><strong>{player.name}</strong><small>{player.club}</small></div>
            <b>{score(player, key)}</b>
          </li>)}
        </ol>
      </section>
      <div className="vxh-host" dangerouslySetInnerHTML={{__html: card}}/>
    </div>
    <p>{detail[key]}</p>
  </main>;
}
