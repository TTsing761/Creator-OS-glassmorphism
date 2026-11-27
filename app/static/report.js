const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// The page is served at /report/<video_id>; keep ?id= as a fallback.
const videoId = new URLSearchParams(location.search).get('id')
  || (location.pathname.match(/^\/report\/([^/]+)/) || [])[1]
  || null;

async function load(refresh=false){
  if(!videoId){ document.getElementById('loadingHint').textContent='缺少 id 参数'; return; }
  try{
    const r = await fetch(`/api/report/${videoId}?refresh=${refresh}`);
    if(!r.ok) throw new Error((await r.json()).detail || r.statusText);
    render(await r.json());
  }catch(e){
    document.getElementById('loadingHint').textContent = '加载失败：'+e.message;
  }
}

function render(d){
  $('#loading').classList.add('hidden');
  $('#page').classList.remove('hidden');
  document.title = `${d.overview.title} · 视频深度分析报告`;

  const badge = $('#modeBadge');
  badge.textContent = d.mode==='llm' ? `AI · ${d.model}` : '规则版';
  badge.classList.toggle('llm', d.mode==='llm');

  $('#title').textContent = d.overview.title || '未命名视频';
  $('#oneLine').textContent = d.overview.one_line || '';
  $('#tags').innerHTML = (d.overview.tags||[]).map(t=>`<span class="tag primary">${esc(t)}</span>`).join('');
  $('#scoreNum').textContent = Math.round(d.overview.overall_score||0);
  const score = d.overview.overall_score||0;
  $('#scoreRing').style.strokeDashoffset = String(327 - 327*score/100);

  const vm = d._videoMeta || {};
  $('#meta').innerHTML = [
    vm.duration ? `时长 ${Number(vm.duration).toFixed(0)}s` : '',
    vm.creator ? `创作者 ${esc(vm.creator)}` : '',
    vm.analyzer ? `分析器 ${esc(vm.analyzer)}` : '',
    d.created_at ? `生成于 ${new Date(d.created_at).toLocaleString('zh-CN')}` : '',
  ].filter(Boolean).join('<span>·</span>');

  const ct = d.content, ed = d.editing, st = d.style, dm = d.dimensions;
  $('#topicReading').textContent = ct.topic_reading;
  $('#coreReading').textContent = ct.core_message_reading;
  $('#structureReading').textContent = ct.structure_evaluation;
  $('#audienceReading').textContent = ct.audience_fit;
  const moments = ct.key_moments || [];
  $('#timeline').innerHTML = moments.length
    ? moments.map(m=>`
    <div class="tl-item"><span class="tl-time">${esc(m.time)}</span><strong>${esc(m.label)}</strong><span class="tl-why">${esc(m.why)}</span></div>`).join('')
    : '<p class="hint">这条视频没有可用于切分时间轴的文本（无口播或未启用转写）。导入带人声的视频后，这里会按剪辑点自动分段。</p>';
  const insights = ct.insights || [];
  $('#insights').innerHTML = insights.length
    ? insights.map(i=>`<li>${esc(i)}</li>`).join('')
    : '<li class="hint">暂无可归纳的洞察：文本缺失时不做推断，视觉与剪辑结论仍为实测值。</li>';

  const cpm = ed.rhythm_curve ? (ed.rhythm_curve.reduce((a,b)=>a+b,0)/ed.rhythm_curve.length) : 0;
  const cuts = ed.cut_distribution ? Object.values(ed.cut_distribution).reduce((a,b)=>a+b,0) : 0;
  $('#editingKpis').innerHTML = `
    <div class="kpi"><div class="v">${Math.round(cpm)}</div><div class="l">平均剪辑密度 / 分钟</div></div>
    <div class="kpi"><div class="v">${cuts}</div><div class="l">剪辑点总数</div></div>
    <div class="kpi"><div class="v">${Math.round(ed.score||0)}</div><div class="l">剪辑评分</div></div>
    <div class="kpi"><div class="v">${(dm.pacing||0).toFixed(0)}</div><div class="l">节奏维度得分</div></div>`;
  $('#pacingReading').textContent = ed.pacing_evaluation;
  $('#cutReading').textContent = ed.cut_reading;
  $('#cameraReading').textContent = ed.camera_reading;
  $('#transitionReading').textContent = ed.transition_reading;
  drawBars($('#rhythmChart'), (ed.rhythm_curve||[]).map((v,i)=>({label:`${i*12}%`,value:v})), '#c99a3f');
  drawBars($('#cutChart'), Object.entries(ed.cut_distribution||{}).map(([k,v])=>({label:k,value:v})), '#6b7c8a');

  drawRadar($('#radarChart'), dm);
  $('#palette').innerHTML = (st.palette||[]).map(c=>`<div class="swatch" style="background:${esc(c)}"><span>${esc(c)}</span></div>`).join('');
  $('#colorReading').textContent = st.color_reading;
  $('#compositionReading').textContent = st.composition_reading;
  $('#captionReading').textContent = st.caption_reading;
  $('#audioReading').textContent = st.audio_reading;
  $('#narrativeReading').textContent = st.narrative_reading;
  $('#styleTags').innerHTML = (st.style_tags||[]).map(t=>`<span class="tag">${esc(t)}</span>`).join('');
  $('#styleSummary').textContent = st.summary;

  $('#strengths').innerHTML = (d.suggestions.strengths||[]).map(x=>`<li>${esc(x)}</li>`).join('');
  $('#improvements').innerHTML = (d.suggestions.improvements||[]).map(x=>`<li>${esc(x)}</li>`).join('');
  $('#disclaimer').textContent = d.disclaimer || '';
}

