<template>
  <div class="world-stories">
    <h2>{{ worldName }} 的故事</h2>

    <div v-if="stories.length > 0" class="story-cards">
      <div class="story-card" v-for="(story, index) in stories" :key="index" @click="viewStory(story)">
        <h3>{{ story.title }}</h3>
        <p><strong>创建时间：</strong>{{ story.createdAt }}</p>
        <p><strong>故事简介：</strong>{{ story.summary }}</p>
      </div>
    </div>

    <div v-else>
      <p>该世界没有生成任何故事。</p>
    </div>
  </div>
</template>

<script>
import http from "@/api/http";
export default {
  name: "WorldStories",
  data() {
    return {
      worldName: this.$route.params.worldName,  // 从路由获取世界名称
      stories: [],                              // 该世界的故事列表
    };
  },
  methods: {
    // 加载该世界的所有故事
    async loadStoriesForWorld() {
      try {
        const res = await http.post("/story/query", {
          world_name: this.worldName,
        });
        if (res.data.status === "success") {
          this.stories = res.data.story_list || [];
        } else {
          alert("故事加载失败：" + (res.data.error || "未知错误"));
        }
      } catch (err) {
        alert("发生错误：" + err.message);
      }
    },

    // 查看某个故事的详细信息
    async viewStory(story) {
      try {
        const res = await http.post("/story/detail", {
          story_id: story.id,  // 传递故事ID来获取详细信息
        });
        if (res.data.status === "success") {
          this.selectedStory = res.data.story || {}; // 假设返回字段是 story
          this.$router.push({ name: "StoryDetail", params: { storyId: story.id } });
        } else {
          alert("加载故事详情失败：" + (res.data.error || "未知错误"));
        }
      } catch (err) {
        alert("发生错误：" + err.message);
      }
    }
  },
  mounted() {
    this.loadStoriesForWorld();
  },
};
</script>

<style scoped>
.world-stories {
  max-width: 800px;
  margin: auto;
  padding: 24px;
}
.story-cards {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.story-card {
  padding: 16px;
  border: 1px solid #ccc;
  border-radius: 8px;
  background: #f8f8f8;
  cursor: pointer;
}
.story-card:hover {
  background-color: #e7e7e7;
}
</style>
