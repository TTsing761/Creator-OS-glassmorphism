const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => n==null ? '0' : Number(n)>=10000 ? (Number(n)/10000).toFixed(1)+'w' : String(n);
const engOf = e => {
  if(!e) return 0;
  if(typeof e.engagement_rate==='number') return e.engagement_rate;
  const v=Number(e.views)||0;
  if(!v) return 0;
  return Math.min(100,((Number(e.likes)||0)+(Number(e.comments)||0)+(Number(e.shares)||0)+(Number(e.collects)||0))/v*100);
};

const S = { view:'dashboard', metrics:null, videos:[], libraries:[], selected:null, currentVideo:null, jobs:[] };

function toast(msg){const t=$('#toast');t.textContent=msg;t.classList.add('show');clearTimeout(t._t);t._t=setTimeout(()=>t.classList.remove('show'),2600);}
async function api(p,o={}){const r=await fetch(p,o);if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch{}throw new Error(m)}return r.json();}
function log(msg){const l=$('#logList');const d=new Date().toLocaleTimeString('zh-CN');l.innerHTML=`<div>[${d}] ${esc(msg)}</div>`+l.innerHTML;}

// ---------- navigation ----------
const VIEW_NAMES={dashboard:'工作台',metrics:'流量数据',videos:'视频分析',library:'爆款选题库',settings:'API 设置'};
$('#navTree').onclick = e => { const b=e.target.closest('.nav-item'); if(b) go(b.dataset.view); };
$('#btnSettings').onclick = ()=>go('settings');
$$('[data-goto]').forEach(b=>b.onclick=()=>go(b.dataset.goto));
function go(view){
  S.view=view;
  $$('.nav-item').forEach(n=>n.classList.toggle('active',n.dataset.view===view));
  $$('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+view));
  $('#crumbCurrent').textContent=VIEW_NAMES[view]||view;
  log(`切换到 ${VIEW_NAMES[view]}`);
  if(view==='dashboard') loadDashboard();
  if(view==='metrics') loadMetrics();
  if(view==='videos') loadVideos();
  if(view==='library') loadLibraries();
  if(view==='settings') loadLlmStatus();
}

// ---------- boot ----------
async function boot(){
  try{
    const h=await api('/api/health');
    $('#apiDot').className='dot '+(h.llm?.configured?'green':'amber');
    $('#apiText').textContent=h.llm?.configured?'AI 已连接':'本地模式';
    $('#statusLlm').textContent='大模型: '+(h.llm?.configured?h.llm.model:'未配置');
    $('#statusModels').textContent='分析器: '+h.analyzers.join(' / ');
  }catch{}
  const ds=await api('/api/metrics/datasets').catch(()=>[]);
  if(ds.length) await loadDataset(ds[0].dataset_id);
  await Promise.all([loadVideos(),loadLibraries(),loadJobs(),loadDashboard()]);
  log('工作台就绪');
}

// ---------- dashboard ----------
async function loadDashboard(){
  const [vids,libs]=await Promise.all([api('/api/videos').catch(()=>[]),api('/api/libraries').catch(()=>[])]);
  const totalViews=(S.metrics?.entries||[]).reduce((a,e)=>a+e.views,0);
  const totalLikes=(S.metrics?.entries||[]).reduce((a,e)=>a+e.likes,0);
  const hot=libs.reduce((a,l)=>a+(l.n_items||0),0);
  $('#dashKpis').innerHTML=`
    <div class="kpi"><div class="k-label">累计播放量</div><div class="k-value">${num(totalViews)}</div><div class="k-sub">${S.metrics?.entries?.length||0} 条内容</div></div>
    <div class="kpi"><div class="k-label">累计点赞</div><div class="k-value">${num(totalLikes)}</div><div class="k-sub">跨平台合计</div></div>
    <div class="kpi"><div class="k-label">已分析视频</div><div class="k-value">${vids.length}</div><div class="k-sub">风格与内容拆解</div></div>
    <div class="kpi"><div class="k-label">选题库样本</div><div class="k-value">${hot}</div><div class="k-sub">${libs.length} 个选题库</div></div>`;
  const sums=S.metrics?.summaries||[];
  const max=Math.max(...sums.map(s=>s.total_views),1);
  const colors={'抖音':'#fe2c55','小红书':'#ff2442','B站':'#00a1d6'};
  $('#dashPlatforms').innerHTML=sums.length?sums.map(s=>`
    <div class="platform-row"><span class="pname">${esc(s.platform)}</span><div class="pbar"><div class="pfill" style="width:${s.total_views/max*100}%;background:${colors[s.platform]||'#4f46e5'}"></div></div><span class="pval">${num(s.total_views)}</span></div>`).join(''):'<p class="muted">暂无流量数据，点左侧「生成演示流量数据」体验。</p>';
  $('#dashRecent').innerHTML=vids.length?vids.slice(0,6).map(v=>`
    <div class="recent-item" data-v="${v.video_id}"><span class="r-title">${esc(v.topic||v.filename||v.video_id)}</span><span class="r-tag">${esc(v.analyzer)}</span></div>`).join(''):'<p class="muted">还没有分析视频。</p>';
  $$('.recent-item').forEach(el=>el.onclick=()=>{window.open(`/report/${el.dataset.v}`,'_blank')});
  $('#cntDy').textContent=sums.find(s=>s.platform==='抖音')?.n_posts||0;
  $('#cntXhs').textContent=sums.find(s=>s.platform==='小红书')?.n_posts||0;
  $('#cntBili').textContent=sums.find(s=>s.platform==='B站')?.n_posts||0;
  $('#cntHot').textContent=hot;
}

// ---------- metrics ----------
let metricFilter='all';
$('#platformTabs').onclick=e=>{const b=e.target.closest('.tab');if(!b)return;$$('#platformTabs .tab').forEach(t=>t.classList.remove('active'));b.classList.add('active');metricFilter=b.dataset.platform;renderMetrics();};
async function loadDataset(id){S.metrics=await api('/api/metrics/datasets/'+id);renderMetrics();loadDashboard();}
async function loadMetrics(){
  const ds=await api('/api/metrics/datasets').catch(()=>[]);
  if(!ds.length){$('#metricsTable').innerHTML='<tr><td class="muted">暂无数据，点「生成演示流量数据」。</td></tr>';return;}
  if(!S.metrics||S.metrics.dataset_id!==ds[0].dataset_id) await loadDataset(ds[0].dataset_id);
  else renderMetrics();
}
function renderMetrics(){
  const entries=(S.metrics?.entries||[]).filter(e=>metricFilter==='all'||e.platform===metricFilter);
  $('#metricsCount').textContent=`共 ${entries.length} 条`;
  const views=entries.reduce((a,e)=>a+e.views,0),likes=entries.reduce((a,e)=>a+e.likes,0);
  const eng=entries.length?entries.reduce((a,e)=>a+engOf(e),0)/entries.length:0;
  const fans=entries.reduce((a,e)=>a+e.followers_gained,0);
  $('#metricKpis').innerHTML=`
    <div class="kpi"><div class="k-label">播放量</div><div class="k-value">${num(views)}</div></div>
    <div class="kpi"><div class="k-label">点赞数</div><div class="k-value">${num(likes)}</div></div>
    <div class="kpi"><div class="k-label">平均互动率</div><div class="k-value">${eng.toFixed(2)}%</div></div>
    <div class="kpi"><div class="k-label">新增粉丝</div><div class="k-value">${num(fans)}</div></div>`;
  $('#metricsTable').innerHTML=`<thead><tr><th>平台</th><th>标题</th><th>发布日期</th><th>播放</th><th>点赞</th><th>评论</th><th>互动率</th><th>涨粉</th></tr></thead><tbody>`+
    entries.slice().sort((a,b)=>b.views-a.views).map(e=>{
      const cls=e.platform==='抖音'?'dy':e.platform==='小红书'?'xhs':'bili';
      return `<tr data-id="${e.entry_id}"><td><span class="plat-tag ${cls}">${esc(e.platform)}</span></td><td class="t-title">${esc(e.title)}</td><td>${esc(e.publish_date||'-')}</td><td>${num(e.views)}</td><td>${num(e.likes)}</td><td>${num(e.comments)}</td><td><span class="eng-bar"><span class="eb"><i style="width:${Math.min(100,engOf(e)*8)}%"></i></span>${engOf(e).toFixed(1)}%</span></td><td>+${num(e.followers_gained)}</td></tr>`;
    }).join('')+'</tbody>';
  $$('#metricsTable tbody tr').forEach(tr=>tr.onclick=()=>{
    const e=S.metrics.entries.find(x=>x.entry_id===tr.dataset.id);
    $$('#metricsTable tbody tr').forEach(r=>r.classList.remove('selected'));tr.classList.add('selected');
    showInspector('内容详情',[
      ['平台',e.platform],['标题',e.title],['发布日期',e.publish_date],['播放量',num(e.views)],['点赞',num(e.likes)],['评论',num(e.comments)],['分享',num(e.shares)],['收藏',num(e.collects)],['涨粉','+'+num(e.followers_gained)],['互动率',engOf(e).toFixed(2)+'%']
    ], e.url?`<button class="insp-btn" onclick="window.open('${esc(e.url)}','_blank')">打开原链接</button>`:'');
  });
}
$('#qSeedMetrics').onclick=async()=>{
  try{const ds=await api('/api/metrics/seed',{method:'POST'});S.metrics=ds;log('已生成演示流量数据');toast('已生成 10 条三平台演示数据');renderMetrics();loadDashboard();}
  catch(e){toast('失败：'+e.message)}
};

// ---------- videos ----------
async function loadVideos(){
  S.videos=await api('/api/videos').catch(()=>[]);
  $('#videosTable').innerHTML=S.videos.length?`<thead><tr><th>选题</th><th>创作者</th><th>时长</th><th>分析器</th><th>生成时间</th><th></th></tr></thead><tbody>`+
    S.videos.map(v=>`<tr data-id="${v.video_id}"><td class="t-title">${esc(v.topic||v.filename||v.video_id)}</td><td>${esc(v.creator||'-')}</td><td>${v.duration_sec?.toFixed(0)}s</td><td>${esc(v.analyzer)}</td><td>${v.generated_at?new Date(v.generated_at).toLocaleDateString('zh-CN'):'-'}</td><td><button class="link-btn" data-report="${v.video_id}">查看报告 →</button></td></tr>`).join('')+'</tbody>':'<thead><tr><th>视频</th></tr></thead><tbody><tr><td class="muted">还没有分析的视频，拖放文件或生成演示数据。</td></tr></tbody>';
  $$('#videosTable tbody tr[data-id]').forEach(tr=>tr.onclick=e=>{
    if(e.target.closest('[data-report]'))return;
    const v=S.videos.find(x=>x.video_id===tr.dataset.id);
    $$('#videosTable tbody tr').forEach(r=>r.classList.remove('selected'));tr.classList.add('selected');
    showInspector('视频详情',[['选题',v.topic],['创作者',v.creator],['时长',v.duration_sec?.toFixed(1)+'s'],['分析器',v.analyzer],['视频 ID',v.video_id]],`<button class="insp-btn" onclick="window.open('/report/${v.video_id}','_blank')">打开 AI 报告</button>`);
    loadVideoWave(v.video_id);
  });
  $$('[data-report]').forEach(b=>b.onclick=e=>{e.stopPropagation();window.open('/report/'+b.dataset.report,'_blank')});
}
$('#btnSeedVideos').onclick=async()=>{
  try{await api('/api/analyze/seeded?count=5&creator=demo_creator',{method:'POST'});await loadVideos();loadDashboard();toast('已生成 5 条演示视频');log('生成演示视频完成');}
  catch(e){toast('失败：'+e.message)}
};
$('#btnChooseFile').onclick=()=>$('#fileInput').click();
$('#dropZone').onclick=e=>{if(!e.target.closest('#btnChooseFile'))$('#fileInput').click()};
$('#fileInput').onchange=()=>uploadFile();
$('#dropZone').ondragover=e=>{e.preventDefault();$('#dropZone').style.background='var(--accent-bg)'};
$('#dropZone').ondragleave=()=>{$('#dropZone').style.background=''};
$('#dropZone').ondrop=e=>{e.preventDefault();$('#dropZone').style.background='';if(e.dataTransfer.files[0])uploadFile(e.dataTransfer.files[0])};
async function uploadFile(file){
  const f=file||$('#fileInput').files[0];if(!f)return;
  const fd=new FormData();fd.append('file',f);fd.append('creator','我的账号');fd.append('analyzer','mock');
  toast('上传中…');log('上传视频 '+f.name);
  try{const r=await api('/api/videos/upload',{method:'POST',body:fd});toast('上传完成，分析中');pollJob(r.job_id,r.video_id);$('#fileInput').value='';}
  catch(e){toast('上传失败：'+e.message)}
}
function pollJob(id,vid){
  const timer=setInterval(async()=>{
    try{const j=await api('/api/jobs/'+id);
      if(j.status==='done'||j.status==='error'){
        clearInterval(timer);toast(j.status==='done'?'分析完成，打开报告':'分析失败:'+j.error);
        await loadVideos();loadJobs();
        if(j.status==='done'&&vid)window.open('/report/'+vid,'_blank');
      }
    }catch{clearInterval(timer)}
  },900);
}
async function loadVideoWave(vid){
  const r=await api('/api/report/'+vid).catch(()=>null);if(!r)return;
  const curve=r.editing.rhythm_curve||[];
  $('#timelineLabel').textContent=`节奏时间轴 · ${r.overview.title}`;
  drawWave(curve);
}

// ---------- library ----------
async function loadLibraries(){
  S.libraries=await api('/api/libraries').catch(()=>[]);
  $('#libraryTable').innerHTML=S.libraries.length?`<thead><tr><th>库名称</th><th>创作者</th><th>内容条数</th><th>分析模式</th><th>创建时间</th><th></th></tr></thead><tbody>`+
    S.libraries.map(l=>`<tr data-id="${l.library_id}"><td>${esc(l.name)}</td><td>${esc(l.creator||'-')}</td><td>${l.n_items}</td><td>${esc(l.mode)}</td><td>${l.created_at?new Date(l.created_at).toLocaleDateString('zh-CN'):'-'}</td><td><button class="link-btn" data-open="${l.library_id}">打开看板 →</button></td></tr>`).join('')+'</tbody>':'<thead><tr><th>选题库</th></tr></thead><tbody><tr><td class="muted">暂无选题库。</td></tr></tbody>';
  $$('#libraryTable tbody tr[data-id]').forEach(tr=>tr.onclick=e=>{
    if(e.target.closest('[data-open]'))return;
    const l=S.libraries.find(x=>x.library_id===tr.dataset.id);
    $$('#libraryTable tbody tr').forEach(r=>r.classList.remove('selected'));tr.classList.add('selected');
    showInspector('选题库详情',[['名称',l.name],['创作者',l.creator],['条数',l.n_items],['模式',l.mode],['ID',l.library_id]],`<button class="insp-btn" onclick="window.open('/library/${l.library_id}','_blank')">打开选题库看板</button>`);
  });
  $$('[data-open]').forEach(b=>b.onclick=e=>{e.stopPropagation();window.open('/library/'+b.dataset.open,'_blank')});
}
$('#qSeedLibrary').onclick=$('#btnSeedLibrary').onclick=async()=>{
  try{const r=await api('/api/libraries/seed',{method:'POST'});await loadLibraries();loadDashboard();toast('演示选题库已生成');log('生成演示选题库 '+r.library_id)}
  catch(e){toast('失败：'+e.message)}
};
$('#btnOpenLibrary').onclick=()=>{const l=S.libraries[0];if(l)window.open('/library/'+l.library_id,'_blank');else toast('请先生成演示选题库')};

// ---------- inspector ----------
function showInspector(title,rows,extra=''){
  $('#inspTitle').textContent=title;
  $('#inspBody').innerHTML=`<div class="insp-group"><h4>基本信息</h4>${rows.map(([k,v])=>`<div class="insp-row"><span class="l">${esc(k)}</span><span class="v">${esc(v||'-')}</span></div>`).join('')}</div>${extra?`<div class="insp-group"><h4>操作</h4>${extra}</div>`:''}`;
}

// ---------- bottom panel ----------
$$('.btab').forEach(b=>b.onclick=()=>{$$('.btab').forEach(x=>x.classList.remove('active'));$$('.btab-view').forEach(x=>x.classList.remove('active'));b.classList.add('active');$('#btab-'+b.dataset.btab).classList.add('active')});
$('#btnCollapseBottom').onclick=()=>{$('#bottomPanel').classList.toggle('collapsed');$('#btnCollapseBottom').textContent=$('#bottomPanel').classList.contains('collapsed')?'展开':'收起'};
$('#btnCollapseInsp').onclick=()=>{$('#inspector').classList.toggle('collapsed')};
function drawWave(curve){
  const svg=$('#waveSvg');
  if(!curve||!curve.length){svg.innerHTML='<text x="500" y="45" text-anchor="middle" font-size="11" fill="#9ca3af">暂无节奏数据</text>';return;}
  const max=Math.max(...curve,1),W=1000,H=90,mid=H/2;
  let bars='';
  curve.forEach((v,i)=>{
    const x=30+i*(W-60)/curve.length, h=v/max*30;
    bars+=`<rect x="${x}" y="${mid-h}" width="${(W-60)/curve.length*.55}" height="${h*2}" fill="#4f46e5" opacity="${.35+v/max*.5}" rx="1"/>`;
    bars+=`<text x="${x+4}" y="${H-6}" font-size="9" fill="#9ca3af">${i*12}%</text>`;
  });
  svg.innerHTML=`<line x1="0" y1="${mid}" x2="${W}" y2="${mid}" stroke="#e5e7eb"/>${bars}`;
}
async function loadJobs(){
  const jobs=await api('/api/jobs').catch(()=>[]);
  S.jobs=jobs;
  $('#jobQueue').innerHTML=jobs.length?jobs.slice().reverse().slice(0,20).map(j=>`
    <div class="queue-row"><span class="q-status">●</span><span>${esc(j.kind)}</span><span>${esc(j.progress||j.status)}</span><span style="margin-left:auto;color:var(--faint)">${esc(j.status)}</span></div>`).join(''):'<div class="muted">暂无任务</div>';
}

// ---------- settings ----------
async function loadLlmStatus(){
  const h=await api('/api/health').catch(()=>({llm:{}}));
  const l=h.llm||{};
  if(l.base_url)$('#llmBase').value=l.base_url;
  if(l.model)$('#llmModel').value=l.model;
}
$('#btnSaveLlm').onclick=async()=>{
  try{const r=await api('/api/llm/configure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base_url:$('#llmBase').value.trim(),api_key:$('#llmKey').value.trim(),model:$('#llmModel').value.trim(),timeout:Number($('#llmTimeout').value)||120})});
    toast(r.configured?'接口已保存':'接口信息不完整');$('#apiDot').className='dot '+(r.configured?'green':'amber');$('#apiText').textContent=r.configured?'AI 已连接':'本地模式';}
  catch(e){toast('保存失败：'+e.message)}
};
$('#btnTestLlm').onclick=async()=>{
  const box=$('#llmOutput');box.style.display='block';box.textContent='测试中…';
  try{box.textContent=JSON.stringify(await api('/api/llm/test'),null,2)}catch(e){box.textContent='失败：'+e.message}
};
$('#btnClearLlm').onclick=async()=>{
  await api('/api/llm/configure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base_url:'',api_key:'',model:'deepseek-chat'})});
  $('#llmBase').value='';$('#llmKey').value='';toast('已清除');$('#apiDot').className='dot amber';$('#apiText').textContent='本地模式';
};

// ---------- import modal (simple prompt-based) ----------
function importDialog(){
  const fmt=prompt('导入格式：输入 csv / json / pasted','csv');if(!fmt)return;
  const content=prompt('粘贴数据内容：',fmt==='csv'?'标题,播放量,点赞,评论,标签\n示例内容,10000,800,50,知识分享':'');
  if(!content)return;
  const name=prompt('数据集名称：','我的导入数据')||'导入数据';
  api('/api/metrics/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,format:fmt,content})})
    .then(ds=>{S.metrics=ds;renderMetrics();loadDashboard();toast('导入成功：'+ds.entries.length+' 条');log('导入数据 '+ds.entries.length+' 条')})
    .catch(e=>toast('导入失败：'+e.message));
}
$('#btnImportMetrics').onclick=importDialog;
$('#qImport').onclick=importDialog;
$('#btnQuickStart').onclick=importDialog;

boot();
