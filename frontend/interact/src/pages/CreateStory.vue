<template>
  <div class="create-story">
    <h2>创作故事</h2>

    <div class="section">
      <h3>故事标题</h3>
      <input v-model="storyTitle" type="text" placeholder="请输入故事标题" />
    </div>

    <div class="section">
      <h3>选择世界</h3>
      <select v-model="selectedWorld">
        <option v-for="world in worldList" :key="world.name" :value="world">
          {{ world.name }}
        </option>
      </select>
    </div>

    <div class="section">
      <h3>选择角色（可多选）</h3>
      <div v-for="oc in ocList" :key="oc.name">
        <label>
          <input type="checkbox" :value="oc" v-model="selectedOCs" />
          {{ oc.name }}
        </label>
      </div>
    </div>

    <div class="section">
      <h3>故事大纲</h3>
      <textarea v-model="outline" rows="4" placeholder="简述主线、冲突、目标..."></textarea>
    </div>

    <div class="section">
      <h3>起始情节</h3>
      <textarea v-model="userInput" rows="3" placeholder="从这里开始写..."></textarea>
    </div>

    <button :disabled="!canSubmit" @click="generateStory">生成故事</button>

    <div v-if="generatedStory" class="result">
      <h3>生成的故事：</h3>
      <pre style="white-space: pre-wrap;">{{ generatedStory }}</pre>
    </div>
  </div>
</template>

<script>
import http from "@/api/http";

export default {
  name: "CreateStory",
  data() {
    return {
      userId: "user123",   // 先写死，后面用 store/props 替换
      worldList: [],
      ocList: [],
      selectedWorld: null, // 整个对象
      selectedOCs: [],     // 角色对象数组
      outline: "",
      userInput: "",
      storyTitle: "",       // 用于存储用户输入的故事标题
      generatedStory: ""
    };
  },
  computed: {
    canSubmit() {
      return (
        this.userId &&
        this.selectedWorld &&
        this.selectedOCs.length > 0 &&
        this.outline.trim() &&
        this.userInput.trim() &&
        this.storyTitle.trim()  // 确保有标题才能提交
      );
    }
  },
  async mounted() {
    await this.loadWorlds();
    await this.loadOCs();
  },
  methods: {
    async loadWorlds() {
      const res = await http.post("/world/query", {
        user_id: this.userId
      });
      this.worldList = res.data.world_list || [];
      if (!this.selectedWorld && this.worldList.length) {
        this.selectedWorld = this.worldList[0]; // 默认选中第一个
      }
    },
    async loadOCs() {
      const res = await http.post("/oc/query_all", {
        user_id: this.userId
      });
      this.ocList = res.data.oc_list || [];
    },
    async generateStory() {
      // 获取世界名称
      const worldName = this.selectedWorld?.name || "";
      // 获取选中的角色名称（如果多个角色，返回一个数组）
      const ocNames = this.selectedOCs.map(o => o.name);
      // 获取故事标题
      const storyTitle = this.storyTitle || "Untitled Story"; // 如果没有输入标题，使用默认标题

      try {
        // 调用后端接口生成故事
        const res = await http.post("/story/generate_once", {
          user_id: this.userId,
          world: worldName,
          oc_list: ocNames, // 传递多个角色名称数组
          outline: this.outline,
          user_input: this.userInput,
          story_title: storyTitle  // 将标题传给后端
        });

        // 获取返回的故事文本
        this.generatedStory = res.data.reply || "生成失败";
      } catch (e) {
        this.generatedStory =
          "请求失败：" + (e?.response?.data?.error || e.message || "未知错误");
      }
    }
  }
};
</script>

<style scoped>
/* 基本样式 */
.create-story {
  max-width: 800px;
  margin: 0 auto;
  padding: 30px;
  background-color: #f9f9f9;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  font-family: 'Arial', sans-serif;
}

h2 {
  font-size: 1.5rem;
  color: #333;
  text-align: center;
  margin-bottom: 20px;
}

h3 {
  font-size: 1.2rem;
  margin-bottom: 8px;
  color: #555;
}

.section {
  margin-bottom: 20px;
  display: grid;
  gap: 12px;
}

textarea,
input[type="text"],
select {
  width: 100%;
  padding: 10px;
  border-radius: 6px;
  border: 1px solid #ddd;
  font-size: 1rem;
  background-color: #fff;
  transition: border-color 0.3s ease;
}

textarea:focus,
input[type="text"]:focus,
select:focus {
  border-color: #4caf50;
  outline: none;
}

button {
  padding: 12px 20px;
  background-color: #4caf50;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 1rem;
  transition: background-color 0.3s ease;
}

button:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

button:not(:disabled):hover {
  background-color: #45a049;
}

button:not(:disabled):active {
  background-color: #388e3c;
}

.result {
  margin-top: 30px;
  background-color: #fafafa;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #ddd;
  font-size: 1rem;
}

.result h3 {
  margin-bottom: 12px;
  color: #333;
}

.result pre {
  white-space: pre-wrap;
  word-wrap: break-word;
  font-size: 1rem;
  color: #333;
}

input[type="checkbox"] {
  margin-right: 8px;
}

label {
  font-size: 1rem;
  color: #555;
}
</style>
