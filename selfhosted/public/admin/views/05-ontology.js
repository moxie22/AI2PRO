// ===== 本体标准 =====
async function loadOntology(){
  const o=state.ont;
  const q=encodeURIComponent(o.q);
  const url='/api/ontology/list?page='+o.page+'&size='+o.size+'&q='+q;
  try{
    const d=await fetch(url).then(r=>r.json());
    o.total=d.total||0; o.page=d.page||1; o.pages=d.pages||1; o.size=d.size||20; o.items=d.items||[];
  }catch(e){
    $('ontList').innerHTML='<div class="kb-empty">本体列表加载失败：'+e.message+'</div>'; return;
  }
  $('ontTotal').textContent='共 '+o.total.toLocaleString()+' 条';
  $('ontPageInfo').textContent='每页 '+o.size+' 条';
  const box=$('ontList'); box.innerHTML='';
  if(!o.items.length){ box.innerHTML='<div class="kb-empty">没有匹配的本体品类。</div>'; $('ontPager').innerHTML=''; return; }
  o.items.forEach((it,idx)=>{
    const row=document.createElement('div'); row.className='ont-row';
    const line=document.createElement('div'); line.className='ont-line';
    const nm=document.createElement('span'); nm.className='ont-name'; nm.textContent=it.name||'—'; line.appendChild(nm);
    const cd=document.createElement('span'); cd.className='ont-code'; cd.textContent=it.categoryCode||it.ontologyId||'—'; line.appendChild(cd);
    const an=document.createElement('span'); an.className='ont-num'; an.textContent=(it.attrs||[]).length+' 项'; line.appendChild(an);
    const sc=document.createElement('span'); sc.className='ont-src'; sc.textContent=it.source||'—'; sc.title=it.source||''; line.appendChild(sc);
    row.appendChild(line);

    const det=document.createElement('div'); det.className='ont-detail'; det.dataset.idx=idx;
    const syns=(it.synonyms||[]).filter(Boolean);
    if(syns.length){
      const s=document.createElement('div'); s.className='ont-syn';
      s.innerHTML='<b>别名：</b>';
      s.appendChild(document.createTextNode(syns.join('、')));
      det.appendChild(s);
    }
    const attrs=it.attrs||[];
    if(attrs.length){
      const tb=document.createElement('table'); tb.className='ui-table';
      const thead=document.createElement('thead');
      thead.innerHTML='<tr><th>属性</th><th>类型</th><th>单位</th><th>可选值 / 示例</th><th>必填</th><th>备注</th></tr>';
      tb.appendChild(thead);
      const tbody=document.createElement('tbody');
      attrs.forEach(a=>{
        const tr=document.createElement('tr');
        const vals=(a.values||[]).concat(a.examples||[]);
        const cells=[a.name||'',a.type||'',a.unit||'',vals.join('、'),a.required?'是':'',a.note||''];
        cells.forEach((c,ci)=>{
          const td=document.createElement('td');
          if(ci===3 && vals.length) td.className='ui-table-accent';
          td.textContent=c; tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
      tb.appendChild(tbody); det.appendChild(tb);
    }
    const excl=it.exclusions||[];
    if(excl.length){
      const e=document.createElement('div'); e.className='ont-excl';
      e.innerHTML='<b>排除：</b>';
      e.appendChild(document.createTextNode(excl.join('；')));
      det.appendChild(e);
    }
    if(it.source){
      const src=document.createElement('div'); src.className='ont-excl';
      src.innerHTML='<b>来源：</b>';
      src.appendChild(document.createTextNode(String(it.source)));
      det.appendChild(src);
    }
    if(!det.children.length){ const em=document.createElement('div'); em.className='ont-syn'; em.textContent='该条目无扩展属性。'; det.appendChild(em); }
    row.appendChild(det);
    line.onclick=()=>det.classList.toggle('open');
    box.appendChild(row);
  });
  renderPager('ontPager', o.page, o.pages, o.total, o.size,
    p=>{ o.page=p; loadOntology(); },
    s=>{ o.size=s; o.page=1; loadOntology(); });
}
$('ontSearchBtn').onclick=()=>{ state.ont.q=$('ontSearch').value.trim(); state.ont.page=1; loadOntology(); };
$('ontSearch').addEventListener('keydown',e=>{ if(e.key==='Enter') $('ontSearchBtn').click(); });

