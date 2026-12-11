<template>
  <div class="oc-detail-container">
    <div class="card">
      <div class="left-panel">
        <img v-if="imageUrl(oc.image_path)" :src="imageUrl(oc.image_path)" class="portrait" :alt="oc.name" />
        <div v-else class="portrait-placeholder">{{ oc.name ? oc.name[0] : "O" }}</div>
      </div>
      <div class="right-panel">
        <div class="eyebrow">Persistent OC Card</div>
        <h2>{{ oc.name || "Character Detail" }}</h2>
        <ul>
          <li><strong>Gender</strong>{{ oc.gender }}</li>
          <li><strong>Age</strong>{{ oc.age }}</li>
          <li><strong>Appearance</strong>{{ oc.appearance }}</li>
          <li><strong>Ability</strong>{{ oc.ability }}</li>
          <li><strong>Personality</strong>{{ oc.personality }}</li>
        </ul>
        <button @click="$router.push('/playwithoc-live')">Back to Workspace</button>
      </div>
    </div>
  </div>
</template>

<script>
import http from "@/api/http";
import { ocAssetUrl } from "@/api/story";

export default {
  name: "OCDetail",
  data() {
    return {
      oc: {},
    };
  },
  methods: {
    imageUrl(path) {
      return ocAssetUrl(path);
    },
    async fetchOC() {
      const index = this.$route.params.id;
      try {
        const res = await http.post("/oc/query_all", {
          user_id: "user123",
        });
        const ocList = res.data.oc_list || [];
        this.oc = ocList[index];
      } catch (e) {
        alert("Failed to load character.");
      }
    },
  },
  mounted() {
    this.fetchOC();
  },
};
</script>

<style scoped>
.oc-detail-container {
  display: flex;
  justify-content: center;
  padding: 40px 20px;
  background: #f5f6fb;
  min-height: 100vh;
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

.card {
  display: flex;
  background-color: #fff;
  border: 1px solid #e4e6ee;
  box-shadow: 0 12px 28px rgba(40, 45, 80, 0.08);
  border-radius: 22px;
  overflow: hidden;
  max-width: 1000px;
  width: 100%;
}

.left-panel {
  flex: 1;
  background-color: #efedff;
  display: flex;
  align-items: center;
  justify-content: center;
}

.portrait {
  width: 100%;
  height: 100%;
  max-width: 400px;
  object-fit: cover;
  border-right: 1px solid #e4e6ee;
}

.portrait-placeholder {
  width: 100%;
  min-height: 460px;
  display: grid;
  place-items: center;
  color: #6757e8;
  font-size: 72px;
  font-weight: 800;
}

.right-panel {
  flex: 1;
  padding: 30px 40px;
}

.right-panel h2 {
  margin: 8px 0 20px;
  font-size: 24px;
  color: #242632;
}

.eyebrow {
  color: #6757e8;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.right-panel ul {
  list-style: none;
  padding: 0;
  color: #656a78;
}

.right-panel li strong {
  display: block;
  margin-bottom: 5px;
  color: #969baa;
  font-size: 10px;
  text-transform: uppercase;
}

.right-panel li {
  margin-bottom: 12px;
  padding: 12px;
  border: 1px solid #e4e6ee;
  border-radius: 12px;
  background: #fafbfe;
}

button {
  border: 1px solid #d5d8e4;
  border-radius: 11px;
  padding: 10px 15px;
  background: white;
  color: #242632;
  font-weight: 700;
}
</style>
