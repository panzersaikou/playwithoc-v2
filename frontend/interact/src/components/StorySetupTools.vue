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
      <p v-else>AI records the setting, time and key props with the beat. You can confirm the location in the timeline.</p>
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
