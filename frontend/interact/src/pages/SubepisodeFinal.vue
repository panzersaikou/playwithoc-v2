<template>
  <div class="page">
    <h2>Step 4 · 收尾成文 & 写回记忆</h2>

    <div class="grid">
      <div><b>Saga:</b> {{ saga_id }}</div>
      <div><b>Episode:</b> {{ episode_id }}</div>
      <div><b>Subepisode:</b> {{ subepisode_id }}</div>
    </div>

    <div class="panel">
      <h3>成文设置</h3>
      <div class="grid2">
        <div>
          <label>目标字数</label>
          <input v-model.number="targetWords" type="number" min="300" />
        </div>
        <div>
          <label>叙述风格</label>
          <select v-model="style">
            <option value="third_person_close">third_person_close</option>
            <option value="third_person">third_person</option>
          </select>
        </div>
      </div>
      <button @click="onFinalize">生成最终故事</button>
    </div>

    <div v-if="finalStory" class="panel">
      <h3>最终故事</h3>
      <pre class="pre">{{ finalStory }}</pre>
    </div>

    <div class="panel">
      <h3>记忆更新</h3>
      <p>基于各回合 state_delta 直接写回（不依赖最终故事）。</p>
      <button @click="onUpdateMemory">写回记忆</button>
      <div v-if="updateResp" class="box">
        <p><b>updated:</b> {{ updateResp.updated }}</p>
        <p><b>characters:</b> {{ updateResp.characters?.join(", ") }}</p>
        <p><b>global_facts_added_count:</b> {{ updateResp.global_facts_added_count }}</p>
      </div>
    </div>

    <div class="footer">
      <button @click="$router.push('/episode')">← 重新开始</button>
    </div>
  </div>
</template>

<script>
import { finalizeStory, updateMemory } from "@/api/story";

export default {
  name: "SubepisodeFinal",
  data() {
    return {
      saga_id: localStorage.getItem("saga_id") || "",
      episode_id: localStorage.getItem("episode_id") || "",
      subepisode_id: localStorage.getItem("subepisode_id") || "",
      targetWords: 800,
      style: "third_person_close",
      finalStory: "",
      updateResp: null
    };
  },
  methods: {
    async onFinalize() {
      const res = await finalizeStory({
        saga_id: this.saga_id,
        episode_id: this.episode_id,
        subepisode_id: this.subepisode_id,
        target_words: this.targetWords,
        style: this.style
      });
      this.finalStory = res.data.data?.story || "";
    },
    async onUpdateMemory() {
      const res = await updateMemory({
        saga_id: this.saga_id,
        episode_id: this.episode_id,
        subepisode_id: this.subepisode_id
      });
      this.updateResp = res.data.data;
    }
  }
};
</script>

<style scoped>
.page { max-width: 900px; margin: 0 auto; padding: 24px; }
.grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.panel { border: 1px solid #eee; border-radius: 8px; padding: 12px; margin-top: 12px; background: #fafafa; }
.box { padding: 8px; background: #fff; border: 1px dashed #ccc; border-radius: 6px; margin-top: 8px; }
.pre { white-space: pre-wrap; word-break: break-word; background: #fff; padding: 8px; border-radius: 6px; border: 1px solid #eee; }
.footer { margin-top: 16px; display: flex; justify-content: space-between; }
input, select { width: 100%; padding: 8px; }
button { padding: 10px 14px; }
</style>
