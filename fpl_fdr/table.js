/* Small progressive enhancement: all data remains readable if JavaScript is off. */
function renumber(body){[...body.rows].filter(row=>!row.hidden).forEach((row,i)=>{const rank=row.querySelector('.rank');if(rank&&!row.closest('.rotation-grid,.rolling-grid'))rank.textContent=String(i+1).padStart(2,'0')})}
function setupBoard(root){
const input=root.querySelector('input[id$="team-filter"]'),select=root.querySelector('select[id$="sort"]');
function update(){
  const search=(input?.value||'').toLowerCase(), key=select?.value||'fdr';
  root.querySelectorAll('[data-panel] tbody').forEach(body=>{
    const rows=[...body.rows];
    rows.sort((a,b)=>key==='name'?a.dataset.name.localeCompare(b.dataset.name):
      (key==='fdr'?1:-1)*(Number(a.dataset[key])-Number(b.dataset[key]))||a.dataset.name.localeCompare(b.dataset.name));
    rows.forEach(row=>{row.hidden=!row.dataset.name.toLowerCase().includes(search);body.append(row)});
    renumber(body);
  });
  const active=root.querySelector('[data-panel]:not([hidden]) tbody');
  root.querySelector('[id$="empty-filter"]').hidden=!active||[...active.rows].some(row=>!row.hidden);
}
root.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',()=>{
  root.querySelectorAll('[data-panel]').forEach(panel=>panel.hidden=panel.dataset.panel!==button.dataset.mode);
  root.querySelectorAll('[data-mode]').forEach(other=>other.setAttribute('aria-pressed',String(other===button)));update();
}));
input?.addEventListener('input',update);select?.addEventListener('change',update);
const dialog=document.querySelector('#tooltip');
root.querySelectorAll('[data-tip]').forEach(cell=>{
  cell.title=cell.dataset.tip;
  const open=()=>{dialog.querySelector('p').textContent=cell.dataset.tip;dialog.showModal()};
  cell.addEventListener('click',open);
  if(cell.tagName!=='BUTTON'){cell.tabIndex=0;cell.setAttribute('role','button');cell.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();open()}})}
});


/* Clickable headers: numeric fixture metrics; missing values always last. */
root.querySelectorAll('[data-panel] table').forEach(table=>{
  const occupied=[];
  [...table.tHead.rows].forEach((row,ri)=>{
    occupied[ri] ||= [];
    let col=0;
    [...row.cells].forEach(header=>{
      while(occupied[ri][col])col++;
      const start=col, span=header.colSpan;
      for(let y=ri;y<ri+header.rowSpan;y++){
        occupied[y] ||= [];
        for(let x=start;x<start+span;x++)occupied[y][x]=true;
      }
      col+=span;
      if(document.body.classList.contains('capture'))return;
      header.classList.add('sort-ready');header.tabIndex=0;header.setAttribute('aria-sort',/AVG\s*FDR/.test(header.textContent.trim())?'ascending':'none');
      const sort=()=>{
        const key=header.textContent.trim();
        const isClub=start===0, isGoals=/GOALS/.test(key)&&!/FDR/.test(key), isCS=/CS/.test(key)&&!/FDR/.test(key)&&!isGoals;
        const previous=header.getAttribute('aria-sort');
        const asc=previous==='ascending'?false:previous==='descending'?true:!(isGoals||isCS);
        table.querySelectorAll('thead th').forEach(h=>h.setAttribute('aria-sort',h===header?(asc?'ascending':'descending'):'none'));
        const value=row=>{
          if(isClub)return row.dataset.name;
          if(/EXPECTED\s*CS/.test(key)){const n=Number(row.dataset.ecs);return Number.isFinite(n)&&n>=0?n:null;}
          if(/TOTAL\s*PROJ GOALS/.test(key)){const n=Number(row.dataset.goals);return Number.isFinite(n)&&n>=0?n:null;}
          if(/AVG\s*FDR/.test(key)){const n=Number(row.dataset.fdr);return Number.isFinite(n)&&n!==99?n:null;}
          let offset=0;
          const cell=[...row.cells].find(c=>{const hit=offset<=start&&start<offset+c.colSpan;offset+=c.colSpan;return hit});
          if(!cell||cell.classList.contains('blank'))return null;
          const metric=[...cell.querySelectorAll('.fdr-value,.number,.calendar-fdr-line strong')].map(n=>parseFloat(n.textContent)).filter(Number.isFinite);
          if(metric.length)return isGoals?metric.reduce((a,b)=>a+b,0):metric.reduce((a,b)=>a+b,0)/metric.length;
          const raw=parseFloat(cell.textContent);return Number.isFinite(raw)?raw:null;
        };
        const body=table.tBodies[0];
        [...body.rows].sort((a,b)=>{
          const x=value(a),y=value(b);
          if(x===null)return y===null?a.dataset.name.localeCompare(b.dataset.name):1;
          if(y===null)return -1;
          return (asc?1:-1)*(isClub?String(x).localeCompare(String(y)):x-y)||a.dataset.name.localeCompare(b.dataset.name);
        }).forEach(r=>body.append(r));
        renumber(body);
      };
      header.addEventListener('click',sort);
      header.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();sort()}});
    });
  });
});

}
document.querySelectorAll('main.sheet').forEach(setupBoard);
document.querySelector('#close-tip')?.addEventListener('click',()=>document.querySelector('#tooltip').close());
