import React from 'react';
import {AbsoluteFill, Audio, Composition, Img, OffthreadVideo, Sequence, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import './broadcast.css';
import ValueBoard from './ValueBoard';
import PlayerReports, {reportTitle} from './PlayerReports';
import './branding.css';
import vortexLogo from '../../1.png';
import leagueLogo from '../../2.png';
import footerArtwork from '../../3.png';

function Broadcast({scene, media = false}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const value = scene.number === 5 && scene.valueBoard;
  const report = value && (value.playerReports?.slides || []).findLast(slide => frame / fps >= slide.start);
  const sourceHeight = scene.bottom - scene.top;
  const scale = Math.min(1, 876 / sourceHeight);
  const light = interpolate(frame, [0, fps * 1.15], [-35, 112], {extrapolateRight: 'clamp'});
  return <AbsoluteFill className={`canvas ${value ? "canvas--value-board" : ""} ${report ? "canvas--player-report" : ""}`}>
    {media && scene.number === 5 && scene.valueBoard && <>{report ? <PlayerReports report={report} edition={value.playerReports}/> : <ValueBoard board={value}/>}<Audio src={staticFile(scene.narrationAudio || `scene-${scene.number}.mp4`)}/></>}
    {media && !(scene.number === 5 && scene.valueBoard) && <div className="scene-window" style={{width:1920*scale,height:sourceHeight*scale,left:(1920-1920*scale)/2,top:104+(876-sourceHeight*scale)/2}}>
      <OffthreadVideo src={staticFile(`scene-${scene.number}.mp4`)} style={{position:'absolute',top:-scene.top*scale,width:1920*scale,height:1080*scale}}/>
    </div>}
    <header className="rail header">
      <div className="sheen" style={{left:`${light}%`,opacity:light>100?0:.7}}/>
      <div className="brand" aria-label="FPL VORTEX"><Img src={vortexLogo} alt="FPL VORTEX original logo"/></div>
      <div className="heading">
        {report ? <>
          <span className="value-board-kicker">{report.key === "xpts"
            ? "MY-FPL-DATA · Forecast"
            : `${value.playerReports.history} · ${value.playerReports.provisional ? "Provisional results" : "Completed fixtures"}`}</span>
          <h1>{reportTitle[report.key]}</h1>
        </> : value ? <>
          <span className="value-board-kicker">{value.modelDiagnostics?.forecast_source === 'phase10'
            ? 'Phase 10 · fixture projections'
            : value.modelDiagnostics?.forecast_source === 'master_v3_canonical'
              ? 'MY-FPL-DATA · Research forecast'
              : 'Research estimate · form, minutes and fixture difficulty'}</span>
          <h1>Value Board <span>– Gameweek {scene.valueBoard.nextGameweek}</span></h1>
          <div className="vb-total" aria-label="Squad value, bank and projected points">
            <div><span>Squad value</span><strong>£{scene.valueBoard.totalCost.toFixed(1)}m</strong></div>
            <div><span>Bank left</span><strong>£{scene.valueBoard.bank.toFixed(1)}m</strong></div>
            <div><span>{scene.valueBoard.forecastHorizonWeeks}-GW xPts</span><strong>{scene.valueBoard.fiveGwXpts.toFixed(1)}</strong></div>
          </div>
        </> : <>
          <div className="scene-kicker">FPL VORTEX · DAY 1 · SCENE {String(scene.number).padStart(2,'0')}</div>
          <h1>{scene.title}</h1>
        </>}
      </div>
      <b className="gameweek">{scene.label}</b>
      <div className="vb-league"><Img src={leagueLogo} alt="Premier League original logo"/></div>
    </header>
    <footer className="brand-footer">
      <Img src={footerArtwork} alt="FPL VORTEX social channels: YouTube, X, Telegram and Instagram"/>
    </footer>
  </AbsoluteFill>;
}

function Episode({scenes}) {
  let from = 0;
  return scenes.map(scene => {
    const start = from;
    from += scene.frames;
    return <Sequence key={scene.title} from={start} durationInFrames={scene.frames} premountFor={30}>
      <Broadcast scene={scene} media/>
    </Sequence>;
  });
}

function ValueBoardStandalone({board}) {
  if (!board) return null;
  return <Broadcast scene={{number:5,top:0,bottom:1080,title:"The Value Board",label:`GW${board.nextGameweek}`,leagueLogo:board.leagueLogo && staticFile(board.leagueLogo),logo:staticFile("value-assets/original-logo.png"),valueBoard:board,narrationAudio:"value-assets/scene-5-narration.mp3"}} media/>;
}

function Root() {
  return <>
    <Composition id="ValueBoardStandalone" component={ValueBoardStandalone} fps={30} width={1920} height={1080} durationInFrames={1800} defaultProps={{board:null,durationInFrames:1800,fps:30}} calculateMetadata={async ({props}) => ({props,durationInFrames:props.durationInFrames,fps:props.fps ?? 30})}/>
    <Composition id="Day1Broadcast" component={Episode} fps={30} width={1920} height={1080} durationInFrames={1} calculateMetadata={async ({props}) => {
      const scenes = props.scenes ?? await (await fetch(staticFile("scenes.json"))).json();
      return {props:{scenes},durationInFrames:scenes.reduce((sum,scene)=>sum+scene.frames,0)};
    }}/>
    <Composition id="BroadcastRails" component={Broadcast} fps={30} width={1920} height={1080} durationInFrames={36} defaultProps={{scene:{number:1,title:"The Gameweek Brief",label:"",top:0,bottom:1080}}}/>
  </>;
}
registerRoot(Root);
