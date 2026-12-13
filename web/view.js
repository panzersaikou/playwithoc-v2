'use strict';
// Shared by the live workspace and the standalone, read-only story example.
const $ = id => document.getElementById(id);
const names={target:'直接修改',rewrite:'必须修复',review:'建议复核',preserve:'保留',candidate:'候选'};
function el(tag, text, cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function svg(tag,attrs,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs||{}))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
function sceneLabel(a){
  const place=a?.location||(a?.suggested_location?'待核对 · '+a.suggested_location:'地点待确认');
  return [place,a?.time?.label].filter(Boolean).join(' · ');
}

// Move the two scrollable views independently, without jumping the whole page.
function revealActiveBeat(){
  for(const [container, selector] of [['graphWrap','.graph-event.active'],['timelineScroll','.event-card.active']]){
    const box=$(container), target=box.querySelector(selector);
    if(!target)continue;
    const rect=target.getBoundingClientRect(), bounds=box.getBoundingClientRect();
    if(rect.bottom>bounds.bottom||rect.top<bounds.top)box.scrollTop+=rect.top-bounds.top-(box.clientHeight-rect.height)/2;
    if(rect.right>bounds.right||rect.left<bounds.left)box.scrollLeft+=rect.left-bounds.left-(box.clientWidth-rect.width)/2;
  }
}

function drawWorkspace(story,graph,selected,impacts,actions){
  const current=story.events.find(e=>e.id===selected);
  const decisions=new Map((impacts||[]).map(r=>[r.event_id,r.decision]));
  const cast=new Map(story.characters.map(c=>[c.id,{...c,beats:[]}]));
  const timeline=$('eventList');
  timeline.replaceChildren();
  for(const beat of story.events){
    for(const id of beat.participants)cast.get(id)?.beats.push(beat);
    const active=beat.id===selected;
    const card=el('button',undefined,'event-card'+(active?' active':'')+(beat.status==='cancelled'?' cancelled':''));
    const header=el('span',undefined,'beat-head');
    header.append(el('span','Beat '+beat.order));
    if(beat.important)header.append(el('span','✦ 关键','key'));
    if(beat.locked)header.append(el('span','锁定'));
    if(decisions.has(beat.id)){
      const decision=decisions.get(beat.id);
      header.append(el('span',names[decision],'badge '+decision));
    }
    card.setAttribute('aria-pressed',String(active));
    card.append(header,el('strong',beat.title||'未命名事件'),el('p',beat.text),el('small',sceneLabel(beat.attributes)));
    card.addEventListener('click',()=>actions.pick(beat.id));
    timeline.append(card);
  }
  $('castCount').textContent=cast.size;
  $('eventCount').textContent=story.events.length;
  $('castList').replaceChildren();
  let i=0;
  for(const person of cast.values()){
    const active=current?.participants.includes(person.id);
    const item=el('article',undefined,'character-card'+(active?' present':''));
    const face=el('div',Array.from(person.name)[0],'avatar color-'+(i++%4));
    const info=el('div');
    info.append(el('strong',person.name),el('small',person.beats.length?'参与 '+person.beats.length+' 个 Beat':'尚未出场'));
    const head=el('div',undefined,'character-head');
    head.append(face,info);
    if(active)head.append(el('span','在场','counter'));
    const chips=el('div',undefined,'chips');
    for(const beat of person.beats){
      const b=el('button','Beat '+beat.order,beat.id===selected?'current':'');
      b.title=beat.title;
      b.addEventListener('click',()=>actions.pick(beat.id));
      chips.append(b);
    }
    item.append(head,chips);
    $('castList').append(item);
  }
  if(!cast.size)$('castList').append(el('p','故事中还没有角色。','hint'));
  $('keyEvents').replaceChildren();
  for(const e of graph.key_events){
    const b=el('button',undefined,'key-item');
    const deps=new Set(graph.edges.filter(edge=>edge.type==='depends_on'&&edge.source===e.id).map(edge=>edge.target));
    const counts=[];
    if(e.reference_count)counts.push(e.reference_count+' 处引用');
    if(deps.size)counts.push(deps.size+' 处依赖');
    b.append(el('strong',e.title),el('span',counts.join(' · ')||'已标记'));
    b.title=e.reason;
    b.addEventListener('click',()=>actions.pick(e.id));
    $('keyEvents').append(b);
  }
  if(!graph.key_events.length)$('keyEvents').append(el('p','在修订时标记关键事件，方便随时跳转。','hint'));

  $('beatTitle').textContent=current?'Beat '+current.order+' · '+current.title:'还没有 Beat';
  $('beatText').textContent=current?.text||'先生成一个事件，或从「故事管理」导入故事。';
  $('beatTags').replaceChildren();
  if(current){
    const a=current.attributes;
    const people=current.participants.map(id=>cast.get(id)?.name).join('、');
    for(const word of [people,sceneLabel(a),...a.props.map(p=>'◇ '+p.name)].filter(Boolean)){
      $('beatTags').append(el('span',word));
    }
  }
  drawGraph(graph,selected,impacts,actions);
}

