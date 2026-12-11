<template>
  <div class="view-my-world">
    <h2>我的世界观</h2>

    <!-- 显示已创建的世界观 -->
    <div v-for="world in worldList" :key="world.name">
      <h3>{{ world.name }}</h3>
      <p><strong>主题：</strong>{{ world.theme }}</p>
      <p><strong>时代：</strong>{{ world.era }}</p>
      <p><strong>场景：</strong>{{ world.locations }}</p>
      <p><strong>世界规则：</strong>{{ world.world_rules }}</p>
      <p><strong>画风：</strong>{{ world.visual_style }}</p>
    </div>
  </div>
</template>

<script>
import http from "@/api/http";

export default {
  data() {
    return {
      worldList: [],
    };
  },
  methods: {
    async fetchWorld() {
      try {
        const response = await http.post("/world/query", {
          user_id: 'user123',
        });
        this.worldList = response.data.world_list || [];
      } catch (error) {
        console.error('查询世界观失败：', error);
      }
    },
  },
  mounted() {
    this.fetchWorld();
  },
};
</script>
