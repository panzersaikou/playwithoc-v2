<template>
  <div class="cast-shade" @click.self="close" @keydown.esc="close">
    <section role="dialog" aria-modal="true" aria-labelledby="castHeading" class="cast-sheet">
      <header><div><h2 id="castHeading">Add an OC</h2>
        <p>{{ userId }} · {{ episodeId ? 'OC Library + current path · '+branchId : 'OC Library + episode setup' }}</p>
      </div><button type="button" class="close" :disabled="busy" aria-label="Close" @click="close">×</button></header>
      <template v-if="!saved">
        <div class="tabs">
          <button :class="{active: !existing}" :disabled="busy" @click="existing=false">Create new OC</button>
          <button :class="{active: existing}" :disabled="busy" @click="existing=true">From my library</button>
        </div>
        <details v-if="episodeId" class="entry">
          <summary>Story entrance &amp; connections · optional</summary>
          <label>Entrance<textarea v-model="note" maxlength="3000" placeholder="How do they enter the story?" /></label>
          <label>Related character<select v-model="related"><option value="">None</option>
            <option v-for="name in names" :key="name">{{name}}</option></select></label>
          <label v-if="related">Relationship<input v-model="relationship" maxlength="3000" /></label>
          <label>Linked beat<select v-model="linked"><option value="">None</option>
            <option v-for="b in beats" :key="b.beat_id" :value="b.beat_id">{{b.display_label}} · {{b.title}}</option></select></label>
        </details>
        <template v-if="existing">
          <label>OC<select v-model="choice"><option value="">Choose an OC</option>
            <option v-for="oc in available" :key="oc.name">{{oc.name}}</option></select></label>
          <p v-if="!available.length">No other OCs loaded. Check your library connection or create a new OC.</p>
          <button class="active" :disabled="!choice || busy || !valid" @click="attach(choice)">Add and select</button>
        </template>
        <CreateCharacter v-show="!existing" embedded :account="userId" :taken="taken"
          :disabled="!valid || attaching" @created="created" @busy="generating=$event" />
      </template>
      <div v-else>
        <strong>{{ saved.name }} has been saved to your OC Library.</strong>
        <p v-if="attaching">Adding to this story…</p>
        <button v-else class="active" @click="attach(saved.name)">Add saved OC to this story</button>
      </div>
      <p v-if="error" role="alert">{{error}}</p>
    </section>
  </div>
</template>
<script>
import CreateCharacter from '@/pages/CreateCharacter.vue';
import { addEpisodeCharacter } from '@/api/story';
export default {
  name:'CastDialog', components:{CreateCharacter},
  props:{userId:String, sagaId:String, episodeId:String, branchId:String, beats:Array, names:Array, taken:Array, library:Array},
  emits:['close','saved','added'],
  data:()=>({existing:false, note:'', related:'', relationship:'', linked:'', choice:'', generating:false, attaching:false, saved:null, error:''}),
  computed:{
    busy(){return this.generating||this.attaching;},
    valid(){return !this.related||!!this.relationship.trim();},
    available(){return this.library.filter(oc=>!this.taken.includes(oc.name));}
  },
  methods:{
    close(){if(!this.busy)this.$emit('close');},
    created(oc, warning){
      this.saved=oc;this.$emit('saved',oc);
      if(warning){this.error=warning;return;}
      this.attach(oc.name);
    },
    async attach(name){
      if(!this.episodeId){this.$emit('added',{name});return;}
      this.attaching=true;this.error='';
      try{
        const last=this.beats[this.beats.length-1];
        const res=await addEpisodeCharacter({saga_id:this.sagaId,episode_id:this.episodeId,user_id:this.userId,
          branch_id:this.branchId,after_beat_id:last?.beat_id||'',existing_oc_name:name,
          entry_note:this.note.trim()||'Introduce '+name+' naturally when first selected. Do not assume prior involvement.',
          related_character:this.related,relationship:this.related?this.relationship:'',linked_beat_id:this.linked});
        this.$emit('added',res.data.data.character);
      }catch(e){this.error=e.message;}
      finally{this.attaching=false;}
    }
  }
};
</script>
<style scoped>
.cast-shade{position:fixed;inset:0;background:rgba(22,20,46,.43);z-index:200;display:grid;place-items:center;padding:14px}
.cast-sheet{background:#f7f8fd;border-radius:18px;width:min(910px,100%);box-sizing:border-box;padding:20px;max-height:92vh;overflow:auto;color:#282b41;box-shadow:0 20px 65px #22203930}
header,.tabs{display:flex;gap:10px;align-items:center;margin-bottom:12px}
header{justify-content:space-between}h2,p{margin:4px 0}p{font-size:13px;color:#6f7285;line-height:1.6}p[role=alert]{color:#a33633}
button{background:white;padding:9px 15px;color:#4e5061;border:1px solid #dedfea;cursor:pointer;border-radius:10px;font-size:13px;font-weight:600}
button.active{background:#6757e8;border-color:#6757e8;color:white}button:disabled{opacity:.5}button.close{font-size:20px;padding:4px 12px}
.entry{margin-bottom:14px;font-size:13px;color:#5247a6}summary{cursor:pointer}
label{display:grid;gap:6px;margin:12px 0;font-size:13px}
input,textarea,select{font:inherit;border:1px solid #d7d9ea;border-radius:8px;padding:10px;min-width:0;background:white}
</style>