// Nodes are laid out in story order. Curved arrows between beats follow the
// direction of the dependency. Dashed arcs indicate weaker shared attributes.
function drawGraph(graph,selected,impacts,actions){
  const root=$('graph'), show=$('showEntities').checked;
  root.replaceChildren();
  const events=graph.nodes.filter(n=>n.type==='event');
  const chars=graph.nodes.filter(n=>n.type==='character');
  const right=graph.nodes.filter(n=>['location','prop'].includes(n.type));
  const compact=matchMedia('(max-width:640px)').matches;
  const height=Math.max(210,events.length*(compact?130:106)+28,show?Math.max(chars.length,right.length)*(compact?84:66)+32:0);
  root.setAttribute('viewBox','0 0 720 '+height);
  root.toggleAttribute('hidden',!events.length);
  const positions=new Map();
  function place(group,x,half){
    group.forEach((node,i)=>{
      const step=height/group.length;
      positions.set(node.id,{x,y:step*(i+.5),half});
    });
  }
  place(events,360,115);
  if(show){place(chars,88,72);place(right,632,76);}
  const defs=svg('defs');
  for(const [id,fill] of [['arrow','#8171d4'],['focusArrow','#d27142']]){
    const marker=svg('marker',{id,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto'});
    marker.append(svg('path',{d:'M 0 0 L 10 5 L 0 10 z',fill}));
    defs.append(marker);
  }
  root.append(defs);
  const activePaths=new Set();
  const decisions=new Map();
  for(const row of impacts||[]){
    decisions.set(row.event_id,row.decision);
    if(['rewrite','review'].includes(row.decision)){
      for(const p of row.path)activePaths.add([p.from,p.to,p.type].join('|'));
    }
  }
  const connections={participates:'人物参与',located_at:'地点',appears_in:'道具出现',
    depends_on:'状态依赖',references:'事件引用',shared_character:'共同人物',shared_prop:'共同道具',shared_location:'共同地点'};
  const linked=new Set();
  const edges=svg('g'), focus=svg('g');
  root.append(edges,focus);
  for(const edge of graph.edges){
    const a=positions.get(edge.source),b=positions.get(edge.target);
    if(!a||!b)continue;
    const weak=edge.type.startsWith('shared_');
    const impact=activePaths.has([edge.source,edge.target,edge.type].join('|'))||
                 activePaths.has([edge.target,edge.source,edge.type].join('|'));
    if(weak&&!impact&&(events.length>12||show))continue;
    const direct=edge.target===selected||edge.source===selected;
    if(direct)linked.add(edge.target===selected?edge.source:edge.target);
    const dependency=a.x===b.x;
    let d;
    if(dependency){
      const direction=weak?-1:1;
      const bend=direction*(edge.type==='references'?199:165);
      const x=a.x+direction*a.half;
      d='M '+x+' '+a.y+' C '+(a.x+bend)+' '+a.y+','+(b.x+bend)+' '+b.y+','+x+' '+b.y;
    }else{
      const direction=Math.sign(b.x-a.x);
      const mid=(a.x+direction*a.half+b.x-direction*b.half)/2;
      d='M '+(a.x+direction*a.half)+' '+a.y+' C '+mid+' '+a.y+','+mid+' '+b.y+','+(b.x-direction*b.half)+' '+b.y;
    }
    const path=svg('path',{d,class:['edge',edge.type,direct?'direct':'',impact?'highlight':''].join(' ')});
    if(weak||(edge.type==='located_at'&&edge.confirmation!=='confirmed'))path.setAttribute('stroke-dasharray','4 5');
    if(dependency&&!weak)path.setAttribute('marker-end',impact?'url(#focusArrow)':'url(#arrow)');
    path.append(svg('title',{},connections[edge.type]+(edge.weight?' · '+edge.weight:'')));
    (impact||direct?focus:edges).append(path);
  }
  function label(group,x,y,text,cls,width){
    const line=svg('text',{x,y,class:cls,'text-anchor':'middle'},text);
    group.append(line);
    // Fit mixed Latin/CJK names, keeping the full title in the tooltip.
    if(line.getComputedTextLength()>width){
      const chars=Array.from(text);
      let lo=0,hi=chars.length;
      while(hi-lo>1){
        const mid=Math.floor((lo+hi)/2);
        line.textContent=chars.slice(0,mid).join('')+'…';
        if(line.getComputedTextLength()>width)hi=mid;
        else lo=mid;
      }
      line.textContent=chars.slice(0,lo).join('')+'…';
    }
  }
  for(const node of graph.nodes){
    const p=positions.get(node.id);
    if(!p)continue;
    const decision=decisions.get(node.id);
    const cls=['graph-'+node.type,node.id===selected?'active':'',linked.has(node.id)?'linked':'',decision||''];
    const group=svg('g',{class:cls.join(' '),transform:'translate('+p.x+' '+p.y+')'});
    root.append(group);
    group.append(svg('title',{},node.label));
    const event=node.type==='event';
    const h=event?(compact?96:72):(compact?64:44);
    group.append(svg('rect',{x:-p.half,y:-h/2,width:p.half*2,height:h,rx:event?13:18}));
    if(event){
      label(group,0,compact?-7:-5,(node.important?'✦ ':'')+node.label,'node-title',204);
      const meta=decision?names[decision]:node.status==='cancelled'?'已取消':sceneLabel(node.attributes);
      label(group,0,compact?26:18,'Beat '+node.order+(compact&&!decision?'':' · '+meta),'node-detail',205);
    }else{
      label(group,0,compact?8:6,(node.type==='prop'?'◇ ':'')+node.label,'entity-label',2*p.half-18);
    }
    const action=event?()=>actions.pick(node.id):node.type==='prop'&&actions.prop?()=>actions.prop(node.label):null;
    if(action){
      group.setAttribute('tabindex','0');
      group.setAttribute('role','button');
      group.setAttribute('aria-label',(event?'Beat '+node.order+' ':'搜索道具 ')+node.label);
      group.addEventListener('click',action);
      group.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();action();}});
    }
  }
}
