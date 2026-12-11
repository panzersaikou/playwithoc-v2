<template>
  <div class="page">
    <h2>Step 3 · 回合推进</h2>
    <div class="grid">
      <div><b>Saga:</b> {{ saga_id }}</div>
      <div><b>Episode:</b> {{ episode_id }}</div>
      <div><b>Subepisode:</b> {{ subepisode_id }}</div>
    </div>

    <div class="panel">
      <h3>限定模式</h3>
      <label>本轮指令（你来定）</label>
      <textarea v-model="instruction" rows="3" placeholder="Arus finds Illya in the forge, they plan an escape..."></textarea>

      <label>选择参与角色</label>
      <div class="checkboxes">
        <label v-for="n in availActors" :key="n">
          <input type="checkbox" :value="n" v-model="actors" /> {{ n }}
        </label>
      </div>

      <button :disabled="!canConstrained" @click="runConstrained">提交本轮</button>
    </div>

    <div class="panel">
      <h3>自动建议</h3>
      <button @click="onSuggest">生成下一步建议</button>
      <div v-if="suggestion" class="box">
        <p><b>suggested instruction:</b> {{ suggestion.instruction }}</p>
        <button @click="applySuggested">用建议作为指令并全选演员 → 运行限定模式</button>
      </div>
    </div>

    <div v-if="turnResp" class="panel">
      <h3>本轮结果</h3>
      <pre class="pre">{{ turnResp.merged_text }}</pre>
      <details>
        <summary>per_role_output.json</summary>
        <pre class="pre">{{ turnResp.expansions }}</pre>
      </details>
    </div>

    <div class="footer">
      <button @click="goFinal">→ 去收尾成文</button>
    </div>
  </div>
</template>

<script>
import { turnConstrained, suggestNext } from "@/api/story";

export default {
  name: "SubepisodeTurns",
  data() {
    return {
      saga_id: localStorage.getItem("saga_id") || "",
      episode_id: localStorage.getItem("episode_id") || "",
      subepisode_id: localStorage.getItem("subepisode_id") || "",
      availActors: JSON.parse(localStorage.getItem("subepisode_characters") || "[]"),
      instruction: "",
      actors: [],
      suggestion: null,
      turnResp: null
    };
  },
  computed: {
    canConstrained() {
      return this.saga_id && this.episode_id && this.subepisode_id && this.instruction.trim() && this.actors.length > 0;
    }
  },
  mounted() {
    if (!this.actors.length) this.actors = [...this.availActors];
  },
  methods: {
    async runConstrained() {
      const res = await turnConstrained({
        saga_id: this.saga_id,
        episode_id: this.episode_id,
        subepisode_id: this.subepisode_id,
        instruction: this.instruction,
        actors: this.actors
      });
      this.turnResp = res.data.data;
    },
    async onSuggest() {
      const res = await suggestNext({
        saga_id: this.saga_id,
        episode_id: this.episode_id,
        subepisode_id: this.subepisode_id
      });
      this.suggestion = res.data.data || null;
    },
    async applySuggested() {
      if (!this.suggestion) return;
      this.instruction = this.suggestion.instruction || "";
      this.actors = [...this.availActors];
      await this.runConstrained();
    },
    goFinal() {
      this.$router.push("/final");
    }
  }
};
</script>

<style scoped>
.page { max-width: 900px; margin: 0 auto; padding: 24px; }
.grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px; }
.panel { border: 1px solid #eee; border-radius: 8px; padding: 12px; margin-top: 12px; background: #fafafa; }
.box { padding: 8px; background: #fff; border: 1px dashed #ccc; border-radius: 6px; margin-top: 8px; }
textarea, input, select { width: 100%; padding: 8px; }
.checkboxes { display: flex; flex-wrap: wrap; gap: 12px; margin: 8px 0; }
.pre { white-space: pre-wrap; word-break: break-word; background: #fff; padding: 8px; border-radius: 6px; border: 1px solid #eee; }
.footer { margin-top: 16px; display: flex; justify-content: flex-end; }
button { padding: 10px 14px; }
</style>
