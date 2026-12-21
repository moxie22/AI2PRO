// ===== 商品库 =====
function prodListPane(){ return $('prodListPane'); }
function prodDetailPane(){ return $('prodDetailPane'); }
function showProdList(){
  prodListPane().style.display='';
  prodDetailPane().style.display='none';
}
async function loadProducts(){
  const p=state.prod;
  const url='/api/products?page='+p.page+'&size='+p.size+'&q='+encodeURIComponent(p.q);
  let d;
  try{ d=await fetch(url).then(r=>r.json()); }
  catch(e){ $('prodRows').innerHTML=''; $('prodEmpty').style.display=''; $('prodEmpty').textContent='商品库加载失败：'+e.message; $('prodPager').innerHTML=''; return; }
  p.total=d.total||0; p.page=d.page||1; p.pages=d.pages||1; p.size=d.size||5; p.items=d.items||[]; p.loaded=true;
  $('prodTotal').textContent='共 '+p.total.toLocaleString()+' 条';
  const box=$('prodRows'); box.innerHTML='';
  if(!p.items.length){
    $('prodEmpty').style.display=''; $('prodPager').innerHTML=''; return;
  }
  $('prodEmpty').style.display='none';
  p.items.forEach(it=>{
    const tr=document.createElement('tr'); tr.className='ui-table-row-click';
    const cImg=document.createElement('td');
    const im=document.createElement('img'); im.className='ui-table-thumb'; im.src=it.image||''; im.alt=it.name||''; im.loading='lazy';
    im.onerror=()=>{ im.style.visibility='hidden'; };
    cImg.appendChild(im); tr.appendChild(cImg);
    const cName=document.createElement('td');
    const nm=document.createElement('div'); nm.className='ui-table-main'; nm.textContent=it.name||'—';
    const id=document.createElement('div'); id.className='ui-table-sub'; id.textContent=it.id||'';
    cName.appendChild(nm); cName.appendChild(id); tr.appendChild(cName);
    const cBrand=document.createElement('td'); cBrand.textContent=it.brand||'—'; tr.appendChild(cBrand);
    const cCat=document.createElement('td');
    const tag=document.createElement('span'); tag.className='ui-table-tag'; tag.textContent=it.category||'—';
    cCat.appendChild(tag); tr.appendChild(cCat);
    const cTitle=document.createElement('td'); cTitle.className='ui-table-ellipsis'; cTitle.textContent=it.title||'—'; cTitle.title=it.title||''; tr.appendChild(cTitle);
    const cAttr=document.createElement('td');
    const ac=document.createElement('span'); ac.className='ui-table-num'; ac.textContent=(it.attrCount||0)+' 项';
    cAttr.appendChild(ac); tr.appendChild(cAttr);
    tr.onclick=()=>openProduct(it.id);
    box.appendChild(tr);
  });
  renderPager('prodPager', p.page, p.pages, p.total, p.size,
    pg=>{ p.page=pg; loadProducts(); },
    sz=>{ p.size=sz; p.page=1; loadProducts(); });
}
async function openProduct(id){
  let d;
  try{ d=await fetch('/api/products/detail?id='+encodeURIComponent(id)).then(r=>r.json()); }
  catch(e){ toast('详情加载失败：'+e.message,'err'); return; }
  if(!d.found){ toast('商品不存在','err'); return; }
  renderProductDetail(d.item);
}
function renderProductDetail(it){
  const pane=prodDetailPane(); pane.innerHTML='';
  const crumb=document.createElement('div'); crumb.className='ui-crumb';
  crumb.innerHTML='<button class="ui-crumb-link" data-goto="products">商品中心</button>';
  pane.appendChild(crumb);
  const head=document.createElement('div'); head.className='prod-detail-head';
  const name=document.createElement('h3'); name.className='ui-page-title';
  name.textContent=it.name||'—'; head.appendChild(name); pane.appendChild(head);

  const grid=document.createElement('div'); grid.className='prod-detail-grid';
  const img=document.createElement('img'); img.className='prod-hero'; img.src=it.image||''; img.alt=it.name||'';
  img.onerror=()=>{ img.style.visibility='hidden'; };
  grid.appendChild(img);

  const fields=document.createElement('div'); fields.className='prod-fields';
  const fixed=[
    ['商品编码',it.id,true],['商品品名',it.name,false],
    ['品牌',it.brand,false],['类目',it.category,false],
    ['标题',it.title,false]
  ];
  fixed.forEach(([lab,val,mono])=>{
    const f=document.createElement('div'); f.className='prod-field';
    const l=document.createElement('div'); l.className='lab'; l.textContent=lab;
    const v=document.createElement('div'); v.className='val'+(mono?' mono':''); v.textContent=val||'—';
    f.appendChild(l); f.appendChild(v); fields.appendChild(f);
  });
  grid.appendChild(fields); pane.appendChild(grid);

  const sec=document.createElement('div'); sec.className='prod-section';
  const h4=document.createElement('h4');
  h4.textContent='动态属性';
  const cnt=document.createElement('span'); cnt.className='ui-table-tag'; cnt.textContent=(it.attrs||[]).length+' 项';
  h4.appendChild(cnt); sec.appendChild(h4);
  const attrs=it.attrs||[];
  if(attrs.length){
    const tb=document.createElement('table'); tb.className='ui-table';
    const thead=document.createElement('thead');
    thead.innerHTML='<tr><th>属性名</th><th>属性值</th></tr>'; tb.appendChild(thead);
    const tbody=document.createElement('tbody');
    attrs.forEach(a=>{
      const tr=document.createElement('tr');
      const td1=document.createElement('td'); td1.textContent=a.name;
      const td2=document.createElement('td'); td2.textContent=a.value;
      tr.appendChild(td1); tr.appendChild(td2); tbody.appendChild(tr);
    });
    tb.appendChild(tbody); sec.appendChild(tb);
  }else{
    const em=document.createElement('div'); em.className='ui-table-empty'; em.style.padding='20px'; em.textContent='该商品无动态属性。';
    sec.appendChild(em);
  }
  pane.appendChild(sec);
  prodListPane().style.display='none';
  pane.style.display='';
}
$('prodSearchBtn').onclick=()=>{ state.prod.q=$('prodSearch').value.trim(); state.prod.page=1; loadProducts(); };
$('prodSearch').addEventListener('keydown',e=>{ if(e.key==='Enter') $('prodSearchBtn').click(); });