function drawBars(host, items, color){
  if(!items.length){ host.innerHTML='<p style="color:#98a1b0;font-size:12px">暂无数据</p>'; return; }
  const max = Math.max(...items.map(x=>x.value), 1);
  host.innerHTML = items.map(x=>`
    <div class="bar-row"><div class="bar-label">${esc(x.label)}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100,x.value/max*100)}%;background:${color}"></div></div>
      <div class="bar-val">${Number(x.value).toFixed(x.value%1?1:0)}</div></div>`).join('');
}

function drawRadar(host, dm){
  const labels = [['content_depth','内容深度'],['pacing','剪辑节奏'],['visual_style','视觉风格'],['audio_design','音频设计'],['narrative','叙事语气']];
  const vals = labels.map(([k])=>Math.max(0,Math.min(100,dm[k]||0))/100);
  const cx=130, cy=105, R=78, n=labels.length;
  const pt=(i,r)=>{const a=-Math.PI/2+i*2*Math.PI/n;return [cx+Math.cos(a)*r,cy+Math.sin(a)*r];};
  const ring=(r)=>labels.map((_,i)=>pt(i,r).join(',')).join(' ');
  const poly=vals.map((v,i)=>pt(i,v*R).join(',')).join(' ');
  const axes=labels.map((_,i)=>{const [x,y]=pt(i,R);return `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#e6e8ec" stroke-width="1"/>`;}).join('');
  const pts=vals.map((v,i)=>{const [x,y]=pt(i,v*R);return `<circle cx="${x}" cy="${y}" r="3.5" fill="#8a6a2a"/>`;}).join('');
  const texts=labels.map(([,label],i)=>{const [x,y]=pt(i,R+20);return `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-size="11" fill="#5f6878">${label}</text>`;}).join('');
  host.innerHTML=`<svg viewBox="0 0 260 220">
    ${[.25,.5,.75,1].map(f=>`<polygon points="${ring(R*f)}" fill="none" stroke="#eceef2" stroke-width="1"/>`).join('')}
    ${axes}<polygon points="${poly}" fill="rgba(138,106,42,.16)" stroke="#8a6a2a" stroke-width="2"/>${pts}${texts}
    ${vals.map((v,i)=>{const [x,y]=pt(i,v*R+16);return `<text x="${x}" y="${y}" text-anchor="middle" font-size="10" fill="#8a6a2a">${(v*100).toFixed(0)}</text>`;}).join('')}
  </svg>`;
}

$('#regenBtn').onclick = async ()=>{
  $('#regenBtn').disabled=true; $('#regenBtn').textContent='生成中…';
  await load(true);
  $('#regenBtn').disabled=false; $('#regenBtn').textContent='重新生成';
};

load();
