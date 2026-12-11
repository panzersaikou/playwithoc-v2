<template>
  <div class="director-page">
    <h2>Director 后端测试</h2>

    <section class="panel">
      <h3>1. 选择 Saga / 时间线</h3>
      <div class="row">
        <input v-model="sagaId" placeholder="saga_id，例如 arthurian_golden_age" />
        <button @click="loadSagas">加载 Sagas</button>
        <button :disabled="!sagaId" @click="loadTimeline">加载时间线</button>
      </div>

      <div v-if="sagas.length" class="chips">
        <button
          v-for="s in sagas"
          :key="s.saga_id"
          @click="selectSaga(s.saga_id)"
        >
          {{ s.saga_id }}
        </button>
      </div>

      <div v-if="timeline.nodes.length" class="timeline">
        <div
          v-for="node in timeline.nodes"
          :key="node.id"
          class="node"
          :class="{ selected: selectedNode && selectedNode.id === node.id }"
          @click="selectNode(node)"
        >
          <div class="node-title">{{ node.title }}</div>
          <div class="node-meta">
            {{ node.type }} · {{ node.status }}
            <span v-if="node.turn_count !== undefined"> · turns {{ node.turn_count }}</span>
          </div>
          <p>{{ node.summary }}</p>
        </div>
      </div>
    </section>

    <section class="panel">
      <h3>2. 场景左右展示</h3>
      <div class="row">
        <input v-model="extraInstruction" placeholder="图片补充要求，例如 cinematic lighting" />
        <label class="inline">
          <input type="checkbox" v-model="generateImage" />
          调用 ComfyUI
        </label>
        <button :disabled="!canScenePanel" @click="loadScenePanel">生成/预览场景面板</button>
      </div>

      <textarea
        v-model="manualSceneText"
        rows="3"
        placeholder="可选：手动指定场景文本。留空则使用 final story / turns / brief。"
      ></textarea>

      <div v-if="scenePanel" class="scene-grid">
        <div class="story-box">
          <h4>左侧故事：{{ scenePanel.left.title }}</h4>
          <p class="muted">source: {{ scenePanel.left.source }}</p>
          <pre>{{ scenePanel.left.story }}</pre>
        </div>

        <div class="image-box">
          <h4>右侧 AI 图片</h4>
          <div v-if="imageUrl" class="image-wrap">
            <img :src="imageUrl" alt="AI scene" />
          </div>
          <div v-else class="placeholder">
            暂无可展示图片。可以先用 generate=false 只看 prompt。
          </div>

          <h5>Prompt</h5>
          <pre>{{ scenePanel.right.prompt.image_prompt }}</pre>
          <h5>Image Result</h5>
          <pre>{{ scenePanel.right.image }}</pre>
        </div>
      </div>
    </section>

    <section class="panel">
      <h3>3. Director 对话 / 重写测试</h3>
      <textarea v-model="chatMessage" rows="3" placeholder="跟导演说：帮我看看这个场景怎么改，或者下一步做什么"></textarea>
      <div class="row">
        <button :disabled="!chatMessage" @click="sendDirectorChat">发送对话</button>
        <button :disabled="!canRewrite" @click="rewriteStory">按这段话重写当前故事</button>
      </div>

      <div v-if="chatReply" class="box">
        <h4>Director Reply</h4>
        <pre>{{ chatReply }}</pre>
      </div>

      <div v-if="rewriteResult" class="box">
        <h4>Rewrite Result</h4>
        <pre>{{ rewriteResult.story }}</pre>
      </div>
    </section>

    <p v-if="error" class="error">{{ error }}</p>
  </div>
</template>

<script>
import {
  listSagas,
  directorTimeline,
  directorScenePanel,
  directorChat,
  directorRewriteStory
} from "@/api/story";

