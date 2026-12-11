<template>
  <div class="explore-oc">
    <h2>探索 Original Universe</h2>

    <div class="nav-buttons">
      <button @click="$router.push('/select-world')">🌍 查看已有世界</button>
      <button @click="$router.push('/create-world')">✨ 创建新世界</button>
      <button @click="$router.push('/create-story')">📖 创建故事</button>
      <button @click="$router.push('/director-test')">导演台测试</button>
      <button @click="$router.push('/playwithoc')">PlayWithOC 演示</button>
      <button @click="$router.push('/playwithoc-live')">PlayWithOC 后端联调</button>
    </div>
  </div>
</template>

<script>
export default {
  name: "ExploreOC"
};
</script>

<style scoped>
.explore-oc {
  text-align: center;
  margin-top: 60px;
}
.nav-buttons {
  display: flex;
  justify-content: center;
  gap: 20px;
}
button {
  font-size: 18px;
  padding: 12px 24px;
  border-radius: 8px;
  cursor: pointer;
}
</style>
