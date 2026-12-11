<template>
  <section class="story-tools" aria-label="Characters and scene location">
    <div class="location-row">
      <label>BEAT LOCATION
        <select :value="locationChoice.id" :disabled="disabled || saving" @change="chooseLocation($event.target.value)">
          <option value="">Choose a specific setting</option>
          <option v-for="place in locations" :key="place.id" :value="place.id">{{ place.name }}</option>
        </select>
      </label>
      <label class="confirmation"><input type="checkbox" :checked="locationChoice.confirmed" :disabled="!locationChoice.id || disabled || saving"
        @change="$emit('location-change', { id: locationChoice.id, confirmed: $event.target.checked })" />
        I confirm this is the setting for the next beat.
      </label>
    </div>
    <details>
      <summary>Add a location</summary>
      <label>Place name<input v-model="placeName" maxlength="120" placeholder="The Lantern Inn · upstairs room" /></label>
      <label>Details<textarea v-model="placeDescription" maxlength="3000" placeholder="What distinguishes this place?" /></label>
      <button type="button" :disabled="saving || disabled || !placeName.trim()" @click="saveLocation">Add place</button>
    </details>
    <details v-if="allowCharacter" ref="characterForm">
      <summary>Add main character</summary>
      <p>Introduce someone on this story path. Their entrance will happen when you generate the next beat with them selected.</p>
      <label>Character source<select v-model="source">
        <option value="new">Create a character for this story</option><option value="existing">Use an OC from my library</option>
      </select></label>
      <label v-if="source === 'existing'">Existing OC<select v-model="existingName">
        <option value="">Select an OC</option><option v-for="oc in availableOCs" :key="oc.name" :value="oc.name">{{ oc.name }}</option>
      </select></label>
      <template v-else>
        <label>Name<input v-model="profile.name" maxlength="80" placeholder="New main character's name" /></label>
        <label>Personality<input v-model="profile.personality" maxlength="3000" placeholder="How do they think and act?" /></label>
        <label>Goal<input v-model="profile.goal" maxlength="3000" placeholder="What do they want in this story?" /></label>
        <label>Background<textarea v-model="profile.background" maxlength="3000" placeholder="Their personal background and what they already know" /></label>
      </template>
      <label>Connect to a character<select v-model="related">
        <option value="">No existing relationship</option><option v-for="name in characterNames" :key="name" :value="name">{{ name }}</option>
      </select></label>
      <label v-if="related">Relationship<input v-model="relationship" maxlength="3000" :placeholder="`How are they connected to ${related}?`" /></label>
      <label>Connect to an earlier beat<select v-model="linkedBeat">
        <option value="">No earlier event link</option><option v-for="beat in beats" :key="beat.beat_id" :value="beat.beat_id">{{ beat.display_label }} · {{ beat.title }}</option>
      </select></label>
      <label>How do they enter now?<textarea v-model="entryNote" maxlength="3000" placeholder="They arrive carrying the key mentioned in the earlier scene…" /></label>
      <button type="button" :disabled="saving || disabled || !canSaveCharacter" @click="saveCharacter">Add and select for next beat</button>
    </details>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
  </section>
</template>

<script>
import { addEpisodeCharacter, addEpisodeLocation } from '@/api/story';

export default {
  name: 'StorySetupTools',
  props: {
    sagaId: String, episodeId: String, userId: String, branchId: String,
    beats: { type: Array, default: () => [] }, characterNames: { type: Array, default: () => [] },
    libraryOCs: { type: Array, default: () => [] }, locations: { type: Array, default: () => [] },
    locationChoice: { type: Object, required: true }, disabled: Boolean,
    allowCharacter: { type: Boolean, default: true }
  },
  emits: ['character-added', 'location-added', 'location-change'],
  data: () => ({ source: 'new', existingName: '', profile: { name: '', personality: '', goal: '', background: '' },
    related: '', relationship: '', linkedBeat: '', entryNote: '', placeName: '', placeDescription: '', saving: false, error: '', message: '' }),
  computed: {
    availableOCs() { return this.libraryOCs.filter(oc => !this.characterNames.includes(oc.name)); },
    canSaveCharacter() { return (this.source === 'existing' ? this.existingName : this.profile.name.trim()) && this.entryNote.trim() && (!this.related || this.relationship.trim()); }
  },
  methods: {
    chooseLocation(id) { this.$emit('location-change', { id, confirmed: false }); },
    async saveLocation() {
      this.saving = true; this.error = ''; this.message = '';
      try {
        const response = await addEpisodeLocation({ saga_id: this.sagaId, episode_id: this.episodeId, name: this.placeName, description: this.placeDescription });
        this.$emit('location-added', response.data.data);
        this.placeName = ''; this.placeDescription = ''; this.message = 'Place added. Confirm it above before generating.';
      } catch (error) { this.error = error.message; } finally { this.saving = false; }
    },
    async saveCharacter() {
      this.saving = true; this.error = ''; this.message = '';
      try {
        const last = this.beats[this.beats.length - 1];
        const response = await addEpisodeCharacter({ saga_id: this.sagaId, episode_id: this.episodeId, user_id: this.userId,
          branch_id: this.branchId, after_beat_id: last?.beat_id || '',
          profile: this.source === 'new' ? this.profile : undefined,
          existing_oc_name: this.source === 'existing' ? this.existingName : undefined,
          entry_note: this.entryNote, related_character: this.related, relationship: this.relationship, linked_beat_id: this.linkedBeat });
        this.$emit('character-added', response.data.data.character);
        this.$refs.characterForm.open = false;
        this.message = `${response.data.data.character.name} added. Write your next beat with them selected.`;
        this.profile = { name: '', personality: '', goal: '', background: '' };
        this.existingName = ''; this.entryNote = ''; this.related = ''; this.relationship = ''; this.linkedBeat = '';
      } catch (error) { this.error = error.message; } finally { this.saving = false; }
    }
  }
};
</script>

<style scoped>
.story-tools { margin: 12px 0; padding: 16px; border: 1px solid #c4d1bf; border-radius: 12px; background: #f5f8ef; }
label { display: grid; gap: 6px; margin: 10px 0; font-size: 13px; }
input:not([type=checkbox]), select, textarea { width: 100%; box-sizing: border-box; padding: 9px; border: 1px solid #bcc9b7; border-radius: 6px; font: inherit; background: white; }
textarea { min-height: 65px; resize: vertical; }
.confirmation { display: flex; align-items: center; }
summary { cursor: pointer; padding: 10px 0; font-weight: 600; }
details + details { border-top: 1px solid #d3ddce; }
button { padding: 10px 14px; border: 0; border-radius: 7px; background: #315f4c; color: white; cursor: pointer; }
button:disabled { opacity: .5; cursor: default; }
p { font-size: 13px; line-height: 1.6; }
.error { color: #a33428; }
</style>
