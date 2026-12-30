/* Accessible independent tabs, native file sharing and practical desktop fallback. */
(()=>{
  const tabs=[...document.querySelectorAll('.dashboard-tabs [role="tab"]')];
  const data=JSON.parse(document.querySelector('#board-share-data').textContent);
  let active=tabs[0].dataset.board;
  const picker=document.querySelector('#board-picker');
  const mobile=document.querySelector('.dashboard-mobile-tabs');
  if(mobile)document.querySelector('.dashboard-bar').append(mobile);
  document.querySelector('.dashboard-tabs').style.setProperty('--tab-count',tabs.length);
  for(const tab of tabs) {
    const full=tab.textContent.trim();
    if(picker)picker.add(new Option(full,tab.dataset.board));
    const compact={'01-full-season':'Full FDR','02-rotation-fdr':'Rotate','03-all-competitions':'All comps','04-pl-six-gw':'Next 6 GW','05-market-intelligence':'Market','06-fixture-swing-targets':'Swings','07-midseason-swing':'Mid GW','08-run-in-swing':'Run-in',
      'TEAM-STATS':'Team stats','xG':'xG','DEFCON':'DEFCON','GAME-STATE':'Game state','OPPONENT-EXPLOIT':'Opp edge','OWNERSHIP':'Own %','NEXT6-XPTS':'Next6 xPts','CHIP-STRATEGY':'Chips','model-comparison':'Model','team-targets':'Team tgt','player-targets':'Player tgt'};
    const numbered=full.match(/^(\d+\.)\s*/);
    tab.title=full;tab.setAttribute('aria-label',full);
    if(compact[tab.dataset.board])tab.textContent=(numbered?numbered[0]:'')+compact[tab.dataset.board];
  }
  picker?.addEventListener('change',()=>show(tabs.find(t=>t.dataset.board===picker.value)));
  document.querySelector('#previous-board')?.addEventListener('click',()=>show(tabs[(tabs.findIndex(t=>t.dataset.board===active)+tabs.length-1)%tabs.length]));
  document.querySelector('#next-board')?.addEventListener('click',()=>show(tabs[(tabs.findIndex(t=>t.dataset.board===active)+1)%tabs.length]));

  // Associate every physical column with its actual logical header, including
  // colspan/rowspan in the rolling and calendar grids.
  function columnMap(table){
    if(!table.tHead)return [];
    const occupied=[],cols=[];
    [...table.tHead.rows].forEach((row,y)=>{
      occupied[y] ||= [];
      let x=0;
      for(const cell of row.cells){
        while(occupied[y][x])x++;
        const label=cell.textContent.trim().replace(/\s+/g,' ');
        for(let i=x;i<x+cell.colSpan;i++){
          cols[i] ||= [];
          if(label&&!cols[i].includes(label))cols[i].push(label);
          for(let j=y;j<y+cell.rowSpan;j++){occupied[j] ||= [];occupied[j][i]=true;}
        }
        cell.dataset.column=String(x);
        x+=cell.colSpan;
      }
    });
    for(const row of table.tBodies[0]?.rows||[]){
      let x=0;
      for(const cell of row.cells){
        cell.dataset.column=String(x);
        const labels=(cols[x]||[]).filter(Boolean);
        if(cell.tagName==='TD'&&labels.length)cell.dataset.label=labels.join(' · ');
        x+=cell.colSpan;
      }
    }
    return cols;
  }

  function reflow(){
    const panel=document.getElementById('panel-'+active);
    if(!panel)return;
    for(const table of panel.querySelectorAll('table')){
      // Market's small tables retain their normal table structure.
      if(table.closest('.market-board'))continue;
      if(!table.tHead)continue;
      const max= Math.max(...[...table.tHead.rows].map(row=>[...row.cells].filter(c=>!c.hidden).reduce((n,c)=>n+c.colSpan,0)));
      const available=panel.clientWidth-24;
      // Long selections and portrait views keep all cells in one page, grouped
      // by club rather than introducing horizontal or nested vertical scrolling.
      table.classList.toggle('card-grid',max>Math.max(4,Math.floor(available/57)));
    }
  }

  function labelsAndControls(){
    for(const main of document.querySelectorAll('main.sheet')){
      const nav=main.querySelector('nav[aria-label="Table controls"]');
      const legend=main.querySelector('.legend');
      if(nav&&legend){
        const rail=document.createElement('div');rail.className='controls-and-legend';
        nav.before(rail);rail.append(nav,legend);
      }else if(legend){
        const scroll=main.querySelector('.scroll');if(scroll)scroll.before(legend);
      }
      // Mathematical notes immediately beneath table, before the small social footer.
      const notes=main.querySelector('.elite-note,.definitions');
      const scroll=main.querySelector('.scroll');
      if(notes&&scroll)scroll.after(notes);
    }
    for(const table of document.querySelectorAll('main table')) columnMap(table);
    const full=document.querySelector('#panel-01-full-season main');
    const fullTables=[...full?.querySelectorAll('.season-fdr-grid')||[]];
    const table=fullTables[0];
    if(!table||!table.tHead)return;
    const nav=full.querySelector('nav[aria-label="Table controls"]');
    if(!nav)return;
    const heads=[...table.tHead.rows[0].cells].filter(h=>/^GW\d+/.test(h.textContent.trim()));
    const weeks=heads.map(h=>Number(h.textContent.match(/GW(\d+)/)[1]));
    if(!weeks.length)return;
    const current=heads.find(h=>h.classList.contains('current'));
    const first=current?Number(current.textContent.match(/GW(\d+)/)[1]):weeks[0];
    const range=document.createElement('div');range.className='range-control';
    range.innerHTML='<label>FROM GW <select id="fdr-from" aria-label="First gameweek"></select></label><label>TO GW <select id="fdr-to" aria-label="Last gameweek"></select></label>';
    nav.append(range);
    const from=range.querySelector('#fdr-from'),to=range.querySelector('#fdr-to');
    for(const week of weeks){from.add(new Option('GW'+week,week));to.add(new Option('GW'+week,week));}
    from.value=first;
    to.value=Math.min(weeks.at(-1),first+5);
    function selectRange(changed){
      let start=Number(from.value),end=Number(to.value);
      if(start>end){if(changed===from)to.value=start;else from.value=end;}
      start=Number(from.value);end=Number(to.value);
      for(const grid of fullTables){
        const mapping=columnMap(grid);
        const visible=mapping.map(labels=>{
          const match=labels.join(' ').match(/GW(\d+)/);
          return !match||(Number(match[1])>=start&&Number(match[1])<=end);
        });
        for(const row of [...grid.tHead.rows,...grid.tBodies[0].rows]){
          for(const cell of row.cells){
            const col=Number(cell.dataset.column);
            cell.hidden=!visible.slice(col,col+cell.colSpan).some(Boolean);
          }
        }
      }
      reflow();
    }
    from.addEventListener('change',()=>selectRange(from));to.addEventListener('change',()=>selectRange(to));
    selectRange(from);
  }

  // Other two interactive presentation families (swing and market) have no
  // data-panel wrapper, so extend sorting without touching the original model.
  function enableExtraSort(){
    const collator=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
    for(const table of document.querySelectorAll('.swing-board table,.market-board table')){
      const body=table.tBodies[0];if(!table.tHead||!body)continue;
      for(const header of table.tHead.rows[0].cells){
        const index=header.cellIndex;
        header.classList.add('sort-ready');header.tabIndex=0;header.setAttribute('aria-sort','none');
        function value(row){
          const cell=row.cells[index];if(!cell)return null;
          const tiles=[...cell.querySelectorAll('.swing-tile:not(.swing-blank)')].map(t=>Number(t.textContent.match(/([0-9]+\.[0-9]+)\s*$/)?.[1])).filter(Number.isFinite);
          if(tiles.length)return tiles.reduce((a,b)=>a+b,0)/tiles.length;
          const raw=cell.textContent.trim().replace(/−/g,'-');
          if(!raw||/^(—|N\/A|BGW|TBC|No fixture)/i.test(raw))return null;
          if(/^GW\d+/i.test(raw))return Number(raw.match(/GW(\d+)/i)[1]);
          if(/^[-+]?\d/.test(raw))return parseFloat(raw);
          return raw;
        }
        function sort(){
          const asc=header.getAttribute('aria-sort')!=='ascending';
          table.querySelectorAll('thead th').forEach(h=>h.setAttribute('aria-sort',h===header?(asc?'ascending':'descending'):'none'));
          [...body.rows].sort((a,b)=>{
            const x=value(a),y=value(b);
            if(x==null||y==null)return x==null?(y==null?0:1):-1;
            const order=typeof x==='number'&&typeof y==='number'?x-y:collator.compare(String(x),String(y));
            return (asc?1:-1)*order;
          }).forEach(row=>body.append(row));
        }
        header.addEventListener('click',sort);
        header.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();sort()}});
      }
    }
  }
  labelsAndControls();enableExtraSort();
  window.addEventListener('resize',reflow,{passive:true});
  function show(tab,focus=false){
    active=tab.dataset.board;
    if(picker)picker.value=active;
    tabs.forEach(t=>{
      const chosen=t===tab;t.setAttribute('aria-selected',String(chosen));t.tabIndex=chosen?0:-1;
      document.getElementById(t.getAttribute('aria-controls')).hidden=!chosen;
    });
    reflow();
    if(focus)tab.focus();
    if(location.protocol==='http:'||location.protocol==='https:'){
      try{history.replaceState(null,'','#'+active)}catch(_){}
    }
  }
  for(const tab of tabs){
    tab.addEventListener('click',()=>show(tab));
    tab.addEventListener('keydown',e=>{
      const i=tabs.indexOf(tab);
      let next=e.key==='ArrowRight'?(i+1)%tabs.length:e.key==='ArrowLeft'?(i+tabs.length-1)%tabs.length:e.key==='Home'?0:e.key==='End'?tabs.length-1:null;
      if(next!==null){e.preventDefault();show(tabs[next],true)}
    });
  }
  const initial=tabs.find(t=>('#'+t.dataset.board)===location.hash);show(initial||tabs[0]);
  const share=document.querySelector('#share-dialog'),status=document.querySelector('#share-status');
  const native=document.querySelector('#share-native'),link=document.querySelector('#copy-link');
  function file(){
    const item=data[active],bytes=Uint8Array.from(atob(item.png),c=>c.charCodeAt(0));
    return new File([bytes],item.filename,{type:'image/png'});
  }
  const tell=t=>status.textContent=t;
  async function copy(text){
    try{await navigator.clipboard.writeText(text);tell('Copied.')}
    catch(_){const ta=document.createElement('textarea');ta.value=text;share.append(ta);ta.select();
      const ok=document.execCommand('copy');ta.remove();tell(ok?'Copied.':'Copy unavailable in this browser. Select the caption manually.')}
  }
  async function nativeShare(){
    try{
      const image=file();
      const payload={files:[image],title:'FPL VORTEX FDR',text:data[active].caption};
      if(!navigator.share||!navigator.canShare?.({files:[image]}))throw new Error('File sharing unavailable');
      await navigator.share(payload);tell('Share sheet completed.');
    }catch(e){if(e.name!=='AbortError')tell('Native file sharing is unavailable. Download the PNG or copy its caption below.')}
  }
  document.querySelector('#share-board').addEventListener('click',()=>{
    document.querySelector('#share-caption').textContent=data[active].caption;
    native.hidden=!navigator.share;
    link.hidden=!(location.protocol==='https:'||location.protocol==='http:');
    const mode=document.getElementById('panel-'+active)?.querySelector('[data-mode][aria-pressed="true"]')?.dataset.mode;
    tell(mode&&mode!=='overall'?'The downloadable PNG is the original overall FDR board, not the selected '+mode+' ranking.':'');share.showModal();
  });
  native.addEventListener('click',nativeShare);
  document.querySelector('#download-board').addEventListener('click',()=>{
    const url=URL.createObjectURL(file()),a=document.createElement('a');a.href=url;a.download=data[active].filename;
    a.click();setTimeout(()=>URL.revokeObjectURL(url),10000);tell('PNG download requested.');
  });
  document.querySelector('#copy-caption').addEventListener('click',()=>copy(data[active].caption));
  document.querySelector('#copy-link').addEventListener('click',()=>copy(location.href.split('#')[0]+'#'+active));
  document.querySelector('#post-x').addEventListener('click',()=>{
    window.open('https://twitter.com/intent/tweet?text='+encodeURIComponent(data[active].caption),'_blank','noopener,noreferrer');
    tell('Attach the downloaded PNG to the X composer.');
  });
  document.querySelector('#close-share').addEventListener('click',()=>share.close());
})();
