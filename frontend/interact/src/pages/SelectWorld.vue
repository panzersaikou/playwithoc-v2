<template>
  <div class="select-world">
    <h2>选择世界</h2>

    <div class="input-area">
      <label for="user-id">用户 ID：</label>
      <input v-model="userId" id="user-id" placeholder="请输入用户 ID" />
      <button @click="loadWorlds">加载我的世界</button>
    </div>

    <div v-if="worldList.length > 0" class="world-cards">
      <div class="world-card" v-for="(world, index) in worldList" :key="index" @click="selectWorld(world)">
        <h3>{{ world.name }}</h3>
        <p><strong>主题：</strong>{{ world.theme }}</p>
        <p><strong>时代：</strong>{{ world.era }}</p>
        <p><strong>地点：</strong>{{ world.locations }}</p>
        <p><strong>世界规则：</strong>{{ world.world_rules }}</p>
        <p><strong>视觉风格：</strong>{{ world.visual_style }}</p>
      </div>
    </div>

    <div v-else>
      <p>暂无世界，请先创建一个世界。</p>
    </div>
  </div>
</template>

<script>
import http from "@/api/http";
// import { mapActions } from 'vuex';

export default {
  name: "SelectWorld",
  data() {
    return {
      userId: "",         // 用户ID，绑定输入框
      worldList: [],      // 存储世界列表
    };
  },
  methods: {
    // 加载用户的所有世界
    async loadWorlds() {
      if (!this.userId) {
        alert("请输入用户 ID");
        return;
      }
      try {
        const res = await http.post("/world/query", {
          user_id: this.userId,
        });
        if (res.data.status === "success") {
          this.worldList = res.data.world_list;
        } else {
          alert("世界加载失败：" + (res.data.error || "未知错误"));
        }
      } catch (err) {
        alert("发生错误：" + err.message);
      }
    },

    // 选择某个世界并跳转到该世界的故事列表
    selectWorld(world) {
      this.$router.push({ name: "WorldStories", params: { worldName: world.name } });
    }
  },
};
</script>

<style scoped>
.select-world {
  max-width: 800px;
  margin: auto;
  padding: 24px;
}
.input-area {
  margin-bottom: 20px;
}
input {
  padding: 8px;
  width: 300px;
  margin-right: 12px;
}
button {
  padding: 8px 16px;
}
.world-cards {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.world-card {
  padding: 16px;
  border: 1px solid #ccc;
  border-radius: 8px;
  background: #f8f8f8;
  cursor: pointer;
}
.world-card:hover {
  background-color: #e7e7e7;
}
</style>
