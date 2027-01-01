/* ================= 工具函数 ================= */
// 统一的 AI 星芒矢量图标（渐变 SVG，定义在 index.html 的 <symbol id="ico-ai">）
const AI_ICON = '<svg class="ai-ico" viewBox="0 0 24 24" aria-hidden="true"><use href="#ico-ai"/></svg>';
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const esc = s => String(s ?? '').replace(/[&<>"']/g,
  c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function todayStr() {
  const d = new Date(); const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function fmtD(v) { return v ? String(v).replace('T', ' ').slice(0, 10) : '—'; }
function fmtDT(v) {
  if (!v) return '—';
  const d = new Date(v);
  if (isNaN(d.getTime())) return String(v);
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function fmtFull(ts) {
  if (!ts) return '—';
  const d = new Date(ts); if (isNaN(d.getTime())) return '—';
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function fmtSize(n) { n = n || 0; return n > 1048576 ? (n/1048576).toFixed(1)+'MB' : (n/1024).toFixed(1)+'KB'; }

/* ================= 标签（纯文字、无 # 号、最多 5 个、自动提取可编辑） ================= */
const TAG_STOP = new Set(['我们','你们','他们','这个','那个','可以','需要','应该','已经','进行','是否','如何','什么','一下','一些','以及','或者','因为','所以','如果','但是','然后','关于','没有','不是','就是','这里','那里','现在','今天','明天','昨天','大家','一起','一个','两个','三个','问题','事项','内容','标题','描述','详细','具体','直接','使用','通过','按照','根据','对于','并且','同时','还有','主要','相关','每个','所有','部分','第一','第二']);
const TAG_HINT = ['移动端','安全策略','布局修复','版本发布','清单','讨论','标签','权限','登录','设备','备份','恢复','导出','导入','模板','日期','首页','看板','热力图','时间线','需求','任务','灵感','文档','说明','测试','设计','发布','上线','部署','服务器','证书','日志','字体','颜色','外观','主题','深色','浅色','开关','按钮','弹窗','菜单','导航','搜索','筛选','统计','报表','审计','成员','账户','密码','注册','通知','反馈','异常','报错','修复','优化','调整','更新','同步','清理','缓存','数据','附件','文件','图片','表格','Excel','JSON','API','AI','HTTPS','systemd','SELinux','Docker','GitHub','Linux'];
function normTagsClient(tags){
  const out=[], seen=new Set();
  (Array.isArray(tags)?tags:[]).forEach(t=>{
    const s=String(t||'').trim().replace(/^#+/,'').trim().slice(0,30);
    if(s && !seen.has(s)){ seen.add(s); out.push(s); }
    if(out.length>=5) return false;
  });
  return out.slice(0,5);
}
function autoExtractTags(text, limit=5){
  const s=String(text||'').replace(/#/g,' '), low=s.toLowerCase(), found=[];
  for(const kw of TAG_HINT){
    if(low.includes(kw.toLowerCase()) && !found.includes(kw)){ found.push(kw); if(found.length>=limit) return normTagsClient(found); }
  }
  for(const w of (s.match(/[A-Za-z][A-Za-z0-9_-]{1,20}/g)||[])){
    if(!found.some(x=>x.toLowerCase()===w.toLowerCase())){ found.push(w); if(found.length>=limit) return normTagsClient(found); }
  }
  if(found.length<limit){
    const grams={};
    for(const ch of (s.match(/[\u4e00-\u9fa5]{2,}/g)||[])){
      for(const n of [3,2]) for(let i=0;i<=ch.length-n;i++){
        const g=ch.slice(i,i+n);
        if(TAG_STOP.has(g) || found.some(f=>g.includes(f)||f.includes(g))) continue;
        grams[g]=(grams[g]||0)+1;
      }
    }
    Object.keys(grams).sort((a,b)=>grams[b]-grams[a]||b.length-a.length).slice(0,limit-found.length).forEach(g=>found.push(g));
  }
  return normTagsClient(found.slice(0,limit));
}
// 纯文字标签展示：自动提取=蓝色，手动添加=紫色；空则不渲染任何标签行
function tagChipsHtml(tags, autoSet=null){
  const list=normTagsClient(tags||[]);
  const auto=new Set(autoSet||[]);
  return list.length ? `<div class="item-tags">${list.map(t=>`<span class="tag ${auto.has(t)?'blue':'purple'}">${esc(t)}</span>`).join('')}</div>` : '';
}
// 任务自动标签来自“标题 + 内容”，灵感来自书写内容；与编辑器的蓝/紫规则保持一致
function taskTagChips(t){ return tagChipsHtml(t.tags, autoExtractTags((t.title||'')+' '+(t.content||''))); }
function inboxTagChips(it){ return tagChipsHtml(it.tags, autoExtractTags(it.text)); }
const tagEditors = {};
function tagEditorHtml(id, tags, autoSet, sources){
  const auto=new Set(autoSet||[]);
  tagEditors[id]={ tags:normTagsClient(tags||[]), auto:sources?auto:new Set(autoSet||[]), touched:!!sources===false, sources:sources||[] };
  return `<div class="tag-editor" id="${id}"></div>`;
}
function renderTagEditor(id){
  const ed=tagEditors[id], box=document.getElementById(id); if(!ed||!box) return;
  const chips=ed.tags.map(t=>`<span class="tg-chip ${ed.auto.has(t)?'auto':'custom'}">${esc(t)}<b onclick="tagEditorRemove('${id}','${esc(t).replace(/'/g,"\\'")}')" title="移除">×</b></span>`).join('');
  box.innerHTML=`<div class="tg-chips">${chips}<input class="tg-input" id="${id}_in" enterkeyhint="done" placeholder="输入标签名，回车或点「添加」（最多 5 个）" onkeydown="if(event.key==='Enter'){event.preventDefault();tagEditorAdd('${id}')}"><button type="button" class="tg-add" onclick="tagEditorAdd('${id}')" title="添加标签">＋ 添加</button></div>
    <div class="tg-bar"><span>已选 ${ed.tags.length} / 5 · <span style="color:var(--brand)">蓝色=自动提取</span>，<span style="color:var(--purple)">紫色=手动</span></span>
    <span><a onclick="tagEditorReextract('${id}')">↻ 重新提取</a> · <a onclick="tagEditorClear('${id}')">清空</a></span></div>`;
}
function tagEditorAdd(id){
  const ed=tagEditors[id], inp=document.getElementById(id+'_in'); if(!ed||!inp) return;
  const s=inp.value.trim().replace(/^#+/,'').trim().slice(0,30); if(!s) return;
  if(ed.tags.length>=5) return toast('最多 5 个标签','err');
  if(ed.tags.includes(s)) return toast('标签已存在','err');
  ed.tags.push(s); ed.auto.delete(s); ed.touched=true; inp.value=''; renderTagEditor(id);
  const next=document.getElementById(id+'_in'); if(next) next.focus();
}
function tagEditorRemove(id,t){
  const ed=tagEditors[id]; if(!ed) return;
  ed.tags=ed.tags.filter(x=>x!==t); ed.auto.delete(t); ed.touched=true; renderTagEditor(id);
}
function tagEditorClear(id){
  const ed=tagEditors[id]; if(!ed) return;
  ed.tags=[]; ed.auto.clear(); ed.touched=true; renderTagEditor(id);
}
function tagEditorReextract(id){
  const ed=tagEditors[id]; if(!ed) return;
  const text=(ed.sources||[]).map(s=>document.getElementById(s)?.value||'').join(' ');
  const tags=autoExtractTags(text);
  ed.tags=tags; ed.auto=new Set(tags); ed.touched=false; renderTagEditor(id);
}
function tagEditorAuto(id){
  const ed=tagEditors[id]; if(!ed||ed.touched||!(ed.sources||[]).length) return;
  const text=ed.sources.map(s=>document.getElementById(s)?.value||'').join(' ');
  const tags=autoExtractTags(text);
  ed.tags=tags; ed.auto=new Set(tags); renderTagEditor(id);
}
function collectTagEditor(id){ return normTagsClient((tagEditors[id]||{}).tags||[]); }

/* ================= Toast ================= */
let toastTimer = null;
function toast(msg, type) {
  const el = $('#toast');
  el.textContent = String(msg || '操作失败，请重试');
  el.className = 'toast show' + (type ? ' ' + type : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, 2400);
}

/* ================= 错误信息净化（杜绝原始 HTML / 404 页面文案） ================= */
function cleanErr(text, status) {
  let m = String(text == null ? '' : text).trim();
  // 任何看起来像 HTML 的响应一律替换为友好文案
  if (/<(!doctype|html|body|head|title|h1)/i.test(m) || m.startsWith('<')) {
    return status === 404 ? '请求的资源不存在，请刷新页面重试' : '服务暂时不可用，请稍后重试';
  }
  try { const j = JSON.parse(m); if (j && j.detail) m = j.detail; } catch (e) {}
  if (!m) m = status === 404 ? '请求的资源不存在，请刷新页面重试' : '操作失败，请重试';
  if (m.length > 160) m = m.slice(0, 160) + '…';
  return m;
}

/* ================= API 层 ================= */
async function _handle(res) {
  if (res.status === 401) { showAuth(); const e=new Error('登录状态已失效，请重新登录'); e.status=401; throw e; }
  if (!res.ok) {
    const text = await res.text();
    const e = new Error(cleanErr(text, res.status)); e.status = res.status; throw e;
  }
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) return res.json();
  return res;
}
async function apiGet(path) { return _handle(await fetch(path, { credentials: 'same-origin' })); }
const ALL_Q = () => state.allData ? '?all=1' : '';
async function apiSend(method, path, body) {
  return _handle(await fetch(path, { method, credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }));
}
async function apiDelete(path) { return _handle(await fetch(path, { method: 'DELETE', credentials: 'same-origin' })); }
async function apiForm(path, fd) { return _handle(await fetch(path, { method: 'POST', credentials: 'same-origin', body: fd })); }

/* ================= 全局状态 ================= */
const state = { view: 'home', subtab: 'account', requirements: [], tasks: [], issues: [], issuesLoaded: false, assigneeNames: [], inbox: [], inboxLoaded: false, tlDate: null, tlFilter: 'done',
  selectedReq: null, selectedTask: null, user: null, perms: {},
  allData: false, viewMode: { home: 'card', req: 'card', task: 'card' }, tableCache: {},
  dictMap: {}, // 字典：{type:{code:name}}，用于把 code 转成显示名
  mobDetail: false, // 移动端主从视图：false=看列表，true=看详情
  reqFilters: { title:'', content:'', dateFrom:'', dateTo:'', priority:'', status:'' },
  taskFilters: { title:'', content:'', dateFrom:'', dateTo:'', status:'' },
  // 筛选草稿：输入框只写草稿，点击「查询」后才同步到上面的正式筛选条件
  reqDraft: { title:'', content:'', dateFrom:'', dateTo:'', priority:'', status:'' },
  taskDraft: { title:'', content:'', dateFrom:'', dateTo:'', status:'' },
  // 系统版本与更新检查（设置 → 关于系统）
  versionInfo: null, versionChecking: false, ignoredVersion: '',
  // 问题板块：筛选条件（status 可为 ''(全部) / open(未处理) / open / doing / closed；taskId 为 '__none__' 表示未关联）
  issueFilters: { status: '', severity: '', taskId: '', assignee: '', kw: '' },
  // 任务弹窗「关联问题」小节的临时选择（sel=已勾选已有问题 id，news=待创建的新问题）
  tIssue: null,
  // 列表分页：需求/任务/问题/灵感各自页号，每页条数 10/20/50（默认 10，记忆到本地）
  pages: { req: 1, task: 1, issue: 1, inbox: 1 },
  pageSize: (function(){ try{ var n = +localStorage.getItem('tf_page_size'); return [10,20,50].indexOf(n) >= 0 ? n : 10; }catch(e){ return 10; } })() };
function isMobile(){ return window.matchMedia('(max-width: 900px)').matches; }
let modalAttachments = [];

const FINE_TO_COARSE={create:'edit',delete:'edit',cancel:'edit',toTask:'edit',start:'edit',complete:'edit',close:'edit',account:'view',perm:'view',backup:'view',migration:'view',audit:'view',appearance:'view',security:'view',config:'view',usage:'view',kb:'view'};
function can(module, op) {
  const p=(state.perms||{})[module]||{};
  if(op in p) return !!p[op];
  return !!p[FINE_TO_COARSE[op]||''];
}

async function loadData() {
  const q = state.allData ? '?all=1' : '';
  // 单个接口因权限不足(403)失败时留空，不影响其它模块；401 登录失效仍继续抛出
  const safe = (path) => apiGet(path).catch((e) => { if (e && e.status === 403) return []; throw e; });
  const canIssue = can('issue','view');
  const [reqs, tasks, issues, names] = await Promise.all([
    safe('/api/requirements' + q), safe('/api/tasks' + q),
    canIssue ? safe('/api/issues' + q) : Promise.resolve([]),
    safe('/api/users/names') ]);
  state.requirements = Array.isArray(reqs) ? reqs : [];
  state.tasks = Array.isArray(tasks) ? tasks : [];
  state.issues = Array.isArray(issues) ? issues : [];
  state.assigneeNames = Array.isArray(names) ? names : [];
  state.issuesLoaded = true;
  state.tableCache = {};
}

/* ================= 操作记录 / 历史 ================= */
function addHistory(obj, action, detail) {
  obj.history = obj.history || [];
  obj.history.push({ time: Date.now(), action, detail: detail || '' });
}
function buildChanges(changes) {
  return changes.filter(c => String(c.from ?? '') !== String(c.to ?? ''))
    .map(c => `${c.label}：${(c.from===''||c.from==null)?'空':c.from} → ${(c.to===''||c.to==null)?'空':c.to}`);
}
function historyHtml(list) {
  if (!list || !list.length) return '<div class="empty" style="padding:12px">暂无操作记录</div>';
  return `<div class="history">${list.slice().sort((a,b)=>b.time-a.time).map(h => `
    <div class="hist-item"><div class="hist-time">${fmtFull(h.time)}</div>
    <div class="hist-action">${esc(h.action==='闭环'?'处理':h.action)}</div>
    <div class="hist-detail">${esc(h.detail||'')}</div></div>`).join('')}</div>`;
}
// 增量追加操作记录：只动 history 字段，绝不整体 PUT 对象（避免父对象附件被旧 state 覆盖）
async function pushTaskHistory(taskId, action, detail) {
  if (!taskId) return;
  const now = Date.now();
  try { await apiSend('POST', `/api/tasks/${taskId}/history`, { action, detail, time: now }); }
  catch (e) { console.warn('追加任务记录失败', e); return; }
  const t = state.tasks.find(x => x.id === taskId);
  if (t) { t.history = t.history || []; t.history.push({ time: now, action, detail }); t.updatedAt = now; }
}
async function pushReqHistory(reqId, action, detail) {
  if (!reqId) return;
  const now = Date.now();
  try { await apiSend('POST', `/api/requirements/${reqId}/history`, { action, detail, time: now }); }
  catch (e) { console.warn('追加需求记录失败', e); return; }
  const r = state.requirements.find(x => x.id === reqId);
  if (r) { r.history = r.history || []; r.history.push({ time: now, action, detail }); r.updatedAt = now; }
}
const STATUS = { todo: ['待开始','gray'], doing: ['进行中','blue'], done: ['已完成','green'] };
const REQ_STATUS_FALLBACK = ['todo','doing','done','cancelled'];
const REQ_STATUS_CN = { todo:'待办', doing:'进行中', done:'已完成', cancelled:'已取消' };
const REQ_STATUS_CN_TO_CODE = { '待办':'todo', '进行中':'doing', '已完成':'done', '已取消':'cancelled' };
function reqStatusCode(code){ return REQ_STATUS_CN_TO_CODE[code] || code || 'todo'; }
const PRI_FALLBACK = ['高','中','低'];
// 字典：code → 显示名（优先字典表，回退内置映射）
function dictName(type, code, fallback){
  const m=(state.dictMap||{})[type]||{};
  return m[code] || fallback || code;
}
function taskStatusName(code){ return dictName('task_status', code, STATUS[code]?STATUS[code][0]:code); }
function reqStatusName(code){ const c=reqStatusCode(code); return dictName('req_status', c, REQ_STATUS_CN[c] || c); }
function taskStatusCodes(){ const m=(state.dictMap||{})['task_status']; return m?Object.keys(m):Object.keys(STATUS); }
function reqStatusCodes(){
  const m=(state.dictMap||{})['req_status'];
  const codes = m ? Object.keys(m).map(reqStatusCode) : REQ_STATUS_FALLBACK.slice();
  REQ_STATUS_FALLBACK.forEach(c=>{ if(codes.indexOf(c)<0) codes.push(c); });
  const out=[]; codes.forEach(c=>{ if(out.indexOf(c)<0) out.push(c); });
  return out;
}
function priorityCodes(){ const m=(state.dictMap||{})['priority']; return m?Object.keys(m):PRI_FALLBACK; }
const stText = s => taskStatusName(s);
function statusTag(t) {
  const [,cls]=STATUS[t.status]||STATUS.todo;
  return `<span class="tag ${cls}">${esc(taskStatusName(t.status))}</span>`;
}
function reqStatusTag(s) {
  const c=reqStatusCode(s), map = { todo:'gray', doing:'blue', done:'green', cancelled:'warn' };
  return `<span class="tag ${map[c]||'gray'}">${esc(reqStatusName(c))}</span>`;
}
// 任务状态可能是英文 code（todo/doing/done）或中文（待开始/进行中/已完成），统一成 [显示名, 颜色类]
function taskStatusTagInfo(v) {
  const byCode = STATUS[v];
  if (byCode) return byCode;
  const cnColor = { '待开始':'gray','进行中':'blue','已完成':'green' };
  if (v in cnColor) return [v, cnColor[v]];
  return [v || '', 'gray'];
}
function isOverdue(t) { return t.status!=='done' && t.planEnd && String(t.planEnd).slice(0,10) < todayStr(); }

/* ================= LCS 代码对比 ================= */
function diffLines(a, b) {
  const A=(a||'').split('\n'), B=(b||'').split('\n'); const n=A.length,m=B.length;
  if (n*m>400000){const out=[];A.forEach(t=>out.push({type:'del',text:t}));B.forEach(t=>out.push({type:'add',text:t}));return out;}
  const dp=Array.from({length:n+1},()=>new Uint16Array(m+1));
  for(let i=n-1;i>=0;i--) for(let j=m-1;j>=0;j--) dp[i][j]=A[i]===B[j]?dp[i+1][j+1]+1:Math.max(dp[i+1][j],dp[i][j+1]);
  const out=[]; let i=0,j=0;
  while(i<n&&j<m){ if(A[i]===B[j]){out.push({type:'same',text:A[i]});i++;j++;} else if(dp[i+1][j]>=dp[i][j+1]){out.push({type:'del',text:A[i]});i++;} else {out.push({type:'add',text:B[j]});j++;} }
  while(i<n)out.push({type:'del',text:A[i++]}); while(j<m)out.push({type:'add',text:B[j++]}); return out;
}
let allDiffLines=[];
function diffLinesHtml(lines){
  return `<div class="diff">${lines.map(l=>{
    const cls=l.type==='add'?'add':l.type==='del'?'del':''; const sign=l.type==='add'?'+':l.type==='del'?'-':' ';
    return `<div class="dl ${cls}"><span class="sign">${sign}</span>${esc(l.text)||' '}</div>`;
  }).join('')}</div>`;
}
function diffHtml(before, after) { return diffLinesHtml(diffLines(before,after)); }
function openCodeWindow(taskId, mode){
  const t=state.tasks.find(x=>x.id===taskId); if(!t){ toast('未找到任务','err'); return; }
  let title='代码', bodyHtml='', raw='';
  if(mode==='diff'){ title='代码对比 · '+t.title; bodyHtml=diffLinesHtml(diffLines(t.codeBefore||'',t.codeAfter||'')); raw=(t.codeBefore||'')+'\n---- 完成代码 ----\n'+(t.codeAfter||''); }
  else if(mode==='after'){ title='完成代码 · '+t.title; bodyHtml=`<pre class="code">${esc(t.codeAfter||'')}</pre>`; raw=t.codeAfter||''; }
  else { title='代码 · '+t.title; bodyHtml=`<pre class="code">${esc(t.codeBefore||'')}</pre>`; raw=t.codeBefore||''; }
  const dark=document.documentElement.getAttribute('data-theme')==='dark';
  const rawEsc=esc(raw);
  const w=window.open('','_blank');
  if(!w){ toast('请允许弹出窗口以查看完整代码','err'); return; }
  w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title>
<style>
:root{--bg:${dark?'#0f1419':'#f4f6f9'};--panel:${dark?'#1a2027':'#fff'};--text:${dark?'#e5e7eb':'#1f2937'};--muted:${dark?'#9ca3af':'#6b7280'};--line:${dark?'#2d3748':'#e5e7eb'};--add:${dark?'#14342a':'#dcfce7'};--del:${dark?'#3b1d1d':'#fee2e2'};--brand:${dark?'#60a5fa':'#2563eb'}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"PingFang SC",sans-serif}
.bar{position:sticky;top:0;display:flex;align-items:center;gap:12px;padding:12px 18px;background:var(--panel);border-bottom:1px solid var(--line);z-index:2}
.bar h1{font-size:15px;margin:0;flex:1}button{border:none;background:var(--brand);color:#fff;padding:7px 14px;border-radius:8px;cursor:pointer;font-size:13px}
.wrap{padding:16px 18px}.code,.diff{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;line-height:1.6;white-space:pre;overflow-x:auto;margin:0}
.diff .dl{padding:0 6px}.diff .add{background:var(--add)}.diff .del{background:var(--del)}.diff .sign{display:inline-block;width:16px;color:var(--muted)}
</style></head><body>
<div class="bar"><h1>${esc(title)}</h1><button onclick="cp()">复制代码</button><button onclick="window.close()">关闭</button></div>
<div class="wrap">${bodyHtml}</div>
<textarea id="raw" style="display:none">${rawEsc}</textarea>
<script>function cp(){var t=document.getElementById('raw');t.style.display='block';t.select();try{document.execCommand('copy');alert('已复制到剪贴板')}catch(e){alert('复制失败')}t.style.display='none'}<\/script>
</body></html>`);
  w.document.close();
}

/* ================= 视图 / 导航 ================= */
const NAV = [
  { key: 'home',  icon: '🏠', label: '首页' },
  { key: 'req',   icon: '📋', label: '需求' },
  { key: 'task',  icon: '☑️', label: '任务' },
  { key: 'issue', icon: '⚠️', label: '问题', issue: true },
  { key: 'inbox', icon: '💡', label: '灵感', inbox: true },
  { key: 'ai',    icon: AI_ICON, label: 'AI 助手', ai: true },
  { key: 'setting', icon: '⚙️', label: '设置' },
];
function renderNav() {
  // 设置板块不再在左侧展开子菜单：所有导航项统一为普通按钮，
  // 点击「设置」直接进入，右侧 tab 栏负责切换各设置板块。
  const navs = NAV.filter(n => (!n.ai || can('ai','view')) && (!n.inbox || can('inbox','view')) && (!n.issue || can('issue','view')));
  const updDot = updateDot();
  $('#sideNav').innerHTML = navs.map(n => {
    const active = state.view === n.key;
    const dot = (n.key === 'setting' && updDot) ? '<span class="nav-dot" title="发现新版本"></span>' : '';
    // 问题板块：未处理数量红点（与首页小卡、问题页同一口径：只数未处理）
    const icnt = n.key === 'issue' ? issueOpenCount() : 0;
    const ibadge = icnt ? `<span class="nav-cnt" title="未处理问题">${icnt > 99 ? '99+' : icnt}</span>` : '';
    return `<button class="nav-item ${active?'active':''}" onclick="navClick('${n.key}')">
      <span class="ic">${n.icon}</span><span class="txt">${n.label}</span>${ibadge}${dot}</button>`;
  }).join('');
  // 移动左侧图标栏高亮 + AI / 灵感 / 问题入口权限控制（与侧栏一致）
  const railAi = $('#railAi');
  if (railAi) railAi.hidden = !can('ai','view');
  const railInbox = $('#railInbox');
  if (railInbox) railInbox.hidden = !can('inbox','view');
  const railIssue = $('#railIssue');
  if (railIssue) railIssue.hidden = !can('issue','view');
  $$('.rail-btn').forEach(b => b.classList.toggle('active', b.dataset.key === state.view));
}
function closeDrawerOnMobile(){ if (window.matchMedia('(max-width: 900px)').matches) toggleSidebar(false); }
function navClick(key) {
  if (key === 'inbox' && !can('inbox','view')) return toast('无此操作权限','err');
  if (key === 'issue' && !can('issue','view')) return toast('无此操作权限','err');
  if (key === 'setting') {
    state.view = 'setting';
    // 进入设置时若停留在无权板块，回到账户管理（renderSetting 内也有权限兜底）
    if (state.subtab==='perm'||state.subtab==='audit'||state.subtab==='appearance'||state.subtab==='aiconfig'||state.subtab==='dict') state.subtab='account';
  }
  else { state.view = key; if(key==='req'||key==='task'||key==='issue') state.mobDetail=false; }
  closeDrawerOnMobile(); render();
  if (key === 'setting') lazySetting();
}
function subClick(t) { state.view = 'setting'; state.subtab = t; closeDrawerOnMobile(); render(); lazySetting(); }

function render() {
  if (state.view === 'inbox' && !can('inbox','view')) state.view = 'home';
  renderNav();
  renderUserChip();
  if (state.view === 'issue' && !can('issue','view')) state.view = 'home';
  if (state.view === 'home') renderHome();
  else if (state.view === 'req') renderReq();
  else if (state.view === 'task') renderTask();
  else if (state.view === 'issue') renderIssues();
  else if (state.view === 'inbox') renderInbox();
  else if (state.view === 'ai') renderAI();
  else renderSetting();
  syncDatePickers();
}
function selectTask(id){ state.selectedTask=id; state.view='task'; state.mobDetail=true; render(); scrollToTop(); }
function selectReq(id){ state.selectedReq=id; state.view='req'; state.mobDetail=true; render(); scrollToTop(); }
function backToList(){ state.mobDetail=false; render(); scrollToTop(); }
function scrollToTop(){ if(isMobile()) window.scrollTo({top:0,behavior:'smooth'}); }
function renderUserChip() {
  const u = state.user || {};
  const name = u.nickname || u.username || '';
  const av = u.avatar ? `<img src="/api/files/${u.avatar}" alt="头像">` : esc(name.slice(0,1).toUpperCase());
  $('#userChip').innerHTML = `<div class="av" onclick="goAvatarSetting()" title="点击更换头像">${av}</div>
    <div style="min-width:0"><div class="un">${esc(name)}</div><div class="rl">${u.role==='admin'?'管理员':'成员'}</div></div>`;
}
function goAvatarSetting(){ state.view='setting'; state.subtab='account'; closeDrawerOnMobile(); render(); lazySetting(); }

/* ================= 侧栏折叠 / 抽屉 ================= */
function toggleSidebar(force) {
  const shell = $('#appShell');
  const isMobile = window.matchMedia('(max-width: 900px)').matches;
  if (isMobile) {
    const open = force===undefined ? !shell.classList.contains('open') : force;
    shell.classList.toggle('open', open);
  } else {
    // collapsed 与 open 语义相反：当前收起=要展开
    const open = force===undefined ? shell.classList.contains('collapsed') : force;
    shell.classList.toggle('collapsed', !open);
    const btn=document.querySelector('.collapse-btn'); if(btn) btn.textContent = open ? '«' : '»';
  }
}
window.addEventListener('resize', () => {
  const shell = $('#appShell');
  if (!window.matchMedia('(max-width: 900px)').matches) shell.classList.remove('open');
});

/* ================= 模态框 ================= */
function showModal(title, body, onSave, wide, saveText) {
  $('#modalRoot').innerHTML = `
    <div class="mask">
      <div class="modal ${wide?'wide':''}">
        <h3>${title}</h3><div class="mbody">${body}</div>
        <div class="mfoot"><button onclick="closeModal()">取消</button>
        <button class="primary" onclick="__modalSave()">${esc(saveText||'保存')}</button></div>
      </div></div>`;
  window.__modalSave = onSave;
  syncDatePickers();
}
function closeModal(){ $('#modalRoot').innerHTML=''; window.__modalSave=null; state.tIssue=null;
  modalAttachments.forEach(a=>{ if(a && a._objUrl){ try{URL.revokeObjectURL(a._objUrl);}catch(e){} } });
  modalAttachments=[]; }

/* ================= 附件 ================= */
function addFiles(input){ for(const f of input.files) modalAttachments.push({id:uid(),name:f.name,size:f.size,type:f.type,blob:f}); input.value=''; renderAttList(); }
function removeAtt(id){ const i=modalAttachments.findIndex(a=>a.id===id); if(i<0)return;
  const a=modalAttachments[i]; if(a && a._objUrl){ try{URL.revokeObjectURL(a._objUrl);}catch(e){} }
  modalAttachments.splice(i,1); renderAttList(); }
function isImageAtt(a){ const ext=(a?.name||'').split('.').pop().toLowerCase(); return /^(png|jpe?g|gif|webp|bmp|svg)$/.test(ext) || (a?.type||'').startsWith('image/'); }
// 附件显示名：主文件名过长时截为「部分名称 + … + 扩展名」，按视觉宽度计算避免中文撑破页面；完整名放 title
function shortAttName(name, maxUnits=28){
  const s=String(name||'未命名');
  const dot=s.lastIndexOf('.');
  const ext=dot>0 && dot<s.length-1 ? s.slice(dot) : '';   // 含点扩展名，如 .pdf
  const base=ext ? s.slice(0,dot) : s;
  const unit=ch=>/[\u2e80-\uffff]/.test(ch)?2:1;           // 中文/全角按 2 个单位
  let w=0, cut=0;
  for(const ch of base){ const c=unit(ch); if(w+c>maxUnits) break; w+=c; cut+=ch.length; }
  return cut>=base.length ? s : base.slice(0,cut)+'…'+ext;
}
function attThumbUrl(a){ if(!a)return ''; if(a.blob){ if(!a._objUrl) a._objUrl=URL.createObjectURL(a.blob); return a._objUrl; } return `/api/files/${a.id}`; }
function renderAttList(){ const el=document.getElementById('attList'); if(!el)return;
  el.innerHTML = modalAttachments.length ? modalAttachments.map(a=>{
    const img=isImageAtt(a); const thumb=img?`<img class="att-thumb" src="${attThumbUrl(a)}" onclick="previewImageAtt('${a.id}')" title="点击预览">`:'';
    return `<div class="att">${thumb}<a onclick="downloadAtt('${a.id}')" title="${esc(a.name)}">${esc(shortAttName(a.name))}</a><span class="muted">${fmtSize(a.size)}</span><button type="button" class="del" onclick="removeAtt('${a.id}')">×</button></div>`;
  }).join('') : '<small class="muted">暂无附件（可上传图片，支持预览）</small>'; }
function previewImageAtt(id){
  const a=modalAttachments.find(x=>x.id===id); if(!a)return;
  openImageViewer(attThumbUrl(a), a.name);
}
function downloadAtt(id){ const a=modalAttachments.find(x=>x.id===id); if(!a)return;
  if(a.blob){ const url=URL.createObjectURL(a.blob); const el=document.createElement('a'); el.href=url; el.download=a.name; el.click(); setTimeout(()=>URL.revokeObjectURL(url),2000);} else downloadFile(`/api/files/${id}`, a.name); }
async function uploadNewFiles(){ const nf=modalAttachments.filter(a=>a.blob); if(!nf.length) return [];
  const fd=new FormData(); nf.forEach(a=>fd.append('files',a.blob,a.name)); return await apiForm('/api/files',fd); }
async function persistAttachments(){ const up=await uploadNewFiles(); let i=0; return modalAttachments.map(a=>a.blob?up[i++]:{id:a.id,name:a.name,size:a.size,type:a.type}); }
function attsHtml(list){ if(!list||!list.length)return'';
  const files=list.filter(a=>!isImageAtt(a)).map(a=>`<a data-name="${esc(a.name)}" onclick="downloadFile('/api/files/${a.id}',this.dataset.name)" title="${esc(a.name)}">${esc(shortAttName(a.name))}</a>`);
  const imgs=list.filter(a=>isImageAtt(a));
  let html='<div class="atts"><div class="atts-title">附件</div>';
  // 图片缩略图加载失败时降级为文件名链接，避免误以为“附件不见了”
  if(imgs.length) html+=`<div class="att-imgs">${imgs.map(a=>`<span class="att-img-item" title="${esc(a.name)}"><img class="att-thumb" src="/api/files/${esc(a.id)}" data-fid="${esc(a.id)}" data-name="${esc(a.name)}" alt="${esc(a.name)}" onerror="attImgFail(this)" onclick="previewSavedImage(this)"><a class="att-img-fallback" style="display:none;cursor:pointer;color:var(--brand)" data-fid="${esc(a.id)}" data-name="${esc(a.name)}" title="${esc(a.name)}" onclick="previewSavedImage(this)">🖼 ${esc(shortAttName(a.name,20))}</a></span>`).join('')}</div>`;
  if(files.length) html+=`📎 ${files.join('、')}`;
  return html+'</div>'; }
// 安全修复：用户可控的名称只放 data-* 属性（HTML 解码后仍是纯文本），绝不再拼进 onclick 的 JS 字符串
function previewSavedImage(elOrId,name){
  const id = typeof elOrId==='string' ? elOrId : elOrId.dataset.fid;
  const nm = typeof elOrId==='string' ? name : elOrId.dataset.name;
  openImageViewer(`/api/files/${id}`, nm);
}
// 保存成功后把刚提交的附件写回前端状态，确保详情立即显示（不依赖 loadData 结果）
function syncSavedAttachments(obj){
  const r=state.requirements.find(x=>x.id===obj.id); if(r) r.attachments=obj.attachments;
  const t=state.tasks.find(x=>x.id===obj.id); if(t) t.attachments=obj.attachments;
}
// 缩略图加载失败：隐藏图片，显示同名可点击文本链接（不依赖 DOM 兄弟节点顺序）
function attImgFail(img){
  img.style.display='none';
  const box=img.parentElement; if(!box)return;
  const fb=box.querySelector('.att-img-fallback'); if(fb) fb.style.display='inline-block';
}

/* ================= 图片预览层（当前界面内，滚轮/双指缩放 + 拖拽平移） ================= */
const IV_MIN=0.2, IV_MAX=8, IV_STEP=1.25;
let ivState=null;
function closeImageViewer(){
  if(ivState){
    if(ivState.keyHandler){ document.removeEventListener('keydown', ivState.keyHandler); }
    if(ivState.el && ivState.el.parentNode) ivState.el.parentNode.removeChild(ivState.el);
    ivState=null;
  }
}
function openImageViewer(url, name){
  closeImageViewer();
  const dispName=name||'图片';
  const wrap=document.createElement('div');
  wrap.className='iv-wrap';
  wrap.innerHTML=`
    <div class="iv-mask" onclick="closeImageViewer()"></div>
    <div class="iv-stage" id="ivStage">
      <img class="iv-img" id="ivImg" src="${url}" alt="${esc(dispName)}" draggable="false">
    </div>
    <div class="iv-bar">
      <span class="iv-title" title="${esc(dispName)}">${esc(dispName)}</span>
      <span class="iv-tools">
        <button type="button" onclick="ivOneToOne()" title="按原始像素显示">1:1</button>
        <button type="button" onclick="ivZoom(${IV_STEP})" title="放大">＋ 放大</button>
        <button type="button" onclick="ivZoom(${1/IV_STEP})" title="缩小">－ 缩小</button>
        <span class="iv-pct" id="ivPct">--%</span>
        <button type="button" class="iv-close" onclick="closeImageViewer()">关闭</button>
      </span>
    </div>`;
  document.body.appendChild(wrap);
  const img=wrap.querySelector('#ivImg');
  const stage=wrap.querySelector('#ivStage');
  const pct=wrap.querySelector('#ivPct');
  ivState={ el:wrap, img, stage, pct, scale:1, tx:0, ty:0, baseW:0, baseH:0, natW:0, natH:0, pointers:new Map(), pinchDist:0, pinchScale:1, drag:false, dsx:0, dsy:0, dtx:0, dty:0, moved:false };

  function apply(){
    img.style.transform=`translate(${ivState.tx}px,${ivState.ty}px) scale(${ivState.scale})`;
    pct.textContent = ivState.natW ? Math.round(ivState.baseW*ivState.scale/ivState.natW*100)+'%' : '--%';
  }
  function measure(){
    const s=ivState;
    s.natW=img.naturalWidth||0; s.natH=img.naturalHeight||0;
    s.baseW=img.clientWidth||0; s.baseH=img.clientHeight||0;
    apply();
  }
  ivState.apply=apply;
  img.addEventListener('load',measure);
  if(img.complete && img.naturalWidth) measure();

  // 滚轮缩放（PC）
  stage.addEventListener('wheel',e=>{
    e.preventDefault();
    ivZoom(e.deltaY<0?IV_STEP:1/IV_STEP);
  },{passive:false});

  // 指针事件：鼠标拖拽 / 单指平移 / 双指缩放
  function dist(){
    const p=[...ivState.pointers.values()];
    if(p.length<2)return 0;
    return Math.hypot(p[0].x-p[1].x, p[0].y-p[1].y);
  }
  stage.addEventListener('pointerdown',e=>{
    const s=ivState;
    s.pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    try{ stage.setPointerCapture(e.pointerId); }catch(err){}
    if(s.pointers.size>=2){
      s.drag=false; s.pinchDist=dist(); s.pinchScale=s.scale;
    } else if(s.pointers.size===1){
      s.drag=true; s.moved=false; s.dsx=e.clientX; s.dsy=e.clientY; s.dtx=s.tx; s.dty=s.ty;
    }
    stage.classList.add('grabbing');
  });
  stage.addEventListener('pointermove',e=>{
    const s=ivState; if(!s.pointers.has(e.pointerId))return;
    s.pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(s.pointers.size>=2){
      const d=dist();
      if(s.pinchDist>0) ivSetScale(s.pinchScale*d/s.pinchDist);
    } else if(s.pointers.size===1 && s.drag){
      if(Math.abs(e.clientX-s.dsx)>3||Math.abs(e.clientY-s.dsy)>3) s.moved=true;
      s.tx=s.dtx+(e.clientX-s.dsx); s.ty=s.dty+(e.clientY-s.dsy); s.apply();
    }
  });
  function endPointer(e){
    const s=ivState; if(!s)return;
    s.pointers.delete(e.pointerId);
    try{ stage.releasePointerCapture(e.pointerId); }catch(err){}
    if(s.pointers.size<2) s.pinchDist=0;
    if(s.pointers.size===0){ s.drag=false; stage.classList.remove('grabbing'); }
    else if(s.pointers.size===1){
      const p=[...s.pointers.values()][0];
      s.drag=true; s.dsx=p.x; s.dsy=p.y; s.dtx=s.tx; s.dty=s.ty;
    }
  }
  stage.addEventListener('pointerup',endPointer);
  stage.addEventListener('pointercancel',endPointer);
  // 点击图片外的空白处关闭（拖拽时不触发）
  stage.addEventListener('click',e=>{
    if(e.target===stage && !ivState.moved) closeImageViewer();
  });

  // ESC 关闭
  ivState.keyHandler=e=>{ if(e.key==='Escape') closeImageViewer(); };
  document.addEventListener('keydown', ivState.keyHandler);
  apply();
}
function ivSetScale(s){
  if(!ivState)return;
  ivState.scale=Math.min(IV_MAX,Math.max(IV_MIN,s));
  ivState.apply();
}
function ivZoom(factor){ ivSetScale((ivState?ivState.scale:1)*factor); }
function ivOneToOne(){
  if(!ivState)return;
  ivState.tx=0; ivState.ty=0;
  ivSetScale(ivState.natW&&ivState.baseW ? ivState.natW/ivState.baseW : 1);
}
// 附件下载：优先用附件自身原名（preferredName，上传时的完整文件名），
// 无则解析 Content-Disposition（兼容 filename*=utf-8'' 大小写与带引号/不带引号写法）。
async function downloadFile(path, preferredName){
  try{
    const res = await fetch(path, { credentials:'same-origin' });
    if(!res.ok){ const t=await res.text(); throw new Error(cleanErr(t,res.status)); }
    const blob=await res.blob(); const cd=res.headers.get('Content-Disposition')||'';
    let name=(preferredName||'').trim();
    if(!name){
      const m1=/filename\*\s*=\s*utf-8''([^;]+)/i.exec(cd);
      const m2=/filename\s*=\s*"([^"]+)"/i.exec(cd) || /filename\s*=\s*([^;]+)/i.exec(cd);
      if(m1){ try{ name=decodeURIComponent(m1[1].trim()); }catch(err){ name=m1[1].trim(); } }
      else if(m2){ name=m2[1].trim(); }
    }
    if(!name) name='download';
    const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download=name; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }catch(e){ toast(e.message,'err'); }
}

/* ================= 视图切换 + 统一表格（与 Excel 同源） ================= */
function viewSwitch(page){
  const modes = [['card','卡片'],['table','表格']];
  return `<div class="view-switch">${modes.map(([m,l])=>
    `<button class="${state.viewMode[page]===m?'active':''}" onclick="setViewMode('${page}','${m}')">${l}</button>`).join('')}</div>`;
}
function setViewMode(page, mode){ state.viewMode[page]=mode; if(mode==='table') loadTable(page).then(render).catch(e=>toast(e.message,'err')); else render(); }

/* ================= 列表筛选 ================= */
// 首页表格与需求管理共用需求筛选；任务页独立。输入只改草稿，点「查询」才生效。
function filterKey(page){ return page==='task' ? 'task' : 'req'; }
function getDraft(page){ return filterKey(page)==='task' ? state.taskDraft : state.reqDraft; }
function getFilters(page){ return filterKey(page)==='task' ? state.taskFilters : state.reqFilters; }
function emptyFilter(page){ return filterKey(page)==='task'
  ? { title:'', content:'', dateFrom:'', dateTo:'', status:'' }
  : { title:'', content:'', dateFrom:'', dateTo:'', priority:'', status:'' }; }
function filterBarHtml(page){
  const f = getDraft(page);
  const isReq = filterKey(page)==='req';
  const priOpts = [''].concat(priorityCodes()).map(p=>`<option value="${p}" ${f.priority===p?'selected':''}>${p||'全部优先级'}</option>`).join('');
  const reqStatusOpts = [''].concat(reqStatusCodes()).map(s=>`<option value="${s}" ${f.status===s?'selected':''}>${s?reqStatusName(s):'全部状态'}</option>`).join('');
  const taskStatusOpts = [''].concat(taskStatusCodes()).map(s=>`<option value="${s}" ${f.status===s?'selected':''}>${s?taskStatusName(s):'全部状态'}</option>`).join('');
  return `<div class="filter-bar">
    <div class="filter-row">
      <input type="text" id="fltTitle" value="${esc(f.title)}" placeholder="🔍 标题模糊搜索" oninput="onFilterInput('${page}')">
      <input type="text" id="fltContent" value="${esc(f.content)}" placeholder="内容模糊搜索" oninput="onFilterInput('${page}')">
    </div>
    <div class="filter-row">
      <input type="date" class="dp-native" data-dp-group="filterRange" data-dp-role="from" data-dp-to="fltTo" id="fltFrom" value="${esc(f.dateFrom)}" onchange="onFilterInput('${page}')" title="开始日期">
      <span class="filter-sep">至</span>
      <input type="date" class="dp-native" data-dp-group="filterRange" data-dp-role="to" data-dp-from="fltFrom" id="fltTo" value="${esc(f.dateTo)}" onchange="onFilterInput('${page}')" title="结束日期">
      ${isReq?`<select id="fltPriority" onchange="onFilterInput('${page}')">${priOpts}</select>`:''}
      <select id="fltStatus" onchange="onFilterInput('${page}')">${isReq?reqStatusOpts:taskStatusOpts}</select>
      <button class="primary sm" onclick="applyFilters('${page}')">查询</button>
      <button class="ghost2 sm" onclick="resetFilters('${page}')">重置</button>
    </div>
  </div>`;
}
// 输入时只更新草稿，不触发筛选
function onFilterInput(page){
  const f = getDraft(page);
  const g = id => (document.getElementById(id)||{}).value || '';
  f.title=g('fltTitle'); f.content=g('fltContent'); f.dateFrom=g('fltFrom'); f.dateTo=g('fltTo'); f.status=g('fltStatus');
  if(filterKey(page)==='req') f.priority=g('fltPriority');
}
// 点击查询：草稿同步到正式筛选条件后重渲染
function applyFilters(page){
  const key = filterKey(page);
  const target = key==='task' ? 'taskFilters' : 'reqFilters';
  state[target] = { ...getDraft(page) };
  state.pages[key] = 1;   // 筛选结果变化后回到第 1 页
  render();
}
function resetFilters(page){
  const empty = emptyFilter(page);
  state.pages[filterKey(page)] = 1;
  if(filterKey(page)==='task'){ state.taskDraft={...empty}; state.taskFilters={...empty}; }
  else { state.reqDraft={...empty}; state.reqFilters={...empty}; }
  render();
}
function filterActive(page){ const f=getFilters(page); return Object.values(f).some(v=>!!v); }
// 按时间段判断：需求/任务的计划区间与筛选区间有交集
function matchDateRange(item, from, to){
  const s=item.planStart||'', e=item.planEnd||'';
  if(from && e && e<from) return false;
  if(to && s && s>to) return false;
  return true;
}
function filteredReqs(){
  const f=state.reqFilters;
  return state.requirements.filter(r=>{
    if(f.title && !(r.title||'').toLowerCase().includes(f.title.toLowerCase())) return false;
    if(f.content && !(r.content||'').toLowerCase().includes(f.content.toLowerCase())) return false;
    if(f.priority && (r.priority||'')!==f.priority) return false;
    if(f.status && reqStatusCode(r.status||'todo')!==reqStatusCode(f.status)) return false;
    if(!matchDateRange(r, f.dateFrom, f.dateTo)) return false;
    return true;
  });
}
function filteredTasks(){
  const f=state.taskFilters;
  return state.tasks.filter(t=>{
    if(f.title && !(t.title||'').toLowerCase().includes(f.title.toLowerCase())) return false;
    if(f.content && !(t.content||'').toLowerCase().includes(f.content.toLowerCase())) return false;
    if(f.status && (t.status||'todo')!==f.status) return false;
    if(!matchDateRange(t, f.dateFrom, f.dateTo)) return false;
    return true;
  });
}
async function loadTable(page){
  const q = state.allData ? '?all=1' : '';
  state.tableCache[page] = await apiGet('/api/table/' + page + q);
}
function cellHtml(col, row){
  const v = row[col.key];
  const t = col.type;
  if (t === 'reqStatus') return reqStatusTag(v);
  // 后端已将任务状态转为中文（待开始/进行中/已完成），这里中英文 key 都兼容，避免恒灰
  if (t === 'taskStatus') { const s = taskStatusTagInfo(v); return `<span class="tag ${s[1]}">${esc(s[0])}</span>`; }
  if (t === 'priority') { const m={'高':'danger','中':'warn','低':'gray'}; return `<span class="tag ${m[v]||'gray'}">${esc(v)}</span>`; }
  if (t === 'yesno') return v==='是' ? '<span class="tag danger">是</span>' : '<span class="tag gray">否</span>';
  if (t === 'percent') { const n = parseInt(v)||0; return `<div class="bar"><i style="width:${n}%"></i></div> ${esc(v)}`; }
  if (col.align === 'left' || !t) return esc(v ?? '');
  return esc(v ?? '');
}
// opts.card: 移动端卡片式(data-label)；opts.clickReq: 标题点击跳转需求详情；opts.filter: 是否带筛选栏
function tableHtml(page, opts){
  opts = opts || {};
  const tb = state.tableCache[page];
  if (!tb) return '<div class="empty">表格加载中…</div>';
  const cols = tb.columns;
  let rows = tb.rows;
  // 应用筛选：首页/需求表格按需求筛选，任务表格按任务筛选
  if (filterActive(page)) {
    if (filterKey(page)==='task') {
      const ids = new Set(filteredTasks().map(t=>t.id));
      rows = rows.filter(r=>ids.has(r._taskId));
    } else {
      const ids = new Set(filteredReqs().map(r=>r.id));
      rows = rows.filter(r=>ids.has(r._reqId));
    }
  }
  // 需求 / 任务表格视图同样分页（其它调用方不受影响）
  let pager = '';
  if (page === 'req' || page === 'task') {
    const pg = pageSlice(page, rows.length);
    rows = rows.slice(pg.start, pg.end);
    pager = pagerHtml(pg);
  }
  const tblCls = opts.card ? 'tbl card-tbl' : 'data-tbl';
  const extraIssueCol = page === 'task' && !!state.tableCache.task;
  const head = cols.map(c=>`<th class="${['number'].includes(c.type)?'num':''}">${esc(c.label)}</th>`).join('') + (extraIssueCol ? '<th>关联问题</th>' : '');
  const body = rows.length ? rows.map(r=>`<tr>${cols.map(c=>{
    const label = opts.card ? ` data-label="${esc(c.label)}"` : '';
    let html = cellHtml(c,r);
    if(opts.clickReq && c.key==='title' && r._reqId) html = `<span class="tt" style="cursor:pointer" onclick="selectReq('${r._reqId}')">${html}</span>`;
    return `<td class="${c.type==='number'?'num':''}"${label}>${html}</td>`;
  }).join('')}${extraIssueCol ? `<td${opts.card?' data-label="关联问题"':''}>${taskIssueBadge(state.tasks.find(x=>x.id===r._taskId)||{})}</td>` : ''}</tr>`).join('')
    : `<tr><td colspan="${cols.length + (extraIssueCol?1:0)}" class="empty">${filterActive(page)?'没有符合筛选条件的数据':'暂无数据'}</td></tr>`;
  const bar = opts.filter===false ? '' : filterBarHtml(page);
  return bar + `<div class="table-wrap"><table class="${tblCls}"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>` + pager;
}
function filteredTableHtml(page){ return tableHtml(page); }
// 列表排序：按最后保存时间倒序（新建时等于创建时间），最新创建或编辑保存的排在最上
function byLatestSave(a,b){ return (b.updatedAt||b.createdAt||0)-(a.updatedAt||a.createdAt||0); }

/* ================= 列表分页（需求 / 任务 / 灵感；默认每页 10 条，可选 10/20/50） ================= */
const PAGE_SIZES = [10, 20, 50];
function pageSizeNow(){ const n = +state.pageSize; return PAGE_SIZES.indexOf(n) >= 0 ? n : 10; }
// 计算某列表的分页信息并修正越界页号（筛选/删除后总页数变少时自动回到最后一页）
function pageSlice(key, total){
  const size = pageSizeNow();
  const pages = Math.max(1, Math.ceil(total / size));
  let p = +state.pages[key] || 1;
  p = Math.min(Math.max(1, p), pages);
  state.pages[key] = p;
  return { key, size, total, pages, page: p, start: (p - 1) * size, end: Math.min(total, p * size) };
}
function pagerHtml(pg){
  if(!pg || !pg.total) return '';
  const opts = PAGE_SIZES.map(n => `<option value="${n}" ${n === pg.size ? 'selected' : ''}>${n}</option>`).join('');
  return `<div class="pager">
    <span class="pager-info">共 ${pg.total} 条 · 第 ${pg.page}/${pg.pages} 页</span>
    <span class="pager-size">每页 <select onchange="setPageSize(this.value)" title="每页显示条数" aria-label="每页显示条数">${opts}</select> 条</span>
    <span class="pager-btns">
      <button class="ghost2 sm" ${pg.page <= 1 ? 'disabled' : ''} onclick="gotoPage('${pg.key}',${pg.page - 1})">上一页</button>
      <button class="ghost2 sm" ${pg.page >= pg.pages ? 'disabled' : ''} onclick="gotoPage('${pg.key}',${pg.page + 1})">下一页</button>
    </span>
  </div>`;
}
function gotoPage(key, p){ state.pages[key] = p; render(); }
function setPageSize(v){
  const n = +v;
  state.pageSize = PAGE_SIZES.indexOf(n) >= 0 ? n : 10;
  state.pages = { req: 1, task: 1, issue: 1, inbox: 1 }; // 每页条数变化后回到各列表第 1 页
  try{ localStorage.setItem('tf_page_size', String(state.pageSize)); }catch(e){}
  render();
}

/* ================= 通用页头（含导出 Excel）================= */
function pageHead(title, extra, exportKey, tablePage, desc) {
  let btns = extra || '';
  if (tablePage) btns += viewSwitch(tablePage);
  if (exportKey && can(exportKey, 'export')) {
    btns += `<button class="ghost2 sm" onclick="exportExcel('${exportKey}')">⬇ 导出 Excel</button>`;
  }
  let allBtn = '';
  // 「查看全部数据」为管理员专属能力：仅管理员角色且具备 viewAll 权限时显示
  if (state.user && state.user.role === 'admin' && can('home','viewAll')) {
    allBtn = `<label class="ghost2 sm" style="display:flex;align-items:center;gap:6px;cursor:pointer">
      <input type="checkbox" ${state.allData?'checked':''} onchange="toggleAll(this.checked)"> 查看全部数据</label>`;
  }
  return `<div class="page-head"><div class="ph-left"><button class="mob-menu" onclick="toggleSidebar()" title="打开菜单" aria-label="打开菜单">☰</button><h2>${title}</h2>${desc?`<p class="ph-desc">${desc}</p>`:''}</div><div class="tools">${allBtn}${btns}</div></div>`;
}
function toggleAll(v){ state.allData=v; state.pages={ req:1, task:1, issue:1, inbox:1 }; loadData().then(()=>{
  if (state.viewMode[state.view]==='table' && state.tableCache[state.view]) return loadTable(state.view);
}).then(()=>{ render(); if(state.view==='setting') lazySetting(); }).catch(e=>toast(e.message,'err')); }
function exportExcel(page){
  // 有筛选条件时按当前筛选结果导出；无筛选则导出全部
  let url = '/api/export/excel?page=' + page + (state.allData?'&all=1':'');
  if(filterActive(page)){
    const ids = filterKey(page)==='task'
      ? filteredTasks().map(t=>t.id)
      : filteredReqs().map(r=>r.id);
    url += '&ids=' + encodeURIComponent(ids.join(','));
  }
  window.location.href = url;
}
function sideToggleBtn(){ return `<button class="side-toggle" onclick="toggleSide(this)">展开/收起</button>`; }
function toggleSide(btn){ const side=btn.closest('.side'); side.classList.toggle('collapsed'); }

/* ================= 首页 ================= */
function card(l,v,cls=''){ return `<div class="card ${cls}"><div class="cv">${v}</div><div class="cl">${l}</div></div>`; }

// 时间线：把需求/任务的操作历史按天聚合，真实反映「做过什么」
function buildTimeline() {
  const events = [];
  const push = (obj, type) => {
    (obj.history || []).forEach(h => {
      const t = Number(h.time) || 0;
      if (t > 0) events.push({ time: t, action: h.action || '', detail: h.detail || '',
                               title: obj.title || '', type });
    });
  };
  state.requirements.forEach(r => push(r, 'req'));
  state.tasks.forEach(t => push(t, 'task'));
  events.sort((a, b) => b.time - a.time);
  const dayKey = ts => { const d = new Date(ts); const p = n => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
  const groups = {};
  events.forEach(e => { const k = dayKey(e.time); (groups[k] = groups[k] || []).push(e); });
  const days = Object.keys(groups).sort().reverse().map(k => ({ date: k, events: groups[k] }));
  // 统计：今日完成数（按 task.id 去重，避免同一任务多条完成记录重复计数）、今日实际工时、近 90 天活跃、连续/最长连续、本月完成数
  const today = todayStr(), ym = today.slice(0, 7);
  const todayDoneIds = new Set(state.tasks.filter(t =>
    t.status === 'done' && t.completedAt && dayKey(t.completedAt) === today
  ).map(t => t.id));
  const todayDone = todayDoneIds.size;
  const todayHours = state.tasks.filter(t => todayDoneIds.has(t.id))
    .reduce((s, t) => s + (+t.actualHours || 0), 0);
  const monthDone = state.tasks.filter(t => t.status === 'done' && t.completedAt &&
    dayKey(t.completedAt).slice(0, 7) === ym).length;
  const counts = {};
  Object.keys(groups).forEach(k => { counts[k] = groups[k].length; });
  // 近 90 天活跃天数与活跃率
  let activeDays90 = 0;
  for (let i = 0; i < 90; i++) if (counts[tlShiftDate(today, -i)]) activeDays90++;
  // 当前连续
  let streak = 0; const cur = new Date();
  for (let i = 0; i < 400; i++) {
    const k = dayKey(cur.getTime());
    if (counts[k]) streak++;
    else if (i > 0) break;
    cur.setDate(cur.getDate() - 1);
  }
  // 最长连续
  const allDates = Object.keys(counts).sort();
  let maxStreak = 0, run = 0, prev = null;
  allDates.forEach(k => {
    run = (prev && tlShiftDate(prev, 1) === k) ? run + 1 : 1;
    if (run > maxStreak) maxStreak = run;
    prev = k;
  });
  // 近 52 周（近 1 年）热力图：每周 7 天，按当天操作记录数分级 0-4
  const heatWeeks = [];
  for (let w = 0; w < 52; w++) {
    const col = [];
    for (let d = 0; d < 7; d++) {
      const k = tlShiftDate(today, -((51 - w) * 7 + (6 - d)));
      const c = counts[k] || 0;
      const l = c === 0 ? 0 : c === 1 ? 1 : c === 2 ? 2 : c === 3 ? 3 : 4;
      const dt = new Date(k + 'T00:00:00');
      col.push({ date: k, c, l, m: dt.getMonth(), label: `${k} · ${c} 条操作记录` });
    }
    heatWeeks.push(col);
  }
  // 月份轴：某列首次出现新月份时标注（对齐 GitHub 贡献图顶部月份轴）
  const monthMarks = [];
  let prevM = -1;
  heatWeeks.forEach((col, w) => {
    const m = col[3].m;
    if (m !== prevM && w > 0 && w < 50 && (!monthMarks.length || w - monthMarks[monthMarks.length - 1].w >= 3)) {
      monthMarks.push({ w, txt: (m + 1) + '月' });
      prevM = m;
    }
  });
  // 近一年记录总数（与热力图 52 周窗口一致）
  const yearStart = heatWeeks[0][0].date;
  const yearTotal = events.filter(e => dayKey(e.time) >= yearStart).length;
  return { days, events, todayDone, todayHours, activeDays90, streak, maxStreak, monthDone, heatWeeks, monthMarks, yearTotal };
}
const tlPad = n => String(n).padStart(2, '0');
function tlDateKey(d) { return `${d.getFullYear()}-${tlPad(d.getMonth() + 1)}-${tlPad(d.getDate())}`; }
function tlShiftDate(key, delta) { const d = new Date(key + 'T00:00:00'); d.setDate(d.getDate() + delta); return tlDateKey(d); }
function tlShift(delta) {
  const base = state.tlDate || todayStr();
  const k = tlShiftDate(base, delta);
  if (k > todayStr()) return;
  state.tlDate = k; render();
}
function tlToday() { state.tlDate = null; render(); }
// 热力图面板：GitHub 贡献图样式，基于 history[].time 聚合的近 1 年记录密度
function tlHeatmapHtml(tl) {
  const cells = tl.heatWeeks.map(col => `<div class="tl-hm-col">${col.map(c =>
    `<i data-l="${c.l}" data-date="${c.date}" title="${c.label}" onclick="tlDrillDate('${c.date}')"></i>`).join('')}</div>`).join('');
  const monthCols = tl.heatWeeks.map((_, w) => {
    const m = tl.monthMarks.find(x => x.w === w);
    return `<div class="tl-hm-col">${m ? `<span>${m.txt}</span>` : ''}</div>`;
  }).join('');
  const wdays = ['周一','','周三','','周五','',''].map(t => `<span>${t}</span>`).join('');
  return `<div class="panel tl-hm-panel">
    <div class="tl-head"><div class="tl-title"><b>节奏 · 活跃热力图</b><span>近 1 年记录密度</span></div></div>
    <div class="tl-gh-title">在过去的一年中记录 <b>${tl.yearTotal}</b> 次</div>
    <div class="tl-gh-box">
      <div class="tl-gh-months">${monthCols}</div>
      <div class="tl-gh-body"><div class="tl-gh-wdays">${wdays}</div><div class="tl-hm">${cells}</div></div>
      <div class="tl-gh-foot">
        <button class="tl-gh-about" onclick="toast('按每天的操作记录（history[].time）聚合：0 条为浅色，1/2/3/≥4 条逐级加深')">了解我们如何统计记录</button>
        <div class="tl-hm-legend"><span>更少</span><span class="scale"><i data-l="0"></i><i data-l="1"></i><i data-l="2"></i><i data-l="3"></i><i data-l="4"></i></span><span>更多</span></div>
      </div>
    </div>
    <div class="tl-consist"><span>近 90 天有记录 <b>${tl.activeDays90} 天</b></span><span>活跃率 <b>${Math.round(tl.activeDays90/90*100)}%</b></span><span>最长连续 <b>${tl.maxStreak} 天</b></span></div>
  </div>`;
}
// 明日聚焦：从待办中挑出逾期 / 近 3 天到期 / 高优先级 top3，点击直达任务详情
function tlFocusHtml() {
  const today = todayStr(), soon = tlShiftDate(today, 3);
  const priRank = { '高': 0, '中': 1, '低': 2 };
  const items = state.tasks.filter(t => t.status !== 'done').map(t => {
    const end = String(t.planEnd || '').slice(0, 10);
    const overdue = !!end && end < today;
    const dueSoon = !!end && end >= today && end <= soon;
    return { t, end, overdue, dueSoon };
  }).filter(x => x.overdue || x.dueSoon || x.t.priority === '高')
    .sort((a, b) => {
      if (a.overdue !== b.overdue) return a.overdue ? -1 : 1;
      if ((a.end || '9999') !== (b.end || '9999')) return (a.end || '9999') < (b.end || '9999') ? -1 : 1;
      return (priRank[a.t.priority] ?? 3) - (priRank[b.t.priority] ?? 3);
    }).slice(0, 3);
  const rows = items.map(({ t, end, overdue, dueSoon }) => {
    const dot = overdue ? 'var(--red)' : dueSoon ? 'var(--amber)' : 'var(--brand)';
    const tag = overdue ? '<span class="tag danger">逾期</span>' : dueSoon ? `<span class="tag warn">${end===today?'今日到期':'即将到期'}</span>` : '<span class="tag blue">高优</span>';
    return `<div class="tl-pri" onclick="selectTask('${t.id}')"><span class="tl-pri-dot" style="background:${dot}"></span>
      <span>${esc(t.title)}</span>${tag}<span class="tl-pri-when">${fmtD(t.planEnd)}</span></div>`;
  }).join('');
  return `<div class="panel tl-focus-panel">
    <div class="tl-head"><div class="tl-title"><b>明日聚焦</b><span>最该先做的 3 件事</span></div></div>
    ${rows || '<div class="empty">近 3 天没有逾期或到期的待办，节奏很稳</div>'}
  </div>`;
}
function tlSetFilter(f){ state.tlFilter=f; render(); }
function tlDrillDate(k){ state.tlDate=k; state.tlFilter='all'; render(); }
function timelineHtml() {
  const tl = buildTimeline();
  const selDate = state.tlDate || todayStr();
  const byDate = Object.fromEntries(tl.days.map(d => [d.date, d.events]));
  const friendlyDate = k => {
    if (k === todayStr()) return '今天';
    if (k === tlShiftDate(todayStr(), -1)) return '昨天';
    if (k === tlShiftDate(todayStr(), -2)) return '前天';
    const d = new Date(k + 'T00:00:00'); return `${d.getMonth() + 1}月${d.getDate()}日`;
  };
  const dotColor = e => /完成/.test(e.action) ? 'var(--green)' : (/创建|新建|拆解/.test(e.action) ? 'var(--brand)' : 'var(--amber)');
  const hm = ts => { const d = new Date(ts); return `${tlPad(d.getHours())}:${tlPad(d.getMinutes())}`; };
  const stats = `<div class="cards">
    ${card('今日完成', tl.todayDone + ' 项', 'green')}
    ${card('今日工时', tl.todayHours.toFixed(1) + 'h')}
    ${card('近 90 天活跃', tl.activeDays90 + ' 天')}
    ${card('本月完成', tl.monthDone + ' 项', 'amber')}
  </div>`;
  // 足迹筛选：默认「完成任务」，可选「全部足迹」「需求动态」
  const f = state.tlFilter || 'done';
  const match = e => {
    if (f === 'done') return e.action === '完成任务' || e.action === '重新完成任务';
    if (f === 'req') return e.type === 'req';
    return true;
  };
  // 以所选日期为基准，展示当天及前 2 天（共 3 天）的筛选记录；通过「前一天 / 今天 / 后一天」翻页
  const winDates = [0, -1, -2].map(i => tlShiftDate(selDate, i));
  const shown = winDates.map(k => ({ date: k, events: (byDate[k] || []).filter(match) })).filter(d => d.events.length);
  const emptyMsg = f === 'done' ? '这段时间还没有完成记录，完成一个任务后这里就会留下足迹'
    : f === 'req' ? '这段时间还没有需求动态' : '这段时间还没有记录';
  const list = shown.map(d => `
    <div class="tl-day"><div class="tl-date">${friendlyDate(d.date)} <span>${d.date} · ${d.events.length} 条记录</span></div>
      ${d.events.map(e => `<div class="tl-row">
        <span class="dot" style="background:${dotColor(e)}"></span>
        <span class="t">${esc(e.title || e.action)}</span>
        <span class="tag ${e.type === 'req' ? 'purple' : 'blue'}">${e.type === 'req' ? '需求' : '任务'}</span>
        <span class="tl-act">${esc(e.action)}</span>
        ${e.detail ? `<span class="tl-detail" title="${esc(e.detail)}">${esc(e.detail)}</span>` : ''}
        <span class="m">${hm(e.time)}</span></div>`).join('')}
    </div>`).join('') || `<div class="empty">${emptyMsg}</div>`;
  const filters = `<div class="tl-filters">
    <span class="tl-chip ${f === 'all' ? 'on' : ''}" onclick="tlSetFilter('all')">全部足迹</span>
    <span class="tl-chip ${f === 'done' ? 'on' : ''}" onclick="tlSetFilter('done')">完成任务</span>
    <span class="tl-chip ${f === 'req' ? 'on' : ''}" onclick="tlSetFilter('req')">需求动态</span>
  </div>`;
  const nav = `<div class="tl-head">
    <div class="tl-title"><b>时间线</b><span>记录走过的每一步</span></div>
    <div class="tl-nav">
      <button class="ghost2 sm" onclick="tlShift(-1)" title="查看前一天">‹ 前一天</button>
      <button class="ghost2 sm ${state.tlDate ? '' : 'primary'}" onclick="tlToday()">今天</button>
      <button class="ghost2 sm" onclick="tlShift(1)" ${selDate >= todayStr() ? 'disabled' : ''} title="查看后一天">后一天 ›</button>
    </div></div>`;
  return `${stats}${tlHeatmapHtml(tl)}<div class="panel">${nav}${filters}<div class="tl">${list}</div></div>${tlFocusHtml()}`;
}
function renderHome() {
  const ts=state.tasks;
  const pending=ts.filter(t=>t.status!=='done');
  const overdue=pending.filter(isOverdue); const today=todayStr();
  const todayDue=pending.filter(t=>String(t.planEnd||'').slice(0,10)===today);
  const sorted=pending.slice().sort((a,b)=>{const ka=String(a.planEnd||'9999'),kb=String(b.planEnd||'9999');return ka<kb?-1:ka>kb?1:0;});
  let banner;
  if(!pending.length) banner=`<div class="banner ok">🎉 当前没有待办事项，太棒了！</div>`;
  else{ const tg=[]; if(overdue.length)tg.push(`<span class="tag danger">逾期 ${overdue.length} 项</span>`);
    if(todayDue.length)tg.push(`<span class="tag warn">今日到期 ${todayDue.length} 项</span>`);
    banner=`<div class="banner ${overdue.length?'danger':''}">📋 当前有 <b>${pending.length}</b> 项待办任务 ${tg.join(' ')}</div>`; }
  const sideList=sorted.map(t=>`<div class="item" onclick="selectTask('${t.id}')"><div class="it">${esc(t.title)} ${statusTag(t)} ${isOverdue(t)?'<span class="tag danger">逾期</span>':''}</div><div class="im">计划结束：${fmtD(t.planEnd)} · 进度 ${t.progress||0}%</div>${taskTagChips(t)}</div>`).join('')||'<div class="empty">暂无待办</div>';
  // 待办提示横幅只放在「待办清单」板块上方（左栏内，不横跨右侧时间线）；右侧为时间线（PC 与移动端同源同内容）
  $('#view').innerHTML = pageHead('首页') + `
    <div class="layout"><div class="side">${banner}${homeIssueCardHtml()}<div class="side-head"><b>待办清单</b>${sideToggleBtn()}<span class="tag ${pending.length?'blue':'gray'}">${pending.length} 项</span></div>${sideList}</div>
    <div class="content">${timelineHtml()}</div></div>`;
}

/* ================= 灵感 ================= */
const INBOX_DESC = '记录想法与待讨论事项，标签自动从书写内容提取，可一键转为任务';
async function loadInbox(){
  try{ state.inbox = await apiGet('/api/inbox'); state.inboxLoaded = true; }
  catch(e){ toast(e.message,'err'); }
}
function inboxAdd(){
  const inp=document.getElementById('inboxText'); if(!inp) return;
  const text=inp.value.trim(); if(!text) return toast('先写点什么吧','err');
  const tags=collectTagEditor('inboxTagEd');
  apiSend('POST','/api/inbox',{text,tags})
    .then(()=>{ inp.value=''; tagEditorClear('inboxTagEd'); tagEditors['inboxTagEd'].touched=false; return loadInbox(); })
    .then(render).then(()=>toast('已记入灵感','ok'))
    .catch(e=>toast(e.message,'err'));
}
function inboxEdit(iid){
  const it=state.inbox.find(x=>x.id===iid); if(!it) return;
  const auto=autoExtractTags(it.text);
  showModal('编辑灵感',`<label>内容<textarea id="inboxEditText" rows="4" oninput="tagEditorAuto('inboxEditTagEd')">${esc(it.text)}</textarea></label>
    <label>标签（自动从内容提取，可增删改，最多 5 个）</label>
    ${tagEditorHtml('inboxEditTagEd', it.tags||auto, auto, ['inboxEditText'])}
    <div class="hint">标签为纯文字，不带 # 号；清空后不显示标签</div>`,async()=>{
    const text=document.getElementById('inboxEditText').value.trim();
    if(!text) return toast('内容不能为空','err');
    await apiSend('PUT','/api/inbox/'+iid,{text,tags:collectTagEditor('inboxEditTagEd')});
    closeModal(); await loadInbox(); render(); toast('已保存','ok');
  });
  renderTagEditor('inboxEditTagEd');
}
async function inboxDelete(iid, silent){
  try{
    await apiDelete('/api/inbox/'+iid);
    await loadInbox();
    if(state.view==='inbox') render();
    if(!silent) toast('已删除','ok');
  }catch(e){ toast(e.message,'err'); }
}
function inboxExpand(el){
  // 点击的 <a> 在 .inbox-txt 内，需从容器取短/全文两段文本切换（不能直接改 <a> 自身）
  const box=el.closest('.inbox-txt'); if(!box) return;
  const s=box.querySelector('.ib-short'), f=box.querySelector('.ib-full'); if(!s||!f) return;
  const open=box.dataset.open==='1';
  s.hidden=!open; f.hidden=open;
  el.textContent=open ? '展开全文' : '收起';
  box.dataset.open=open ? '0' : '1';
}
// 转成需求/任务：带入标题、内容与标签，保存成功后自动移除该条记录
function inboxConvert(iid, kind){
  const it=state.inbox.find(x=>x.id===iid); if(!it) return;
  const title=String(it.text||'').replace(/#([^\s#，。]+)/g,'').trim().slice(0,60) || '未命名';
  const tags=normTagsClient(it.tags&&it.tags.length?it.tags:autoExtractTags(it.text));
  const preset={title, content:it.text, tags};
  const onSaved=()=>inboxDelete(iid, true);
  if(kind==='req') openReqForm(null, preset, onSaved);
  else openTaskForm(null, null, '', preset, onSaved);
}
function renderInbox(){
  if(!state.inboxLoaded){
    $('#view').innerHTML=pageHead('💡 灵感','',null,null,INBOX_DESC)+'<div class="empty">加载中…</div>';
    loadInbox().then(render); return;
  }
  const allItems=state.inbox;
  const pg=pageSlice('inbox', allItems.length);
  const items=allItems.slice(pg.start, pg.end);
  const pCreate=can('inbox','create'), pEdit=can('inbox','edit'), pDel=can('inbox','delete');
  const pToReq=can('req','create'), pToTask=can('task','create');
  const list=items.map(it=>{
    const raw=String(it.text||''), txt=esc(raw), long=raw.length>140;
    const short=esc(raw.slice(0,140)+'…');
    // 短/全文各放一个 span 切换显示（内容进 DOM 文本而非 data 属性，长文本含引号/换行也不会破坏结构）
    const body=long?`<div class="inbox-txt" data-open="0"><span class="ib-short">${short}</span><span class="ib-full" hidden>${txt}</span> <a class="lnk" onclick="inboxExpand(this)">展开全文</a></div>`
      :`<div class="inbox-txt">${txt}</div>`;
    return `<div class="inbox-item">
      <div class="inbox-main">${body}
        <div class="inbox-meta"><span class="faint">${fmtDT(it.createdAt)}</span>${inboxTagChips(it)}</div></div>
      <div class="inbox-acts">
        ${pToTask?`<button class="primary sm" onclick="inboxConvert('${it.id}','task')">＋ 转为任务</button>`:''}
        ${pToReq?`<button class="ghost2 sm" onclick="inboxConvert('${it.id}','req')">转需求</button>`:''}
        ${pEdit?`<button class="ghost2 sm" onclick="inboxEdit('${it.id}')">编辑标签</button>`:''}
        ${pDel?`<button class="ghost2 sm danger" onclick="inboxDelete('${it.id}')">删除</button>`:''}
      </div></div>`;
  }).join('') || '<div class="empty">还没有灵感，想到什么就随手记一笔吧 ✨</div>';
  const inputHtml=pCreate?`<div class="inbox-input"><textarea id="inboxText" rows="2" placeholder="写下一条灵感或讨论…（Enter 保存，Shift+Enter 换行）"
      oninput="tagEditorAuto('inboxTagEd')" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();inboxAdd()}"></textarea>
      ${tagEditorHtml('inboxTagEd', [], [], ['inboxText'])}
      <div class="inbox-bar"><span class="mini faint">标签自动从内容提取，可点标签修改或删除（最多 5 个）</span><button class="primary sm" onclick="inboxAdd()">＋ 记一笔</button></div></div>`:'';
  $('#view').innerHTML=pageHead('💡 灵感','',null,null,INBOX_DESC) + inputHtml +
    `<div class="panel"><h3>全部记录 <span class="tag ${allItems.length?'blue':'gray'}">${allItems.length} 条</span></h3>${list}${pagerHtml(pg)}</div>`;
  renderTagEditor('inboxTagEd');
}

/* ================= 需求管理 ================= */
function renderReq() {
  const all=filteredReqs().sort(byLatestSave);
  const pg=pageSlice('req', all.length);
  const list=all.slice(pg.start, pg.end);
  if(!list.find(r=>r.id===state.selectedReq)) state.selectedReq=list[0]?.id||null;
  const r=list.find(x=>x.id===state.selectedReq);
  const side=list.map((x,i)=>`<div class="item ${x.id===state.selectedReq?'active':''}" onclick="selectReq('${x.id}')" title="点击查看需求详情"><div class="it">${pg.start+i+1}. ${esc(x.title)}</div><div class="im">计划：${fmtD(x.planStart)} ~ ${fmtD(x.planEnd)} · ${esc(reqStatusName(x.status||'todo'))} · ${state.tasks.filter(t=>t.requirementId===x.id).length} 个任务</div></div>`).join('')||'<div class="empty">暂无需求</div>';
  const detail=r?reqDetailHtml(r):'<div class="detail"><div class="empty">请选择或新建需求</div></div>';
  const newBtn=can('req','create')?`<button class="primary sm" onclick="openReqForm()">+ 新建</button>`:'';
  const tableMode = state.viewMode.req === 'table';
  const backBtn = `<button class="mob-back" onclick="backToList()">‹ 返回列表</button>`;
  $('#view').innerHTML = pageHead('需求', newBtn, 'req', 'req') +
    (tableMode ? filteredTableHtml('req') : `
    <div class="layout mob-master ${state.mobDetail?'show-detail':''}"><div class="side"><div class="side-head"><b>需求列表</b>${sideToggleBtn()}</div>${filterBarHtml('req')}${side}${pagerHtml(pg)}</div><div class="content">${backBtn}${detail}</div></div>`);
  if (tableMode && !state.tableCache.req) loadTable('req').then(render).catch(e=>toast(e.message,'err'));
}
function reqDetailHtml(r) {
  const PRI={'高':'danger','中':'warn','低':'gray'};
  const list=state.tasks.filter(t=>t.requirementId===r.id);
  const done=list.filter(t=>t.status==='done').length;
  const pToTask=can('req','toTask'), pNewTask=can('task','create'), pReqEdit=can('req','edit'),
        pCancel=can('req','cancel'), pDel=can('req','delete'), pTaskEdit=can('task','edit'), pComplete=can('task','complete');
  const pAiDecompose=can('ai','view')&&pNewTask;
  const hasReqOps=pToTask||pNewTask||pReqEdit||pCancel||pDel||pAiDecompose;
  const taskRows=list.map(t=>`<div class="rel-item" style="display:flex;align-items:center;gap:8px">
      <span onclick="selectTask('${t.id}')" style="flex:1;cursor:pointer">${esc(t.title)} ${statusTag(t)} ${isOverdue(t)?'<span class="tag danger">逾期</span>':''}</span>
      ${pComplete&&t.status!=='done'?`<button class="ghost2 sm" onclick="openComplete('${t.id}')">完成</button>`:''}
      ${pTaskEdit?`<button class="ghost2 sm" onclick="openTaskForm('${t.id}')">编辑</button>`:''}
    </div>`).join('')||'<div class="empty">暂无任务，点击下方“转为任务 / 新建任务”开始管理</div>';
  return `<div class="detail">
    <h3>${esc(r.title)} <span class="tag ${PRI[r.priority]||'gray'}">${esc(r.priority||'中')}</span> ${reqStatusTag(r.status||'todo')}</h3>
    <div class="meta"><span>创建：${fmtDT(r.createdAt)}</span><span>计划时间：<b>${fmtD(r.planStart)} ~ ${fmtD(r.planEnd)}</b></span><span>任务完成：<b>${done}/${list.length}</b></span></div>
    <div class="sec"><div class="sec-t">需求内容</div><div class="wrap">${esc(r.content||'（无）')}</div>${attsHtml(r.attachments)}</div>
    ${hasReqOps?`<div class="ops2">
      ${pToTask?`<button class="primary" onclick="reqToTask('${r.id}')">转任务</button>`:''}
      ${pNewTask?`<button class="btn-green" onclick="openTaskForm(null,null,'${r.id}')">新建任务</button>`:''}
      ${pAiDecompose?`<button class="ai-decompose-btn" onclick="aiDecomposeReq('${r.id}')">${AI_ICON} AI 拆解</button>`:''}
      ${pReqEdit?`<button onclick="openReqForm('${r.id}')">编辑</button>`:''}
      ${pCancel&&r.status!=='cancelled'?`<button onclick="cancelReq('${r.id}')">取消需求</button>`:''}
      ${pDel?`<button class="danger" onclick="delReq('${r.id}')">删除</button>`:''}</div>`:''}
    <div class="sec"><div class="sec-t">需求工作台 · 关联任务（${list.length}，已完成 ${done}）</div>
      ${taskRows}</div>
    <div class="sec"><div class="sec-t">操作记录（${(r.history||[]).length}）</div>${historyHtml(r.history)}</div>
  </div>`;
}
// 需求 → 已取消：详情页快捷触发（不影响关联任务）
async function cancelReq(id){
  const r=state.requirements.find(x=>x.id===id); if(!r) return;
  if(r.status==='cancelled') return toast('该需求已取消','err');
  if(!confirm(`确定取消需求「${r.title}」？取消后状态变为「已取消」，关联任务不受影响。`)) return;
  try{
    const obj={...r, status:'cancelled', updatedAt:Date.now()};
    addHistory(obj,'取消需求',`需求状态由「${reqStatusName(r.status||'todo')}」变更为「${reqStatusName('cancelled')}」`);
    await apiSend('POST',`/api/requirements/${id}/cancel${ALL_Q()}`,obj);
    toast('需求已取消','ok'); await loadData(); render();
  }catch(e){ toast(e.message,'err'); }
}
async function reqToTask(id){
  try{
    const task = await apiSend('POST',`/api/requirements/${id}/to-task${ALL_Q()}`,{});
    await loadData();
    toast('已转为任务，正在打开任务','ok');
    state.selectedTask = task.id; state.view='task'; state.mobDetail=true; render(); scrollToTop();  // 直达任务并管理
  }catch(e){ toast(e.message,'err'); }
}
/* ---------- 标题判重：未删除的同类型数据，范围与「查看全部数据」一致 ---------- */
function findDupTitle(kind, title, selfId){
  const t=(title||'').trim(); if(!t) return null;
  const list = kind==='req' ? (state.requirements||[]) : (state.tasks||[]);
  const mine = (x)=> state.allData || !x.ownerId || x.ownerId===(state.user&&state.user.id);
  return list.find(x=> x.id!==selfId && mine(x) && (x.title||'').trim()===t) || null;
}
function dupTitleHtml(kind, title, selfId){
  const d=findDupTitle(kind,title,selfId); if(!d) return '';
  const label=kind==='req'?'需求':'任务';
  const st=kind==='req'?reqStatusName(d.status||'todo'):taskStatusName(d.status||'todo');
  const sub=kind==='req'?'':(d.parentId?'子任务 · ':'主任务 · ');
  return `<div class="dup-tip">⚠ 已存在同名${label}「${esc(d.title)}」（${sub}${esc(st)}），请换一个标题</div>`;
}
function checkTitleDup(kind, inputId, selfId){
  const inp=document.getElementById(inputId), box=document.getElementById(inputId+'Dup');
  if(!inp||!box) return null;
  const d=findDupTitle(kind,inp.value,selfId);
  inp.classList.toggle('err', !!d);
  box.innerHTML=d ? dupTitleHtml(kind,inp.value,selfId) : '';
  return d;
}

function openReqForm(id, preset, onSaved) {
  const r=id?state.requirements.find(x=>x.id===id):null;
  const init=r||preset||{};
  modalAttachments=(r?.attachments||[]).map(a=>({...a}));
  const aiBtns=can('ai','view')?`<div class="ai-inline-bar"><button type="button" class="ghost2 sm" onclick="aiPolishField('reqContent','reqContent')">✍️ AI 润色内容</button></div>`:'';
  const body=`<label>需求标题 *<input type="text" id="reqTitle" value="${esc(init.title||'')}" placeholder="请输入需求标题" oninput="checkTitleDup('req','reqTitle','${r?.id||''}')"></label><div id="reqTitleDup" class="dup-tip"></div>
    <label>需求内容<textarea id="reqContent" rows="4" placeholder="需求描述">${esc(init.content||'')}</textarea></label>
    ${aiBtns}
    <div class="row2"><label>计划开始 *<input type="date" class="dp-native" data-dp-hide-car="1" id="reqPlanStart" value="${init.planStart||''}"></label><label>计划结束 *<input type="date" class="dp-native" data-dp-hide-car="1" id="reqPlanEnd" value="${init.planEnd||''}"></label></div>
    <div class="row2"><label>优先级<select id="reqPriority">${priorityCodes().map(p=>`<option value="${p}" ${init.priority===p?'selected':''}>${esc(dictName('priority',p,p))}</option>`).join('')}</select></label>
    <label>状态<select id="reqStatus">${reqStatusCodes().map(s=>`<option value="${s}" ${init.status===s?'selected':''}>${esc(reqStatusName(s))}</option>`).join('')}</select></label></div>
    <label>图片 / 附件<input type="file" multiple accept="image/*,.pdf,.doc,.docx,.xls,.xlsx,.txt,.zip" onchange="addFiles(this)" title="可上传图片（支持预览）及其他附件"></label><div id="attList" class="atts-box"></div>`;
  showModal(r?'编辑需求':'新建需求',body,async()=>{
    const title=document.getElementById('reqTitle').value.trim();
    const content=document.getElementById('reqContent').value.trim();
    const planStart=document.getElementById('reqPlanStart').value;
    const planEnd=document.getElementById('reqPlanEnd').value;
    const priority=document.getElementById('reqPriority').value;
    const status=document.getElementById('reqStatus').value;
    if(!title)return toast('请填写需求标题','err');
    if(findDupTitle('req',title,r?.id))return toast('需求标题已存在，请勿重复创建','err');
    if(!planStart)return toast('请填写计划开始日期','err');
    if(!planEnd)return toast('请填写计划结束日期','err');
    if(planEnd<planStart)return toast('计划结束日期不能早于计划开始日期','err');
    const old=r; const attachments=await persistAttachments();
    const obj={id:old?.id||uid(),title,content,planStart,planEnd,priority,status,attachments,createdAt:old?.createdAt||Date.now(),updatedAt:Date.now(),history:old?.history?[...old.history]:[]};
    if(old){ const ch=buildChanges([{label:'标题',from:old.title,to:title},{label:'内容',from:old.content,to:content},{label:'计划开始',from:old.planStart,to:planStart},{label:'计划结束',from:old.planEnd,to:planEnd},{label:'优先级',from:old.priority,to:priority},{label:'状态',from:old.status,to:status}]);
      if(ch.length)addHistory(obj,'编辑需求',ch.join('；')); await apiSend('PUT',`/api/requirements/${old.id}${ALL_Q()}`,obj); }
    else{ addHistory(obj,'创建需求',`创建需求「${title}」，计划 ${planStart} ~ ${planEnd}，优先级 ${priority}`); await apiSend('POST','/api/requirements'+ALL_Q(),obj); }
    closeModal(); await loadData(); syncSavedAttachments(obj);
    if(!old){ state.selectedReq=obj.id; state.view='req'; state.viewMode.req='card'; state.mobDetail=true; }
    render(); scrollToTop();
    if(!old && onSaved) await onSaved(obj);
    if(!old) toast('需求已创建并展示','ok'); else toast('需求已更新','ok');
  });
  renderAttList(); checkTitleDup('req','reqTitle',r?.id||'');
}
async function delReq(id){
  const r=state.requirements.find(x=>x.id===id);
  const cnt=state.tasks.filter(t=>t.requirementId===id).length;
  if(!confirm(cnt?`该需求下有 ${cnt} 个任务，删除后任务保留但失去关联（任务详情会记录“此任务需求被删除，已取消关联”）。确定删除？`:'确定删除该需求？'))return;
  // 取消关联由后端增量处理（不整体 PUT 任务，避免覆盖附件），再逻辑删除需求本体
  try{
    const res=await apiDelete(`/api/requirements/${id}`);
    await loadData(); render();
    toast('需求已删除'+(res?.unlinked?`，已取消 ${res.unlinked} 个任务的关联`:''),'ok');
  }catch(e){ toast('删除失败：'+(e.message||'未知错误'),'err'); }
}

/* ================= 任务管理 ================= */
function renderTask(){
  const pool=filteredTasks();
  const mains=pool.filter(t=>!t.parentId).sort(byLatestSave);
  // 按主任务分页：子任务随所属主任务同页显示，避免父子被分页拆开
  const pg=pageSlice('task', mains.length);
  const flat=[]; mains.slice(pg.start, pg.end).forEach((t,k)=>{const i=pg.start+k; flat.push({t,no:String(i+1),sub:false}); pool.filter(s=>s.parentId===t.id).sort(byLatestSave).forEach((s,j)=>flat.push({t:s,no:`${i+1}.${j+1}`,sub:true}));});
  if(!flat.find(x=>x.t.id===state.selectedTask)) state.selectedTask=flat[0]?.t.id||null;
  const side=flat.map(x=>{const t=x.t; return `<div class="item ${x.sub?'sub':''} ${t.id===state.selectedTask?'active':''}" onclick="selectTask('${t.id}')" title="点击查看任务详情"><div class="it">${x.no}. ${esc(t.title)} ${statusTag(t)} ${isOverdue(t)?'<span class="tag danger">逾期</span>':''}</div><div class="im">${fmtD(t.planStart)} ~ ${fmtD(t.planEnd)} · 进度 ${t.progress||0}%</div>${taskTagChips(t)}${taskIssueBadge(t)}</div>`;}).join('')||'<div class="empty">暂无任务</div>';
  const sel=flat.find(x=>x.t.id===state.selectedTask)?.t;
  const detail=sel?taskDetailHtml(sel):'<div class="detail"><div class="empty">请选择或新建任务</div></div>';
  const newBtn=can('task','create')?`<button class="primary sm" onclick="openTaskForm()">+ 新建</button>`:'';
  const mode = state.viewMode.task === 'table' ? 'table' : 'card'; // 已移除看板，旧状态回落到卡片
  const tableMode = mode === 'table';
  const backBtn = `<button class="mob-back" onclick="backToList()">‹ 返回列表</button>`;
  $('#view').innerHTML=pageHead('任务',newBtn,'task','task')+
    (tableMode ? filteredTableHtml('task')
      : `<div class="layout mob-master ${state.mobDetail?'show-detail':''}"><div class="side"><div class="side-head"><b>任务列表</b>${sideToggleBtn()}</div>${filterBarHtml('task')}${side}${pagerHtml(pg)}</div><div class="content">${backBtn}${detail}</div></div>`);
  if (tableMode && !state.tableCache.task) loadTable('task').then(render).catch(e=>toast(e.message,'err'));
}
function taskDetailHtml(t){
  const req=state.requirements.find(r=>r.id===t.requirementId);
  const subs=state.tasks.filter(x=>x.parentId===t.id);
  const parent=t.parentId?state.tasks.find(x=>x.id===t.parentId):null;
  const done=t.status==='done', ov=isOverdue(t);
  const pEdit=can('task','edit'), pStart=can('task','start'), pComplete=can('task','complete'),
        pNew=can('task','create'), pDel=can('task','delete');
  const hasTaskOps=pEdit||pStart||pComplete||pNew||pDel;
  let codeHtml='';
  const CODE_FOLD_LINES=15;
  if(t.codeBefore&&t.codeAfter){
    allDiffLines=diffLines(t.codeBefore,t.codeAfter);
    const over=allDiffLines.length>CODE_FOLD_LINES;
    const shown=over?allDiffLines.slice(0,CODE_FOLD_LINES):allDiffLines;
    codeHtml=`<div class="sec"><div class="sec-t">代码对比（<span style="color:#b91c1c">红色</span>为差异处）${over?`<button class="ghost2 sm code-more" onclick="openCodeWindow('${t.id}','diff')">查看全部（${allDiffLines.length} 行）↗</button>`:''}</div>${diffLinesHtml(shown)}${over?'<div class="code-fade">… 更多内容已省略</div>':''}</div>`;
  }
  else if(t.codeBefore){
    const lines=(t.codeBefore||'').split('\n'), over=lines.length>CODE_FOLD_LINES;
    codeHtml=`<div class="sec"><div class="sec-t">代码${over?`<button class="ghost2 sm code-more" onclick="openCodeWindow('${t.id}','before')">查看全部（${lines.length} 行）↗</button>`:''}</div><pre class="code">${esc(over?lines.slice(0,CODE_FOLD_LINES).join('\n'):t.codeBefore)}</pre>${over?'<div class="code-fade">… 更多内容已省略</div>':''}</div>`;
  }
  else if(t.codeAfter){
    const lines=(t.codeAfter||'').split('\n'), over=lines.length>CODE_FOLD_LINES;
    codeHtml=`<div class="sec"><div class="sec-t">完成代码${over?`<button class="ghost2 sm code-more" onclick="openCodeWindow('${t.id}','after')">查看全部（${lines.length} 行）↗</button>`:''}</div><pre class="code">${esc(over?lines.slice(0,CODE_FOLD_LINES).join('\n'):t.codeAfter)}</pre>${over?'<div class="code-fade">… 更多内容已省略</div>':''}</div>`;
  }
  return `<div class="detail">
    <h3>${esc(t.title)} ${statusTag(t)} ${ov?'<span class="tag danger">逾期</span>':''}</h3>
    ${taskTagChips(t)}
    <div class="meta">${parent?`<span>所属主任务：<b>${esc(parent.title)}</b></span>`:''}
      <span>需求：<b>${req?esc(req.title):'未关联'}</b>${req?' '+reqStatusTag(req.status||'todo'):''}</span>
      <span>计划：<b>${fmtD(t.planStart)} ~ ${fmtD(t.planEnd)}</b></span>
      <span>预计工时：<b>${t.estHours||0}h</b></span><span>进度：<b>${t.progress||0}%</b></span></div>
    <div class="sec"><div class="sec-t">任务内容</div><div class="wrap">${esc(t.content||'（无）')}</div>${attsHtml(t.attachments)}</div>
    ${done?`<div class="sec"><div class="sec-t">完成信息</div><div class="meta"><span>实际：<b>${fmtD(t.actualStart)} ~ ${fmtD(t.actualEnd)}</b></span><span>实际工时：<b>${t.actualHours||0}h</b></span><span>完成时间：<b>${fmtDT(t.completedAt)}</b></span></div>${t.completeNote?`<div class="wrap">${esc(t.completeNote)}</div>`:''}</div>`:''}
    ${codeHtml}
    ${hasTaskOps?`<div class="ops2">
      ${pEdit?`<button onclick="openTaskForm('${t.id}')">编辑</button>`:''}
      ${pStart&&!done&&t.status==='todo'?`<button class="btn-green" onclick="startTask('${t.id}')">开始任务</button>`:''}
      ${pComplete?`<button class="primary" onclick="openComplete('${t.id}')">${done?'重新完成':'完成任务'}</button>`:''}
      ${pNew&&!t.parentId?`<button onclick="openTaskForm(null,'${t.id}')">+ 子任务</button>`:''}
      ${pDel?`<button class="danger" onclick="delTask('${t.id}')">删除</button>`:''}</div>`:''}
    ${subs.length?`<div class="sec"><div class="sec-t">子任务（${subs.length}）</div>${subs.map(s=>`<div class="rel-item" onclick="selectTask('${s.id}')">${statusTag(s)} ${esc(s.title)} ${isOverdue(s)?'<span class="tag danger">逾期</span>':''}</div>`).join('')}</div>`:''}
    <div class="sec"><div class="sec-t">操作记录（${(t.history||[]).length}）</div>${historyHtml(t.history)}</div>
  </div>`;
}
// 待开始 → 进行中：详情页快捷触发
async function startTask(id){
  const t=state.tasks.find(x=>x.id===id); if(!t) return;
  if(t.status!=='todo') return toast('只有「待开始」的任务可以开始','err');
  try{
    const obj={...t, status:'doing', progress:(+t.progress||0)<5?5:(+t.progress), updatedAt:Date.now()};
    addHistory(obj,'开始任务','任务状态由「待开始」变更为「进行中」');
    await apiSend('POST',`/api/tasks/${id}/start`,obj);
    toast('任务已开始','ok'); await loadData(); render();
  }catch(e){ toast(e.message,'err'); }
}
function onTaskStatusChange(sel){ const p=document.getElementById('tProgress'),v=document.getElementById('tProgressVal'); if(!p)return;
  if(sel.value==='done'){p.value=100;v.textContent=100;} else if(sel.value==='todo'&&+p.value===100){p.value=0;v.textContent=0;} else if(sel.value==='doing'&&+p.value===100){p.value=50;v.textContent=50;} }
// 关联需求后：任务日期必须落在该需求的计划时间段内
function reqDateRange(reqId){
  const r = state.requirements.find(x=>x.id===reqId);
  return r && r.planStart && r.planEnd ? { start:r.planStart, end:r.planEnd, title:r.title } : null;
}
function onTaskReqChange(){
  const sel=document.getElementById('tReq');
  const ps=document.getElementById('tPlanStart'), pe=document.getElementById('tPlanEnd');
  const hint=document.getElementById('tReqDateHint');
  if(!sel||!ps||!pe) return;
  const range=reqDateRange(sel.value);
  if(range){
    ps.min=range.start; ps.max=range.end;
    pe.min=range.start; pe.max=range.end;
    if(hint){ hint.style.display='block'; hint.innerHTML=`任务日期须在需求「${esc(range.title)}」计划时间内：<b>${fmtD(range.start)} ~ ${fmtD(range.end)}</b>`; }
    // 自动把越界的当前值夹到需求范围内
    if(ps.value && ps.value<range.start) ps.value=range.start;
    if(ps.value && ps.value>range.end) ps.value=range.end;
    if(pe.value && pe.value<range.start) pe.value=range.start;
    if(pe.value && pe.value>range.end) pe.value=range.end;
  }else{
    ps.removeAttribute('min'); ps.removeAttribute('max');
    pe.removeAttribute('min'); pe.removeAttribute('max');
    if(hint){ hint.style.display='none'; hint.textContent=''; }
  }
  onTaskPlanChange();
  syncDatePickers();
}
// 子任务日期选择随所属主任务时间段限制（新建与编辑通用）；不自动改动已填日期
function applySubDateRange(){
  const hint=document.getElementById('tParentDateHint');
  const ps=document.getElementById('tPlanStart'), pe=document.getElementById('tPlanEnd');
  if(!hint||!ps||!pe) return;
  const sel=document.getElementById('tParent');
  const p=state.tasks.find(x=>x.id===(sel?sel.value:hint.dataset.parent));
  if(!p || !p.planStart || !p.planEnd){
    ps.removeAttribute('min'); ps.removeAttribute('max');
    pe.removeAttribute('min'); pe.removeAttribute('max');
    hint.style.display='none'; hint.textContent='';
    return;
  }
  ps.min=p.planStart; ps.max=p.planEnd;
  pe.min=p.planStart; pe.max=p.planEnd;
  let html=`所属主任务「${esc(p.title)}」时间为 <b>${fmtD(p.planStart)} ~ ${fmtD(p.planEnd)}</b>；子任务时间须在此范围内才能保存。`;
  if(ps.value && pe.value && (ps.value<p.planStart || pe.value>p.planEnd))
    html+=` <span style="color:var(--danger,#dc2626)">当前时间已超出范围，请调整后再保存</span>`;
  hint.style.display='block'; hint.innerHTML=html;
}
// 编辑子任务切换所属主任务时：同步所属主任务与时间范围限制，不自动改动子任务日期
function onTaskParentChange(){
  const sel=document.getElementById('tParent'), hint=document.getElementById('tParentDateHint');
  if(!sel||!hint) return;
  hint.dataset.parent=sel.value;
  applySubDateRange();
}
// 计划天数（含首尾）：硬上限 天数 × 24h；超过 天数 × 8h 仅提示注意休息
function planDays(){
  const ps=document.getElementById('tPlanStart'), pe=document.getElementById('tPlanEnd');
  if(!ps||!pe||!ps.value||!pe.value) return 0;
  const a=new Date(ps.value+'T00:00:00'), b=new Date(pe.value+'T00:00:00');
  if(isNaN(a.getTime())||isNaN(b.getTime())||b<a) return 0;
  return Math.round((b-a)/86400000)+1;
}
function estMax(){ return planDays()*24; }
function estHintBase(){
  const d=planDays(), mx=estMax();
  return d>0
    ? `计划 <b>${d}</b> 天 · 工时需 ≥ 0.5h 且 ≤ <b>${mx}h</b>（天数 × 24h）`
    : '工时需 ≥ 0.5h，且不超过计划天数 × 24h';
}
function onTaskPlanChange(){
  const hint=document.getElementById('tEstHint'); if(!hint) return;
  hint.dataset.base = estHintBase();
  checkEstHours();
  if(document.getElementById('tParentDateHint')) applySubDateRange();
}
function checkEstHours(){
  const el=document.getElementById('tEst'); if(!el) return;
  const v=parseFloat(el.value), d=planDays(), mx=estMax();
  el.classList.toggle('invalid', !!el.value && (!isNaN(v) && (v<0.5 || v>mx)));
  const hint=document.getElementById('tEstHint'); if(!hint) return;
  const base = hint.dataset.base || estHintBase();
  if(!isNaN(v) && v>0 && d>0 && v>d*8)
    hint.innerHTML = base + ' <span style="color:var(--warn,#d97706)">⚠ 要好好休息，不要这么拼命！</span>';
  else hint.innerHTML = base;
}
function openTaskForm(id,parentId,preReqId,preset,onSaved){
  const t=id?state.tasks.find(x=>x.id===id):null;
  const init=t||preset||{};
  const parent=t?.parentId?state.tasks.find(x=>x.id===t.parentId):(parentId?state.tasks.find(x=>x.id===parentId):null);
  const isSub=!!parent;
  modalAttachments=(t?.attachments||[]).map(a=>({...a}));
  // 需求下拉：列出所有需求（含已完成），并显示状态
  const reqOpts='<option value="">无</option>'+state.requirements.map(r=>`<option value="${r.id}" ${(t?t.requirementId:preReqId)===r.id?'selected':''}>${esc(r.title)} [${esc(reqStatusName(r.status||'todo'))}]（${fmtD(r.planStart)} ~ ${fmtD(r.planEnd)}）</option>`).join('');
  // 所属主任务下拉（仅编辑子任务时显示）：与上方需求下拉同格式，列出全部主任务（含已完成），因子任务必须挂靠故不含“无”
  const parentOpts=state.tasks.filter(x=>!x.parentId && x.id!==t?.id).map(m=>`<option value="${m.id}" ${(t?t.parentId:parent?.id)===m.id?'selected':''}>${esc(m.title)} [${esc(taskStatusName(m.status||'todo'))}]（${fmtD(m.planStart)} ~ ${fmtD(m.planEnd)}）</option>`).join('');
  const aiBtns=can('ai','view')?`<div class="ai-inline-bar"><button type="button" class="ghost2 sm" onclick="aiPolishField('tContent','tContent')">✍️ AI 润色内容</button></div>`:'';
  const autoTags=autoExtractTags((init.title||'')+' '+(init.content||''));
  const initTags=init.tags!==undefined?init.tags:autoTags;
  const body=`${isSub?(t?`<label>所属主任务<select id="tParent" onchange="onTaskParentChange()">${parentOpts}</select></label>`:`<div class="hint">所属主任务：${esc(parent.title)}</div>`):''}${isSub?`<div class="hint" id="tParentDateHint" data-parent="${esc(parent.id)}" style="display:none"></div>`:''}
    <label>任务标题 *<input type="text" id="tTitle" value="${esc(init.title||'')}" placeholder="请输入任务标题" oninput="tagEditorAuto('taskTagEd');checkTitleDup('task','tTitle','${t?.id||''}')"></label><div id="tTitleDup" class="dup-tip"></div>
    <label>任务内容<textarea id="tContent" rows="3" placeholder="任务详细描述" oninput="tagEditorAuto('taskTagEd')">${esc(init.content||'')}</textarea></label>
    ${aiBtns}
    <label>任务标签（自动从标题与内容提取，可修改，最多 5 个；不填写则不显示）</label>
    ${tagEditorHtml('taskTagEd', initTags, autoTags, ['tTitle','tContent'])}
    ${isSub?'':`<label>所属需求（可选，已完成需求亦可关联）<select id="tReq" onchange="onTaskReqChange()">${reqOpts}</select></label>`}
    <div class="hint" id="tReqDateHint" style="display:none"></div>
    <div class="row2"><label>计划开始 *<input type="date" class="dp-native" data-dp-hide-car="1" id="tPlanStart" value="${t?.planStart||''}" onchange="onTaskPlanChange()"></label><label>计划结束 *<input type="date" class="dp-native" data-dp-hide-car="1" id="tPlanEnd" value="${t?.planEnd||''}" onchange="onTaskPlanChange()"></label></div>
    <div class="row2"><label>预计工时 (h) *<input type="number" id="tEst" min="0.5" step="0.5" value="${t?.estHours??''}" oninput="checkEstHours()" onchange="checkEstHours()"></label>
      <label>状态<select id="tStatus" onchange="onTaskStatusChange(this)">${taskStatusCodes().map(s=>`<option value="${s}" ${(t?.status||'todo')===s?'selected':''}>${esc(taskStatusName(s))}</option>`).join('')}</select></label></div>
    <div class="hint" id="tEstHint">工时需 ≥ 0.5h，且不超过计划天数 × 24h</div>
    <label>进度 <span id="tProgressVal">${t?.progress||0}</span>%<input type="range" id="tProgress" min="0" max="100" step="5" value="${t?.progress||0}" oninput="document.getElementById('tProgressVal').textContent=this.value"></label>
    <label>代码粘贴栏<textarea id="tCode" rows="6" placeholder="粘贴相关代码（可选），完成后可对比">${esc(t?.codeBefore||'')}</textarea></label>
    <label>附件<input type="file" multiple onchange="addFiles(this)"></label><div id="attList" class="atts-box"></div>${can('issue','view')?taskIssueFoldHtml(t):''}`;
  showModal(isSub?(t?'编辑子任务':'新建子任务'):(t?'编辑任务':'新建任务'),body,async()=>{
    const title=document.getElementById('tTitle').value.trim();
    const content=document.getElementById('tContent').value.trim();
    const planStart=document.getElementById('tPlanStart').value;
    const planEnd=document.getElementById('tPlanEnd').value;
    const estRaw=document.getElementById('tEst').value.trim(); const estHours=parseFloat(estRaw);
    let progress=+document.getElementById('tProgress').value; let status=document.getElementById('tStatus').value;
    if(!title)return toast('请填写任务标题','err'); if(findDupTitle('task',title,t?.id))return toast('任务标题已存在，请勿重复创建','err'); if(!planStart)return toast('请填写计划开始日期','err'); if(!planEnd)return toast('请填写计划结束日期','err');
    if(planEnd<planStart)return toast('计划结束日期不能早于计划开始日期','err');
    if(estRaw===''||isNaN(estHours))return toast('请填写预计工时','err');
    if(estHours<0.5)return toast('预计工时不能小于 0.5 小时','err');
    const _days=Math.round((new Date(planEnd+'T00:00:00')-new Date(planStart+'T00:00:00'))/86400000)+1;
    const _estMax=_days*24;
    if(estHours>_estMax)return toast(`预计工时不能超过 ${_days} 天的上限 ${_estMax} 小时（天数 × 24h）`,'err');
    // 编辑子任务时：所属主任务可从下拉改选其他主任务
    const newParent=(isSub&&t)?state.tasks.find(x=>x.id===document.getElementById('tParent')?.value):parent;
    if(isSub&&!newParent) return toast('请选择所属主任务','err');
    // 新建子任务、或编辑子任务改挂到另一个主任务时，子任务时间须落在主任务时间内；不匹配则阻断并提示手动修改
    if(isSub&&(!t||newParent.id!==t.parentId)&&newParent.planStart&&newParent.planEnd
       &&(planStart<newParent.planStart||planEnd>newParent.planEnd))
      return toast(`时间不匹配，无法挂靠：所属主任务「${newParent.title}」时间为 ${fmtD(newParent.planStart)} ~ ${fmtD(newParent.planEnd)}，请先将子任务时间调整到此范围内，再保存挂靠`,'err');
    const newReqId=isSub?(newParent?.requirementId||''):(document.getElementById('tReq')?.value||'');
    // 关联需求时，任务日期必须在需求计划时间段内
    if(newReqId){
      const range=reqDateRange(newReqId);
      if(range && (planStart<range.start || planEnd>range.end))
        return toast(`任务日期须在需求「${range.title}」计划时间内（${fmtD(range.start)} ~ ${fmtD(range.end)}）`,'err');
    }
    if(status==='done')progress=100;
    const old=t; const obj={id:old?.id||uid(),parentId:isSub?(newParent?.id||''):'',requirementId:newReqId,title,content,tags:collectTagEditor('taskTagEd'),planStart,planEnd,estHours,progress,status,codeBefore:document.getElementById('tCode').value,codeAfter:old?.codeAfter||'',attachments:await persistAttachments(),actualStart:old?.actualStart||'',actualEnd:old?.actualEnd||'',actualHours:old?.actualHours||0,completeNote:old?.completeNote||'',completedAt:old?.completedAt||0,createdAt:old?.createdAt||Date.now(),updatedAt:Date.now(),history:old?.history?[...old.history]:[]};
    if(old){ const ch=buildChanges([{label:'标题',from:old.title,to:title},{label:'内容',from:old.content,to:content},{label:'计划开始',from:old.planStart,to:planStart},{label:'计划结束',from:old.planEnd,to:planEnd},{label:'预计工时',from:old.estHours??'',to:estHours},{label:'状态',from:stText(old.status),to:stText(status)},{label:'进度',from:(old.progress||0)+'%',to:progress+'%'},{label:'所属需求',from:state.requirements.find(x=>x.id===old.requirementId)?.title||'无',to:state.requirements.find(x=>x.id===obj.requirementId)?.title||'无'},...(isSub?[{label:'所属主任务',from:state.tasks.find(x=>x.id===old.parentId)?.title||'无',to:newParent?.title||'无'}]:[])]);
      if(ch.length)addHistory(obj,'编辑任务',ch.join('；')); await apiSend('PUT',`/api/tasks/${old.id}${ALL_Q()}`,obj); }
    else{ addHistory(obj,isSub?'创建子任务':'创建任务',`${isSub?'创建子任务':'创建任务'}「${title}」，计划 ${planStart} ~ ${planEnd}，预计 ${estHours}h`); await apiSend('POST','/api/tasks'+ALL_Q(),obj); }
    if(!old){ if(parent)await pushTaskHistory(parent.id,'新增子任务',`新增子任务「${title}」`); if(obj.requirementId)await pushReqHistory(obj.requirementId,'新增任务',`新增任务「${title}」`);}
    else{ if(!isSub&&old.requirementId!==obj.requirementId){const nt=state.requirements.find(r=>r.id===obj.requirementId)?.title||'无'; for(const s of state.tasks.filter(x=>x.parentId===obj.id)){s.requirementId=obj.requirementId;addHistory(s,'所属需求变更',`随主任务变更为「${nt}」`);await apiSend('PUT',`/api/tasks/${s.id}${ALL_Q()}`,s);}}
      if(old.requirementId&&old.requirementId!==obj.requirementId)await pushReqHistory(old.requirementId,'任务移出需求',`任务「${title}」移出`);
      if(obj.requirementId&&old.requirementId!==obj.requirementId)await pushReqHistory(obj.requirementId,'任务加入需求',`任务「${title}」加入`);}
    if(can('issue','view')) await applyTaskIssues(obj.id);   // 勾选关联 / 取消解绑 / 就地新建，一次提交
    closeModal(); await loadData(); syncSavedAttachments(obj);
    if(!old){ state.selectedTask=obj.id; state.view='task'; state.viewMode.task='card'; state.mobDetail=true; }
    render(); scrollToTop();
    if(!old && onSaved) await onSaved(obj);
    if(!old) toast('任务已创建并展示','ok'); else toast('任务已更新','ok');
  });
  renderAttList(); checkTitleDup('task','tTitle',t?.id||'');
  renderTagEditor('taskTagEd');
  onTaskReqChange();  // 编辑/预选需求时立即套用日期限制
  if(isSub) applySubDateRange();  // 子任务日期套用所属主任务时间段
}
// 完成任务弹窗：实际工时提示（超预计提醒但不阻断；上限由提交校验按实际起止天数 × 24h 控制）
function checkActualHours(){
  const el=document.getElementById('cHours'), hint=document.getElementById('cHoursHint'); if(!el||!hint)return;
  const base=hint.dataset.base || hint.textContent.replace(/ <span[^>]*>[\s\S]*?<\/span>/,'');
  hint.dataset.base=base;
  const s=document.getElementById('cStart')?.value, e=document.getElementById('cEnd')?.value;
  const v=parseFloat(el.value), est=parseFloat(hint.dataset.est||0)||0;
  const d1=s?new Date(s+'T00:00:00'):null, d2=e?new Date(e+'T00:00:00'):null;
  const days=(d1&&d2)?Math.round((d2-d1)/86400000)+1:0;
  let extra='';
  if(!isNaN(v)&&v>0&&est>0&&v>est) extra=` <span style="color:var(--warn,#d97706)">⚠ 超出预计 ${(v-est).toFixed(1)}h</span>`;
  if(!isNaN(v)&&days>0&&v>days*24) extra=` <span style="color:var(--danger,#dc2626)">⚠ 超过 ${days} 天上限 ${days*24}h</span>`;
  hint.innerHTML=base+extra;
}
function openComplete(id){
  const t=state.tasks.find(x=>x.id===id); if(!t)return; modalAttachments=(t.attachments||[]).map(a=>({...a}));
  const was=t.status==='done' && !!t.completedAt;
  // 任务完成联动：只提示未处理问题，不阻断、不自动处理
  const openIssues=(state.issues||[]).filter(i=>i.taskId===id && i.status!=='closed').length;
  const issueHint=openIssues?`<div class="hint hint-warn">⚠ 该任务仍有 <b>${openIssues}</b> 条未处理问题，完成后它们保持未处理（仅提示，不阻断；处理请到「问题」板块操作）</div>`:'';
  const body=`<div class="hint">任务：${esc(t.title)}${was?'（重新完成）':''}</div>${issueHint}
    <div class="row2"><label>实际开始 *<input type="date" class="dp-native" data-dp-hide-car="1" id="cStart" value="${t.actualStart||''}" onchange="checkActualHours()"></label><label>实际结束 *<input type="date" class="dp-native" data-dp-hide-car="1" id="cEnd" value="${t.actualEnd||''}" onchange="checkActualHours()"></label></div>
    <label>实际工时 (h) *<input type="number" id="cHours" min="0.1" step="0.1" value="${t.actualHours||''}" oninput="checkActualHours()" onchange="checkActualHours()"></label>
    <div class="hint" id="cHoursHint" data-est="${t.estHours||0}">实际工时需 ≥ 0.1h，且不超过实际起止天数 × 24h${t.estHours?`（预计 ${t.estHours}h）`:''}</div>
    <label>备注<textarea id="cNote" rows="3" placeholder="完成情况说明">${esc(t.completeNote||'')}</textarea></label>
    ${t.codeBefore?`<label>原代码（只读）<textarea id="cCodeBefore" rows="5" readonly>${esc(t.codeBefore)}</textarea></label>`:''}
    <label>完成代码粘贴栏<textarea id="cCode" rows="6" placeholder="粘贴完成后的代码，将自动对比差异">${esc(t.codeAfter||'')}</textarea></label>
    <label>附件<input type="file" multiple onchange="addFiles(this)"></label><div id="attList" class="atts-box"></div>`;
  showModal(was?'重新完成任务':'完成任务',body,async()=>{
    const cStart=document.getElementById('cStart').value,cEnd=document.getElementById('cEnd').value;
    const cHoursRaw=document.getElementById('cHours').value.trim(),cHours=parseFloat(cHoursRaw);
    const note=document.getElementById('cNote').value.trim(),code=document.getElementById('cCode').value;
    if(!cStart)return toast('请填写实际开始日期','err'); if(!cEnd)return toast('请填写实际结束日期','err'); if(cEnd<cStart)return toast('实际结束不能早于实际开始','err');
    if(cHoursRaw===''||isNaN(cHours)||cHours<0.1)return toast('实际工时不能小于 0.1 小时','err');
    const _cDays=Math.round((new Date(cEnd+'T00:00:00')-new Date(cStart+'T00:00:00'))/86400000)+1;
    if(cHours>_cDays*24)return toast(`实际工时不能超过 ${_cDays} 天的上限 ${_cDays*24} 小时（实际起止天数 × 24h）`,'err');
    const obj={...t,actualStart:cStart,actualEnd:cEnd,actualHours:cHours,completeNote:note,codeAfter:code,attachments:await persistAttachments(),status:'done',progress:100,completedAt:Date.now(),updatedAt:Date.now(),history:t.history?[...t.history]:[]};
    const action=was?'重新完成任务':'完成任务'; let detail=`实际 ${cStart} ~ ${cEnd}；${cHours}h`; if(note)detail+=`；备注：${note}`; if(code)detail+='；已填写完成代码';
    addHistory(obj,action,detail); await apiSend('POST',`/api/tasks/${t.id}/complete`,obj);
    if(t.parentId)await pushTaskHistory(t.parentId,'子任务完成',`子任务「${t.title}」${was?'重新完成':'完成'}`);
    if(t.requirementId)await pushReqHistory(t.requirementId,'关联任务完成',`任务「${t.title}」${was?'重新完成':'完成'}`);
    closeModal(); await loadData(); render();
    if(openIssues) toast(`任务已完成，仍有 ${openIssues} 条未处理问题`,'ok');
  });
  renderAttList(); checkActualHours();
}
async function delTask(id){
  const t=state.tasks.find(x=>x.id===id); if(!t)return;
  // 递归收集所有后代（子任务、孙任务…），用于确认弹窗展示
  const descendants=[]; const walk=(pid)=>{ state.tasks.filter(x=>x.parentId===pid&&!descendants.includes(x.id)).forEach(s=>{ descendants.push(s.id); walk(s.id); }); }; walk(id);
  const names=descendants.map(d=>state.tasks.find(x=>x.id===d)?.title||'').filter(Boolean);
  let msg=`确定删除任务「${t.title}」？`;
  if(names.length) msg+=`\n\n该任务下包含 ${names.length} 个子任务，删除后这些子任务会一并删除：\n· `+names.slice(0,12).join('\n· ')+(names.length>12?`\n… 等共 ${names.length} 项`:'');
  if(!confirm(msg))return;
  if(t.parentId)await pushTaskHistory(t.parentId,'删除子任务',`删除子任务「${t.title}」`);
  else if(t.requirementId)await pushReqHistory(t.requirementId,'删除任务',`删除任务「${t.title}」`);
  // 服务端递归逻辑删除（本任务 + 全部后代），附件关联保留
  try{
    const res=await apiDelete(`/api/tasks/${id}?cascade=1`);
    await loadData(); render();
    toast(`任务已删除${res?.deleted?.length>1?`（含 ${res.deleted.length} 项子任务）`:''}`,'ok');
  }catch(e){ toast('删除失败：'+(e.message||'未知错误'),'err'); }
}

/* ================= 问题（独立板块 · 可关联任务/子任务 · 处理） ================= */
const ISSUE_SEVS = ['致命','严重','一般','轻微'];
const ISSUE_SEV_CLS = { '致命':'danger','严重':'warn','一般':'blue','轻微':'gray' };
const ISSUE_ST = { open:['待处理','danger'], doing:['处理中','blue'], closed:['已处理','green'] };
function issueStatusName(code){ return dictName('issue_status', code, ISSUE_ST[code]?ISSUE_ST[code][0]:code); }
function issueSevTag(s){ s = ISSUE_SEVS.indexOf(s)>=0 ? s : '一般'; return `<span class="tag ${ISSUE_SEV_CLS[s]||'gray'}">${esc(s)}</span>`; }
function issueStatusTag(s){ const x = ISSUE_ST[s] || ISSUE_ST.open; return `<span class="tag ${x[1]}">${esc(issueStatusName(s))}</span>`; }
function issueOpenCount(){ return (state.issues||[]).filter(i=>i.status!=='closed').length; }

// 筛选：status 取值 '' 全部 / 'open' 未处理(待处理+处理中) / 'todo' 待处理 / 'doing' 处理中 / 'closed' 已处理
function issueFiltered(){
  const f = state.issueFilters || {};
  const kw = String(f.kw||'').trim().toLowerCase();
  return (state.issues||[]).filter(it=>{
    if(f.status==='open'){ if(it.status==='closed') return false; }
    else if(f.status==='todo'){ if(it.status!=='open') return false; }
    else if(f.status && it.status!==f.status) return false;
    if(f.severity && (it.severity||'一般')!==f.severity) return false;
    if(f.taskId==='__none__'){ if(it.taskId) return false; }
    else if(f.taskId && it.taskId!==f.taskId) return false;
    if(f.assignee==='__none__'){ if(it.assignee) return false; }
    else if(f.assignee && (it.assignee||'')!==f.assignee) return false;
    if(kw && !((it.title||'').toLowerCase().includes(kw) || (it.content||'').toLowerCase().includes(kw))) return false;
    return true;
  });
}
function setIssueFilter(k, v){
  state.issueFilters = state.issueFilters || {};
  state.issueFilters[k] = v;
  state.pages.issue = 1;
  render();
}
function applyIssueKw(){
  const el = document.getElementById('iflKw');
  setIssueFilter('kw', el ? el.value.trim() : '');
}
function resetIssueFilters(){
  state.issueFilters = { status:'', severity:'', taskId:'', assignee:'', kw:'' };
  state.pages.issue = 1;
  render();
}
function gotoIssueList(status){
  if(!can('issue','view')) return toast('无「问题」板块查看权限','err');
  state.issueFilters = { status: status||'', severity:'', taskId:'', assignee:'', kw:'' };
  state.pages.issue = 1;
  state.view = 'issue'; state.mobDetail = false;
  closeDrawerOnMobile(); render(); scrollToTop();
}
function gotoIssuesOfTask(tid){
  if(!can('issue','view')) return toast('无「问题」板块查看权限','err');
  state.issueFilters = { status:'', severity:'', taskId: tid||'', assignee:'', kw:'' };
  state.pages.issue = 1;
  state.view = 'issue'; state.mobDetail = false;
  closeDrawerOnMobile(); render(); scrollToTop();
}
// 任务列表徽标：只统计「直接挂在自身」的问题（后端聚合返回），未处理用琥珀色强调，全部处理转灰
function taskIssueBadge(t){
  const n = +t.issueCount || 0;
  if(!n) return '';
  const o = +t.issueOpenCount || 0;
  const click = can('issue','view') ? ` onclick="event.stopPropagation();gotoIssuesOfTask('${t.id}')" title="查看该任务关联的问题"` : '';
  return o > 0
    ? `<div class="tibadge-row"><span class="tibadge open"${click}><i></i>问题 ${n} · 未处理 ${o}</span></div>`
    : `<div class="tibadge-row"><span class="tibadge done"${click}><i></i>问题 ${n}</span></div>`;
}
// 问题关联的任务 / 子任务展示
function issueTaskCell(it){
  if(!it.taskId) return '<span class="itask none">未关联任务</span>';
  const t = state.tasks.find(x=>x.id===it.taskId);
  if(!t) return '<span class="itask none">原任务已删除</span>';
  if(t.parentId){
    const p = state.tasks.find(x=>x.id===t.parentId);
    return `<span class="itask" title="${esc((p?p.title+' › ':'')+t.title)}">${esc(t.title)}<small>子任务${p?' · '+esc(p.title):''}</small></span>`;
  }
  return `<span class="itask" title="${esc(t.title)}">${esc(t.title)}<small>主任务</small></span>`;
}
// 任务下拉选项（问题表单 / 列表筛选共用）：主任务后紧跟其子任务，缩进显示
function issueTaskOptions(sel){
  let html = '';
  const mains = state.tasks.filter(t=>!t.parentId).sort(byLatestSave);
  mains.forEach(m=>{
    html += `<option value="${m.id}" ${sel===m.id?'selected':''}>${esc(m.title)}</option>`;
    state.tasks.filter(t=>t.parentId===m.id).sort(byLatestSave).forEach(s=>{
      html += `<option value="${s.id}" ${sel===s.id?'selected':''}>　› 子任务：${esc(s.title)}（${esc(m.title)}）</option>`;
    });
  });
  return html;
}
function issueRowHtml(it){
  const closed = it.status==='closed';
  const ops = [];
  if(can('issue','edit')) ops.push(`<button class="ghost2 sm" onclick="openIssueForm('${it.id}')">编辑</button>`);
  if(can('issue','close')){
    if(closed) ops.push(`<button class="ghost2 sm" onclick="reopenIssue('${it.id}')">重新打开</button>`);
    else ops.push(`<button class="primary sm" onclick="openIssueClose('${it.id}')">处理</button>`);
  }
  if(can('issue','delete')) ops.push(`<button class="ghost2 sm" onclick="delIssue('${it.id}')">删除</button>`);
  const brief = String(it.content||'').replace(/\s+/g,' ').trim();
  const who = it.assignee ? `处理人：${esc(it.assignee)}` : '未指派';
  return `<div class="issue-row">
    <div class="ir-sev">${issueSevTag(it.severity)}</div>
    <div class="ir-main">
      <div class="ir-title">${esc(it.title)}</div>
      <div class="ir-meta">${brief?esc(brief.slice(0,80))+' · ':''}${fmtDT(it.updatedAt)} · ${who}${closed&&it.resolvedBy?` · 由 ${esc(it.resolvedBy)} 处理`:''}</div>
    </div>
    <div class="ir-task">${issueTaskCell(it)}</div>
    <div class="ir-st">${issueStatusTag(it.status)}</div>
    <div class="ir-ops">${ops.join('')}</div>
  </div>`;
}
function renderIssues(){
  if(!state.issuesLoaded){
    $('#view').innerHTML = pageHead('问题','') + '<div class="empty">加载中…</div>';
    loadData().then(render).catch(e=>toast(e.message,'err'));
    return;
  }
  const all = state.issues || [];
  const f = state.issueFilters || {status:'',severity:'',taskId:'',kw:''};
  const list = issueFiltered();
  const pg = pageSlice('issue', list.length);
  const items = list.slice(pg.start, pg.end);
  const nAll = all.length, nOpen = issueOpenCount();
  const nTodo = all.filter(i=>i.status==='open').length;
  const nDoing = all.filter(i=>i.status==='doing').length;
  const nClosed = all.filter(i=>i.status==='closed').length;
  const newBtn = can('issue','create') ? `<button class="primary sm" onclick="openIssueForm()">+ 新建问题</button>` : '';
  const tab = (k,l,n)=>`<button class="iseg-btn ${f.status===k?'active':''}" onclick="setIssueFilter('status','${k}')">${l} <em>${n}</em></button>`;
  const sevOpts = [''].concat(ISSUE_SEVS).map(s=>`<option value="${s}" ${f.severity===s?'selected':''}>${s||'全部级别'}</option>`).join('');
  const taskOpts = `<option value="">全部任务</option><option value="__none__" ${f.taskId==='__none__'?'selected':''}>未关联任务</option>${issueTaskOptions(f.taskId)}`;
  const asgNames = (state.assigneeNames||[]).slice();
  (all||[]).forEach(i=>{ if(i.assignee && asgNames.indexOf(i.assignee)<0) asgNames.push(i.assignee); });
  const asgOpts = `<option value="">全部处理人</option><option value="__none__" ${f.assignee==='__none__'?'selected':''}>未指派</option>${asgNames.map(n=>`<option value="${esc(n)}" ${f.assignee===n?'selected':''}>${esc(n)}</option>`).join('')}`;
  const body = items.length ? `<div class="issue-list">${items.map(issueRowHtml).join('')}</div>`
    : `<div class="empty">${all.length?'没有符合筛选条件的问题':'还没有问题，遇到问题随时记一条'}</div>`;
  $('#view').innerHTML = pageHead('问题', newBtn, null, null, '独立记录问题，可关联任务或子任务；处理须填写解决说明') + `
    <div class="issue-toolbar">
      <div class="iseg">${tab('','全部',nAll)}${tab('open','未处理',nOpen)}${tab('todo',issueStatusName('open'),nTodo)}${tab('doing',issueStatusName('doing'),nDoing)}${tab('closed',issueStatusName('closed'),nClosed)}</div>
      <select id="iflSev" onchange="setIssueFilter('severity',this.value)">${sevOpts}</select>
      <select id="iflTask" onchange="setIssueFilter('taskId',this.value)">${taskOpts}</select>
      <select id="iflAssignee" onchange="setIssueFilter('assignee',this.value)">${asgOpts}</select>
      <span class="ifl-search"><input type="text" id="iflKw" value="${esc(f.kw||'')}" placeholder="搜索标题 / 描述，回车查询" onkeydown="if(event.key==='Enter'){applyIssueKw()}"><button class="ghost2 sm" onclick="applyIssueKw()">查询</button></span>
      <button class="ghost2 sm" onclick="resetIssueFilters()">重置</button>
    </div>
    ${body}${pagerHtml(pg)}`;
}
/* ---------- 问题弹窗：处理人可搜索下拉 ---------- */
function asgCandidates(extra){
  const names=(state.assigneeNames||[]).slice();
  if(extra && names.indexOf(extra)<0) names.push(extra);
  return [''].concat(names);
}
function openAsgPop(){
  const inp=document.getElementById('isAssignee'); if(!inp) return;
  renderAsgPop(asgCandidates(inp.dataset.extra||''), inp.value);
}
function renderAsgPop(list, current){
  const pop=document.getElementById('asgPop'); if(!pop) return;
  const arr=list||asgCandidates('');
  pop.innerHTML = arr.length
    ? arr.map(n=>`<div class="asg-opt ${n===current?'sel':''}" data-val="${esc(n)}" onmousedown="event.preventDefault();pickAsg(this.dataset.val)">${n?esc(n):'未指派'}<small>${n?'成员':'不指派任何人'}</small></div>`).join('')
    : '<div class="asg-empty">没有匹配的成员</div>';
}
function filterAsgPop(){
  const inp=document.getElementById('isAssignee'); if(!inp) return;
  const kw=(inp.value||'').trim().toLowerCase();
  const arr=asgCandidates(inp.dataset.extra||'').filter(n=> !n ? (!kw||'未指派'.indexOf(kw)>=0) : (!kw||n.toLowerCase().indexOf(kw)>=0));
  renderAsgPop(arr, null);
}
function pickAsg(v){
  const inp=document.getElementById('isAssignee'); if(!inp) return;
  inp.value=v; const pop=document.getElementById('asgPop'); if(pop) pop.innerHTML='';
}
function asgKey(e){
  const pop=document.getElementById('asgPop');
  if(e.key==='Escape'){ if(pop) pop.innerHTML=''; }
  else if(e.key==='Enter' && pop){ e.preventDefault(); const f=pop.querySelector('.asg-opt'); if(f) pickAsg(f.dataset.val); }
}
document.addEventListener('click', (e)=>{
  const c=document.getElementById('asgCombo');
  if(c && !c.contains(e.target)){ const p=document.getElementById('asgPop'); if(p) p.innerHTML=''; }
});

function openIssueForm(id, preset){
  const it = id ? state.issues.find(x=>x.id===id) : null;
  const init = it || preset || {};
  const sev = ISSUE_SEVS.indexOf(init.severity)>=0 ? init.severity : '一般';
  const extraAssignee = init.assignee || '';
  const body = `
    <label>问题标题 *<input type="text" id="isTitle" value="${esc(init.title||'')}" placeholder="一句话描述问题"></label>
    <label>问题描述<textarea id="isContent" rows="4" placeholder="复现步骤、期望结果（可选）">${esc(init.content||'')}</textarea></label>
    <div class="row2">
      <label>严重级别<select id="isSev">${ISSUE_SEVS.map(s=>`<option value="${s}" ${s===sev?'selected':''}>${s}</option>`).join('')}</select></label>
      <label>处理人（可选）<div class="asg-combo" id="asgCombo"><input type="text" id="isAssignee" class="asg-in" value="${esc(init.assignee||'')}" data-extra="${esc(extraAssignee)}" placeholder="搜索或选择处理人" autocomplete="off" onfocus="openAsgPop()" oninput="filterAsgPop()" onkeydown="asgKey(event)"><span class="asg-ico">▾</span><div class="asg-pop" id="asgPop"></div></div></label>
    </div>
    <label>关联任务 / 子任务（可选，一条问题只关联一个）<select id="isTask"><option value="">不关联</option>${issueTaskOptions(it?it.taskId:(preset&&preset.taskId)||'')}</select></label>
    ${it&&it.status==='closed'?`<div class="hint">该问题已处理（${esc(it.resolvedBy||'')} · ${fmtDT(it.resolvedAt)}）${it.closeNote?`<br>解决说明：${esc(it.closeNote)}`:''}<br>如需继续跟进，请在列表里「重新打开」。</div>`:''}
    ${it?`<div class="ihist-t">操作记录（${(it.history||[]).length}）</div><div class="ihist">${(it.history||[]).slice(-5).reverse().map(h=>`<div class="ih-row"><span>${fmtFull(h.time)}</span> ${esc(h.action)}${h.detail?'：'+esc(h.detail):''}</div>`).join('')||'<span class="faint">暂无</span>'}</div>`:''}`;
  showModal(it?'编辑问题':'新建问题', body, async ()=>{
    const title = (document.getElementById('isTitle').value||'').trim();
    if(!title) return toast('请填写问题标题','err');
    const content = document.getElementById('isContent').value;
    const severity = document.getElementById('isSev').value;
    const assignee = (document.getElementById('isAssignee').value||'').trim();
    const taskId = document.getElementById('isTask').value;
    const old = it;
    const obj = { id: old?.id||uid(), ownerId: old?.ownerId||(state.user&&state.user.id)||'', title, content, severity,
      status: old?.status||'open', taskId, assignee, resolvedBy: old?.resolvedBy||'', resolvedAt: old?.resolvedAt||0,
      closeNote: old?.closeNote||'', reopenCount: old?.reopenCount||0, createdAt: old?.createdAt||Date.now(),
      updatedAt: Date.now(), attachments: old?.attachments||[], history: old&&old.history?[...old.history]:[] };
    const tname = tid => { const t = state.tasks.find(x=>x.id===tid); return t?t.title:'未关联'; };
    try{
      if(old){
        const ch = buildChanges([{label:'标题',from:old.title,to:title},{label:'描述',from:old.content,to:content},
          {label:'级别',from:old.severity,to:severity},{label:'处理人',from:old.assignee||'未指派',to:assignee||'未指派'},
          {label:'关联任务',from:tname(old.taskId),to:tname(taskId)}]);
        if(ch.length) addHistory(obj,'编辑问题',ch.join('；'));
        await apiSend('PUT','/api/issues/'+old.id,obj);
      }else{
        addHistory(obj,'新建问题',`新建问题「${title}」，级别 ${severity}${taskId?`，关联任务「${tname(taskId)}」`:''}`);
        await apiSend('POST','/api/issues',obj);
      }
    }catch(e){ return toast(e.message,'err'); }
    closeModal(); await loadData(); render(); toast(old?'问题已更新':'问题已创建','ok');
  }, false, it?'保存':'创建');
}
function openIssueClose(id){
  const it = state.issues.find(x=>x.id===id); if(!it) return;
  const body = `<div class="hint"><b>${esc(it.title)}</b><br>级别 ${esc(it.severity)} · 当前${issueStatusName(it.status)}${it.assignee?' · 处理人 '+esc(it.assignee):''}</div>
    <label>解决说明 *<textarea id="icNote" rows="4" placeholder="写清怎么解决的，至少 2 个字"></textarea></label>
    <div class="hint">标记后状态变为「已处理」，记录处理人与时间；之后可在列表里「重新打开」。关联任务可继续推进。</div>`;
  showModal('问题处理', body, async ()=>{
    const note = (document.getElementById('icNote').value||'').trim();
    if(note.length<2) return toast('请填写解决说明（至少 2 个字）','err');
    try{ await apiSend('POST',`/api/issues/${id}/close`,{note}); }
    catch(e){ return toast(e.message,'err'); }
    closeModal(); await loadData(); render(); toast('问题已处理','ok');
  }, false, '确认处理');
}
async function reopenIssue(id){
  if(!confirm('重新打开该问题？将回到「待处理」并清空处理信息（历史记录保留）。')) return;
  try{ await apiSend('POST',`/api/issues/${id}/reopen`,{}); }catch(e){ return toast(e.message,'err'); }
  await loadData(); render(); toast('问题已重新打开','ok');
}
async function delIssue(id){
  const it = state.issues.find(x=>x.id===id); if(!it) return;
  if(!confirm(`确定删除问题「${it.title}」？`)) return;
  try{ await apiDelete('/api/issues/'+id); }catch(e){ return toast('删除失败：'+(e.message||'未知错误'),'err'); }
  await loadData(); render(); toast('问题已删除','ok');
}

/* ---------- 任务 / 子任务弹窗：「关联问题」折叠小节 ---------- */
function taskIssueFoldHtml(t){
  const sel = new Set(t ? (state.issues||[]).filter(i=>i.taskId===t.id).map(i=>i.id) : []);
  state.tIssue = { sel, news: [], taskId: t?t.id:null, origIds: Array.from(sel) };
  return `<div class="tifold" id="tIssueFold">
    <button type="button" class="tifold-h" onclick="toggleTaskIssueFold()"><span class="caret" id="tIssueCaret">▸</span><span>关联问题</span><span id="tIssueBadge">${tIssueBadgeHtml()}</span><span class="tifold-tip">可选，是否为本任务添加问题</span></button>
    <div class="tifold-b" id="tIssueBody" hidden></div>
  </div>`;
}
function tIssueBadgeHtml(){
  const st = state.tIssue; if(!st) return '';
  const linked = (state.issues||[]).filter(i=>st.sel.has(i.id));
  const n = linked.length + st.news.length;
  if(!n) return '<span class="tibadge zero">未关联</span>';
  const open = linked.filter(i=>i.status!=='closed').length + st.news.length;
  return open>0 ? `<span class="tibadge open"><i></i>问题 ${n} · 未处理 ${open}</span>` : `<span class="tibadge done"><i></i>问题 ${n}</span>`;
}
function updateTaskIssueBadge(){ const el=document.getElementById('tIssueBadge'); if(el) el.innerHTML=tIssueBadgeHtml(); }
function toggleTaskIssueFold(){
  const body=document.getElementById('tIssueBody'), caret=document.getElementById('tIssueCaret');
  if(!body) return;
  const open = body.hidden;
  body.hidden = !open;
  if(caret) caret.textContent = open ? '▾' : '▸';
  if(open) renderTaskIssueBody();
}
function renderTaskIssueBody(){
  const st=state.tIssue, box=document.getElementById('tIssueBody'); if(!st||!box) return;
  const canLink=can('issue','edit'), canNew=can('issue','create');
  // 候选：已关联本任务的 + 尚未关联任何任务的 + 已勾选的（勾选后不会从列表里消失）
  const cands=(state.issues||[]).filter(i=> i.taskId===st.taskId || !i.taskId || st.sel.has(i.id))
    .sort((a,b)=>((st.sel.has(b.id)?1:0)-(st.sel.has(a.id)?1:0)) || ((b.updatedAt||0)-(a.updatedAt||0)));  // 已关联的排前面，便于核对
  const rows=cands.map(i=>{
    const checked=st.sel.has(i.id);
    return `<label class="tipick"><input type="checkbox" ${checked?'checked':''} ${canLink?'':'disabled'} onchange="toggleTaskIssuePick('${i.id}',this.checked)">${issueSevTag(i.severity)}<span class="tt">${esc(i.title)}</span>${issueStatusTag(i.status)}</label>`;
  }).join('') || '<div class="tihint">暂无可关联的问题，可在下方直接新建。</div>';
  const news=st.news.map(n=>`<div class="tipick new"><span class="tag ${ISSUE_SEV_CLS[n.severity]||'gray'}">${esc(n.severity)}</span><span class="tt">${esc(n.title)}</span><span class="tinew-state">待创建</span><button type="button" class="tix" title="移除" onclick="removeTaskNewIssue('${n.tmpId}')">×</button></div>`).join('');
  box.innerHTML = `${rows}${news}
    ${canNew?`<div class="tinew-row"><input type="text" id="tiNewTitle" placeholder="新问题标题" onkeydown="if(event.key==='Enter'){event.preventDefault();addTaskNewIssue()}"><select id="tiNewSev">${ISSUE_SEVS.map(s=>`<option value="${s}">${s}</option>`).join('')}</select><button type="button" class="tiadd" onclick="addTaskNewIssue()">＋ 新建并关联</button></div>`:''}
    <div class="tihint">勾选 = 关联到本任务；取消勾选 = 解绑（问题不删，回到未关联）；新建的问题在保存任务时一并创建。</div>`;
}
function toggleTaskIssuePick(id,on){ const st=state.tIssue; if(!st) return; if(on) st.sel.add(id); else st.sel.delete(id); updateTaskIssueBadge(); }
function addTaskNewIssue(){
  const inp=document.getElementById('tiNewTitle'); if(!inp) return;
  const title=(inp.value||'').trim(); if(!title) return toast('请填写新问题标题','err');
  const sevEl=document.getElementById('tiNewSev');
  const sev=(sevEl&&sevEl.value)||'一般';
  state.tIssue.news.push({tmpId: uid(), title, severity: sev});
  renderTaskIssueBody(); updateTaskIssueBadge();
}
function removeTaskNewIssue(tmpId){ const st=state.tIssue; if(!st) return; st.news=st.news.filter(n=>n.tmpId!==tmpId); renderTaskIssueBody(); updateTaskIssueBadge(); }
// 保存任务后把 勾选关联 / 取消解绑 / 就地新建 一次提交（任务已保存成功，此处失败只提示不阻断）
async function applyTaskIssues(taskId){
  const st=state.tIssue; if(!st) return;
  const sel=Array.from(st.sel), orig=st.origIds||[];
  const linkIds=sel.filter(id=>orig.indexOf(id)<0);
  const unlinkIds=orig.filter(id=>sel.indexOf(id)<0);
  const newIssues=st.news.map(n=>({title:n.title, severity:n.severity}));
  if(!linkIds.length && !unlinkIds.length && !newIssues.length){ state.tIssue=null; return; }
  try{
    await apiSend('POST','/api/issues/apply-task',{taskId, linkIds, unlinkIds, newIssues});
  }catch(e){
    toast('任务已保存，但关联问题处理失败：'+(e.message||'未知错误'),'err');
  }
  state.tIssue=null;
}

/* ---------- 首页「未处理问题」小卡（方案 A：待办提示下方） ---------- */
function homeIssueCardHtml(){
  if(!can('issue','view')) return '';
  const all = state.issues || [];
  const open = all.filter(i=>i.status!=='closed');
  const closedN = all.filter(i=>i.status==='closed').length;
  if(!open.length){
    return `<div class="hcard ok" onclick="gotoIssueList('closed')" title="查看问题列表">
      <div class="hch"><span class="hic">✓</span>未处理问题<span class="hcnt zero">0</span><span class="hlnk">查看全部 →</span></div>
      <div class="hfoot">当前没有未处理的问题${closedN?`，已处理 ${closedN} 条`:''}</div></div>`;
  }
  const rank = { '致命':0, '严重':1, '一般':2, '轻微':3 };
  const sorted = open.slice().sort((a,b)=>((rank[a.severity]??9)-(rank[b.severity]??9)) || ((b.updatedAt||0)-(a.updatedAt||0)));
  const cnt = {}; open.forEach(i=>{ const s=i.severity||'一般'; cnt[s]=(cnt[s]||0)+1; });
  const segs = ISSUE_SEVS.filter(s=>cnt[s]).map(s=>`<span class="tag ${ISSUE_SEV_CLS[s]}">${s} ${cnt[s]}</span>`).join('');
  const canEdit = can('issue','edit');
  const top = sorted.slice(0,3).map(i=>`<div class="hsrow"${canEdit?` onclick="event.stopPropagation();openIssueForm('${i.id}')" title="点击查看 / 编辑该问题"`:''}><span class="tag ${ISSUE_SEV_CLS[i.severity]||'gray'}">${esc(i.severity||'一般')}</span><span class="ht">${esc(i.title)}</span></div>`).join('');
  const more = open.length>3
    ? `<div class="hfoot">还有 ${open.length-3} 条未处理 · 点击查看全部</div>`
    : `<div class="hfoot">点击查看全部 ${open.length} 条未处理</div>`;
  return `<div class="hcard" onclick="gotoIssueList('open')" title="查看未处理问题">
    <div class="hch"><span class="hic">!</span>未处理问题<span class="hcnt">${open.length}</span><span class="hlnk">查看全部 →</span></div>
    <div class="hsevs">${segs}</div>${top}${more}</div>`;
}

/* ================= 设置 ================= */
function renderSetting(){
  const isAdmin=state.user.role==='admin';
  // 新增设置子板块请追加在「审计日志」之前，保证审计日志始终排在最后
  const tabs=[{t:'account',l:'账户管理'}]; if(isAdmin) tabs.push({t:'perm',l:'功能权限'});
  tabs.push({t:'migrate',l:'数据与安全'}); if(isAdmin) tabs.push({t:'appearance',l:'外观'});
  if(isAdmin) tabs.push({t:'aiconfig',l:'AI 设置'});
  // 普通成员可见的 AI 使用记录入口
  if(!isAdmin && can('ai','usage')) tabs.push({t:'aiusage',l:'AI 用量'});
  // 关于系统固定排在「审计日志」之前（审计日志始终最后）；所有可进入设置页的账户都可见
  tabs.push({t:'about',l:'关于系统'+(updateDot()?'<span class="tab-dot"></span>':'')});
  if(isAdmin) tabs.push({t:'audit',l:'审计日志'}); // 固定最后
  if(state.subtab==='perm'&&!isAdmin)state.subtab='account';
  if(state.subtab==='dict'&&!isAdmin)state.subtab='account';
  if(state.subtab==='audit'&&!isAdmin)state.subtab='account';
  if(state.subtab==='aiconfig'&&!isAdmin)state.subtab='account';
  const head=pageHead('设置','');
  const tabBar=`<div class="tabs">${tabs.map(x=>`<button class="tab ${state.subtab===x.t?'active':''}" onclick="subClick('${x.t}')">${x.l}</button>`).join('')}</div>`;
  let body='';
  if(state.subtab==='account')body=accountHtml();
  else if(state.subtab==='perm')body=permHtml();
  else if(state.subtab==='dict')body=dictHtml();
  else if(state.subtab==='migrate')body=migrateHtml();
  else if(state.subtab==='appearance')body=appearanceHtml();
  else if(state.subtab==='audit')body=auditHtml();
  else if(state.subtab==='aiconfig')body=aiConfigHtml();
  else if(state.subtab==='aiusage')body=aiUsageHtml();
  else if(state.subtab==='about')body=aboutHtml();
  $('#view').innerHTML=head+tabBar+`<div class="detail" style="max-width:980px">${body}</div>`;
}
function lazySetting(){
  if(state.subtab==='perm'&&state.user.role==='admin')loadPerm();
  else if(state.subtab==='dict'&&state.user.role==='admin')loadDict();
  else if(state.subtab==='migrate'){
    if(state.user.role==='admin') loadBackup();
    loadSecurity(); // 登录设备板块在 loadSecurity 渲染完成后由 loadMySessions 填充
  }
  else if(state.subtab==='appearance'&&state.user.role==='admin')loadAppearance();
  else if(state.subtab==='audit'&&state.user.role==='admin')loadAudit();
  else if(state.subtab==='account'){ if(state.user.role==='admin') loadMembers(); }
  else if(state.subtab==='aiconfig'&&state.user.role==='admin')loadAiConfig();
  else if(state.subtab==='aiusage')loadAiUsage();
  else if(state.subtab==='about')loadAbout();
}

/* ================= 系统版本与更新检查（设置 → 关于系统） ================= */
function ignoredUpdateVersion(){
  try{ return state.ignoredVersion || localStorage.getItem('tf_ignore_version') || ''; }
  catch(e){ return state.ignoredVersion || ''; }
}
// 有新版本且未忽略时返回 true；红点与登录提示仅管理员可见
function updateDot(){
  const info = state.versionInfo, u = info && info.update;
  if(!info || !u || !u.hasUpdate || !u.latest) return false;
  if(state.user && state.user.role !== 'admin') return false;
  if(ignoredUpdateVersion() === u.latest) return false;
  return true;
}
async function loadVersionInfo(){
  try{
    const info = await apiGet('/api/system/version');
    state.versionInfo = info;
    renderNav();
    if(state.view === 'setting' && state.subtab === 'about') render();
    maybeNotifyUpdate(info);
  }catch(e){ /* 版本信息加载失败静默，不影响使用 */ }
}
function maybeNotifyUpdate(info){
  const u = info && info.update;
  if(!u || !u.hasUpdate || !u.latest) return;
  if(state.user && state.user.role !== 'admin') return;
  if(ignoredUpdateVersion() === u.latest) return;
  try{ if(sessionStorage.getItem('tf_update_toasted') === u.latest) return; }catch(e){}
  // 等其它 toast（如「欢迎回来」）消失后再提示，避免互相覆盖
  let tries = 0;
  const fire = () => {
    const el = document.getElementById('toast');
    if(el && el.classList.contains('show') && tries < 6){ tries++; setTimeout(fire, 800); return; }
    try{ sessionStorage.setItem('tf_update_toasted', u.latest); }catch(e){}
    toast('发现新版本 ' + u.latest + '，可前往「设置 → 关于系统」查看','ok');
  };
  setTimeout(fire, 1200);
}
function runtimeName(r){ return r==='docker' ? 'Docker 容器' : (r==='binary' ? '单文件二进制（onefile）' : '源码运行'); }
function aboutHtml(){
  return `<div id="aboutBox">${state.versionInfo ? aboutBodyHtml(state.versionInfo) : '<div class="empty">加载中…</div>'}</div>`;
}
function renderAboutNow(){
  const box = document.getElementById('aboutBox');
  if(box) box.innerHTML = state.versionInfo ? aboutBodyHtml(state.versionInfo) : '<div class="empty">加载中…</div>';
}
function aboutBodyHtml(info){
  const upd = info.update || {};
  const cur = String(info.version || '');
  const latest = String(upd.latest || '');
  const has = !!upd.hasUpdate;
  const checking = !!state.versionChecking;
  const ignored = !!latest && ignoredUpdateVersion() === latest;
  const isAdmin = !!(state.user && state.user.role === 'admin');
  const lastCheck = upd.lastCheck ? fmtDT(upd.lastCheck) : '从未检查';
  const envTxt = [info.os, info.arch].filter(Boolean).join(' ').trim();
  const verClean = latest.replace(/^v/, '');
  const sub = `项目任务管理系统` + (info.gitSha ? ` · 提交 <span class="mono">${esc(String(info.gitSha).slice(0,7))}</span>` : '');
  const grid = `<div class="vgrid">
      <div class="vcell"><div class="k">当前版本</div><div class="v mono">v${esc(cur)}</div></div>
      <div class="vcell"><div class="k">运行方式</div><div class="v">${esc(runtimeName(info.runtime))}</div></div>
      <div class="vcell"><div class="k">运行环境</div><div class="v">${esc(envTxt)}${envTxt?' · ':''}Python ${esc(info.python||'')}</div></div>
      <div class="vcell"><div class="k">构建时间</div><div class="v mono">${esc(info.buildTime||'—')}</div></div>
      <div class="vcell"><div class="k">数据目录</div><div class="v mono">${esc(info.dataDir||'—')}</div></div>
      <div class="vcell"><div class="k">配置文件</div><div class="v mono">${esc(info.confPath||'—')}</div></div>
    </div>`;

  let stateHtml = '';
  if(checking){
    stateHtml = `<div class="ustate"><span class="ico new">…</span><div><div class="utitle">正在检查更新…</div>
      <div class="usub">上次检查：${esc(lastCheck)} · 更新源 GitHub Releases</div></div></div>`;
  } else if(upd.error){
    stateHtml = `<div class="ustate"><span class="ico err">!</span><div><div class="utitle">无法检查更新</div>
      <div class="usub">${esc(upd.error)} · 上次尝试：${esc(lastCheck)}</div></div></div>
      <div class="vnote">请检查服务器网络或代理设置；内网离线环境可关闭「自动检查更新」，不影响系统正常使用。也可手动前往 GitHub Releases 页面查看最新版本。</div>`;
  } else if(!upd.lastCheck){
    stateHtml = `<div class="ustate"><span class="ico new">?</span><div><div class="utitle">尚未检查更新</div>
      <div class="usub">点击「检查更新」获取最新版本信息 · 更新源 GitHub Releases</div></div></div>`;
  } else if(has){
    const notes = String(upd.notes||'').split('\n').map(x=>x.trim()).filter(Boolean).slice(0,6);
    stateHtml = `<div class="ustate"><span class="ico new">⬆</span><div><div class="utitle">发现新版本 <span class="tag blue">v${esc(verClean)}</span> <span class="tag gray">当前 v${esc(cur)}</span>${ignored?' <span class="tag gray">已忽略提示</span>':''}</div>
      <div class="usub">${upd.publishedAt?`发布时间：${esc(String(upd.publishedAt).slice(0,10))} · `:''}检查时间：${esc(lastCheck)} · 更新源 GitHub Releases</div></div></div>
      ${notes.length?`<ul class="updlist">${notes.map(n=>`<li>${esc(n.replace(/^[-*#\s]+/,''))}</li>`).join('')}</ul>`:''}`;
  } else {
    stateHtml = `<div class="ustate"><span class="ico ok">✓</span><div><div class="utitle">当前已是最新版本</div>
      <div class="usub">上次检查：${esc(lastCheck)} · 更新源 GitHub Releases</div></div></div>`;
  }

  let cmdHtml = '';
  if(has && info.runtime === 'docker' && !upd.error){
    cmdHtml = `<div class="cmdbox"><span class="cmt"># 拉取新版本镜像（Docker Hub / GHCR 二选一）</span>
docker pull idea-jk/taskflow:${esc(verClean)}
docker pull ghcr.io/idea-jk/taskflow:${esc(verClean)}
<span class="cmt"># 重建容器（数据在 /app/data 卷，不会丢失）</span>
docker compose up -d</div>`;
  }

  const checkBtn = `<button class="primary sm" onclick="checkUpdate()" ${checking?'disabled':''}>${checking?'检查中…':'⟳ 检查更新'}</button>`;
  const releasesBtn = `<button class="ghost2 sm" onclick="openReleases()">${has?'查看 Releases':'查看历史版本'}</button>`;
  let acts;
  if(has && !upd.error){
    acts = (info.runtime === 'docker'
        ? `<button class="primary sm" onclick="copyUpgradeCmd()">复制升级命令</button>`
        : `<button class="primary sm" onclick="openReleases()">前往下载（GitHub Releases）</button>`)
      + releasesBtn
      + (ignored ? `<button class="ghost2 sm" onclick="unignoreVersion()">恢复提醒</button>`
                 : `<button class="ghost2 sm" onclick="ignoreVersion()">忽略此版本</button>`)
      + checkBtn;
  } else {
    acts = checkBtn + releasesBtn;
  }

  const swOn = info.autoCheck !== false;
  const sw = `<div class="sw-list" style="margin-top:14px">
      <div class="sw-row">
        <div class="sw-lbl">自动检查更新
          <small>服务启动后自动检查一次，之后每 24 小时检查；发现新版本时在侧栏「设置」与「关于系统」页签显示红点，仅管理员可见提示；无网络时静默跳过，不影响使用</small>
        </div>
        <label class="switch${isAdmin?'':' disabled'}"><input type="checkbox" ${swOn?'checked':''} ${isAdmin?'':'disabled'} onchange="toggleAutoCheck(this.checked)"><span class="slider"></span></label>
      </div>
    </div>
    <div class="ufoot">自动检查开关仅管理员可修改。检查结果保存在服务端，更新源为 GitHub Releases（idea-jk/taskflow）。</div>`;

  let how;
  if(info.runtime === 'docker'){
    how = `<b>Docker：</b>拉取新版本镜像（如 <span class="mono">idea-jk/taskflow:${esc(verClean||'<版本号>')}</span>）后执行 <span class="mono">docker compose up -d</span> 重建容器；数据在 <span class="mono">/app/data</span> 卷，不会丢失。`;
  } else if(info.runtime === 'binary'){
    how = `<b>单文件二进制：</b>下载新版本替换 <span class="mono">taskflow</span> 文件后重启服务（保留 data/ 与 conf/）。`;
  } else {
    how = `<b>源码运行：</b>在项目目录执行 <span class="mono">git pull</span> 后重启进程。<br><b>其他方式：</b>也可在 GitHub Releases 下载单文件二进制或 Docker 镜像。`;
  }

  return `<div class="vcard">
      <div class="vtop">
        <svg class="vlogo" aria-hidden="true"><use href="#ico-brand"/></svg>
        <div>
          <div class="vname">TaskFlow · 笃行不怠 <span class="tag blue">v${esc(cur)}</span>${info.runtime==='docker'?' <span class="tag gray">Docker 镜像</span>':''}</div>
          <div class="vsub">${sub}</div>
        </div>
      </div>
      ${grid}
    </div>
    <div class="ucard"${has && !upd.error?' style="border-color:var(--brand)"':''}>
      ${stateHtml}
      ${cmdHtml}
      <div class="uacts">${acts}</div>
      ${sw}
    </div>
    <div class="sec-t" style="margin:18px 0 8px">更新方式</div>
    <div class="hint" style="margin-bottom:0">${how}</div>`;
}
async function loadAbout(){
  try{
    const info = await apiGet('/api/system/version');
    state.versionInfo = info;
    if(state.view === 'setting' && state.subtab === 'about') render();  // 同步刷新页签红点与内容
    else renderNav();
  }catch(e){
    const box = document.getElementById('aboutBox');
    if(box) box.innerHTML = `<div class="auth-err">${esc(e.message || '加载失败')}</div>`;
  }
}
async function checkUpdate(){
  if(state.versionChecking) return;
  state.versionChecking = true; renderAboutNow();
  try{
    const res = await apiSend('POST','/api/system/check-update',{});
    const base = state.versionInfo || {};
    state.versionInfo = Object.assign({}, base, { update: res });
    state.versionChecking = false;
    render();   // 同步刷新页签红点、侧栏红点与内容
    if(res.error) toast(res.error,'err');
    else if(res.hasUpdate) toast('发现新版本 v' + String(res.latest || '').replace(/^v/, ''),'ok');
    else toast('当前已是最新版本','ok');
  }catch(e){
    state.versionChecking = false; render();
    toast(e.message || '检查更新失败','err');
  }
}
async function toggleAutoCheck(on){
  try{
    const r = await apiSend('PUT','/api/settings/update',{autoCheck:!!on});
    if(state.versionInfo) state.versionInfo.autoCheck = r.autoCheck !== false;
    render();
    toast('已' + (r.autoCheck ? '开启' : '关闭') + '自动检查更新','ok');
  }catch(e){
    if(state.versionInfo) state.versionInfo.autoCheck = !on;
    renderAboutNow();
    toast(e.message || '保存失败','err');
  }
}
function openReleases(){
  const info = state.versionInfo || {};
  const url = (info.update && info.update.url) || info.releasesUrl || '';
  if(url) window.open(url,'_blank','noopener');
}
function upgradeCmdText(){
  const info = state.versionInfo || {};
  const latest = String((info.update && info.update.latest) || '').replace(/^v/,'') || '<版本号>';
  return `docker pull idea-jk/taskflow:${latest}\ndocker pull ghcr.io/idea-jk/taskflow:${latest}\ndocker compose up -d`;
}
function copyUpgradeCmd(){
  const text = upgradeCmdText();
  const done = ()=>toast('升级命令已复制','ok');
  const fallback = ()=>{
    try{
      const ta=document.createElement('textarea'); ta.value=text; ta.style.position='fixed'; ta.style.opacity='0';
      document.body.appendChild(ta); ta.select();
      const ok=document.execCommand('copy'); ta.remove();
      ok ? done() : toast('复制失败，请手动复制命令','err');
    }catch(e){ toast('复制失败，请手动复制命令','err'); }
  };
  if(navigator.clipboard && window.isSecureContext){
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  } else fallback();
}
function ignoreVersion(){
  const latest = state.versionInfo && state.versionInfo.update && state.versionInfo.update.latest;
  if(!latest) return;
  state.ignoredVersion = latest;
  try{ localStorage.setItem('tf_ignore_version', latest); }catch(e){}
  render(); // 同步刷新页签红点与内容
  toast('已忽略 ' + latest + ' 的提示','ok');
}
function unignoreVersion(){
  state.ignoredVersion = '';
  try{ localStorage.removeItem('tf_ignore_version'); }catch(e){}
  render();
  toast('已恢复新版本提醒','ok');
}
function accountHtml(){
  const u=state.user;
  const av=u.avatar?`<img src="/api/files/${u.avatar}" alt="头像">`:esc((u.nickname||u.username||'U').slice(0,1).toUpperCase());
  return `<div class="sec"><div class="sec-t">个人资料</div>
    <div class="profile-card">
      <div class="avatar-edit" onclick="document.getElementById('avatarFile').click()" title="点击更换头像">${av}<span class="avatar-cam">📷</span></div>
      <div class="profile-info"><div class="pi-name">${esc(u.nickname||u.username)}</div><div class="pi-meta">${u.role==='admin'?'管理员':'成员'} · 点击头像可更换</div>
        <input type="file" id="avatarFile" accept="image/*" style="display:none" onchange="uploadAvatar(this)"></div>
    </div>
    <div class="form-row"><label>账户名</label><input type="text" value="${esc(u.username)}" disabled></div>
    <div class="form-row"><label>昵称</label><input type="text" id="accNick" value="${esc(u.nickname||'')}"></div>
    <button class="primary sm" onclick="saveProfile()">保存资料</button></div>
    <div class="sec"><div class="sec-t">修改密码</div>
    <div class="form-row"><label>原密码</label><input type="password" id="pwdOld"></div>
    <div class="form-row"><label>新密码（≥8 位，含特殊字符）</label><input type="password" id="pwdNew"></div>
    <button class="primary sm" onclick="savePassword()">更新密码</button></div>
    ${u.role==='admin'?`<div class="sec"><div class="sec-t">成员管理</div><div id="memberBox"><small class="muted">加载中…</small></div></div>`:''}`;
}
function devTypeName(ua){
  if(!ua) return '未知设备';
  if(/Mobile|Android|iPhone/i.test(ua)) return '手机';
  if(/iPad|Tablet/i.test(ua)) return '平板';
  if(/Macintosh|Windows|Linux/i.test(ua)) return '电脑';
  return '浏览器';
}
async function loadMySessions(){
  const box=document.getElementById('myDevBox'); if(!box) return;
  try{
    const r=await apiGet('/api/auth/sessions'); const items=r.items||[];
    const cnt=document.getElementById('devCount'); if(cnt) cnt.textContent=`${items.length} / ${r.maxDevices} 台`;
    box.innerHTML=`<div class="dev-list">${items.map(s=>`<div class="dev-row"><div><b>${devTypeName(s.ua)}</b> ${s.current?'<span class="tag green">当前设备</span>':''}
      <div class="mini faint">${esc(s.ip||'')} · ${fmtDT(s.loginAt)} · ${esc((s.ua||'').slice(0,60))}</div></div>
      ${s.current?'':`<button class="ghost2 sm danger" onclick="kickMySession('${esc(s.sid)}')">退出</button>`}</div>`).join('')}</div>
      <div class="hint">单账号最多同时登录 ${r.maxDevices} 台设备（可在上方调整）；同一浏览器多标签页算 1 台。</div>
      ${items.length>1?`<button class="ghost2 sm" onclick="logoutOtherSessions()">退出其他设备</button>`:''}`;
  }catch(e){ box.innerHTML=`<div class="auth-err">${esc(e.message)}</div>`; }
}
async function logoutOtherSessions(){
  if(!confirm('确定退出其他所有设备？')) return;
  try{ await apiSend('POST','/api/auth/sessions/logout-others',{}); toast('其他设备已退出','ok'); loadMySessions(); }catch(e){toast(e.message,'err');}
}
async function kickMySession(sid){
  if(!confirm('确定退出该设备？')) return;
  try{ await apiDelete('/api/auth/sessions/'+encodeURIComponent(sid)); toast('已退出','ok'); loadMySessions(); }catch(e){toast(e.message,'err');}
}
async function saveProfile(){ try{ const v=document.getElementById('accNick').value; await apiSend('PUT','/api/auth/profile',{nickname:v}); state.user.nickname=v; toast('资料已保存','ok'); render(); if(state.user.role==='admin') lazySetting(); }catch(e){toast(e.message,'err');} }
async function uploadAvatar(input){
  const f=input.files[0]; if(!f)return;
  if(!f.type.startsWith('image/')){ toast('请选择图片文件','err'); input.value=''; return; }
  try{
    const fd=new FormData(); fd.append('files',f);
    const arr=await apiForm('/api/files',fd);
    const fid=arr[0].id;
    await apiSend('PUT','/api/auth/profile',{avatar:fid});
    state.user.avatar=fid;
    toast('头像已更新','ok'); render(); renderUserChip(); if(state.user.role==='admin') lazySetting();
  }catch(e){toast(e.message,'err');}
  input.value='';
}
async function savePassword(){
  const oldPwd=document.getElementById('pwdOld').value;
  const newPwd=document.getElementById('pwdNew').value;
  const username=state.user.username;
  try{
    await apiSend('PUT','/api/auth/password',{old:oldPwd,new:newPwd});
    toast('密码已更新，正在用新密码重新登录…','ok');
    await apiSend('POST','/api/auth/logout',{});
    await apiSend('POST','/api/auth/login',{username,password:newPwd});
    await afterLogin();
  }catch(e){toast(e.message,'err');}
}
async function loadMembers(){ try{ const us=await apiGet('/api/users'); const box=document.getElementById('memberBox'); if(!box)return;
  box.innerHTML=`<div style="display:flex;justify-content:flex-end;margin-bottom:10px"><button class="primary sm" onclick="showCreateMemberModal()">+ 新增成员</button></div>
  <div style="overflow-x:auto"><table class="tbl card-tbl"><thead><tr><th>账户</th><th>昵称</th><th>角色</th><th>状态</th><th>在线设备</th><th>最近登录</th><th>操作</th></tr></thead><tbody>${us.map(u=>`<tr>
    <td data-label="账户">${esc(u.username)}</td><td data-label="昵称">${esc(u.nickname||'')}</td>
    <td data-label="角色">${u.role==='admin'?'<span class="tag blue">管理员</span>':'<span class="tag gray">成员</span>'}</td>
    <td data-label="状态">${u.status==='active'?'<span class="tag green">正常</span>':'<span class="tag danger">禁用</span>'}</td>
    <td data-label="在线设备"><span class="tag ${(u.onlineCount||0)>0?'blue':'gray'}">${u.onlineCount||0} 台</span></td>
    <td data-label="最近登录">${fmtDT(u.lastLogin)}</td>
    <td data-label="操作" class="op-cell"><div class="ops-nowrap"><button class="ghost2 sm" onclick="showMemberDevices('${u.id}','${esc(u.username)}')">设备 / 踢出</button>
      <button class="ghost2 sm" onclick="toggleRole('${u.id}','${u.role==='admin'?'member':'admin'}')">${u.role==='admin'?'降为成员':'设为管理员'}</button>
      <button class="ghost2 sm" onclick="toggleUserStatus('${u.id}','${u.status==='active'?'disabled':'active'}')">${u.status==='active'?'禁用':'启用'}</button>
      <button class="ghost2 sm" onclick="forceLogoutUser('${u.id}')">强制下线</button></div></td></tr>`).join('')}</tbody></table></div>`; }catch(e){ toast(e.message,'err'); } }
async function showMemberDevices(uid, username){
  try{
    const us=await apiGet('/api/users'); const u=us.find(x=>x.id===uid); if(!u) return;
    const sess=u.sessions||[];
    $('#modalRoot').innerHTML=`<div class="mask" onclick="if(event.target===this)closeModal()"><div class="modal">
      <h3>${esc(username)} · 在线设备（${sess.length} 台）</h3>
      <div class="mbody"><div class="dev-list">${sess.length?sess.map(s=>`<div class="dev-row"><div><b>${devTypeName(s.ua)}</b>
        <div class="mini faint">${esc(s.ip||'')} · ${fmtDT(s.loginAt)} · ${esc((s.ua||'').slice(0,60))}</div></div>
        <button class="ghost2 sm danger" onclick="adminKickSession('${uid}','${esc(s.sid)}')">踢出</button></div>`).join(''):'<div class="empty">当前无在线设备</div>'}</div></div>
      <div class="mfoot"><button onclick="closeModal()">关闭</button></div></div></div>`;
  }catch(e){toast(e.message,'err');}
}
async function adminKickSession(uid, sid){
  if(!confirm('确定强制踢出该设备？该设备需要重新登录。')) return;
  try{ await apiDelete(`/api/users/${uid}/sessions/${encodeURIComponent(sid)}`); toast('已强制踢出','ok'); closeModal(); loadMembers(); loadMySessions(); }catch(e){toast(e.message,'err');}
}
function showCreateMemberModal(){
  showModal('新增成员', `
    <label>账户名（邮箱或纯英文字母）<input type="text" id="newMemberUser" placeholder="如 alice@example.com 或 alice"></label>
    <label>昵称（可选，默认同账户名）<input type="text" id="newMemberNick" placeholder="显示名称"></label>
    <label>初始密码（至少 8 位，含特殊字符）<input type="password" id="newMemberPwd" placeholder="请设置初始密码"></label>
    <label>角色<select id="newMemberRole"><option value="member">成员</option><option value="admin">管理员</option></select></label>
    <div class="hint">关闭自助注册后，管理员可在此手动开通账户；成员凭初始密码登录后建议自行修改密码。</div>`,
    async()=>{
      const username=document.getElementById('newMemberUser').value.trim();
      const nickname=document.getElementById('newMemberNick').value.trim();
      const password=document.getElementById('newMemberPwd').value;
      const role=document.getElementById('newMemberRole').value;
      try{
        await apiSend('POST','/api/users',{username,nickname,password,role});
        toast('成员已开通','ok'); closeModal(); loadMembers();
      }catch(e){ toast(e.message,'err'); }
    });
}
async function toggleRole(uid2,role){ try{ const fd=new FormData(); fd.append('role',role); await apiForm(`/api/users/${uid2}`,fd); toast('已更新角色','ok'); loadMembers(); }catch(e){toast(e.message,'err');} }
async function toggleUserStatus(uid2,status){ try{ const fd=new FormData(); fd.append('status',status); await apiForm(`/api/users/${uid2}`,fd); toast('已更新状态','ok'); loadMembers(); }catch(e){toast(e.message,'err');} }
async function forceLogoutUser(uid2){ try{ const fd=new FormData(); fd.append('force_logout','1'); await apiForm(`/api/users/${uid2}`,fd); toast('已强制下线','ok'); }catch(e){toast(e.message,'err');} }

/* ---------- 功能权限（细粒度 · 角色Tab + 分组卡片） ---------- */
// 板块 -> 功能项。dep: 依赖的 action（勾选时自动带上）；core: 该模块的查看基础
const PERM_SCHEMA=[
  {k:'home',l:'工作台',icon:'🏠',desc:'首页待办清单、节奏热力图与时间线回顾',items:[
    {k:'view',l:'访问首页',icon:'👀'},
  ]},
  {k:'req',l:'需求',icon:'📋',desc:'需求的查看、编辑与流转',items:[
    {k:'view',l:'查看需求',icon:'👀'},
    {k:'create',l:'新建需求',icon:'➕',dep:'view'},
    {k:'edit',l:'编辑需求',icon:'✏️',dep:'view'},
    {k:'cancel',l:'取消需求',icon:'🚫',dep:'view'},
    {k:'toTask',l:'转为任务',icon:'🔁',dep:'view'},
    {k:'delete',l:'删除需求',icon:'🗑',dep:'view'},
    {k:'export',l:'导出 Excel',icon:'⬇',dep:'view'},
  ]},
  {k:'task',l:'任务',icon:'✅',desc:'任务的查看、流转与完成',items:[
    {k:'view',l:'查看任务',icon:'👀'},
    {k:'create',l:'新建 / 子任务',icon:'➕',dep:'view'},
    {k:'edit',l:'编辑任务',icon:'✏️',dep:'view'},
    {k:'start',l:'开始任务',icon:'▶️',dep:'view'},
    {k:'complete',l:'完成任务',icon:'🏁',dep:'view'},
    {k:'delete',l:'删除任务',icon:'🗑',dep:'view'},
    {k:'export',l:'导出 Excel',icon:'⬇',dep:'view'},
  ]},
  {k:'issue',l:'问题',icon:'⚠️',desc:'独立的问题板块：关联任务 / 子任务，处理留痕',items:[
    {k:'view',l:'查看问题',icon:'👀'},
    {k:'create',l:'新建问题',icon:'➕',dep:'view'},
    {k:'edit',l:'编辑 / 关联',icon:'✏️',dep:'view'},
    {k:'close',l:'处理 / 重开',icon:'✅',dep:'view'},
    {k:'delete',l:'删除问题',icon:'🗑',dep:'view'},
  ]},
  {k:'inbox',l:'灵感',icon:'💡',desc:'记录想法与待讨论事项，自动提取标签',items:[
    {k:'view',l:'使用灵感',icon:'👀'},
    {k:'create',l:'记一笔',icon:'➕',dep:'view'},
    {k:'edit',l:'编辑速记',icon:'✏️',dep:'view'},
    {k:'delete',l:'删除速记',icon:'🗑',dep:'view'},
  ]},
  {k:'setting',l:'设置',icon:'⚙️',desc:'账户、备份与系统配置',items:[
    {k:'view',l:'访问设置',icon:'👀'},
    {k:'account',l:'账户管理',icon:'👥',dep:'view'},
    {k:'perm',l:'功能权限',icon:'🔐',dep:'view'},
    {k:'backup',l:'备份与恢复',icon:'💾',dep:'view'},
    {k:'migration',l:'数据与安全',icon:'🔄',dep:'view'},
    {k:'audit',l:'审计日志',icon:'📜',dep:'view'},
    {k:'appearance',l:'外观设置',icon:'🎨',dep:'view'},
    {k:'security',l:'安全策略',icon:'🛡',dep:'view'},
  ]},
  {k:'ai',l:'AI 助手',icon:AI_ICON,desc:'智能写作、查询与知识库',items:[
    {k:'view',l:'使用 AI 功能',icon:'✨'},
    {k:'config',l:'配置 AI',icon:'⚙️',dep:'view'},
    {k:'usage',l:'查看调用记录',icon:'📊',dep:'view'},
    {k:'kb',l:'管理知识库',icon:'📚',dep:'view'},
  ]},
];
const PERM_ROLES=[{k:'admin',l:'管理员'},{k:'member',l:'普通成员'}];
// 管理员保底项：与后端 ADMIN_GUARD 保持一致，界面上禁用以防自锁
const PERM_GUARD={ admin:{ home:['view'], setting:['view','perm'] } };
function isGuardItem(role,mod,op){ return !!(PERM_GUARD[role] && PERM_GUARD[role][mod] && PERM_GUARD[role][mod].includes(op)); }
function permRole(){ return state.permRole||'admin'; }
function permVal(mod,op){ const p=(state.permMatrix||{})[permRole()]||{}; return !!((p[mod]||{})[op]); }
// 数据范围(viewAll)为管理员专属，仅 admin 角色计入覆盖率与变更数
function permTotal(){ return PERM_SCHEMA.reduce((s,m)=>s+m.items.length,0)+(permRole()==='admin'?1:0); }
function permGranted(){ let n=0; PERM_SCHEMA.forEach(m=>m.items.forEach(it=>{if(isGuardItem(permRole(),m.k,it.k)||permVal(m.k,it.k))n++;})); if(permRole()==='admin'&&permVal('home','viewAll'))n++; return n; }
function permDirtyCount(){
  const base=(state.permBase||{})[permRole()]||{}; let n=0;
  PERM_SCHEMA.forEach(m=>m.items.forEach(it=>{if(permVal(m.k,it.k)!==!!((base[m.k]||{})[it.k]))n++;}));
  if(permRole()==='admin'&&permVal('home','viewAll')!==!!((base.home||{}).viewAll))n++;
  return n;
}
function permHtml(){
  if(!state.permRole) state.permRole='admin';
  const pct=Math.round(permGranted()/permTotal()*100);
  const roleTabs=`<div class="perm-role-tabs">${PERM_ROLES.map(r=>`<button class="perm-role-tab ${permRole()===r.k?'active':''}" onclick="switchPermRole('${r.k}')"><span class="prt-ico">${r.k==='admin'?'👑':'👤'}</span><span class="prt-txt"><b>${r.l}</b><small>${r.k==='admin'?'系统全部权限':'按需分配功能'}</small></span></button>`).join('')}</div>`;
  // 数据范围层（独立，仅管理员角色可配：查看全部数据为管理员专属能力）
  const scopeOn=permVal('home','viewAll');
  const scopeHtml=permRole()==='admin'?`<div class="perm-card perm-scope">
    <div class="perm-card-hd"><span class="perm-card-ico ico-blue">🌐</span><div class="perm-card-title-wrap"><div class="perm-card-title">数据范围</div><div class="perm-card-desc">该角色可查看的数据范围，独立于具体功能</div></div></div>
    <div class="perm-scope-opts">
      <label class="perm-radio ${!scopeOn?'on':''}"><input type="radio" name="scopeR" ${!scopeOn?'checked':''} onchange="setDataScope(false)"><span class="pr-ico">👤</span><span class="pr-body"><b>仅本人数据</b><small>只看自己创建的数据</small></span><span class="pr-check">✓</span></label>
      <label class="perm-radio ${scopeOn?'on':''}"><input type="radio" name="scopeR" ${scopeOn?'checked':''} onchange="setDataScope(true)"><span class="pr-ico">🌐</span><span class="pr-body"><b>全部数据</b><small>可查看所有成员的数据</small></span><span class="pr-check">✓</span></label>
    </div></div>` : '';
  // 板块卡片
  const cards=PERM_SCHEMA.map(m=>{
    const on=m.items.filter(it=>permVal(m.k,it.k)).length, all=on===m.items.length, some=on>0&&!all;
    const tri=all?'✓':(some?'－':'');
    const rows=m.items.map(it=>{
      const guard=isGuardItem(permRole(),m.k,it.k);
      const on=guard ? true : permVal(m.k,it.k);   // 保底项始终显示为开启，与后端兜底一致
      const dirty=on!==!!(((state.permBase||{})[permRole()]||{})[m.k]||{})[it.k];
      return `<label class="perm-item ${on?'on':''} ${dirty?'dirty':''} ${guard?'guard':''}" ${guard?'title="管理员必要权限，不可取消（否则无法登录系统）"':''}>
        <span class="perm-item-ico">${it.icon}</span><span class="perm-item-l">${it.l}${guard?'<em class="guard-tag">保底</em>':''}</span>
        <input type="checkbox" class="perm-cb" data-mod="${m.k}" data-op="${it.k}" ${on?'checked':''} ${guard?'disabled':''} onchange="onPermToggle('${m.k}','${it.k}',this.checked)">
        <span class="perm-sw"></span></label>`;
    }).join('');
    return `<div class="perm-card perm-card-${m.k}">
      <div class="perm-card-hd">
        <span class="perm-card-ico ico-${m.k}">${m.icon}</span>
        <div class="perm-card-title-wrap"><div class="perm-card-title">${m.l}</div><div class="perm-card-desc">${m.desc}</div></div>
        <label class="perm-group ${all?'all':(some?'some':'')}" title="全选/取消整个板块">
          <input type="checkbox" ${all?'checked':''} onchange="togglePermGroup('${m.k}',this.checked)"><span class="perm-group-bx">${tri}</span>
        </label>
      </div>
      <div class="perm-items">${rows}</div></div>`;
  }).join('');
  const dirty=permDirtyCount();
  return `<div class="perm-wrap">
    ${roleTabs}
    <div class="perm-cover"><div class="perm-cover-l">权限覆盖率 <b>${permGranted()}/${permTotal()}</b></div><div class="perm-cover-bar"><i style="width:${pct}%"></i></div><span class="perm-cover-pct">${pct}%</span></div>
    <div class="hint">按角色配置细粒度功能权限，勾选后立即生效。修改子项会自动带上「查看」，取消「查看」会关闭该板块全部功能。标有「保底」的权限为管理员必要权限，不可取消，以免把自己锁在系统外。</div>
    ${scopeHtml}
    <div class="perm-grid">${cards}</div>
    <div class="perm-footer"><div class="perm-delta">${dirty?`本次变更 <b class="up">+${dirty}</b> 项待保存`:'暂无未保存的变更'}</div>
      <div><button class="ghost2" onclick="resetPerms()">放弃修改</button> <button class="primary" onclick="savePerms()" ${dirty?'':'disabled'}>保存权限设置${dirty?` (${dirty})`:''}</button></div></div>
  </div>`;
}
function switchPermRole(r){ state.permRole=r; render(); }
function setDataScope(on){
  const role=permRole(); state.permMatrix=state.permMatrix||{};
  state.permMatrix[role]=state.permMatrix[role]||{}; state.permMatrix[role].home=state.permMatrix[role].home||{};
  state.permMatrix[role].home.viewAll=on; render();
}
function onPermToggle(mod,op,on){
  const role=permRole(); state.permMatrix=state.permMatrix||{};
  state.permMatrix[role]=state.permMatrix[role]||{}; state.permMatrix[role][mod]=state.permMatrix[role][mod]||{};
  const m=PERM_SCHEMA.find(x=>x.k===mod), it=m.items.find(x=>x.k===op);
  state.permMatrix[role][mod][op]=on;
  if(on&&it.dep) state.permMatrix[role][mod][it.dep]=true;      // 勾子项自动带上依赖
  if(!on&&op==='view') m.items.forEach(x=>{state.permMatrix[role][mod][x.k]=false;}); // 取消查看关闭整块
  render();
}
function togglePermGroup(mod,on){
  const role=permRole(); state.permMatrix=state.permMatrix||{};
  state.permMatrix[role]=state.permMatrix[role]||{}; state.permMatrix[role][mod]=state.permMatrix[role][mod]||{};
  PERM_SCHEMA.find(x=>x.k===mod).items.forEach(it=>{state.permMatrix[role][mod][it.k]=on;});
  render();
}
function resetPerms(){ state.permMatrix=JSON.parse(JSON.stringify(state.permBase||state.permMatrix||{})); render(); toast('已放弃修改','ok'); }
async function loadPerm(){ try{
  state.permMatrix=await apiGet('/api/settings/permissions');
  state.permBase=JSON.parse(JSON.stringify(state.permMatrix||{}));
  if(state.subtab==='perm')render();
}catch(e){toast(e.message,'err');} }
async function savePerms(){
  const p=JSON.parse(JSON.stringify(state.permMatrix||{admin:{},member:{}}));
  try{ const res=await apiSend('PUT','/api/settings/permissions',p);
    // 用后端返回的矩阵刷新（管理员保底项可能已被强制恢复）
    const me=await apiGet('/api/auth/me'); state.perms=me.perms||{};
    loadPerm(); // 重新拉取权威矩阵，保证界面与后端一致
    if(!can('home','viewAll')) state.allData=false;
    toast(res && res.guarded ? '权限已保存（已保留管理员必要权限，避免无法登录）' : '权限已保存','ok');
  }catch(e){toast(e.message,'err');}
}

/* ---------- 字典管理 ---------- */
const DICT_LABELS={priority:'优先级',req_status:'需求状态',task_status:'任务状态',issue_status:'问题状态'};
function dictHtml(){
  return `<div class="sec"><div class="sec-t">字典管理</div>
    <div class="hint">字典用于统一「优先级 / 需求状态 / 任务状态 / 问题状态」的显示名称与排序。code 为系统内部值不可修改，name 为界面显示名。修改后刷新页面生效。</div>
    <div id="dictBox"><small class="muted">加载中…</small></div></div>`;
}
async function loadDict(){
  try{ const list=await apiGet('/api/dicts'); const box=document.getElementById('dictBox'); if(!box)return;
    const groups={}; list.forEach(d=>(groups[d.type]=groups[d.type]||[]).push(d));
    box.innerHTML=Object.keys(DICT_LABELS).map(t=>{
      const rows=(groups[t]||[]);
      return `<div style="margin-bottom:18px"><b>${DICT_LABELS[t]}</b><div style="overflow-x:auto"><table class="tbl card-tbl" style="margin-top:6px"><thead><tr><th>code</th><th>显示名称</th><th>排序</th><th>操作</th></tr></thead><tbody>${rows.map(d=>`<tr>
        <td data-label="code"><code>${esc(d.code)}</code></td>
        <td data-label="显示名称"><input type="text" class="dict-name" data-type="${t}" data-code="${esc(d.code)}" value="${esc(d.name)}" style="min-width:120px"></td>
        <td data-label="排序"><input type="number" class="dict-sort" data-type="${t}" data-code="${esc(d.code)}" value="${d.sortOrder}" style="width:64px"></td>
        <td data-label="操作"><button class="ghost2 sm" data-type="${t}" data-code="${esc(d.code)}" onclick="saveDictItem(this)">保存</button></td></tr>`).join('')}</tbody></table></div></div>`;
    }).join('');
  }catch(e){ const box=document.getElementById('dictBox'); if(box) box.innerHTML='<span class="muted" style="color:var(--danger)">加载失败：'+esc(e.message)+'</span>'; }
}
async function saveDictItem(elOrType,code){
  const type = typeof elOrType==='string' ? elOrType : elOrType.dataset.type;
  code = typeof elOrType==='string' ? code : elOrType.dataset.code;
  const name=document.querySelector(`.dict-name[data-type="${type}"][data-code="${CSS.escape(code)}"]`)?.value||'';
  const sort=+(document.querySelector(`.dict-sort[data-type="${type}"][data-code="${CSS.escape(code)}"]`)?.value||0);
  try{ await apiSend('PUT',`/api/dicts/${type}/${encodeURIComponent(code)}`,{name,sortOrder:sort});
    // 刷新本地字典映射
    state.dictMap=await apiGet('/api/dicts/map'); toast('字典已保存','ok'); }catch(e){toast(e.message,'err');}
}

/* ---------- 数据与安全 ---------- */
function migrateHtml(){
  const isAdmin = state.user.role === 'admin';
  const importBox = isAdmin ? `<div class="mig-box mig-half"><h4>🔁 Excel 导入为需求</h4><p>把 Excel 表格中的行导入为需求。首行需含表头，识别“标题/优先级/状态/计划开始/计划结束/内容”等列。建议先下载模板，按模板格式填写后再导入。</p>
      <div class="form-row"><label>选择 Excel（.xlsx）</label><input type="file" id="xFile" accept=".xlsx,.xls"></div>
      <div id="xPreview" class="mig-tip"></div>
      <div class="excel-btns"><button class="primary sm" onclick="importExcel()">导入为需求</button>
      <button class="primary sm" onclick="downloadReqTemplate()">⬇ 下载导入模板</button></div></div>` : '';
  const backupBox = isAdmin ? `<div class="mig-box" style="grid-column:1/-1"><h4>🛡️ 自动备份与恢复 <span class="tag blue">服务端</span></h4>
      <p>采用 SQLite 一致性快照 + 附件打包 + gzip 压缩，支持定时自动备份、完整性校验、过期清理与本地恢复。备份由服务端生成，安全可控。</p>
      <div id="bkBox"><small class="muted">加载中…</small></div></div>` : '';
  const secBox = `<div class="mig-box" style="grid-column:1/-1"><h4>🔐 安全策略</h4>
      <p>连续登录失败临时锁定账户，防止暴力破解；可开启“关联任务全部完成后需求自动置为已完成”。</p>
      <div id="secBox"><small class="muted">加载中…</small></div></div>`;
  const gcBox = isAdmin ? `<div class="mig-box mig-half"><h4>🧹 存储空间清理 <span class="tag gray">去重 + GC</span></h4>
      <p>相同内容的文件只存一份（按内容指纹去重）。系统每 6 小时自动清理超过 2 小时且无人引用的文件；也可手动清理。</p>
      <div id="gcBox" class="mig-tip"></div>
      <div class="mig-btn-row"><button class="ghost2 sm" onclick="runGc(false)">清理未引用文件</button>
      <button class="ghost2 sm" onclick="runGc(true)">强制清理（跳过宽限期）</button></div></div>` : '';
  return `<div class="migrate-grid">${importBox}${gcBox}${backupBox}${secBox}</div>`;
}
async function runGc(force){
  if(force && !confirm('强制清理会删除所有未被引用、且刚上传不足 2 小时的文件，可能导致尚未保存的附件丢失。确定继续？'))return;
  const box=document.getElementById('gcBox'); if(box) box.textContent='清理中…';
  try{ const r=await apiSend('POST',`/api/files/gc?force=${force?1:0}`,{}); if(box) box.textContent=`已清理 ${r.removed} 个未引用文件。`; toast(`清理完成，释放 ${r.removed} 个文件`,'ok'); }
  catch(e){ if(box) box.textContent=''; toast(e.message,'err'); }
}
async function importExcel(){ const f=document.getElementById('xFile').files[0]; if(!f)return toast('请选择 Excel','err');
  const fd=new FormData(); fd.append('file',f);
  try{ const r=await apiForm('/api/migration/import-excel',fd); document.getElementById('xPreview').innerHTML=`已导入 <b>${r.count}</b> 条需求。`; await loadData(); render(); toast('Excel 导入完成','ok'); }catch(e){toast(e.message,'err');} }
function downloadReqTemplate(){ window.location.href='/api/migration/excel-template'; }

const backupDeepVerified = {}; // O5：页面内缓存深度校验结果，避免列表仅快检后丢失“已校验”反馈
async function loadBackup(){ try{ const r=await apiGet('/api/backup/list'); renderBackup(r); }catch(e){ const box=document.getElementById('bkBox'); if(box)box.innerHTML=`<div class="auth-err">${esc(e.message)}</div>`; } }
function renderBackup(r){
  const box=document.getElementById('bkBox'); if(!box)return;
  const cfg=r.config||{};
  const items=r.items||[];
  const rows=items.map(b=>{ const verified=(b.name in backupDeepVerified)?backupDeepVerified[b.name]:b.verified; return `<tr>
    <td data-label="备份文件">${esc(b.name)}</td>
    <td data-label="时间">${fmtFull(b.createdAt)}</td>
    <td data-label="大小">${fmtSize(b.size)}</td>
    <td data-label="校验"><span class="status-dot ${verified?'ok':'bad'}"></span>${verified?'已校验':'异常'}</td>
    <td data-label="操作" class="op-cell">
      <button class="ghost2 sm" data-bname="${esc(b.name)}" onclick="backupVerify(this)">校验</button>
      <button class="ghost2 sm" data-bname="${esc(b.name)}" onclick="backupDownload(this)">下载</button>
      <button class="ghost2 sm" data-bname="${esc(b.name)}" onclick="backupRestore(this)">恢复</button>
      <button class="ghost2 sm" data-bname="${esc(b.name)}" onclick="backupDelete(this)">删除</button></td></tr>`; }).join('')||'<tr><td colspan="5" class="empty">暂无备份</td></tr>';
  box.innerHTML=`
    <div class="row2" style="max-width:none;margin-bottom:12px">
      <label style="font-size:13px;display:flex;align-items:center;gap:8px"><span class="switch"><input type="checkbox" id="bkAuto" ${cfg.autoBackup?'checked':''}><span class="slider"></span></span> 启用定时自动备份</label>
      <label style="font-size:13px">备份时间 <input type="time" id="bkTime" value="${esc(cfg.backupTime||'02:00')}" style="padding:6px;border:1px solid var(--line);border-radius:8px"></label>
      <label style="font-size:13px">保留天数 <input type="number" id="bkKeep" min="1" value="${cfg.keepDays||7}" style="width:70px;padding:6px;border:1px solid var(--line);border-radius:8px"></label>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">
      <button class="primary sm" onclick="saveBackupCfg()">保存策略</button>
      <button class="ghost2 sm" onclick="triggerBackup()">立即备份</button>
      <span class="muted" style="font-size:12px;align-self:center">上次自动备份：${cfg.lastAutoDate||'—'}</span>
    </div>
    <div style="overflow-x:auto"><table class="tbl card-tbl"><thead><tr><th>备份文件</th><th>时间</th><th>大小</th><th>校验</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
async function saveBackupCfg(){ const cfg={autoBackup:document.getElementById('bkAuto').checked,backupTime:document.getElementById('bkTime').value,keepDays:+document.getElementById('bkKeep').value||7};
  try{ await apiSend('PUT','/api/backup/config',cfg); toast('备份策略已保存','ok'); loadBackup(); }catch(e){toast(e.message,'err');} }
async function triggerBackup(){ toast('正在生成备份…'); try{ await apiSend('POST','/api/backup/trigger',{}); toast('备份已生成','ok'); loadBackup(); }catch(e){toast(e.message,'err');} }
function _bname(el){ return typeof el==='string'?el:el.dataset.bname; }
async function backupVerify(el){ const name=_bname(el);
  try{ const r=await apiSend('POST','/api/backup/verify',{name}); backupDeepVerified[name]=!!r.ok;
    toast(r.ok?'备份完整性校验通过':'校验失败：'+(r.error||'文件损坏'), r.ok?'ok':'err'); loadBackup(); }catch(e){toast(e.message,'err');} }
function backupDownload(el){ window.location.href='/api/backup/download/'+encodeURIComponent(_bname(el)); }
async function backupRestore(el){ const name=_bname(el); if(!confirm(`确定从「${name}」恢复？当前业务数据将被替换，请谨慎操作。`))return;
  try{ const r=await apiSend('POST','/api/backup/restore',{name,mode:'replace'}); toast(`恢复完成：+${r.count.requirements} 需求 / +${r.count.tasks} 任务 / +${r.count.issues||0} 问题`,'ok'); await loadData(); render(); }catch(e){toast(e.message,'err');} }
async function backupDelete(el){ const name=_bname(el); if(!confirm('确定删除该备份？此操作不可恢复。'))return;
  try{ await apiDelete('/api/backup/'+encodeURIComponent(name)); delete backupDeepVerified[name]; toast('已删除','ok'); loadBackup(); }catch(e){toast(e.message,'err');} }

async function loadSecurity(){ try{ const s=await apiGet('/api/settings/security'); const box=document.getElementById('secBox'); if(!box)return;
  const md=Math.min(10,Math.max(1,+s.maxDevices||3));
  box.innerHTML=`<div class="sec-nums">
      <div class="pair">
        <div class="form-row"><label>失败锁定阈值（次）</label><input type="number" id="secMax" min="1" value="${s.maxFailedAttempts||5}"></div>
        <div class="form-row"><label>锁定时长（分钟）</label><input type="number" id="secLock" min="1" value="${s.lockMinutes||15}"></div>
      </div>
      <div class="form-row wide"><label>单账号最多登录设备数（1–10）</label><input type="number" id="secMaxDev" min="1" max="10" value="${md}"></div></div>
    <div class="dev-sub"><div class="sub-t">📱 登录设备 <span id="devCount" class="tag blue"></span></div>
      <div id="myDevBox"><small class="muted">加载中…</small></div></div>
    <div class="sw-list">
      <div class="sw-row"><div class="sw-lbl">关联任务全部完成时，需求自动置为“已完成”<small>任务全部完成后自动更新所属需求状态</small></div>
        <label class="switch"><input type="checkbox" id="secAuto" ${s.autoCompleteReq?'checked':''}><span class="slider"></span></label></div>
      <div class="sw-row"><div class="sw-lbl">允许新用户自助注册<small>关闭后仅管理员可在账户管理中开通，成员凭管理员分配的初始密码登录</small></div>
        <label class="switch"><input type="checkbox" id="secReg" ${s.allowRegister!==false?'checked':''}><span class="slider"></span></label></div>
    </div>
    <button class="sec-save" onclick="saveSecurity()">保存策略</button>`;
  loadMySessions(); }catch(e){toast(e.message,'err');} }
async function saveSecurity(){
  const md=Math.min(10,Math.max(1,+document.getElementById('secMaxDev').value||3));
  const s={maxFailedAttempts:+document.getElementById('secMax').value||5,lockMinutes:+document.getElementById('secLock').value||15,
    maxDevices:md,autoCompleteReq:document.getElementById('secAuto').checked,allowRegister:document.getElementById('secReg').checked};
  try{ await apiSend('PUT','/api/settings/security',s); toast('安全策略已保存','ok'); loadMySessions(); }catch(e){toast(e.message,'err');}
}

/* ---------- 外观设置（主题 + 登录背景） ---------- */
const APPEARANCE_DEFAULT = { theme:'light', bgMode:'gradient', bgColor:'#2563eb', bgImage:'', bgPreset:'codebreeze' };
const BG_PRESETS = {
  // 代码清风：浅色白底 + 薄荷绿柔光晕，代码符号由独立图层叠加，纯 CSS 无外部依赖（默认预设）
  codebreeze: 'radial-gradient(ellipse 55% 45% at 12% 18%, rgba(167,243,208,.35) 0%, transparent 65%),'
    + 'radial-gradient(ellipse 50% 40% at 88% 78%, rgba(94,234,212,.28) 0%, transparent 65%),'
    + 'radial-gradient(ellipse 45% 40% at 78% 12%, rgba(187,247,208,.3) 0%, transparent 65%),'
    + 'linear-gradient(135deg,#f7fefb 0%,#effbf5 50%,#e9f8f1 100%)',
  blue:  'linear-gradient(135deg,#1e3a8a 0%,#2563eb 55%,#3b82f6 100%)',
  purple:'linear-gradient(135deg,#4c1d95 0%,#7c3aed 55%,#a855f7 100%)',
  green: 'linear-gradient(135deg,#065f46 0%,#059669 55%,#34d399 100%)',
  sunset:'linear-gradient(135deg,#7c2d12 0%,#ea580c 55%,#f59e0b 100%)',
  dark:  'linear-gradient(135deg,#111827 0%,#1f2937 55%,#374151 100%)',
};
// 兼容老数据：旧标识 workbuddy 指向同一渐变
BG_PRESETS.workbuddy = BG_PRESETS.codebreeze;
/* 代码清风：代码符号装饰层（静态散布 + 鼠标滑过浮现） */
const CODE_SNIPPETS = [
  'event','s - 5d','ret n + e & ct )}','mm','ct','c/om','el g v','tt 5 a g + t = ion',
  's a g y r = n','ct and','jo','Wor','Bud','t ct','const x = 1','if (a && b)',
  'return true','=> {}','let n = 0','for (i=0;i<n;i++)','obj.key','await fetch()',
  'null','true / false','{ }','[ ]','git commit','npm run','async ()','class X {}',
];
let codeLayerBound = false;
function randCode(){ return CODE_SNIPPETS[Math.floor(Math.random()*CODE_SNIPPETS.length)]; }
function updateCodeLayer(cfg){
  const layer = document.getElementById('codeLayer'); if(!layer) return;
  const on = cfg.bgMode==='gradient' && (cfg.bgPreset==='codebreeze' || cfg.bgPreset==='workbuddy');
  layer.classList.toggle('on', on);
  if(!on){ layer.innerHTML=''; return; }
  // 静态散布符号：只生成一次，避免预览时反复重建
  if(!layer.dataset.seeded){
    layer.dataset.seeded='1';
    const frag=document.createDocumentFragment();
    for(let i=0;i<40;i++){
      const s=document.createElement('span'); s.className='code-sym';
      s.textContent=randCode();
      s.style.left=(Math.random()*94)+'%';
      s.style.top=(Math.random()*94)+'%';
      s.style.fontSize=(11+Math.random()*5).toFixed(1)+'px';
      s.style.opacity=(.18+Math.random()*.28).toFixed(2);
      s.style.transform='rotate('+(Math.random()*8-4).toFixed(1)+'deg)';
      frag.appendChild(s);
    }
    layer.appendChild(frag);
  }
  // 鼠标滑过处浮现代码符号（节流，事件只绑定一次）
  if(!codeLayerBound){
    codeLayerBound=true;
    const wrap=document.getElementById('authView');
    let last=0;
    wrap.addEventListener('mousemove', e=>{
      if(!layer.classList.contains('on')) return;
      const now=Date.now(); if(now-last<90) return; last=now;
      const rect=wrap.getBoundingClientRect();
      const s=document.createElement('span'); s.className='code-fly';
      s.textContent=randCode();
      s.style.left=(e.clientX-rect.left+(Math.random()*30-15))+'px';
      s.style.top=(e.clientY-rect.top+(Math.random()*30-15))+'px';
      s.style.fontSize=(11+Math.random()*6).toFixed(1)+'px';
      layer.appendChild(s);
      s.addEventListener('animationend',()=>s.remove());
    });
  }
}
// 把外观设置应用到页面（主题 + 登录背景）
function applyAppearance(cfg){
  cfg = cfg || APPEARANCE_DEFAULT;
  state.appearance = cfg;
  // 主题
  const theme = cfg.theme || 'light';
  const dark = theme==='dark' || (theme==='system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  // 登录/注册背景
  const wrap = document.getElementById('authView');
  if(wrap){
    let bg='';
    if(cfg.bgMode==='color') bg = cfg.bgColor || APPEARANCE_DEFAULT.bgColor;
    else if(cfg.bgMode==='image' && cfg.bgImage) bg = `url("${String(cfg.bgImage).replace(/"/g,'%22')}") center/cover no-repeat`;
    else bg = BG_PRESETS[cfg.bgPreset] || BG_PRESETS.codebreeze;
    wrap.style.background = bg;
    updateCodeLayer(cfg);
  }
}
// 跟随系统主题时监听系统变化
if(window.matchMedia){
  try{ window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', ()=>{
    if(state.appearance && state.appearance.theme==='system') applyAppearance(state.appearance);
  }); }catch(e){}
}
function appearanceHtml(){
  const c = Object.assign({}, APPEARANCE_DEFAULT, state.appearance||{});
  return `<div class="hint">外观设置为全局设置，保存后对所有账户生效。主题即时切换；登录背景支持渐变预设（含代码清风）、纯色或图片地址（可填图片 API 接口）。</div>
    <div class="sec"><div class="sec-t">主题模式</div>
      <div class="form-row"><label>界面主题</label>
        <select id="apTheme" class="ap-select" onchange="previewTheme()">
          <option value="light" ${c.theme==='light'?'selected':''}>浅色</option>
          <option value="dark" ${c.theme==='dark'?'selected':''}>深色</option>
          <option value="system" ${c.theme==='system'?'selected':''}>跟随系统</option>
        </select></div>
      <p class="muted" style="font-size:12px">跟随系统会根据操作系统的深色/浅色偏好自动切换。</p></div>
    <div class="sec"><div class="sec-t">登录 / 注册页背景</div>
      <div class="form-row"><label>背景方式</label>
        <select id="apBgMode" class="ap-select" onchange="onBgModeChange()">
          <option value="gradient" ${c.bgMode==='gradient'?'selected':''}>渐变预设</option>
          <option value="color" ${c.bgMode==='color'?'selected':''}>纯色</option>
          <option value="image" ${c.bgMode==='image'?'selected':''}>图片地址 / API</option>
        </select></div>
      <div id="apBgGradient" ${c.bgMode==='gradient'?'':'style="display:none"'}>
        <div class="form-row"><label>渐变预设</label>
          <select id="apBgPreset" class="ap-select" onchange="previewAppearance()">
            <option value="codebreeze" ${(c.bgPreset==='codebreeze'||c.bgPreset==='workbuddy')?'selected':''}>代码清风</option>
            <option value="blue" ${c.bgPreset==='blue'?'selected':''}>科技蓝</option>
            <option value="purple" ${c.bgPreset==='purple'?'selected':''}>优雅紫</option>
            <option value="green" ${c.bgPreset==='green'?'selected':''}>清新绿</option>
            <option value="sunset" ${c.bgPreset==='sunset'?'selected':''}>暖阳橙</option>
            <option value="dark" ${c.bgPreset==='dark'?'selected':''}>深灰</option>
          </select></div></div>
      <div id="apBgColor" ${c.bgMode==='color'?'':'style="display:none"'}>
        <div class="form-row"><label>背景颜色</label><input type="color" id="apBgColorVal" value="${esc(c.bgColor||'#2563eb')}" onchange="previewAppearance()" style="width:80px;height:38px;padding:2px;border:1px solid var(--line);border-radius:8px"></div></div>
      <div id="apBgImage" ${c.bgMode==='image'?'':'style="display:none"'}>
        <div class="form-row"><label>图片地址 / API</label><input type="text" id="apBgImageVal" value="${esc(c.bgImage||'')}" placeholder="https://… 例如 https://picsum.photos/1920/1080" onchange="previewAppearance()"></div>
        <p class="muted" style="font-size:12px">可填任意图片直链，或返回图片的 API 地址（如 picsum.photos、bing 壁纸 API 等）。</p></div>
      <div style="margin-top:10px"><button class="primary sm" onclick="saveAppearance()">保存外观设置</button>
        <button class="ghost2 sm" onclick="resetAppearance()">恢复默认</button></div></div>`;
}
function onBgModeChange(){
  const m=document.getElementById('apBgMode').value;
  const g=document.getElementById('apBgGradient'),c=document.getElementById('apBgColor'),i=document.getElementById('apBgImage');
  if(g)g.style.display=m==='gradient'?'':'none';
  if(c)c.style.display=m==='color'?'':'none';
  if(i)i.style.display=m==='image'?'':'none';
  previewAppearance();
}
function readAppearanceForm(){
  return {
    theme: document.getElementById('apTheme').value,
    bgMode: document.getElementById('apBgMode').value,
    bgPreset: (document.getElementById('apBgPreset')||{}).value || 'codebreeze',
    bgColor: (document.getElementById('apBgColorVal')||{}).value || '#2563eb',
    bgImage: (document.getElementById('apBgImageVal')||{}).value || '',
  };
}
function previewTheme(){
  const t=document.getElementById('apTheme').value;
  const dark = t==='dark' || (t==='system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark?'dark':'light');
}
function previewAppearance(){
  const cfg=readAppearanceForm();
  state.appearance=cfg;
  // 仅预览背景（主题跟随 previewTheme 即时应用）
  const wrap=document.getElementById('authView');
  if(!wrap)return;
  let bg='';
  if(cfg.bgMode==='color')bg=cfg.bgColor;
  else if(cfg.bgMode==='image'&&cfg.bgImage)bg=`url("${String(cfg.bgImage).replace(/"/g,'%22')}") center/cover no-repeat`;
  else bg=BG_PRESETS[cfg.bgPreset]||BG_PRESETS.codebreeze;
  wrap.style.background=bg;
  updateCodeLayer(cfg);
}
async function loadAppearance(){
  try{ const cfg=await apiGet('/api/settings/appearance'); applyAppearance(cfg); if(state.subtab==='appearance')render(); }
  catch(e){ toast(e.message,'err'); }
}
async function saveAppearance(){
  const cfg=readAppearanceForm();
  try{ const saved=await apiSend('PUT','/api/settings/appearance',cfg); applyAppearance(saved); toast('外观设置已保存','ok'); render(); }
  catch(e){ toast(e.message,'err'); }
}
async function resetAppearance(){
  try{ const saved=await apiSend('PUT','/api/settings/appearance',APPEARANCE_DEFAULT); applyAppearance(saved); toast('已恢复默认外观','ok'); render(); }
  catch(e){ toast(e.message,'err'); }
}

function auditHtml(){ return `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;gap:8px;flex-wrap:wrap"><span class="muted" style="font-size:13px">记录关键操作：登录/登出、导出、迁移、改密、权限变更、备份恢复等。</span><button class="ghost2 sm" onclick="clearAudit()">清空日志</button></div><div id="auditList"><small class="muted">加载中…</small></div>`; }
async function loadAudit(){ try{ const rows=await apiGet('/api/audit'); const box=document.getElementById('auditList'); if(!box)return;
  box.innerHTML=rows.length?rows.map(a=>`<div class="audit-item"><span class="at">${fmtFull(a.ts)}</span><span class="aa">${esc(a.username||'-')}</span><span class="tag gray">${esc(a.action)}</span><span style="color:var(--muted)">${esc(a.detail||'')}</span><span class="at" style="margin-left:auto">${esc(a.ip||'')}</span></div>`).join(''):'<div class="empty">暂无审计记录</div>'; }catch(e){toast(e.message,'err');} }
async function clearAudit(){ if(!confirm('确定清空全部审计日志？'))return; try{ await apiDelete('/api/audit'); toast('已清空','ok'); loadAudit(); }catch(e){toast(e.message,'err');} }

/* ================= AI 助手 ================= */
const AI_DEFAULT_CFG={enabled:false,provider:'cloud',cloudProvider:'deepseek',apiKey:'',apiBase:'',chatModel:'deepseek-chat',embedProvider:'cloud',embedModel:'text-embedding-v3',ollamaBase:'http://127.0.0.1:11434',ollamaChatModel:'qwen2.5:7b',ollamaEmbedModel:'nomic-embed-text',temperature:0.5,maxTokens:1500,timeout:40,dailyQuota:100,userQuota:30,cacheEnabled:true};
let aiChatHistory=[]; // [{role,content}]

// ---------- AI 助手对话页 ----------
function renderAI(){
  const head=pageHead('AI 助手','');
  const canKb=can('ai','kb');
  $('#view').innerHTML=head+`<div class="ai-chat-wrap">
    <div class="ai-chat-bar">
      <span class="tag blue">${AI_ICON} 智能助手</span>
      <button class="ghost2 sm" onclick="aiQuick('kbstatus')">📚 知识库状态</button>
      ${canKb?'<button class="ghost2 sm" onclick="rebuildKb()">🔄 重建索引</button>':''}
    </div>
    <div class="ai-chat-body" id="aiChatBody"></div>
    <div class="ai-chat-input">
      <textarea id="aiChatText" rows="2" placeholder="输入问题或指令…（Enter 发送）" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();aiSendChat()}"></textarea>
      <button class="primary" onclick="aiSendChat()" id="aiSendBtn">发送</button>
    </div>
  </div>`;
  aiRenderHistory();
}
function aiRenderHistory(){
  const box=document.getElementById('aiChatBody'); if(!box)return;
  if(!aiChatHistory.length){
    box.innerHTML=`<div class="ai-welcome"><div class="ai-welcome-ico">${AI_ICON}</div><h3>你好，我是 TaskFlow AI 助手</h3>
      <p>我可以帮你润色需求、拆解任务，也能用自然语言查询和语义搜索你的数据。</p>
      <div class="ai-quick-grid">
        <button onclick="aiQuick('polish')">✍️ 润色一段需求</button>
        <button onclick="aiQuick('decompose')">🧩 拆解需求为任务</button>
        <button onclick="aiQuick('query')">🔍 查询待办事项</button>
      </div></div>`;
    return;
  }
  box.innerHTML=aiChatHistory.map(m=>{
    if(m.role==='user') return `<div class="ai-msg user"><div class="ai-msg-bubble">${esc(m.content)}</div></div>`;
    return `<div class="ai-msg bot"><div class="ai-msg-bubble">${aiFormat(m.content)}</div></div>`;
  }).join('');
  box.scrollTop=box.scrollHeight;
}
function aiFormat(s){ // 简单 markdown：**粗体**、`代码`、换行
  return esc(s||'').replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/`(.+?)`/g,'<code>$1</code>').replace(/\n/g,'<br>');
}
async function aiSendChat(){
  const inp=document.getElementById('aiChatText'); if(!inp)return;
  const msg=inp.value.trim(); if(!msg)return toast('请输入内容','err');
  inp.value='';
  aiChatHistory.push({role:'user',content:msg});
  aiChatHistory.push({role:'assistant',content:'<span class="ai-typing">思考中…</span>'});
  aiRenderHistory();
  const btn=document.getElementById('aiSendBtn'); if(btn){btn.disabled=true;btn.textContent='生成中';}
  try{
    const ctx=aiChatHistory.slice(-6,-2).map(m=>m.content).join('\n');
    const r=await apiSend('POST','/api/ai/chat',{message:msg,context:ctx});
    aiChatHistory[aiChatHistory.length-1]={role:'assistant',content:r.text||'（无返回内容）'};
  }catch(e){
    aiChatHistory[aiChatHistory.length-1]={role:'assistant',content:'⚠️ '+e.message};
  }finally{
    if(btn){btn.disabled=false;btn.textContent='发送';}
    aiRenderHistory();
  }
}
async function aiQuick(kind){
  if(kind==='polish') return aiQuickPrompt('润色需求','请粘贴要润色的需求标题和内容，我来帮你优化表达。');
  if(kind==='decompose') return aiQuickPrompt('拆解任务','请粘贴需求标题和内容，我会把它拆成可执行的任务清单。');
  if(kind==='query') return aiQuickPrompt('智能查询','用一句话描述你想查什么，例如"查看所有逾期的进行中任务"。');
  if(kind==='kbstatus'){
    if(state.view!=='ai'){state.view='ai';render();}
    try{const s=await apiGet('/api/ai/kb/status');
      toast(`知识库：${s.chunks} 片，模型 ${s.embedModel||'未建立'}${s.modelMismatch?'（模型已变更，建议重建）':''}`,'ok');
    }catch(e){toast(e.message,'err');} return;
  }
}
function aiQuickPrompt(title,hint){
  showModal(title,`<div class="hint">${esc(hint)}</div><label>标题<input type="text" id="aiqTitle" placeholder="标题（可选）"></label><label>内容<textarea id="aiqContent" rows="5" placeholder="在这里粘贴内容">${(aiChatHistory.filter(m=>m.role==='user').slice(-1)[0]||{}).content||''}</textarea></label>`,async()=>{
    const title=document.getElementById('aiqTitle').value.trim();
    const content=document.getElementById('aiqContent').value.trim();
    if(!content)return toast('请填写内容','err');
    closeModal();
    await aiRunTask(title.includes('拆解')?'decompose':(title.includes('查询')?'query':'polish'),{title,content,question:content});
  });
}
async function aiRunTask(feature,payload){
  if(state.view!=='ai'){state.view='ai';render();}
  aiChatHistory.push({role:'user',content:payload.question||payload.content||feature});
  aiChatHistory.push({role:'assistant',content:'<span class="ai-typing">思考中…</span>'});
  aiRenderHistory();
  const ep={polish:'polish',decompose:'decompose',query:'query'}[feature]||'chat';
  try{
    const r=await apiSend('POST','/api/ai/'+ep,payload);
    let out=r.text||'';
    if(feature==='decompose'&&r.tasks&&r.tasks.length){
      out='已拆解为 '+r.tasks.length+' 个任务：\n'+r.tasks.map((t,i)=>`${i+1}. ${t.title}（${t.estHours}h）：${t.content}`).join('\n');
    }
    if(feature==='query'){
      out=`匹配到 ${r.count} 条${r.module==='req'?'需求':'任务'}：\n`+(r.items||[]).map(x=>'• '+x.title).join('\n');
    }
    aiChatHistory[aiChatHistory.length-1]={role:'assistant',content:out||'（无返回内容）'};
  }catch(e){ aiChatHistory[aiChatHistory.length-1]={role:'assistant',content:'⚠️ '+e.message}; }
  aiRenderHistory();
}
async function aiDecomposeReq(reqId){
  const r=state.requirements.find(x=>x.id===reqId); if(!r)return;
  try{
    toast('AI 正在拆解需求…','ok');
    const res=await apiSend('POST','/api/ai/decompose',{title:r.title,content:r.content});
    const tasks=res.tasks||[];
    if(!tasks.length)return toast('AI 未返回有效任务，请检查需求内容','err');
    // 展示拆解结果，用户勾选后批量创建
    showModal(AI_ICON+' AI 拆解结果（'+tasks.length+' 个任务）',`
      <div class="hint">已根据需求生成以下任务，勾选需要创建的项，可修改标题后确认。日期默认取需求计划期。</div>
      <div class="ai-decompose-list">${tasks.map((t,i)=>`<label class="ai-dec-item" data-hours="${(+t.estHours||1)}"><input type="checkbox" checked data-i="${i}"><span class="adi-title"><input type="text" class="adi-t" value="${esc(t.title||'任务'+(i+1))}"></span><span class="adi-h">${(+t.estHours||1)}h</span><span class="adi-c">${esc(t.content||'')}</span></label>`).join('')}</div>`,
      async()=>{
        const picked=[...document.querySelectorAll('.ai-dec-item')].filter(el=>el.querySelector('input[type=checkbox]').checked).map(el=>({
          title:el.querySelector('.adi-t').value.trim(), content:el.querySelector('.adi-c').textContent.trim(),
          hours:Math.max(0.5, +el.dataset.hours||1), // B4：沿用模型建议工时，不再写死 1h
        })).filter(x=>x.title);
        if(!picked.length)return toast('请至少勾选一个任务','err');
        closeModal();
        let n=0; const fails=[];
        for(const t of picked){
          const obj={id:uid(),parentId:'',requirementId:reqId,title:t.title,content:t.content,
            planStart:r.planStart||todayStr(),planEnd:r.planEnd||todayStr(),estHours:t.hours,progress:0,status:'todo',
            codeBefore:'',codeAfter:'',actualStart:'',actualEnd:'',actualHours:0,completeNote:'',completedAt:0,
            createdAt:Date.now(),updatedAt:Date.now(),attachments:[],history:[]};
          addHistory(obj,'AI 拆解创建',`由需求「${r.title}」AI 拆解生成`);
          try{await apiSend('POST','/api/tasks'+ALL_Q(),obj); n++;}
          catch(e){fails.push(`「${t.title}」：${e.message||'未知错误'}`);} // O11：汇总失败原因
        }
        await loadData(); render();
        if(fails.length) toast(`已创建 ${n} 个任务，${fails.length} 个失败：${fails.slice(0,3).join('；')}${fails.length>3?'…':''}`,'err');
        else toast(`已创建 ${n} 个任务`,'ok');
      },true);
  }catch(e){toast(e.message,'err');}
}
async function rebuildKb(){
  if(!confirm('重建知识库索引会重新分析全部需求与任务，可能需要一点时间。确定继续？'))return;
  toast('正在重建索引…','ok');
  try{const r=await apiSend('POST','/api/ai/kb/rebuild',{});toast(`索引完成：${r.embedded} 片${r.errors?'，失败 '+r.errors+' 片':''}`,'ok');}
  catch(e){toast(e.message,'err');}
}

// ---------- 编辑弹窗里的 AI 按钮 ----------
async function aiPolishField(srcId,dstId){
  const src=document.getElementById(srcId),dst=document.getElementById(dstId);
  if(!src||!dst)return;
  const title=(document.getElementById('reqTitle')||document.getElementById('tTitle'))?.value||'';
  try{
    toast('AI 润色中…','ok');
    const r=await apiSend('POST','/api/ai/polish',{title,content:src.value});
    dst.value=r.text||dst.value; toast('润色完成，已填入，请检查后保存','ok');
  }catch(e){toast(e.message,'err');}
}
async function aiAcceptanceField(srcId,dstId){
  const src=document.getElementById(srcId),dst=document.getElementById(dstId);
  if(!src||!dst)return;
  const title=(document.getElementById('reqTitle')||document.getElementById('tTitle'))?.value||'';
  try{
    toast('生成验收标准中…','ok');
    const r=await apiSend('POST','/api/ai/acceptance',{title,content:src.value});
    dst.value=(dst.value?dst.value+'\n':'')+(r.text||''); toast('已追加到内容框','ok');
  }catch(e){toast(e.message,'err');}
}

// ---------- AI 设置（设置页子标签） ----------
function aiConfigHtml(){
  return `<div class="hint">AI 功能需先启用并选择模型来源。云端 API 需在下方填写密钥（仅保存在服务器，不会下发到浏览器）；本地 Ollama 需在本机运行并填写地址。</div>
    <div id="aiCfgBox"><small class="muted">加载中…</small></div>`;
}
async function loadAiConfig(){
  try{
    const c=await apiGet('/api/ai/config'); const box=document.getElementById('aiCfgBox'); if(!box)return;
    const ckV=(v)=>v?'checked':'';
    box.innerHTML=`
    <div class="form-row"><label class="switch-line"><input type="checkbox" id="aiEnabled" ${ckV(c.enabled)}> 启用 AI 功能</label></div>
    <div class="row2">
      <label>对话模型来源<select id="aiProvider" onchange="aiProviderChange()">
        <option value="cloud" ${c.provider==='cloud'?'selected':''}>☁️ 云端 API</option>
        <option value="ollama" ${c.provider==='ollama'?'selected':''}>🏠 本地 Ollama</option>
      </select></label>
      <label>向量模型来源<select id="aiEmbedProvider">
        <option value="cloud" ${c.embedProvider==='cloud'?'selected':''}>☁️ 云端</option>
        <option value="ollama" ${c.embedProvider==='ollama'?'selected':''}>🏠 本地 Ollama</option>
      </select></label>
    </div>
    <div id="aiCloudCfg">
      <div class="row2">
        <label>云服务商<select id="aiCloudProvider">
          <option value="deepseek" ${c.cloudProvider==='deepseek'?'selected':''}>DeepSeek</option>
          <option value="qwen" ${c.cloudProvider==='qwen'?'selected':''}>通义千问</option>
          <option value="hunyuan" ${c.cloudProvider==='hunyuan'?'selected':''}>混元</option>
          <option value="openai" ${c.cloudProvider==='openai'?'selected':''}>OpenAI 兼容</option>
        </select></label>
        <label>对话模型<input type="text" id="aiChatModel" value="${esc(c.chatModel||'')}"></label>
      </div>
      <label>API Key ${c.apiKeySet?'<span class="tag green">已设置</span>':'<span class="tag warn">未设置</span>'}<input type="password" id="aiApiKey" placeholder="${c.apiKeySet?'留空表示不修改':'粘贴 API Key'}"></label>
      <label>自定义接口地址（可选，OpenAI 兼容）<input type="text" id="aiApiBase" value="${esc(c.apiBase||'')}" placeholder="留空使用内置默认端点"></label>
      <label>向量模型<input type="text" id="aiEmbedModel" value="${esc(c.embedModel||'')}"></label>
    </div>
    <div id="aiOllamaCfg">
      <div class="row2">
        <label>Ollama 地址<input type="text" id="aiOllamaBase" value="${esc(c.ollamaBase||'')}"></label>
        <label>对话模型<input type="text" id="aiOllamaChat" value="${esc(c.ollamaChatModel||'')}"></label>
      </div>
      <label>向量模型<input type="text" id="aiOllamaEmbed" value="${esc(c.ollamaEmbedModel||'')}"></label>
    </div>
    <div class="row2">
      <label>温度（0~1）<input type="number" id="aiTemp" min="0" max="1" step="0.1" value="${c.temperature}"></label>
      <label>最大输出 token<input type="number" id="aiMaxTok" min="100" step="100" value="${c.maxTokens}"></label>
    </div>
    <div class="row2">
      <label>全局每日上限（0=不限）<input type="number" id="aiDayQuota" min="0" value="${c.dailyQuota}"></label>
      <label>每人每日上限（0=不限）<input type="number" id="aiUserQuota" min="0" value="${c.userQuota}"></label>
    </div>
    <div class="form-row"><label class="switch-line"><input type="checkbox" id="aiCache" ${ckV(c.cacheEnabled)}> 启用结果缓存（相同输入不重复消耗 token）</label></div>
    <div id="aiKbBox" class="ai-kb-status"></div>
    <div class="perm-footer"><div class="muted" style="font-size:12px">切换向量模型来源后需重建知识库索引</div>
      <div><button class="ghost2" onclick="testAiConfig()">测试连接</button> <button class="ghost2" onclick="rebuildKb()">重建知识库</button> <button class="primary" onclick="saveAiConfig()">保存 AI 设置</button></div>
    </div>`;
    aiProviderChange(); loadAiKbStatus();
  }catch(e){toast(e.message,'err');}
}
function aiProviderChange(){
  const p=document.getElementById('aiProvider'); if(!p)return;
  document.getElementById('aiCloudCfg').style.display=p.value==='cloud'?'':'none';
  document.getElementById('aiOllamaCfg').style.display=p.value==='ollama'?'':'none';
}
async function saveAiConfig(){
  const g=id=>document.getElementById(id);
  const payload={
    enabled:g('aiEnabled').checked, provider:g('aiProvider').value, embedProvider:g('aiEmbedProvider').value,
    cloudProvider:g('aiCloudProvider').value, chatModel:g('aiChatModel').value.trim(), apiKey:g('aiApiKey').value.trim(),
    apiBase:g('aiApiBase').value.trim(), embedModel:g('aiEmbedModel').value.trim(),
    ollamaBase:g('aiOllamaBase').value.trim(), ollamaChatModel:g('aiOllamaChat').value.trim(), ollamaEmbedModel:g('aiOllamaEmbed').value.trim(),
    temperature:parseFloat(g('aiTemp').value)||0, maxTokens:parseInt(g('aiMaxTok').value)||1500, timeout:40,
    dailyQuota:parseInt(g('aiDayQuota').value)||0, userQuota:parseInt(g('aiUserQuota').value)||0,
    cacheEnabled:g('aiCache').checked,
  };
  try{await apiSend('PUT','/api/ai/config',payload);toast('AI 设置已保存','ok');loadAiConfig();}
  catch(e){toast(e.message,'err');}
}
async function testAiConfig(){
  // 先保存再测试，确保测的是当前填写的配置
  await saveAiConfig();
  try{const r=await apiSend('POST','/api/ai/config/test',{});toast(r.msg,'ok');}
  catch(e){toast('连接失败：'+e.message,'err');}
}
async function loadAiKbStatus(){
  const box=document.getElementById('aiKbBox'); if(!box)return;
  try{const s=await apiGet('/api/ai/kb/status');
    box.innerHTML=`<div class="ai-kb-line">📚 知识库：<b>${s.chunks}</b> 片切片，${s.embedded} 片已向量化${s.lastIndexed?' · 更新于 '+fmtFull(s.lastIndexed*1000):''}</div>
      ${s.modelMismatch?`<div class="ai-kb-warn">⚠️ 索引由 ${esc(s.embedModel)} 建立，当前模型为 ${esc(s.currentModel)}，请重建索引。</div>`:''}`;
  }catch(e){box.innerHTML='<small class="muted">知识库状态加载失败</small>';}
}
function aiUsageHtml(){
  return `<div class="hint">AI 功能调用记录与配额使用情况。</div><div id="aiUsageBox"><small class="muted">加载中…</small></div>`;
}
async function loadAiUsage(){
  const box=document.getElementById('aiUsageBox'); if(!box)return;
  try{const d=await apiGet('/api/ai/usage');
    const rows=d.items||[];
    box.innerHTML=(rows.length?rows.map(x=>`<div class="audit-item"><span class="at">${fmtFull(x.ts)}</span><span class="aa">${esc(x.username||'-')}</span><span class="tag ${x.ok?'green':'danger'}">${esc(x.feature)}</span><span style="color:var(--muted)">${esc(x.model||'')} · 入${x.inTok||0}/出${x.outTok||0} token</span>${x.err?`<span class="tag danger" title="${esc(x.err)}">失败</span>`:''}</div>`).join(''):'<div class="empty">暂无调用记录</div>');
  }catch(e){box.innerHTML='<div class="empty">加载失败：'+esc(e.message)+'</div>';}
}

/* ================= 登录 / 注册视图 ================= */
function showAuth(){ $('#appShell').hidden=true; $('#authView').hidden=false; }
function showApp(){ $('#authView').hidden=true; $('#appShell').hidden=false; }
function markInvalid(el, bad){ el.classList.toggle('invalid', !!bad); }

function bindAuthUI(){
  $$('.atab').forEach(b=>b.onclick=()=>{
    $$('.atab').forEach(x=>x.classList.remove('active')); b.classList.add('active');
    const login=b.dataset.tab==='login'; $('#loginForm').hidden=!login; $('#registerForm').hidden=login;
    $('#loginErr').textContent=''; $('#regErr').textContent='';
  });

  $('#loginForm').onsubmit=async ev=>{
    ev.preventDefault(); const err=$('#loginErr'); err.textContent='';
    const uEl=$('#loginUser'), pEl=$('#loginPass');
    const u=uEl.value.trim(), p=pEl.value;
    markInvalid(uEl,false); markInvalid(pEl,false);
    // 前端输入判断
    if(!u && !p){ err.textContent='请输入账户名和密码'; markInvalid(uEl,true); markInvalid(pEl,true); return; }
    if(!u){ err.textContent='请输入账户名'; markInvalid(uEl,true); return; }
    if(!p){ err.textContent='请输入密码'; markInvalid(pEl,true); return; }
    try{ const r=await apiSend('POST','/api/auth/login',{username:u,password:p}); state.user=r.user; await afterLogin(); }
    catch(e){ err.textContent=e.message; }
  };

  $('#regPass').oninput=ev=>{ const v=ev.target.value; const score=pwdScore(v); const el=$('#pwdScore');
    el.style.width=(score*100)+'%'; el.style.background=score<0.5?'#dc2626':score<0.8?'#d97706':'#15803d'; };

  $('#registerForm').onsubmit=async ev=>{
    ev.preventDefault(); const err=$('#regErr'); err.textContent='';
    const uEl=$('#regUser'), pEl=$('#regPass'), p2El=$('#regPass2');
    const u=uEl.value.trim(), p=pEl.value, p2=p2El.value;
    [uEl,pEl,p2El].forEach(e=>markInvalid(e,false));
    // 前端输入判断
    if(!u && !p && !p2){ err.textContent='请填写账户名、密码与确认密码'; [uEl,pEl,p2El].forEach(e=>markInvalid(e,true)); return; }
    if(!u){ err.textContent='请输入账户名'; markInvalid(uEl,true); return; }
    if(!p){ err.textContent='请输入密码'; markInvalid(pEl,true); return; }
    if(!p2){ err.textContent='请再次输入密码'; markInvalid(p2El,true); return; }
    if(p!==p2){ err.textContent='两次密码不一致'; markInvalid(pEl,true); markInvalid(p2El,true); return; }
    if(p.length<8 || !/[^A-Za-z0-9]/.test(p)){ err.textContent='密码需至少 8 位且包含特殊字符'; markInvalid(pEl,true); return; }
    try{ const r=await apiSend('POST','/api/auth/register',{username:u,password:p,nickname:$('#regNick').value.trim()}); state.user=r.user; await afterLogin(); }
    catch(e){ err.textContent=e.message; }
  };
}
function pwdScore(p){ let s=0; if(p.length>=8)s+=0.4; if(/[A-Z]/.test(p)&&/[a-z]/.test(p))s+=0.2; if(/\d/.test(p))s+=0.2; if(/[^A-Za-z0-9]/.test(p))s+=0.2; return Math.min(1,s); }
async function afterLogin(){
  aiChatHistory=[]; // 切换账号时清空 AI 对话，避免跨账户会话残留
  state.inbox=[]; state.inboxLoaded=false;
  state.allData=false; state.tlDate=null; state.tlFilter='done'; // 重置数据范围、时间线日期游标与足迹筛选，避免跨账户残留
  const me=await apiGet('/api/auth/me'); state.user=me.user; state.perms=me.perms||{}; state.dictMap=me.dictMap||{}; showApp();
  state.view='home'; render();                 // 先渲染骨架，保证导航/内容始终可见
  try{ await loadData(); render(); }catch(e){} // 再异步加载数据；失败也不影响已渲染的界面
  loadVersionInfo();                           // 异步获取版本与新版本提示（失败静默）
  toast('欢迎，'+(state.user.nickname||state.user.username),'ok');
}
async function loadPublicAppearance(){ try{ const cfg=await apiGet('/api/appearance/public'); applyAppearance(cfg||APPEARANCE_DEFAULT);
  // O8：关闭注册时隐藏注册入口，避免用户看到无法提交的注册表单
  const allow=!cfg || cfg.allowRegister!==false;
  $$('.atab[data-tab="register"]').forEach(b=>b.hidden=!allow);
  if(!allow){ const rf=document.getElementById('registerForm'); if(rf)rf.hidden=true;
    const lt=document.querySelector('.atab[data-tab="login"]'); if(lt)lt.click(); }
}catch(e){ applyAppearance(APPEARANCE_DEFAULT); } }
async function doLogout(){
  try{ await apiSend('POST','/api/auth/logout',{}); }catch(e){}
  state.user=null; state.requirements=[]; state.tasks=[]; state.tableCache={}; state.mobDetail=false;
  state.inbox=[]; state.inboxLoaded=false; state.allData=false; state.tlDate=null; state.tlFilter='done';
  state.versionInfo=null; state.ignoredVersion=''; state.versionChecking=false;
  aiChatHistory=[]; // 退出登录即清空 AI 对话，防止下一位登录者看到历史会话
  // 清空登录/注册表单的账号密码与错误提示，避免残留
  ['loginUser','loginPass','regUser','regNick','regPass','regPass2'].forEach(id=>{ const el=document.getElementById(id); if(el) el.value=''; });
  ['loginErr','regErr','imPreview','xPreview'].forEach(id=>{ const el=document.getElementById(id); if(el) el.textContent=''; });
  const meter=document.getElementById('pwdScore'); if(meter) meter.style.width='0';
  $$('.auth-form input.invalid').forEach(el=>el.classList.remove('invalid'));
  showAuth();
}

/* ================= 移动端自定义下拉 =================
   部分 Android WebView 的原生 <select> 弹出层会向左上漂移，
   移动端统一改为自定义浮层：拦截 pointerdown，用 fixed + getBoundingClientRect 定位，不依赖原生 popup。 */
let selPop=null, selPopFor=null;
function closeSelPop(){ if(selPop){ selPop.remove(); selPop=null; selPopFor=null; } }
function openSelPop(sel){
  closeSelPop();
  const opts=Array.from(sel.options||[]);
  if(!opts.length) return;
  const rect=sel.getBoundingClientRect();
  const pop=document.createElement('div');
  pop.className='sel-pop';
  pop.innerHTML=opts.map(o=>`<div class="sel-pop-item${o.selected?' selected':''}" data-v="${esc(o.value)}">${esc(o.text)}</div>`).join('');
  document.body.appendChild(pop);
  const vw=window.innerWidth, vh=window.innerHeight;
  const w=Math.max(rect.width, 110);
  pop.style.width=w+'px';
  const ph=pop.offsetHeight;
  let left=Math.min(rect.left, vw-w-8); if(left<8)left=8;
  let top=rect.bottom+2; if(top+ph>vh-8) top=Math.max(8, rect.top-ph-2);
  pop.style.left=left+'px'; pop.style.top=top+'px';
  pop.addEventListener('click', e=>{
    const it=e.target.closest('.sel-pop-item'); if(!it) return;
    sel.value=it.dataset.v;
    sel.dispatchEvent(new Event('change',{bubbles:true}));
    closeSelPop();
  });
  selPop=pop; selPopFor=sel;
}
// capture 阶段拦截，阻止原生 popup 打开
document.addEventListener('pointerdown', e=>{
  if(!isMobile()) return;
  const sel=e.target && e.target.closest ? e.target.closest('select') : null;
  if(sel && !sel.disabled){ e.preventDefault(); e.stopPropagation(); openSelPop(sel); }
}, true);
// 点击外部 / 滚动 / 缩放关闭浮层
document.addEventListener('pointerdown', e=>{
  if(selPop && (!e.target.closest || !e.target.closest('.sel-pop')) && e.target!==selPopFor) closeSelPop();
});
window.addEventListener('scroll', closeSelPop, true);
window.addEventListener('resize', closeSelPop);

/* ================= 飞书风格统一日期选择器 =================
   保留原生 <input type="date" class="dp-native"> 作为值载体（原有 .value / min / max / onchange 逻辑零改动复用），
   在其旁生成 .dp 触发器与共享浮层日历；值格式仍为 YYYY-MM-DD，后端零改动。
   覆盖：需求筛选、任务筛选、需求表单、任务表单、完成任务弹窗。 */
const DP_CAL = '<svg class="cal" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></svg>';
const DP_CAR = '<svg class="car" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9l6 6 6-6"/></svg>';
let dpCur = null, dpViewY = new Date().getFullYear(), dpViewM = new Date().getMonth(), dpFrom = '', dpTo = '';
function dpPad(n) { return String(n).padStart(2, '0'); }
function dpFmt(d) { return `${d.getFullYear()}-${dpPad(d.getMonth() + 1)}-${dpPad(d.getDate())}`; }
function dpParse(s) { const [y, m, d] = String(s || '').split('-').map(Number); return new Date(y, m - 1, d); }
function dpPlaceholder(inp) { return inp.getAttribute('title') || '请选择日期'; }
function dpSyncOne(inp) {
  let dp = inp.__dp;
  if (!dp || !dp.isConnected) {
    dp = document.createElement('div');
    const cls = ['dp'];
    if (inp.closest('.filter-row')) cls.push('dp-filter');
    else cls.push('full');
    if (inp.dataset.dpHideCar === '1') cls.push('hide-car');
    dp.className = cls.join(' ');
    dp.innerHTML = DP_CAL + '<span class="val"></span><span class="clr">×</span>' + DP_CAR;
    inp.insertAdjacentElement('afterend', dp);
    inp.__dp = dp; dp.__native = inp;
  }
  const v = inp.value || '';
  dp.dataset.val = inp.value || '';
  dp.dataset.dpGroup = inp.dataset.dpGroup || '';
  dp.dataset.role = inp.dataset.dpRole || '';
  const val = dp.querySelector('.val');
  val.textContent = v || dpPlaceholder(inp);
  val.classList.toggle('ph', !v);
  dp.classList.toggle('has-val', !!v);
  dp.classList.toggle('disabled', !!inp.disabled);
}
function syncDatePickers() { $$('input.dp-native').forEach(dpSyncOne); }
function dpGetPop() {
  let pop = document.getElementById('dpPop');
  if (pop) return pop;
  pop = document.createElement('div');
  pop.id = 'dpPop'; pop.className = 'dp-pop';
  pop.innerHTML = `<div class="p-days-view">
      <div class="p-head"><div class="p-nav"><button data-dp-act="prevM" title="上一月">‹</button></div>
        <button class="p-title" data-dp-act="title"></button>
        <div class="p-nav"><button data-dp-act="nextM" title="下一月">›</button></div></div>
      <div class="p-wk"><span>一</span><span>二</span><span>三</span><span>四</span><span>五</span><span>六</span><span>日</span></div>
      <div class="p-days"></div>
      <div class="p-foot"><button data-q="today">今天</button><button data-q="yesterday">昨天</button>
        <button data-q="week">近 7 天</button><button data-q="month">本月</button>
        <button class="clr" data-q="clear">清空</button></div>
    </div>
    <div class="p-ym" id="dpYm"><div class="p-head"><span style="font-size:13px;font-weight:600">选择月份</span>
      <button class="p-nav" data-dp-act="ymBack" style="width:auto;padding:0 8px;font-size:12px">返回</button></div>
      <div class="p-ym-grid"></div></div>`;
  document.body.appendChild(pop);
  return pop;
}
function dpClose() {
  if (dpCur) { dpCur.classList.remove('open'); dpCur = null; }
  const pop = document.getElementById('dpPop');
  if (pop) pop.classList.remove('show');
}
function dpPosition(dp) {
  const pop = dpGetPop(), r = dp.getBoundingClientRect();
  let left = r.left, top = r.bottom + 6;
  const pw = pop.offsetWidth || 264, ph = pop.offsetHeight || 300;
  if (left + pw > innerWidth - 10) left = innerWidth - pw - 10;
  if (top + ph > innerHeight - 10) top = Math.max(10, r.top - ph - 6);
  pop.style.left = Math.max(10, left) + 'px';
  pop.style.top = top + 'px';
}
function dpOpen(dp, keepView) {
  dpClose();
  dpCur = dp; dp.classList.add('open');
  const inp = dp.__native;
  if (inp.dataset.dpGroup === 'filterRange') {
    const f = document.getElementById('fltFrom'), t = document.getElementById('fltTo');
    dpFrom = (f ? f.value : '') || ''; dpTo = (t ? t.value : '') || '';
  }
  if (!keepView) {
    const v = inp.value || todayStr();
    const d = dpParse(v);
    dpViewY = d.getFullYear(); dpViewM = isNaN(d.getMonth()) ? (new Date()).getMonth() : d.getMonth();
  }
  const pop = dpGetPop();
  pop.classList.add('show');
  pop.querySelector('.p-days-view').style.display = 'block';
  pop.querySelector('.p-ym').classList.remove('show');
  dpRenderDays(); dpPosition(dp);
}
function dpRenderDays() {
  const pop = dpGetPop(), inp = dpCur && dpCur.__native;
  pop.querySelector('.p-title').textContent = `${dpViewY}年${dpViewM + 1}月`;
  const first = new Date(dpViewY, dpViewM, 1);
  const offset = (first.getDay() + 6) % 7;
  const start = new Date(dpViewY, dpViewM, 1 - offset);
  const range = inp && inp.dataset.dpGroup === 'filterRange';
  const min = inp ? inp.min || '' : '', max = inp ? inp.max || '' : '';
  const td = todayStr();
  let html = '';
  for (let i = 0; i < 42; i++) {
    const d = new Date(start); d.setDate(start.getDate() + i);
    const k = dpFmt(d), other = d.getMonth() !== dpViewM;
    let cls = 'p-day';
    if (other) cls += ' other';
    if (k === td) cls += ' today';
    const blocked = (min && k < min) || (max && k > max);
    if (blocked) cls += ' blocked';
    if (range) {
      if (dpFrom && dpTo && k > dpFrom && k < dpTo) cls += ' inrange';
      if (k === dpFrom && k === dpTo) cls += ' sel';
      else if (k === dpFrom) cls += ' sel rstart';
      else if (k === dpTo) cls += ' sel rend';
    } else if (inp && k === inp.value) cls += ' sel';
    html += `<button class="${cls}" data-date="${k}" ${blocked ? 'disabled' : ''}>${d.getDate()}</button>`;
  }
  pop.querySelector('.p-days').innerHTML = html;
}
function dpSetNative(inp, v, keepOpen) {
  if (inp.value !== v) {
    inp.value = v;
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    syncDatePickers();
  }
  if (!keepOpen) dpClose();
}
function dpPick(k) {
  if (!dpCur) return;
  const inp = dpCur.__native;
  const min = inp.min || '', max = inp.max || '';
  if ((min && k < min) || (max && k > max)) return;
  if (inp.dataset.dpGroup === 'filterRange') {
    const fromEl = document.getElementById('fltFrom'), toEl = document.getElementById('fltTo');
    if (inp.dataset.dpRole === 'from') {
      dpFrom = k; if (dpTo && dpTo < k) dpTo = '';
      dpSetNative(fromEl, dpFrom, true);
      dpSetNative(toEl, dpTo, true);
      dpCur = toEl.__dp; dpOpen(toEl.__dp, true); return;
    }
    if (dpFrom && k < dpFrom) { dpTo = dpFrom; dpFrom = k; dpSetNative(fromEl, dpFrom, true); }
    else dpTo = k;
    dpSetNative(toEl, dpTo, false); return;
  }
  dpSetNative(inp, k, false);
}
function dpQuick(q) {
  if (!dpCur) return;
  const inp = dpCur.__native, range = inp.dataset.dpGroup === 'filterRange';
  const clearBoth = () => {
    dpFrom = dpTo = '';
    dpSetNative(document.getElementById('fltFrom'), '', true);
    dpSetNative(document.getElementById('fltTo'), '', false);
  };
  if (q === 'clear') { if (range) clearBoth(); else dpSetNative(inp, '', false); return; }
  if (q === 'today') { dpPick(todayStr()); return; }
  const t = dpParse(todayStr());
  if (q === 'yesterday') { const d = new Date(t); d.setDate(d.getDate() - 1); dpPick(dpFmt(d)); return; }
  if (q === 'week') {
    const s = new Date(t); s.setDate(s.getDate() - 6);
    if (range) {
      dpFrom = dpFmt(s); dpTo = todayStr();
      dpSetNative(document.getElementById('fltFrom'), dpFrom, true);
      dpSetNative(document.getElementById('fltTo'), dpTo, false);
    } else dpPick(todayStr());
    return;
  }
  if (q === 'month') {
    if (range) {
      const s = new Date(dpViewY, dpViewM, 1), e = new Date(dpViewY, dpViewM + 1, 0);
      dpFrom = dpFmt(s); dpTo = dpFmt(e);
      dpSetNative(document.getElementById('fltFrom'), dpFrom, true);
      dpSetNative(document.getElementById('fltTo'), dpTo, false);
    } else dpPick(todayStr());
    return;
  }
}
document.addEventListener('click', e => {
  // <label> 会把点击转发给内部的隐藏原生 date input，忽略这次转发以免误关浮层
  if (e.target.closest && e.target.closest('input.dp-native')) return;
  const clr = e.target.closest('.dp .clr');
  if (clr) {
    e.stopPropagation();
    const dp = clr.closest('.dp'), inp = dp.__native;
    if (inp.dataset.dpGroup === 'filterRange') {
      dpFrom = dpTo = '';
      dpSetNative(document.getElementById('fltFrom'), '', true);
      dpSetNative(document.getElementById('fltTo'), '', false);
    } else dpSetNative(inp, '', false);
    return;
  }
  const dp = e.target.closest('.dp');
  if (dp && dp.__native) {
    e.preventDefault(); e.stopPropagation();
    closeSelPop();
    if (dpCur === dp && dp.classList.contains('open')) dpClose(); else dpOpen(dp);
    return;
  }
  const day = e.target.closest('.p-day');
  if (day && day.dataset.date) { e.stopPropagation(); dpPick(day.dataset.date); return; }
  const qBtn = e.target.closest('.p-foot button');
  if (qBtn) { e.stopPropagation(); dpQuick(qBtn.dataset.q); return; }
  const act = e.target.closest('[data-dp-act]');
  if (act) {
    e.stopPropagation();
    const a = act.dataset.dpAct, pop = dpGetPop();
    if (a === 'prevM') { dpViewM--; if (dpViewM < 0) { dpViewM = 11; dpViewY--; } dpRenderDays(); }
    else if (a === 'nextM') { dpViewM++; if (dpViewM > 11) { dpViewM = 0; dpViewY++; } dpRenderDays(); }
    else if (a === 'title') {
      pop.querySelector('.p-days-view').style.display = 'none';
      pop.querySelector('.p-ym').classList.add('show');
      const g = pop.querySelector('.p-ym-grid'); g.innerHTML = '';
      for (let m = 0; m < 12; m++) {
        const b = document.createElement('button');
        b.textContent = (m + 1) + '月'; b.dataset.dpAct = 'ym'; b.dataset.m = m;
        if (m === dpViewM) b.className = 'on';
        g.appendChild(b);
      }
    } else if (a === 'ym') {
      dpViewM = +act.dataset.m;
      pop.querySelector('.p-days-view').style.display = 'block';
      pop.querySelector('.p-ym').classList.remove('show');
      dpRenderDays();
    } else if (a === 'ymBack') {
      pop.querySelector('.p-days-view').style.display = 'block';
      pop.querySelector('.p-ym').classList.remove('show');
    }
    return;
  }
  if (!e.target.closest('#dpPop')) dpClose();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') dpClose(); });
window.addEventListener('scroll', () => { if (dpCur) dpPosition(dpCur); }, true);
window.addEventListener('resize', () => { if (dpCur) dpPosition(dpCur); });

/* ================= 启动 ================= */
(async function init(){
  bindAuthUI();
  await loadPublicAppearance();  // 登录前先应用主题与登录背景
  try{
    const me=await apiGet('/api/auth/me');
    if(me.logged){
      state.user=me.user; state.perms=me.perms||{}; state.dictMap=me.dictMap||{}; showApp();
      render();                                  // 先渲染骨架，杜绝空白页
      try{ await loadData(); render(); }catch(e){ } // 数据加载失败不影响界面
      loadVersionInfo();                         // 版本信息与新版本提示（失败静默）
    }
    else showAuth();
  }catch(e){ showAuth(); }
})();
