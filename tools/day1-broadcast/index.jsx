import React from 'react';
import {Audio, Composition, OffthreadVideo, Sequence, registerRoot, staticFile} from 'remotion';
import BroadcastFrame from './BroadcastFrame';
import ValueBoard from './ValueBoard';
import tokens from './design-system/tokens.json';

const {width, height, fps} = tokens.canvas;
const {content} = tokens.layout;

function SourceWindow({scene}) {
  const sourceHeight = scene.bottom - scene.top;
  const scale = Math.min(1, content.width / width, content.height / sourceHeight);
  const frameWidth = width * scale;
  const frameHeight = sourceHeight * scale;
  return <div className="scene-window" style={{
    width: frameWidth, height: frameHeight, left: content.x + (content.width - frameWidth) / 2,
    top: content.y + (content.height - frameHeight) / 2,
  }}>
    <OffthreadVideo src={staticFile(`scene-${scene.number}.mp4`)}
      style={{position: 'absolute', top: -scene.top * scale, width: frameWidth, height: height * scale}}/>
  </div>;
}

function Broadcast({scene, media = false}) {
  const valueBoard = scene.number === 5 && scene.valueBoard;
  return <BroadcastFrame scene={scene}
    subtitle={valueBoard ? 'Research estimate · official prices, availability and fixtures' : undefined}>
    {media && (valueBoard ? <>
      <ValueBoard board={valueBoard}/>
      <Audio src={staticFile(scene.narrationAudio || `scene-${scene.number}.mp4`)}/>
    </> : <SourceWindow scene={scene}/>)}
  </BroadcastFrame>;
}

function Episode({scenes}) {
  let from = 0;
  return scenes.map(scene => {
    const start = from;
    from += scene.frames;
    return <Sequence key={scene.number} from={start} durationInFrames={scene.frames} premountFor={fps}>
      <Broadcast scene={scene} media/>
    </Sequence>;
  });
}

function ValueBoardStandalone({board}) {
  if (!board) return null;
  const scene = {
    day: 1, number: 5, title: 'The Value Board', label: `GW${board.nextGameweek}`,
    season: board.season, theme: board.theme || tokens.sceneThemes['04_value_board'],
    valueBoard: board, narrationAudio: 'value-assets/scene-5-narration.mp3',
  };
  return <Broadcast scene={scene} media/>;
}

function Root() {
  return <>
    <Composition id="ValueBoardStandalone" component={ValueBoardStandalone} fps={fps} width={width} height={height}
      durationInFrames={1800} defaultProps={{board: null, durationInFrames: 1800}}
      calculateMetadata={({props}) => ({durationInFrames: props.durationInFrames})}/>
    <Composition id="Day1Broadcast" component={Episode} fps={fps} width={width} height={height}
      durationInFrames={1} calculateMetadata={async ({props}) => {
        const scenes = props.scenes ?? await (await fetch(staticFile('scenes.json'))).json();
        return {props: {scenes}, durationInFrames: scenes.reduce((sum, scene) => sum + scene.frames, 0)};
      }}/>
    <Composition id="BroadcastRails" component={Broadcast} fps={fps} width={width} height={height}
      durationInFrames={36} defaultProps={{scene: {day: 1, number: 1, title: 'The Gameweek Brief'}}}/>
    <Composition id="VortexMaster" component={BroadcastFrame} fps={fps} width={width} height={height}
      durationInFrames={1} defaultProps={{scene: {theme: tokens.defaultTheme}}}/>
  </>;
}

registerRoot(Root);
