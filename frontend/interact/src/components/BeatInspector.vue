<template>
  <section v-if="a" class="inspector" aria-label="Beat attributes" @click.stop>
    <div class="section-head"><strong>Beat attributes</strong><span v-if="a.important" class="key">★ Key event</span></div>
    <p v-if="beat.candidate_story" class="notice">Showing the saved beat. Pending text is excluded.</p>
    <dl>
      <dt>Location</dt>
      <dd>{{a.location?.name || 'Unspecified'}}
        <span v-if="a.location" class="status">{{a.location.status==='confirmed'?'Confirmed':'AI suggestion'}}</span>
        <button v-if="a.location?.status==='proposed' && writable" :disabled="disabled || !!busy" @click="update('confirm')">Confirm</button>
      </dd>
      <dt>Time</dt><dd>{{a.time?.label || 'Unspecified'}}</dd>
      <dt>Key props</dt><dd v-if="!a.props.length">None recorded</dd>
      <dd v-for="item in a.props" :key="item.id" class="prop"><b>{{item.name}}</b><p v-if="item.detail">{{item.detail}}</p></dd>
    </dl>
    <details>
      <summary>Story points &amp; evidence · {{a.key_points.length}}</summary>
      <p v-if="a.importance_reason">{{a.importance_reason}}</p>
      <div v-for="(p,i) in a.key_points" :key="i" class="point">
        <b>{{p.kind}}</b> {{p.point}}<blockquote v-if="p.evidence!==p.point">{{p.evidence}}</blockquote>
      </div>
      <div v-for="(item,i) in evidence" :key="i" class="point">
        <b>{{item.name || item.label}}</b><blockquote>{{item.evidence}}</blockquote>
      </div>
    </details>
    <details v-if="a.effects.length || a.requires.length || a.references.length">
      <summary>State &amp; references</summary>
      <p v-for="(group,i) in a.requires" :key="'req'+i">Requires · {{group.map(fact).join(' OR ')}}</p>
      <p v-for="(f,i) in a.effects" :key="'effect'+i">Change · {{fact(f)}}</p>
      <p v-for="(ref,i) in a.references" :key="'ref'+i">{{ref.kind}} · {{ref.event_id}}</p>
    </details>
    <button v-if="writable" :disabled="disabled || !!busy" class="extract" @click="update('extract')">
      {{busy==='extract'?'Reading saved beat…':'Extract attributes with AI'}}
    </button>
    <p v-else>Open the original path to update this beat.</p>
    <p v-if="message" role="status">{{message}}</p>
    <p v-if="error" role="alert">{{error}}</p>
  </section>
</template>
<script>
import {updateBeatAttributes} from '@/api/story';
export default {
  name:'BeatInspector',
  props:{beat:Object, branchId:String, disabled:Boolean},
  emits:['updated'],
  data:()=>({busy:'',error:'',message:''}),
  computed:{
    a(){return this.beat.attributes;},
    writable(){return this.beat.status!=='cancelled' && (this.beat.branch_id||'main')===this.branchId;},
    evidence(){return [this.a.location,this.a.time,...this.a.props].filter(item=>item?.evidence);}
  },
  methods:{
    fact(f){return f.scope+' · '+f.key+' → '+String(f.value);},
    async update(action){
      if(this.busy)return;
      if(action==='extract'&&!window.confirm('Send this saved beat to your configured model? This uses one API request. It updates attributes only and keeps your confirmed location.'))return;
      this.busy=action;this.error='';this.message='';
      try{
        const response=await updateBeatAttributes({...this.beat.ref,beat_id:this.beat.beat_id,branch_id:this.branchId,
          revision:this.a.revision,action});
        this.$emit('updated',this.beat.id,response.data.data);
        this.message=action==='confirm'?'Location confirmed.':'Attributes saved. Review AI suggestions against the text.';
      }catch(e){this.error=e.message;}
      finally{this.busy='';}
    }
  }
};
</script>
<style scoped>
.inspector{cursor:default;color:#393755;margin-top:12px;border-top:1px solid #dcd9ef;padding-top:12px;font-size:12px;line-height:1.55;overflow-wrap:anywhere}
.section-head{display:flex;align-items:center;justify-content:space-between;gap:4px}
.key{color:#926020;font-size:11px}.status{font-size:10px;color:#5d51a0;background:#ece9ff;padding:2px 5px;border-radius:5px}
dl{margin:8px 0;display:grid;grid-template-columns:59px 1fr;gap:7px 6px}
dt{color:#726e87;font-size:11px}dd{margin:0;grid-column:2;min-width:0}
.prop{background:white;border:1px solid #e3e1f2;padding:6px 8px;border-radius:8px}
p{margin:4px 0;color:#69677e}summary{cursor:pointer;font-weight:600;color:#5d52a0;padding:6px 0}
button{border:1px solid #d6cef9;color:#5744bf;background:#fff;border-radius:7px;cursor:pointer;padding:4px 7px;font:inherit}
button:disabled{opacity:.6}.extract{width:100%;margin-top:8px;font-weight:600;padding:7px}
.point{padding:6px 0;border-top:1px solid #e5e1f7}.point b{color:#6452b6}
blockquote{margin:4px 0;padding-left:8px;border-left:2px solid #c4bae9;color:#686079}p[role=alert]{color:#a33040}
</style>
