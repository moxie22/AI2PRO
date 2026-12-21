// ===== 知识库 =====
async function loadKB(){
  try{
    const d=await fetch('/api/kb').then(r=>r.json());
    state.kb=(d.items||[]).map(x=>({id:x.id,title:x.title||'',content:x.content||''}));
    state.kbDirty=false; renderKB();
  }catch(e){ $('kbList').innerHTML='<div class="kb-empty">知识库加载失败：'+e.message+'</div>'; }
}
function renderKB(){
  const box=$('kbList'); box.innerHTML='';
  $('kbTotal').textContent='共 '+state.kb.length+' 条';
  $('kbDirtyInfo').textContent=state.kbDirty?'有未保存的改动':'';
  const pages=Math.max(1,Math.ceil(state.kb.length/state.kbSize));
  if(state.kbPage>pages) state.kbPage=pages;
  if(!state.kb.length){
    $('kbPager').innerHTML='';
    box.innerHTML='<div class="kb-empty">还没有知识条目，点「+ 新增一条」开始。</div>'; return;
  }
  const start=(state.kbPage-1)*state.kbSize;
  state.kb.slice(start,start+state.kbSize).forEach((it,li)=>{
    const i=start+li;
    const row=document.createElement('div'); row.className='kbitem';
    const head=document.createElement('div'); head.className='kbitem-head';
    const num=document.createElement('span'); num.className='kbnum'; num.textContent=i+1; head.appendChild(num);
    const title=document.createElement('input'); title.type='text'; title.className='kb-title';
    title.value=it.title; title.placeholder='条目标题，例如：营业时间';
    title.oninput=()=>{ it.title=title.value; kbMarkDirty(); };
    head.appendChild(title);
    const del=document.createElement('button'); del.className='kb-del'; del.textContent='×'; del.title='删除这条';
    del.onclick=()=>{ if(confirm('删除这条知识？记得点「保存知识库」才生效。')){ state.kb.splice(i,1); kbMarkDirty(); renderKB(); } };
    head.appendChild(del);
    row.appendChild(head);
    const content=document.createElement('textarea'); content.className='kb-content'; content.rows=2;
    content.value=it.content; content.placeholder='这条知识的具体内容，写成明确的事实';
    content.oninput=()=>{ it.content=content.value; kbMarkDirty(); };
    row.appendChild(content);
    box.appendChild(row);
  });
  renderPager('kbPager', state.kbPage, pages, state.kb.length, state.kbSize, p=>{ state.kbPage=p; renderKB(); }, s=>{ state.kbSize=s; state.kbPage=1; renderKB(); });
}
function kbMarkDirty(){ state.kbDirty=true; $('kbDirtyInfo').textContent='有未保存的改动'; }

$('kbAddBtn').onclick=()=>{
  state.kb.push({id:Date.now(),title:'',content:''});
  state.kbPage=Math.ceil(state.kb.length/state.kbSize);
  kbMarkDirty(); renderKB();
  const rows=$('kbList').querySelectorAll('.kbitem');
  const last=rows[rows.length-1]; if(last){ last.scrollIntoView({block:'nearest',behavior:'smooth'}); const inp=last.querySelector('.kb-title'); if(inp) inp.focus(); }
};
$('kbSaveBtn').onclick=async()=>{
  if(!token()){ toast('请先在右上角填写管理口令','err'); return; }
  const items=state.kb.filter(x=>x.title.trim()||x.content.trim());
  if(!items.length && state.kb.length){ toast('请至少填写一条内容完整的信息','err'); return; }
  try{
    const r=await fetch('/api/kb',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Token':token()},body:JSON.stringify({items:items})});
    const d=await r.json();
    if(r.ok){ state.kb=(d.items||[]).map(x=>({id:x.id,title:x.title||'',content:x.content||''})); state.kbDirty=false; renderKB(); toast('知识库已保存 · 访客下次提问生效','ok'); }
    else toast('保存失败：'+(d.error||r.status),'err');
  }catch(e){ toast('保存失败：'+e.message,'err'); }
};
$('kbSearchBtn').onclick=async()=>{
  const q=$('kbQuery').value.trim();
  if(!q){ toast('先输入一个问题','err'); return; }
  const box=$('kbSearchResult'); box.innerHTML='<div class="testing">检索中…</div>';
  try{
    const d=await fetch('/api/kb/search?q='+encodeURIComponent(q)).then(r=>r.json());
    if(!d.hits||!d.hits.length){ box.innerHTML='<div class="kb-empty">没有命中知识库条目，客服会按编排口径回答。</div>'; return; }
    box.innerHTML=d.hits.map(h=>
      '<div class="kb-hit"><div class="kb-hit-head"><span class="kb-hit-title">'+
      escapeHtml(h.title||('知识 '+h.id))+'</span><span class="kb-score">相关度 '+h.score+'</span></div>'+
      '<div class="kb-hit-body">'+escapeHtml(h.content)+'</div></div>'
    ).join('');
  }catch(e){ box.innerHTML='<div class="kb-empty">检索失败：'+e.message+'</div>'; }
};
