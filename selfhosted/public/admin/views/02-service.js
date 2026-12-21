function syncSliders(){
  $('tempRange').value = $('temperature').value || 0.3;
  $('tokRange').value = $('max_tokens').value || 800;
}
function renderPreview(){
  const name=$('bot_name').value.trim() || '产品咨询客服';
  const wel=$('welcome').value.trim() || '你好，有什么可以帮你？';
  $('pvName').textContent=name;
  $('pvBot').textContent=name.slice(0,1).toUpperCase();
  $('pvBubble').textContent=wel;
}
