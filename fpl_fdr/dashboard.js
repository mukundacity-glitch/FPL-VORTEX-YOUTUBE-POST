/* Accessible independent tabs, native file sharing and practical desktop fallback. */
(()=>{
  const tabs=[...document.querySelectorAll('.dashboard-tabs [role="tab"]')];
  const data=JSON.parse(document.querySelector('#board-share-data').textContent);
  let active=tabs[0].dataset.board;
  function show(tab,focus=false){
    active=tab.dataset.board;
    tabs.forEach(t=>{
      const chosen=t===tab;t.setAttribute('aria-selected',String(chosen));t.tabIndex=chosen?0:-1;
      document.getElementById(t.getAttribute('aria-controls')).hidden=!chosen;
    });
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
  const initial=tabs.find(t=>('#'+t.dataset.board)===location.hash);if(initial)show(initial);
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
