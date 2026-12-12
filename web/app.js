'use strict';
const $ = id => document.getElementById(id);
const defaults = {depends_on:.95,references:.85,shared_character:.2,shared_location:.1,shared_prop:.45,review_threshold:.35,decay:.85};
const labels = {depends_on:'状态依赖',references:'事件引用',shared_character:'共同人物',shared_location:'共同地点',shared_prop:'共同道具',review_threshold:'复核阈值',decay:'逐跳衰减'};
let config, fixtures=[], workspace=null, selected=null, plan=null, weights={...defaults};
const names={target:'直接修改',rewrite:'必须修复',review:'建议复核',preserve:'保留',candidate:'候选'};
function el(tag, text, cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function notice(text,error=false){$('notice').textContent=text;$('notice').className=error?'error':'';}
async function api(path,data){const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-Token':config.token},body:JSON.stringify(data)});const value=await r.json();if(!r.ok)throw new Error(value.error||`HTTP ${r.status}`);return value;}
let busy=false;
async function run(fn){if(busy)return;busy=true;document.body.classList.add('loading');for(const b of document.querySelectorAll('button'))b.disabled=true;try{await fn();}catch(e){notice(e.message,true);}finally{busy=false;document.body.classList.remove('loading');for(const b of document.querySelectorAll('button'))b.disabled=false;updateButtons();}}
function updateButtons(){updateTools();const enabled=!!workspace;for(const id of ['analyzeButton','generateButton','branchButton','exportButton','proposeButton'])$(id).disabled=!enabled || (id==='analyzeButton'&&!selected) || (id==='proposeButton'&&!selected);$('commitButton').disabled=!plan;$('rewriteButton').disabled=!plan;const p=workspace?.story.provenance;$('annotateButton').disabled=!enabled||!workspace.story.events.length;$('publishButton').disabled=!enabled||!!plan||p?.source!=='playwithoc-demo'||p?.annotation_status==='pending'||workspace.story.branch_id!==p?.source_branch;}
function invalidate(){plan=null;renderResults();renderGraph();updateButtons();}
async function projectList(){const rows=await api('/api/projects');$('projectSelect').replaceChildren();for(const p of rows){const o=el('option',`${p.title} · v${p.head}`);o.value=p.id;$('projectSelect').append(o);}if(workspace)$('projectSelect').value=workspace.id;}
async function openProject(id){workspace=await api(`/api/projects/${id}`);plan=null;selected=workspace.story.events[0]?.id||null;renderWorkspace();await projectList();localStorage.setItem('playwithoc-v2-project',id);}
function selectedEvent(){return workspace?.story.events.find(e=>e.id===selected);}
function selectEvent(id){selected=id;plan=null;renderEvents();renderEditor();renderResults();renderGraph();updateButtons();}
function renderWorkspace(){$('storyTitle').textContent=workspace.story.title;$('versionLabel').textContent=`v${workspace.version} · ${workspace.story.branch_id}`;$('eventCount').textContent=workspace.story.events.length;const p=workspace.story.provenance;$('legacyStatus').textContent=p?.source==='playwithoc-demo'?`当前来源：${p.saga_id||''} / ${p.episode} / ${p.source_branch}。语义图：${p.annotation_status==='pending'?'待补建，当前只有已知关系，不能据此认定其他事件不受影响':p.annotation_status==='model_checked'?'已通过模型检查（仍需作者核对）':'已有结构化契约，尚非独立语义验证'}。先保存修订，再应用到原故事。`:'原系统与图实验共享模型配置；图实验案例不会覆盖原故事。';renderEvents();renderEditor();renderTools();renderLocationReview();renderGraph();renderHistory();renderResults();updateButtons();}
function renderEvents(){const list=$('eventList');list.replaceChildren();for(const e of workspace.story.events){const card=el('button',undefined,`event-card ${e.id===selected?'active':''} ${e.status==='cancelled'?'cancelled':''}`);card.append(el('small',`${String(e.order).padStart(2,'0')} / ${e.id}`));if(e.important)card.append(el('span','✦','key'));card.append(el('strong',e.title+(e.locked?' 🔒':'')),el('small',sceneLabel(e.attributes)),el('p',e.text.length>85?e.text.slice(0,85)+'…':e.text));card.addEventListener('click',()=>selectEvent(e.id));list.append(card);}}
function renderEditor(){const e=selectedEvent();renderPoints(e);$('eventLocation').replaceChildren();for(const location of workspace.story.locations){if(location.id!==e?.location_id&&!usablePlace(location))continue;const o=el('option',location.name);o.value=location.id;$('eventLocation').append(o);}$('selectedId').textContent=e?.id||'—';$('eventTitle').value=e?.title||'';$('eventText').value=e?.text||'';$('eventLocation').value=e?.location_id||'';$('locationConfirmed').checked=e?.location_status==='confirmed';$('locationHint').textContent=e?.location_status==='confirmed'?'地点已确认。更改地点后请重新核对正文。':'地点待核对：选择或添加具体地点，再确认。未知地点不参与共同地点传播。';$('eventCancelled').checked=e?.status==='cancelled';$('eventImportant').checked=!!e?.important;$('contractEditor').value=e?JSON.stringify({summary:e.summary,participants:e.participants,requires:e.requires,effects:e.effects,references:e.references,importance_reason:e.importance_reason},null,2):'{}';$('repairEditor').value='';}
function editorPatch(){const contract=JSON.parse($('contractEditor').value);return {...contract,title:$('eventTitle').value,text:$('eventText').value,location_id:$('eventLocation').value,location_status:$('locationConfirmed').checked?'confirmed':(selectedEvent()?.location_status==='unknown'&&selectedEvent().location_id===$('eventLocation').value?'unknown':'proposed'),status:$('eventCancelled').checked?'cancelled':'active',important:$('eventImportant').checked};}
function renderWeights(){$('weightControls').replaceChildren();for(const [key,value]of Object.entries(weights)){const row=el('label',undefined,'weight-row');row.append(el('span',labels[key]));const input=el('input');input.type='range';input.min=0;input.max=key==='decay'?.99:1;input.step=.01;input.value=value;input.setAttribute('aria-label',labels[key]);const out=el('output',value.toFixed(2));input.addEventListener('input',()=>{weights[key]=Number(input.value);out.textContent=Number(input.value).toFixed(2);invalidate();});row.append(input,out);$('weightControls').append(row);}}
function svg(tag,attrs,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs||{}))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
function sceneLabel(a){
  const place=a?.location||(a?.suggested_location?'待核对 · '+a.suggested_location:'地点待确认');
  return [place,a?.time?.label].filter(Boolean).join(' · ');
}
function renderGraph(){const root=$('graph');root.replaceChildren();if(!workspace)return;const graph=(plan?($('graphAfter').checked?plan.graph_after:plan.graph_before):workspace.graph);const events=graph.nodes.filter(n=>n.type==='event');const show=$('showEntities').checked;const chars=graph.nodes.filter(n=>n.type==='character');
const places=graph.nodes.filter(n=>n.type==='location');
const props=graph.nodes.filter(n=>n.type==='prop');
const right=[...places,...props],count=Math.max(events.length,1);
const height=Math.max(260,count*102+65,show?Math.max(chars.length,right.length)*68+45:0);
root.setAttribute('viewBox','0 0 720 '+height);
const positions={};
events.forEach((e,i)=>{positions[e.id]={x:360,y:60+i*((height-120)/Math.max(events.length-1,1))};});
for(const [group,x] of [[chars,90],[right,630]]){
  group.forEach((e,i)=>{positions[e.id]={x,y:group.length===1?height/2:55+i*((height-110)/Math.max(group.length-1,1))};});
}
const defs=svg('defs');const marker=svg('marker',{id:'arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto-start-reverse'});marker.append(svg('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:'#9bada0'}));defs.append(marker);root.append(defs);const activePaths=new Set();for(const row of plan?.impacts||[])if(row.decision==='rewrite'||row.decision==='review')for(const p of row.path)activePaths.add(`${p.from}|${p.to}|${p.type}`);
for(const edge of graph.edges){const a=positions[edge.source],b=positions[edge.target];if(!a||!b)continue;if(!show&&['participates','located_at','appears_in'].includes(edge.type))continue;const weak=edge.type.startsWith('shared_');if(weak&&events.length>12)continue;const highlight=activePaths.has(`${edge.source}|${edge.target}|${edge.type}`)||activePaths.has(`${edge.target}|${edge.source}|${edge.type}`);const color=highlight?'#b25b3f':edge.type==='appears_in'?'#559c9c':edge.type==='references'?'#9a78a4':edge.type==='depends_on'?'#4d8270':'#c2cdb8';let d;if(a.x===b.x){const bend=edge.type==='references'?179:edge.type==='depends_on'?143:107;d=`M ${a.x+65} ${a.y} C ${a.x+bend} ${a.y},${b.x+bend} ${b.y},${b.x+65} ${b.y}`;}else{d=`M ${a.x} ${a.y} C ${(a.x+b.x)/2} ${a.y},${(a.x+b.x)/2} ${b.y},${b.x} ${b.y}`;}const path=svg('path',{d,stroke:color,'stroke-dasharray':edge.type==='located_at'&&edge.confirmation!=='confirmed'?'3 5':'',class:`edge ${weak?'weak':''} ${highlight?'highlight':''}`,'marker-end':weak?'':'url(#arrow)'});path.append(svg('title',{},`${edge.type} · ${edge.source} → ${edge.target}${edge.weight?` · ${edge.weight}`:''}`));root.append(path);}
for(const node of graph.nodes){if(!show&&node.type!=='event')continue;const p=positions[node.id];if(!p)continue;const group=svg('g',{class:node.type==='event'?'graph-event':''});const impact=plan?.impacts.find(r=>r.event_id===node.id);if(node.type==='event'){const fill=impact?.mandatory?'#f9e3d7':node.id===selected?'#dfecc8':'#fffefa';const a=node.attributes||{};
const place=a.location||(a.suggested_location?'? '+a.suggested_location:'地点待确认');
const time=a.time?.label||'时间未注明';
group.append(svg('rect',{x:p.x-108,y:p.y-34,width:216,height:68,rx:9,fill,
  stroke:node.id===selected?'#246754':impact?.mandatory?'#b36a35':'#b9c8ad','stroke-width':1.4}));
for(const [dy,label,size] of [[-12,(node.important?'✦ ':'')+node.label,13],[5,node.status==='cancelled'?'已取消':place,11],[21,time,10]]){
  const max=/[一-鿿]/.test(label)?14:25;
  group.append(svg('text',{x:p.x,y:p.y+dy,'text-anchor':'middle',fill:dy<0?'#203536':'#5b705e',style:'font-size:'+size+'px'},
    label.length>max?label.slice(0,max-1)+'…':label));
}
group.addEventListener('click',()=>selectEvent(node.id));}else if(node.type==='prop'){
  group.setAttribute('class','graph-prop');
  group.setAttribute('tabindex','0');
  group.setAttribute('role','button');
  group.setAttribute('aria-label','搜索道具 '+node.label);
  group.append(svg('rect',{x:p.x-78,y:p.y-17,width:156,height:34,rx:7,stroke:'#62a0a0', fill:'#e1f3f0'}),
    svg('text',{x:p.x,y:p.y+4,'text-anchor':'middle',fill:'#245f60'},'◇ '+node.label.slice(0,15)));
  const find=()=>{$('findText').value=node.label;findBeats(false);$('storyTools').scrollIntoView({block:'start'});};
  group.addEventListener('click',find);group.addEventListener('keydown',e=>{if(e.key==='Enter')find();});
}else if(node.type==='location'){
  group.append(svg('rect',{x:p.x-78,y:p.y-18,width:156,height:36,rx:18,fill:'#f5ecdf',stroke:'#c6aa82'}),
    svg('text',{x:p.x,y:p.y+4,'text-anchor':'middle',fill:'#85582d'},node.label.length>18?node.label.slice(0,17)+'…':node.label));
}else{group.append(svg('circle',{cx:p.x,cy:p.y,r:25,fill:node.type==='character'?'#e7edf1':'#f1e9db',stroke:node.type==='character'?'#8ea4b7':'#ccb591'}),svg('text',{x:p.x,y:p.y+4,'text-anchor':'middle',fill:'#51665c'},node.label.slice(0,7)));}group.append(svg('title',{},node.label));root.append(group);}
$('keyEvents').replaceChildren();for(const e of graph.key_events){const b=el('button',undefined,'key-item');b.append(el('strong',e.title),el('span',`${e.reference_count} 处引用`));b.title=e.reason;b.addEventListener('click',()=>selectEvent(e.id));$('keyEvents').append(b);}if(!graph.key_events.length)$('keyEvents').append(el('p','生成或标记关键事件后，它们会显示在这里。','hint'));}
function badge(text){return el('span',names[text]||text,`badge ${text}`);}
function renderResults(){$('impactRows').replaceChildren();$('repairHints').replaceChildren();$('rewrittenTexts').replaceChildren();if(!plan){$('resultSummary').textContent='选中事件并修改后，查看它为什么影响其他情节。';$('stateView').textContent='尚无分析结果';return;}const required=plan.impacts.filter(r=>r.mandatory).length;const review=plan.impacts.filter(r=>r.decision==='review').length;$('resultSummary').textContent=`${required} 个事件必须修复 · ${review} 个事件建议复核 · ${plan.prepared_story?'已生成重写候选，尚未提交': '图分析完成，尚未提交'} · 文本校验：${plan.text_verification.status==='model_checked'?'模型已检查':'未运行模型检查'}`;
for(const row of plan.impacts){const tr=el('tr');const title=el('td');title.append(el('strong',row.title),el('div',row.event_id,'hint'));const b=el('td');b.append(badge(row.baseline));const d=el('td');d.append(badge(row.decision));const why=el('td');const pieces=[];for(const r of row.reasons){if(r.type==='lost_support')pieces.push('前提失去支持：'+r.missing.map(m=>m.alternatives.map(f=>`${f.scope}.${f.key}=${JSON.stringify(f.value)}`).join(' 或 ')).join('；'));if(r.type==='changed_reference')pieces.push(`引用 ${r.source} 的 ${r.fields.join(', ')} 已变化`);if(r.type==='direct_edit')pieces.push('改动字段：'+r.changed_fields.join(', '));}if(row.path.length)pieces.push(row.path.map(p=>`${p.from} → ${p.to} (${(labels[p.type]||p.type)+(p.names?' · '+p.names.join('、'):'')}, ${p.weight})`).join('；'));if(!row.mandatory&&row.remaining_support.length)pieces.push('仍有前提支持：'+row.remaining_support.flatMap(g=>g.alternatives.flatMap(a=>a.sources)).join(', '));why.textContent=pieces.join(' / ')||'未发现需要传播的语义变化';tr.append(title,b,d,el('td',row.score.toFixed(3)),why);$('impactRows').append(tr);}
if(plan.location_warnings?.length)$('repairHints').append(el('p',`${plan.location_warnings.length} 个事件地点尚未确认；共同地点传播暂不使用这些事件。`));if(plan.conflicts.length)$('repairHints').append(el('p','存在锁定或范围冲突：'+plan.conflicts.map(c=>`${c.event_id} (${c.reason})`).join(', ')));for(const repair of plan.upstream_repairs){$('repairHints').append(el('p',`向前查找 ${repair.event_id} 的前提：`+repair.options.map(o=>`${o.fact.scope}.${o.fact.key}，已有来源 ${o.existing_source_events.join(', ')||'无'}；必须在顺序 ${o.latest_insertion_order_exclusive} 之前成立`).join(' / ')));}$('stateView').textContent=JSON.stringify({before:plan.before_state,after:plan.after_state,text_verification:plan.text_verification},null,2);if(plan.proposed_story){const old=new Map(workspace.story.events.map(e=>[e.id,e]));for(const e of (plan.prepared_story||plan.proposed_story).events)if(JSON.stringify(e)!==JSON.stringify(old.get(e.id))){$('rewrittenTexts').append(el('div',`${e.id} · ${e.title}\n${e.text}`,'rewrite-text'));}}}
function renderHistory(){$('historyList').replaceChildren();for(const r of workspace.history.slice(0,12)){const item=el('div',undefined,'history-entry');item.append(el('span',`v${r.version} · ${r.metadata.operation}`));if(r.version!==workspace.version){const b=el('button','恢复');b.addEventListener('click',()=>run(async()=>{await api(`/api/projects/${workspace.id}/restore`,{restore_version:r.version,version:workspace.version});await openProject(workspace.id);notice('已恢复为一个新版本。');}));item.append(b);}$('historyList').append(item);}}
function consumePlan(value){plan=value;renderResults();renderGraph();updateButtons();$('results')?.scrollIntoView({behavior:'smooth'});}
function download(name,obj){const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));const a=el('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
$('loadScenario').addEventListener('click',()=>run(async()=>{const scenario=fixtures.find(s=>s.id===$('scenarioSelect').value);const p=await api('/api/projects',{scenario_id:scenario.id});await openProject(p.id);selected=scenario.target_id;renderEvents();renderEditor();const e={...selectedEvent(),...scenario.patch};$('eventTitle').value=e.title;$('eventText').value=e.text;$('eventLocation').value=e.location_id;$('eventCancelled').checked=e.status==='cancelled';$('contractEditor').value=JSON.stringify({summary:e.summary,participants:e.participants,requires:e.requires,effects:e.effects,references:e.references,importance_reason:e.importance_reason},null,2);renderGraph();notice(scenario.description+' 已预填编辑，点击“分析改动范围”。');}));
$('openProject').addEventListener('click',()=>run(async()=>{if($('projectSelect').value)await openProject($('projectSelect').value);}));
$('newProject').addEventListener('click',()=>run(async()=>{const p=await api('/api/projects',{title:'新故事'});await openProject(p.id);notice('空白故事已创建。在左侧输入第一件事，模型会同时建立人物、地点和事件。也可导入 JSON。');}));
$('branchButton').addEventListener('click',()=>run(async()=>{const p=await api(`/api/projects/${workspace.id}/branch`,{version:workspace.version});await openProject(p.id);notice('已建立独立分支。');}));
$('exportButton').addEventListener('click',()=>download(`playwithoc-v2-${workspace.id.slice(0,8)}.json`,workspace.story));
$('importButton').addEventListener('click',()=>$('importFile').click());
$('importFile').addEventListener('change',()=>run(async()=>{const file=$('importFile').files[0];if(!file)return;if(file.size>2_000_000)throw Error('文件超过 2 MB');const story=JSON.parse(await file.text());const p=await api('/api/projects',{story});await openProject(p.id);notice('已导入结构化故事。');$('importFile').value='';}));
$('analyzeButton').addEventListener('click',()=>run(async()=>{const value=await api(`/api/projects/${workspace.id}/preview`,{version:workspace.version,target_id:selected,patch:editorPatch(),weights,mode:$('modeSelect').value});consumePlan(value);notice('已计算真实的结构化图差异。尚未重写或保存故事。');}));
$('proposeButton').addEventListener('click',()=>run(async()=>{notice('正在调用模型，生成正文与图契约的修改候选…');consumePlan(await api(`/api/projects/${workspace.id}/propose`,{version:workspace.version,target_id:selected,instruction:$('editInstruction').value,weights,mode:$('modeSelect').value}));notice('模型提出的图修改已分析；请检查影响结果。');}));
$('rewriteButton').addEventListener('click',()=>run(async()=>{notice('正在重写必须修复的事件，并逐个核对文本与图契约…');consumePlan(await api(`/api/projects/${workspace.id}/rewrite`,{plan_id:plan.plan_id,selected:[]}));notice('重写候选已完成，尚未提交。展开“重写后的文本与图状态”查看。');}));
$('commitButton').addEventListener('click',()=>run(async()=>{const repairs=$('repairEditor').value.trim()?JSON.parse($('repairEditor').value):{};await api(`/api/projects/${workspace.id}/commit`,{plan_id:plan.plan_id,repairs});await openProject(workspace.id);notice('修订已保存为新版本。原版本仍可恢复。');}));
$('generateButton').addEventListener('click',()=>run(async()=>{notice('正在生成一个事件，并同时建立人物、地点、状态与引用关系…');await api(`/api/projects/${workspace.id}/generate`,{version:workspace.version,instruction:$('generateInstruction').value});await openProject(workspace.id);notice('事件已生成、检查并保存。');}));
$('resetWeights').addEventListener('click',()=>{weights={...defaults};renderWeights();invalidate();});$('showEntities').addEventListener('change',renderGraph);$('graphAfter').addEventListener('change',renderGraph);
for(const id of ['eventTitle','eventText','eventLocation','locationConfirmed','eventCancelled','eventImportant','contractEditor','modeSelect'])$(id).addEventListener('input',invalidate);

function usablePlace(place){
  return !place.unknown && !/^(地点未标注|未标注|待确认|unknown|unspecified|unassigned)$|^待确认 ·/i.test(place.name.trim());
}
function toolStatus(message,error=false){
  $('toolStatus').textContent=message;
  $('toolStatus').className=error?'error':'';
}
function renderPoints(event){
  const a=event?.attributes;
  const list=$('pointList');list.replaceChildren();
  $('pointSummary').textContent=a?
    '查看 #'+event.order+' '+event.title+' 的 '+a.key_points.length+' 条要点 · '+(a.source==='model'?'模型提炼':'本地摘句')+' · '+(a.location||'地点待确认'):
    '选中一个事件查看要点';
  if(!a)return;
  list.append(el('p','场景 · '+sceneLabel(a)+(a.time?'':' · 时间未注明')));
  if(a.location_evidence)list.append(el('blockquote',a.location_evidence));
  if(a.time)list.append(el('blockquote',a.time.evidence));
  for(const item of a.props||[]){
    const row=el('div',undefined,'point-row'), button=el('button','◇ '+item.name);
    button.addEventListener('click',()=>{$('findText').value=item.name;findBeats(false);});
    row.append(button,el('div',item.detail));list.append(row,el('blockquote',item.evidence));
  }
  const kinds={clue:'线索',promise:'承诺',decision:'决定',conflict:'冲突',change:'变化',reveal:'揭示',event:'事件'};
  for(const p of a.key_points){
    const row=el('div',undefined,'point-row');
    row.append(el('span',kinds[p.kind]||'事件','counter'),el('div',p.point));
    list.append(row);
    if(p.point!==p.evidence)list.append(el('blockquote',p.evidence));
  }
  const terms=el('div',undefined,'term-list');
  for(const keyword of a.keywords){
    const b=el('button',keyword);
    b.addEventListener('click',()=>{$('findText').value=keyword;findBeats(false);});
    terms.append(b);
  }
  list.append(terms,el('p','点击词条搜索当前故事。要点由已保存的正文提取，模型提炼内容请对照引文核实。','hint'));
}

function findBeats(byEvent){
  const query=$('findText').value.trim();
  if(!byEvent&&!query){$('findText').focus();toolStatus('请输入要找的线索，或者点击“找相似 Beat”。');return;}
  run(async()=>{
    toolStatus('');
    const prompt=byEvent?'与 #'+selectedEvent().order+' '+selectedEvent().title+' 相似':'“'+query+'”';
    const input=byEvent?{event_id:selected}:{query};
    const data=await api('/api/projects/'+workspace.id+'/search',{version:workspace.version,...input});
    const list=$('matchList');list.replaceChildren();$('matches').hidden=false;
    $('matchHeading').textContent=prompt+(data.results.length?' · 显示 '+data.results.length+' 条':' · 未找到共同词项，试试原文中的名字或编号');
    for(const hit of data.results){
      const b=el('button',undefined,'match-card');
      const title=el('span',undefined,'tools-row');
      title.append(el('strong','#'+hit.order+' '+hit.title),el('span',hit.score.toFixed(3),'counter'));
      b.append(title,el('span',hit.evidence||'命中标题或图属性，正文没有对应原句。'),el('small','命中  '+hit.matches.join(' · ')));
      b.addEventListener('click',()=>{
        if(!canLeaveEditor())return;
        selectEvent(hit.event_id);$('pointDetails').open=true;
        $('pointDetails').scrollIntoView({block:'nearest'});
      });
      list.append(b);
    }
  });
}
function canLeaveEditor(){
  if(!selectedEvent())return true;
  let dirty=!!plan||!!$('repairEditor').value.trim();
  try{
    dirty=dirty||Object.entries(editorPatch()).some(([k,v])=>JSON.stringify(v)!==JSON.stringify(selectedEvent()[k]));
  }catch{dirty=true;}
  return !dirty||window.confirm('当前编辑或分析尚未提交。继续会丢弃这些改动，确定继续吗？');
}
$('findForm').addEventListener('submit',event=>{event.preventDefault();findBeats(false);});
$('similarButton').addEventListener('click',()=>findBeats(true));
$('clearMatches').addEventListener('click',()=>{$('matches').hidden=true;});
function showBatch(show){
  $('batchPanel').hidden=!show;
  $('batchToggle').setAttribute('aria-expanded',String(show));
  if(show)$('batchPanel').scrollIntoView({block:'nearest'});
}
function renderTools(){
  const {story}=workspace, prov=story.provenance;
  $('matches').hidden=true;$('matchList').replaceChildren();$('findText').value='';toolStatus('');
  const sync=config.legacy?.enabled&&prov?.source==='playwithoc-demo'&&prov.source_branch===story.branch_id;
  $('batchSyncLabel').hidden=!sync;$('batchSync').checked=false;
  $('batchPlace').replaceChildren();$('batchName').value='';
  const names=new Set();
  for(const p of story.locations.filter(usablePlace)){
    const key=p.name.trim().replace(/\s+/g,' ').toLowerCase();
    if(names.has(key))continue;
    names.add(key);
    const o=el('option',p.name);o.value=p.name;$('batchPlace').append(o);
  }
  const fresh=el('option','＋ 新建一个可复用的主地点');fresh.value='';$('batchPlace').append(fresh);
  const pending=story.events.filter(e=>e.status==='active'&&!e.locked&&e.location_status!=='confirmed');
  $('batchToggle').textContent=pending.length?'批量补地点 · '+pending.length:'暂无可批量补的地点';
  $('batchRows').replaceChildren();
  const places=new Map(story.locations.map(p=>[p.id,p.name]));
  for(const e of pending){
    const row=el('div',undefined,'batch-row');
    const input=el('input');input.type='checkbox';input.value=e.id;input.id='pick_'+e.id;
    const label=el('label','#'+e.order+' '+e.title);label.htmlFor=input.id;
    const proposed=e.location_status==='proposed'?places.get(e.location_id):null;
    label.append(el('span',proposed?'建议 · '+proposed:'待补','counter'));
    const excerpt=el('details');
    excerpt.append(el('summary',e.text.slice(0,75)+(e.text.length>75?'…':'')),el('p',e.text));
    row.append(input,label,excerpt);$('batchRows').append(row);
  }
  showBatch(false);
}
function pendingPoints(){
  return (workspace?.story.events||[]).filter(e=>e.status==='active'&&!e.locked&&e.text.trim()&&e.attributes.source==='local').length;
}
$('extractPoints').addEventListener('click',()=>run(async()=>{
  if(!canLeaveEditor())return;
  const n=pendingPoints(), target=selected;
  if(!window.confirm('将向当前模型发送 '+n+' 条 Beat 正文，预计调用 '+Math.ceil(n/6)+' 次，可能产生 API 费用。仅更新当前图的要点和关键词，继续吗？'))return;
  toolStatus('正在逐批提炼要点、核对原文引句…');
  try{
    const result=await api('/api/projects/'+workspace.id+'/extract-points',{version:workspace.version,confirmed:true});
    await openProject(workspace.id);selectEvent(target);$('pointDetails').open=true;
    toolStatus('已提炼 '+result.count+' 条 Beat 的要点，保存在当前图版本中。');
  }catch(error){toolStatus(error.message,true);throw error;}
}));
function updateTools(){
  const nPending=pendingPoints();
  $('extractPoints').disabled=!config?.model?.configured||!nPending;
  $('extractHint').textContent=!config?.model?.configured?'本地搜索已可用。配置模型后还可提炼线索、决定和承诺。':
    nPending?'可提炼 '+nPending+' 条可编辑事件，调用模型会消耗 API 额度。':'没有待提炼的可编辑事件。';
  $('findButton').disabled=!workspace;
  $('similarButton').disabled=selectedEvent()?.status!=='active';
  const boxes=$('batchRows').querySelectorAll('input');
  const n=$('batchRows').querySelectorAll('input:checked').length;
  $('batchToggle').disabled=boxes.length===0;
  $('batchAll').checked=n>0&&n===boxes.length;
  $('batchAll').indeterminate=n>0&&n<boxes.length;
  $('batchCount').textContent='已选 '+n+' / '+boxes.length;
  $('batchNewLabel').hidden=!!$('batchPlace').value;
  const place=$('batchPlace').value||$('batchName').value.trim();
  const sync=$('batchSync').checked;
  $('batchHint').textContent=sync?'会备份并同步所选地点，原故事正文、候选稿和人物记忆保持不变。':
    '仅保存到当前图版本。'+($('batchSyncLabel').hidden?'':'如需在原故事中继续写作，请在保存前勾选写回。');
  $('batchSave').disabled=busy||!n||!place;
  $('batchSave').textContent=sync?'确认并同步 '+n+' 条地点':'确认并保存 '+n+' 条地点到图';
}
$('batchToggle').addEventListener('click',()=>showBatch($('batchPanel').hidden));
$('batchAll').addEventListener('input',()=>{
  for(const box of $('batchRows').querySelectorAll('input'))box.checked=$('batchAll').checked;
  updateTools();
});
$('batchPanel').addEventListener('input',updateTools);
$('batchSave').addEventListener('click',()=>run(async()=>{
  if(!canLeaveEditor())return;
  const ids=Array.from($('batchRows').querySelectorAll('input:checked'),el=>el.value);
  const name=$('batchPlace').value||$('batchName').value.trim();
  const sync=$('batchSync').checked, target=selected;
  const data={version:workspace.version,event_ids:ids,name,confirmed:true,sync_source:sync};
  let result;
  try{result=await api('/api/projects/'+workspace.id+'/confirm-locations',data);}
  catch(error){toolStatus(error.message,true);throw error;}
  await openProject(workspace.id);
  if(target)selectEvent(target);
  const message='已把 '+result.count+' 条 Beat 归入「'+result.location.name+'」。'+
    (result.synced?'已同步地点，刷新原故事后可继续写作。备份在 '+result.backup:'只保存到图，原故事保持不变。');
  toolStatus(message);notice(message);
}));

function renderLocationReview(){
  const box=$('locationReview');box.replaceChildren();
  const pending=workspace.story.events.filter(e=>e.status==='active'&&e.location_status!=='confirmed');
  box.hidden=!pending.length;
  if(!pending.length)return;
  box.append(el('strong',pending.length+' 个事件的地点待确认'));
  if(pending.some(e=>!e.locked)){
    const button=el('button','批量补地点','quiet');
    button.addEventListener('click',()=>showBatch(true));box.append(button);
  }
  box.append(el('p','虚线表示待确认地点。仅已确认地点参与共同地点传播。','hint'));
}
$('eventLocation').addEventListener('change',()=>{$('locationConfirmed').checked=false;invalidate();});
$('addLocationButton').addEventListener('click',()=>run(async()=>{
  if(!workspace)throw Error('请先打开故事');
  const target=selected;
  const draft=Object.fromEntries(['eventTitle','eventText','contractEditor','repairEditor'].map(id=>[id,$(id).value]));
  const flags=Object.fromEntries(['eventCancelled','eventImportant'].map(id=>[id,$(id).checked]));
  const result=await api(`/api/projects/${workspace.id}/locations`,{version:workspace.version,name:$('newLocationName').value});
  await openProject(workspace.id);if(target)selectEvent(target);
  for(const [id,value]of Object.entries(draft))$(id).value=value;
  for(const [id,value]of Object.entries(flags))$(id).checked=value;
  $('eventLocation').value=result.location.id;$('locationConfirmed').checked=false;$('newLocationName').value='';
  notice('地点已加入列表。核对正文并勾选确认，再分析改动范围；事件尚未改动。');
}));

let legacyEpisodes=[];
function legacyBranches(){const e=legacyEpisodes[Number($('legacyEpisode').value)];$('legacyBranch').replaceChildren();for(const b of e?.branches||[]){const o=el('option',b);o.value=b;$('legacyBranch').append(o);}}
async function refreshLegacy(){legacyEpisodes=await api('/api/legacy/episodes');$('legacyEpisode').replaceChildren();legacyEpisodes.forEach((e,i)=>{const o=el('option',`${e.title} · ${e.saga_id}`);o.value=i;$('legacyEpisode').append(o);});const q=new URLSearchParams(location.search);const index=legacyEpisodes.findIndex(e=>e.saga_id===q.get('saga_id')&&e.episode_id===q.get('episode_id'));if(index>=0)$('legacyEpisode').value=index;legacyBranches();if(q.get('branch_id')&&[...$('legacyBranch').options].some(o=>o.value===q.get('branch_id')))$('legacyBranch').value=q.get('branch_id');}
$('legacyEpisode').addEventListener('change',legacyBranches);
$('refreshLegacy').addEventListener('click',()=>run(refreshLegacy));
$('loadLegacy').addEventListener('click',()=>run(async()=>{const e=legacyEpisodes[Number($('legacyEpisode').value)];if(!e)throw Error('没有找到已有故事。请配置 STORY_WORKSPACE_ROOT 或复制原 sagas 目录。');const p=await api('/api/legacy/import',{saga_id:e.saga_id,episode_id:e.episode_id,branch_id:$('legacyBranch').value});await openProject(p.id);notice('已读取原故事快照。未接受的候选不在其中；请检查语义图状态，必要时点击“补建 / 校验语义图”。');}));
$('annotateButton').addEventListener('click',()=>run(async()=>{notice('正在为现有正文补建图，并逐个核对。正文不会重新生成；本步骤会调用模型。');await api(`/api/projects/${workspace.id}/annotate`,{version:workspace.version});await openProject(workspace.id);notice('现有故事语义图已补建和模型检查，正文保持不变。');}));
$('publishButton').addEventListener('click',()=>run(async()=>{const r=await api(`/api/projects/${workspace.id}/publish`,{version:workspace.version});await openProject(workspace.id);notice(`已应用到原故事。回原工作区刷新时间线后可继续生成。备份：${r.backup}`);}));
async function boot(){config=await api('/api/config');fixtures=await api('/api/scenarios');$('modelStatus').textContent=config.model.configured?`模型已配置 · ${config.model.model}`:'图实验模式 · 未配置模型';for(const s of fixtures){const o=el('option',s.name);o.value=s.id;$('scenarioSelect').append(o);}renderWeights();await projectList();if(config.legacy?.enabled){$('legacyPanel').hidden=false;await refreshLegacy();}const params=new URLSearchParams(location.search);
const linked=params.get('project');
const last=linked||localStorage.getItem('playwithoc-v2-project');if(last){try{await openProject(last);
  if(linked){
    const beat=workspace.story.events.find(e=>e.source_beat_id===params.get('beat_id'));
    if(beat){selectEvent(beat.id);$('pointDetails').open=true;}
    notice('已载入原故事当前快照。点击道具可搜索相关事件，虚线地点待核对。');return;
  }
}catch(error){if(linked||workspace)throw error;localStorage.removeItem('playwithoc-v2-project');}}if(!workspace){const p=await api('/api/projects',{scenario_id:'cross_character'});await openProject(p.id);}notice(config.legacy?.enabled?'原故事入口已连接：在“从原来的故事继续”中点击“导入当前故事快照”。':'先点击“载入案例”预填改动，也可直接编辑事件。本地检索与图分析无需 API key。');}
run(boot);
