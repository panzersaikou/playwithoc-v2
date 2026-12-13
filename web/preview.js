// The example uses the engine's actual decisions, computed at build time.
// There is no API client or workspace storage in the offline file.
let active='e1', changed=false;
const reasons={
  e1:'假设 Alice 没有捡到钥匙。她接下来还能把钥匙交给谁？',
  e2:'Alice 没有得到钥匙，这里就不能写她把钥匙交给 Jessica。',
  e3:'旧账簿提到了同一把钥匙，但记录早已存在。可以核对这条线索，无需强制改写。',
  e4:'这里没有 Alice，但 Jessica 的钥匙来自上一次交接。交接不成立，开门的情节也要改。',
  e5:'Alice 也在这里出场，但看海的约定与钥匙无关。这段可以保留。'
};
function preview(){
  $('storyTitle').textContent=demo.story.title;
  $('versionLabel').textContent=changed?'影响预览':'原故事';
  $('impactDemo').textContent=changed?'返回原故事':'试试取消 Beat 1';
  $('impactDemo').setAttribute('aria-pressed',String(changed));
  $('notice').textContent=changed?
    '假如 Alice 没捡到钥匙，交接和开门都要改。点选橙色事件看原因，原文仅供对照。':
    '点选角色下的 Beat 或图中的事件，查看谁在场、时间和道具。再试试取消第一段。';
  drawWorkspace(demo.story,demo.graph,active,changed?demo.impacts:null,{
    pick(id){
      active=id;
      preview();
      revealActiveBeat();
      $('selection').scrollIntoView({block:'nearest'});
    },
    prop(name){
      const rows=demo.story.events.filter(e=>e.attributes.props.some(p=>p.name===name));
      $('notice').textContent=name+' 出现在 Beat '+rows.map(e=>e.order).join('、')+'。点击这些事件，可查看它的去向。';
    }
  });
  const decision=demo.impacts.find(row=>row.event_id===active).decision;
  $('explanation').textContent=changed?names[decision]+' · '+reasons[active]:'';
}
$('impactDemo').addEventListener('click',()=>{
  changed=!changed;
  active=changed?'e2':'e1';
  preview();
  revealActiveBeat();
  $('selection').scrollIntoView({block:'nearest'});
});
$('resetDemo').addEventListener('click',()=>{
  active='e1';changed=false;
  $('showEntities').checked=true;
  preview();revealActiveBeat();
});
$('showEntities').addEventListener('change',preview);
matchMedia('(max-width:640px)').addEventListener('change',preview);
preview();
