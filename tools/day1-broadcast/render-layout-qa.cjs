// Exercise the real ValueBoardStandalone composition, not a mock layout.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {execFileSync} = require('node:child_process');
const {bundle} = require('@remotion/bundler');
const {openBrowser, selectComposition, renderStill} = require('@remotion/renderer');

async function main() {
  const output = path.resolve(process.argv[2]);
  fs.mkdirSync(output, {recursive:true});
  const publicDir = fs.mkdtempSync(path.join(os.tmpdir(), 'day1-layout-fixture-'));
  let serveUrl, browser;
  try {
    const assets = path.join(publicDir,'value-assets');
    fs.mkdirSync(assets);
    // Offline, synthetic data and a synthetic portrait only: no live audio or upload.
    fs.writeFileSync(path.join(assets,'portrait.svg'), '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 400"><rect width="300" height="400" fill="#29465c"/><circle cx="150" cy="92" r="58" fill="#e2c5a4"/><path d="M42 400V202Q150 130 258 202V400Z" fill="#88d5cd"/></svg>');
    execFileSync('ffmpeg',['-v','error','-f','lavfi','-i','anullsrc=r=44100:cl=mono','-t','2','-y',path.join(assets,'scene-5-narration.mp3')]);
    const positions = ['GK','GK',...Array(5).fill('DEF'),...Array(5).fill('MID'),...Array(3).fill('FWD')];
    const players = positions.map((position,i)=>({
      id:i+1, position, name:i===2?'Long-name Example Defender':'Fixture Player '+(i+1),
      clubSpeechName:'Example Football Club',clubShortName:'EXM',price:5.0,
      nextGwXpts:4.25,ownership:12.4,modelSignal:'STRONG',expectedMinutesNextGW:83,
      xPtsPerMillion:.85,portrait:'/value-assets/portrait.svg',clubLogo:'',
      heroStats:{xg90:.23,xa90:.16,goals90:.19,assists90:.14,
        minutesPerStart:86,defensiveActions90:13.1,defconHits:7,defconAppearances:12,saves90:3.7},
      recentForm:[-2,0,2,6,12,4].map((points,j)=>({gameweek:10+j,points})),
      weekly:{16:4.25,17:3.25,18:6.1,19:2.9,20:4.7},
      fixtures:Array.from({length:6},(_,j)=>({id:j+1,gw:16+j,opponentShortName:'EXM',venue:j%2?'A':'H',fdr:j%5+1}))
    }));
    const board={nextGameweek:16,starters:players.slice(0,11),bench:players.slice(11),
      totalCost:75,bank:25,forecastHorizonWeeks:5,fiveGwXpts:270,
      modelDiagnostics:{forecast_source:'phase10'},
      narrationCues:[{playerId:3,start:.5,end:1.8}]};
    const reportPlayers = [
      {id:8,name:'Long-name Midfielder',club:'Example Football Club',position:'MID',price:7.5,
        value:6.1,matchups:'EXM (H)',portrait:'/value-assets/portrait.svg',
        details:{expected_minutes:77},
        forecastRun:[
          {gameweek:16,coverage:'complete',value:6.1},
          {gameweek:17,coverage:'pending',value:null},
          {gameweek:18,coverage:'complete',value:-.3},
          {gameweek:19,coverage:'blank',value:0},
          {gameweek:20,coverage:'complete',value:3.8},
        ]},
      {id:9,name:'Example Forward',club:'Example Football Club',position:'FWD',price:7,
        value:-.3,matchups:'EXM (A)',portrait:'/value-assets/portrait.svg',
        details:{expected_minutes:50},forecastRun:[{gameweek:16,coverage:'complete',value:-.3}]},
    ];
    board.playerReports = {gameweek:16,history:'GW1–GW15',provisional:false,slides:[
      {key:'xpts',start:1.4,players:reportPlayers,cues:[
        {playerId:8,start:1.6,end:2.6},
        {playerId:9,start:2.6,end:3.3},
      ]},
    ]};
    serveUrl=await bundle({entryPoint:path.join(__dirname,'index.jsx'),publicDir,onProgress:()=>{}});
    browser=await openBrowser('chrome',{browserExecutable:process.env.VORTEX_CHROMIUM||null});
    for(const [profile,scale,fps] of [['draft',.5,10],['final',2,30]]) {
      const inputProps={board,durationInFrames:3.4*fps,fps};
      const composition=await selectComposition({serveUrl,id:'ValueBoardStandalone',inputProps,puppeteerInstance:browser});
      for(const [label,seconds] of [['squad',.3],['hero',1.3],['report',2.5],['report-second-card',3.2]]) {
        await renderStill({serveUrl,composition,inputProps,frame:Math.round(seconds*fps),scale,
          puppeteerInstance:browser,output:path.join(output,`value-${label}-${profile}.png`)});
      }
      console.log('PASS actual Value Board Remotion stills: '+profile);
    }
  } finally {
    if(browser) await browser.close({silent:true});
    if(serveUrl) fs.rmSync(serveUrl,{recursive:true,force:true});
    fs.rmSync(publicDir,{recursive:true,force:true});
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
