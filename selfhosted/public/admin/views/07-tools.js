function renderTools(){
  const chips=$('catChips'); chips.innerHTML='';
  const cats=['全部'].concat(Array.from(new Set(state.tools.map(t=>t.category))));
  cats.forEach(c=>{
    const b=document.createElement('button');
    b.className='chip'+(state.filterCat===c?' active':'');
    b.textContent=c;
    b.onclick=()=>{ state.filterCat=c; state.toolPage=1; renderTools(); };
    chips.appendChild(b);
  });

  const kw=state.search.trim().toLowerCase();
  const grid=$('toolGrid'); grid.innerHTML='';
  const filtered=state.tools.filter(t=>{
    if(state.filterCat!=='全部' && t.category!==state.filterCat) return false;
    if(kw && !(t.name+' '+t.description+' '+t.source).toLowerCase().includes(kw)) return false;
    return true;
  });
  const pages=Math.max(1,Math.ceil(filtered.length/state.toolSize));
  if(state.toolPage>pages) state.toolPage=pages;
  const start=(state.toolPage-1)*state.toolSize;
  filtered.slice(start,start+state.toolSize).forEach(t=>{
    const card=document.createElement('div');
    card.className='tool'+(t.enabled?'':' off');

    const head=document.createElement('div'); head.className='tool-head';
    const name=document.createElement('span'); name.className='tool-name'; name.textContent=t.name; head.appendChild(name);
    const cat=document.createElement('span'); cat.className='tag'; cat.textContent=t.category; head.appendChild(cat);
    const src=document.createElement('span'); src.className='tag src'; src.textContent=t.source; head.appendChild(src);
    const sw=document.createElement('label'); sw.className='switch';
    const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=!!t.enabled; cb.value=t.name; cb.dataset.tool=t.name; cb.onchange=()=>{ t.enabled=cb.checked; card.classList.toggle('off',!cb.checked); markDirty(); };
    sw.appendChild(cb); sw.appendChild(document.createTextNode('启用')); head.appendChild(sw);
    card.appendChild(head);

    const desc=document.createElement('div'); desc.className='tool-desc'; desc.textContent=t.description; card.appendChild(desc);
    const props=Object.keys(t.parameters.properties||{});
    const params=document.createElement('div'); params.className='tool-params'; params.textContent='参数：'+(props.length?props.join(', '):'无'); card.appendChild(params);

    const actions=document.createElement('div'); actions.className='tool-actions';
    const testBtn=document.createElement('button'); testBtn.className='ui-btn ui-btn-default ui-btn-sm'; testBtn.textContent='测试接口';
    testBtn.onclick=()=>{ panel.classList.toggle('open'); };
    actions.appendChild(testBtn); card.appendChild(actions);

    const panel=document.createElement('div'); panel.className='testpanel';
    props.forEach(k=>{
      const spec=t.parameters.properties[k];
      const arg=document.createElement('div'); arg.className='arg';
      const lab=document.createElement('label');
      const req=(t.parameters.required||[]).includes(k);
      lab.textContent=k+(req?' *':''); arg.appendChild(lab);
      const inp=document.createElement('input'); inp.type='text'; inp.dataset.arg=k; inp.dataset.type=spec.type||'string'; inp.placeholder=spec.description||'';
      arg.appendChild(inp); panel.appendChild(arg);
    });
    const runBtn=document.createElement('button'); runBtn.className='ui-btn ui-btn-primary ui-btn-sm'; runBtn.textContent='运行测试';
    runBtn.onclick=()=>runTest(t.name,panel); panel.appendChild(runBtn);
    const result=document.createElement('div'); result.className='test-result'; result.dataset.result=t.name; panel.appendChild(result);
    card.appendChild(panel);

    grid.appendChild(card);
  });
  $('toolCount').textContent='共 '+filtered.length+' 个';
  renderPager('toolPager', state.toolPage, pages, filtered.length, state.toolSize, p=>{ state.toolPage=p; renderTools(); }, s=>{ state.toolSize=s; state.toolPage=1; renderTools(); });
}
async function runTest(name, panel){
  if(!token()){ toast('请先在右上角填写管理口令','err'); return; }
  const params={};
  panel.querySelectorAll('input[data-arg]').forEach(inp=>{
    const v=inp.value.trim(); if(!v) return;
    params[inp.dataset.arg]=inp.dataset.type==='integer'||inp.dataset.type==='number'?Number(v):v;
  });
  const res=panel.querySelector('[data-result]'); res.textContent='运行中…';
  try{
    const r=await fetch('/api/tool/test',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Token':token()},body:JSON.stringify({name:name,params:params})});
    const d=await r.json();
    if(d.ok) res.textContent=JSON.stringify(d.data,null,2);
    else res.textContent='失败：'+(d.error||r.status);
  }catch(e){ res.textContent='失败：'+e.message; }
}
