<template>
  <div class="page">
    <h2>Step 1 · 初始化 Episode</h2>

    <div class="grid">
      <div>
        <label>用户ID</label>
        <input v-model="form.user_id" />
      </div>

      <div>
        <label>Saga ID（文件夹名）</label>
        <input v-model="form.saga_id" placeholder="arthurian_golden_age" />
      </div>

      <div>
        <label>Episode 标题</label>
        <input v-model="form.episode_title" placeholder="The Castle Turmoil" />
      </div>
    </div>

    <div class="grid">
      <div>
        <label>选择世界</label>
        <select v-model="selectedWorldName">
          <option v-for="w in worldList" :key="w.name" :value="w.name">{{ w.name }}</option>
        </select>
      </div>

      <div>
        <label>选择角色（多选）</label>
        <div class="checkboxes">
          <label v-for="oc in ocList" :key="oc.name">
            <input type="checkbox" :value="oc.name" v-model="selectedOCs" />
            {{ oc.name }}
          </label>
        </div>
      </div>
    </div>

    <div>
      <label>宏观大纲</label>
      <textarea v-model="form.outline" rows="4" placeholder="在城堡里爆发了一场突发纷乱..."></textarea>
    </div>

    <button :disabled="!canSubmit" @click="onInit">初始化 Episode</button>

    <div v-if="resp" class="box">
      <h3>已创建 Episode</h3>
      <p><b>episode_id:</b> {{ resp.data.episode_id }}</p>
      <p><b>hooks:</b> {{ resp.data.hooks.join(" / ") }}</p>
      <p><b>世界状态:</b> {{ resp.data.world_state.tension_level }} / {{ resp.data.world_state.time }}</p>

      <button @click="goNext">→ 下一步：初始化 Subepisode</button>
    </div>
  </div>
</template>

<script>
import { queryWorlds, queryOCs, initEpisode } from "@/api/story";

export default {
  name: "EpisodeSetup",
  data() {
    return {
      worldList: [],
      ocList: [],
      selectedWorldName: "",
      selectedOCs: [],
      form: {
        user_id: "user123",
        saga_id: "arthurian_golden_age",
        episode_title: "",
        outline: ""
      },
      resp: null,
      loading: false,
      err: ""
    };
  },
  computed: {
    canSubmit() {
      const { user_id, saga_id, episode_title, outline } = this.form;
      return (
        user_id && saga_id && episode_title &&
        this.selectedWorldName &&
        this.selectedOCs.length > 0 &&
        outline.trim()
      );
    }
  },
  async mounted() {
    const wid = this.form.user_id;
    const [ws, os] = await Promise.all([queryWorlds(wid), queryOCs(wid)]);
    this.worldList = ws.data.world_list || [];
    this.ocList = os.data.oc_list || [];
    if (this.worldList.length) this.selectedWorldName = this.worldList[0].name;
  },
  methods: {
    async onInit() {
      this.loading = true; this.err = ""; this.resp = null;
      try {
        const res = await initEpisode({
          user_id: this.form.user_id,
          saga_id: this.form.saga_id,
          episode_title: this.form.episode_title,
          world_name: this.selectedWorldName,
          oc_names: this.selectedOCs,
          outline: this.form.outline
        });
        this.resp = res.data;
        const ep = res.data.data;
        // 缓存关键 ID，供后续页面使用
        localStorage.setItem("saga_id", ep.saga_id);
        localStorage.setItem("episode_id", ep.episode_id);
        localStorage.setItem("episode_title", ep.episode_title);
        localStorage.setItem("episode_characters", JSON.stringify(Object.keys(ep.agents || {})));
      } catch (e) {
        this.err = e.message;
        alert("初始化失败：" + this.err);
      } finally {
        this.loading = false;
      }
    },
    goNext() {
      this.$router.push("/subepisode");
    }
  }
};
</script>

<style scoped>
.page { max-width: 900px; margin: 0 auto; padding: 24px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }
.box { margin-top: 16px; padding: 12px; border: 1px solid #eee; border-radius: 8px; background: #fafafa; }
.checkboxes { display: flex; flex-wrap: wrap; gap: 12px; }
textarea, input, select { width: 100%; padding: 8px; }
button { padding: 10px 14px; margin-top: 10px; }
</style>