export default {
  name: "DirectorTest",
  data() {
    return {
      sagaId: localStorage.getItem("saga_id") || "",
      sagas: [],
      timeline: { nodes: [], edges: [] },
      selectedNode: null,
      manualSceneText: "",
      extraInstruction: "",
      generateImage: false,
      scenePanel: null,
      chatMessage: "",
      chatReply: "",
      rewriteResult: null,
      error: ""
    };
  },
  computed: {
    selectedRef() {
      return this.selectedNode?.ref || {};
    },
    canScenePanel() {
      return Boolean(
        this.selectedRef.saga_id &&
        this.selectedRef.episode_id &&
        this.selectedRef.subepisode_id
      );
    },
    canRewrite() {
      return this.canScenePanel && this.chatMessage.trim();
    },
    imageUrl() {
      const path = this.scenePanel?.right?.image?.image_path;
      if (!path) return "";
      if (/^https?:\/\//.test(path)) return path;
      const clean = String(path).replace(/^\/+/, "");
      return `${process.env.VUE_APP_API_BASE_URL || "http://127.0.0.1:5001"}/output/${clean}`;
    }
  },
  mounted() {
    if (this.sagaId) this.loadTimeline();
  },
  methods: {
    async run(task) {
      this.error = "";
      try {
        await task();
      } catch (e) {
        this.error = e.message || String(e);
      }
    },
    async loadSagas() {
      await this.run(async () => {
        const res = await listSagas();
        this.sagas = res.data.data || [];
      });
    },
    selectSaga(id) {
      this.sagaId = id;
      localStorage.setItem("saga_id", id);
      this.loadTimeline();
    },
    async loadTimeline() {
      await this.run(async () => {
        const res = await directorTimeline({ saga_id: this.sagaId });
        this.timeline = res.data.data || { nodes: [], edges: [] };
        this.selectedNode = null;
        this.scenePanel = null;
      });
    },
    selectNode(node) {
      this.selectedNode = node;
      this.scenePanel = null;
      if (node.ref?.episode_id) {
        localStorage.setItem("episode_id", node.ref.episode_id);
      }
      if (node.ref?.subepisode_id) {
        localStorage.setItem("subepisode_id", node.ref.subepisode_id);
      }
    },
    async loadScenePanel() {
      await this.run(async () => {
        const res = await directorScenePanel({
          saga_id: this.selectedRef.saga_id,
          episode_id: this.selectedRef.episode_id,
          subepisode_id: this.selectedRef.subepisode_id,
          scene_text: this.manualSceneText,
          extra_instruction: this.extraInstruction,
          generate: this.generateImage
        });
        this.scenePanel = res.data.data;
      });
    },
    async sendDirectorChat() {
      await this.run(async () => {
        const res = await directorChat({
          saga_id: this.selectedRef.saga_id || this.sagaId,
          episode_id: this.selectedRef.episode_id || "",
          subepisode_id: this.selectedRef.subepisode_id || "",
          message: this.chatMessage,
          mode: "director_test"
        });
        this.chatReply = res.data.data?.reply || "";
      });
    },
    async rewriteStory() {
      await this.run(async () => {
        const res = await directorRewriteStory({
          saga_id: this.selectedRef.saga_id,
          episode_id: this.selectedRef.episode_id,
          subepisode_id: this.selectedRef.subepisode_id,
          instruction: this.chatMessage,
          target_words: 800,
          style: "dialogue_forward"
        });
        this.rewriteResult = res.data.data;
      });
    }
  }
};
</script>

<style scoped>
.director-page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  text-align: left;
}
.panel {
  border: 1px solid #e5e5e5;
  border-radius: 10px;
  padding: 16px;
  margin-bottom: 16px;
  background: #fafafa;
}
.row {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 10px;
}
input, textarea {
  width: 100%;
  padding: 8px;
  box-sizing: border-box;
}
button {
  padding: 8px 12px;
  cursor: pointer;
  white-space: nowrap;
}
button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
.inline {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0;
}
.timeline {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
}
.node {
  border: 1px solid #ddd;
  border-radius: 8px;
  padding: 10px;
  background: white;
  cursor: pointer;
}
.node.selected {
  border-color: #42b983;
  box-shadow: 0 0 0 2px rgba(66, 185, 131, 0.2);
}
.node-title {
  font-weight: 700;
  margin-bottom: 4px;
}
.node-meta, .muted {
  color: #777;
  font-size: 13px;
}
.scene-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 12px;
}
.story-box, .image-box, .box {
  border: 1px solid #ddd;
  border-radius: 8px;
  padding: 12px;
  background: white;
}
pre {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: Menlo, Monaco, Consolas, monospace;
  font-size: 13px;
}
.image-wrap img {
  max-width: 100%;
  border-radius: 8px;
  border: 1px solid #ddd;
}
.placeholder {
  padding: 30px;
  text-align: center;
  background: #f3f3f3;
  border-radius: 8px;
  color: #666;
}
.error {
  color: #b00020;
  font-weight: 700;
}
@media (max-width: 800px) {
  .scene-grid, .row {
    display: block;
  }
  button {
    margin-top: 8px;
  }
}
</style>
