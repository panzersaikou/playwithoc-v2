<template>
  <section class="story-tools" aria-label="Scene location">
    <div class="location-row">
      <label>BEAT LOCATION
        <select :value="locationChoice.id" :disabled="disabled || saving" @change="chooseLocation($event.target.value)">
          <option value="">Auto · AI chooses from the story</option>
          <option v-for="place in locations" :key="place.id" :value="place.id">{{ place.name }}</option>
        </select>
      </label>
      <label v-if="locationChoice.id" class="confirmation"><input type="checkbox" :checked="locationChoice.confirmed" :disabled="!locationChoice.id || disabled || saving"
        @change="$emit('location-change', { id: locationChoice.id, confirmed: $event.target.checked })" />
        I confirm this is the setting for the next beat.
      </label>
      <p v-else>AI records the place, time and props. Confirm the setting in the timeline.</p>
    </div>
    <details>
      <summary>Add a location</summary>
      <label>Place name<input v-model="placeName" maxlength="120" placeholder="The Lantern Inn" /></label>
      <label>Details<textarea v-model="placeDescription" maxlength="3000" placeholder="What distinguishes this place?" /></label>
      <button type="button" :disabled="saving || disabled || !placeName.trim()" @click="saveLocation">Add place</button>
    </details>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
  </section>
</template>

<script>
import { addEpisodeLocation } from '@/api/story';

export default {
  name: 'StorySetupTools',
  props: {
    sagaId: String, episodeId: String,
    locations: { type: Array, default: () => [] },
    locationChoice: { type: Object, required: true }, disabled: Boolean
  },
  emits: ['location-added', 'location-change'],
  data: () => ({ placeName: '', placeDescription: '', saving: false, error: '', message: '' }),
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
  }
};
</script>

<style scoped>
.story-tools { min-width: 0; text-align: left; color: var(--text-2); }
label { display: grid; gap: 7px; font-size: 12px; font-weight: 700; }
.location-row > label:first-child { font-size: 11px; color: var(--text-3); letter-spacing: .08em; }
input:not([type=checkbox]), select, textarea {
  min-width: 0; width: 100%; box-sizing: border-box; padding: 9px 10px;
  border: 1px solid var(--border-strong); border-radius: var(--radius-sm);
  font: inherit; font-size: 13px; font-weight: 500; background: white; color: var(--text);
}
input, select, textarea { accent-color: var(--primary); outline-color: var(--primary); }
textarea { min-height: 65px; resize: vertical; }
.confirmation { display: flex; align-items: flex-start; margin-top: 8px; font-weight: 500; }
.confirmation input { margin: 2px 0 0; }
summary { cursor: pointer; padding: 7px 0; font-size: 12px; font-weight: 650; color: var(--primary-dark); }
details[open] { margin-top: 8px; padding: 4px 12px 12px; background: var(--surface-purple); border-radius: 12px; }
details label { margin: 5px 0 10px; }
button { padding: 8px 12px; border: 0; border-radius: 9px; background: var(--primary); color: white; cursor: pointer; }
button:disabled { opacity: .5; cursor: default; }
p { margin: 6px 0 0; font-size: 12px; line-height: 1.45; }
.error { color: #a33428; }
</style>
