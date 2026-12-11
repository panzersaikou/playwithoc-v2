<template>
  <div class="page">
    <h2>Step 2 · 初始化 Subepisode</h2>

    <div class="grid">
      <div><b>Saga:</b> {{ saga_id }}</div>
      <div><b>Episode:</b> {{ episode_id }}</div>
    </div>

    <div>
      <label>本章简介（用户一句话）</label>
      <textarea v-model="description" rows="3" placeholder="Three characters were framed as the king's killer and escaped the castle."></textarea>
    </div>

    <div>
      <label>选择参与角色（默认沿用 Episode）</label>
      <div class="checkboxes">
        <label v-for="n in allCharacters" :key="n">
          <input type="checkbox" :value="n" v-model="selected" /> {{ n }}
        </label>
      </div>
    </div>

    <button :disabled="!canSubmit" @click="onInit">初始化 Subepisode</button>

    <div v-if="resp" class="box">
      <h3>已创建 Subepisode</h3>
      <p><b>subepisode_id:</b> {{ resp.data.subepisode_id }}</p>
      <p><b>summary:</b> {{ resp.data.summary }}</p>
      <p><b>roles:</b> {{ resp.data.characters.join(", ") }}</p>

      <button @click="goNext">→ 下一步：回合推进</button>
    </div>
  </div>
</template>

<script>
import { initSubepisode } from "@/api/story";

export default {
  name: "SubepisodeInit",
  data() {
    return {
      saga_id: localStorage.getItem("saga_id") || "",
      episode_id: localStorage.getItem("episode_id") || "",
      allCharacters: JSON.parse(localStorage.getItem("episode_characters") || "[]"),
      selected: [],
      description: "",
      resp: null
    };
  },
  computed: {
    canSubmit() {
      return this.saga_id && this.episode_id && this.selected.length > 0 && this.description.trim();
    }
  },
  mounted() {
    // 默认全选
    if (!this.selected.length) this.selected = [...this.allCharacters];
  },
  methods: {
    async onInit() {
      const res = await initSubepisode({
        saga_id: this.saga_id,
        episode_id: this.episode_id,
        description: this.description,
        characters: this.selected
      });
      this.resp = res.data;
      const data = res.data.data;
      localStorage.setItem("subepisode_id", data.subepisode_id);
      localStorage.setItem("subepisode_characters", JSON.stringify(data.characters || this.selected));
    },
    goNext() {
      this.$router.push("/turns");
    }
  }
};
</script>

<style scoped>
.page { max-width: 900px; margin: 0 auto; padding: 24px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }
.box { margin-top: 16px; padding: 12px; border: 1px solid #eee; border-radius: 8px; background: #fafafa; }
textarea, input, select { width: 100%; padding: 8px; }
.checkboxes { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 8px; }
button { padding: 10px 14px; margin-top: 10px; }
</style>
