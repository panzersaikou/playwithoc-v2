<template>
  <div class="view-my-oc">
    <header class="page-head">
      <div>
        <div class="eyebrow">OC Library</div>
        <h2>My Original Characters</h2>
      </div>
      <button @click="$router.push('/create')">Create OC</button>
    </header>

    <section class="toolbar">
      <label>User ID</label>
      <input v-model="userId" placeholder="user123" />
      <button :disabled="loading" @click="fetchOCs">Load Library</button>
    </section>

    <div v-if="loading" class="empty">Loading profiles...</div>
    <div v-else-if="ocList.length === 0" class="empty">No characters yet. Create one first.</div>

    <div class="card-list">
      <div
        v-for="(oc, index) in ocList"
        :key="index"
        class="card"
        @click="goToDetail(index)"
      >
        <img v-if="imageUrl(oc.image_path)" :src="imageUrl(oc.image_path)" :alt="oc.name" />
        <div v-else class="avatar-fallback">{{ oc.name ? oc.name[0] : "O" }}</div>
        <h3>{{ oc.name }}</h3>
        <p>{{ oc.personality || oc.ability || "OC profile" }}</p>
        <label class="upload-btn" @click.stop>
          {{ uploadingName === oc.name ? "Uploading..." : "Upload Image" }}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            :disabled="uploadingName === oc.name"
            @change="uploadImage($event, oc)"
          />
        </label>
      </div>
    </div>

    <div v-if="selectedOC" class="detail">
      <h3>Character Detail: {{ selectedOC.name }}</h3>
      <ul>
        <li><strong>Gender:</strong>{{ selectedOC.gender }}</li>
        <li><strong>Age:</strong>{{ selectedOC.age }}</li>
        <li><strong>Appearance:</strong>{{ selectedOC.appearance }}</li>
        <li><strong>Ability:</strong>{{ selectedOC.ability }}</li>
        <li><strong>Personality:</strong>{{ selectedOC.personality }}</li>
      </ul>
      <img
        v-if="imageUrl(selectedOC.image_path)"
        :src="imageUrl(selectedOC.image_path)"
        alt="Character portrait"
        class="full-image"
      />
    </div>
  </div>
</template>

<script>
import http from "@/api/http";
import { ocAssetUrl, uploadOCImage } from "@/api/story";

export default {
  name: "ViewMyOC",
  data() {
    return {
      userId: "user123",
      ocList: [],
      selectedOC: null,
      loading: false,
      uploadingName: "",
    };
  },
  methods: {
    async fetchOCs() {
      this.loading = true;
      try {
        const res = await http.post("/oc/query_all", {
          user_id: this.userId || "user123",
        });
        this.ocList = res.data.oc_list || [];
      } catch (e) {
        console.error("Failed to load OC profiles:", e);
        alert("Failed to load OC profiles.");
      } finally {
        this.loading = false;
      }
    },
    imageUrl(path) {
      return ocAssetUrl(path);
    },
    selectOC(oc) {
      this.selectedOC = oc;
    },
    goToDetail(index) {
      this.$router.push(`/view/${index}`);
    },
    async uploadImage(event, oc) {
      const file = event.target.files && event.target.files[0];
      event.target.value = "";
      if (!file || !oc?.name) return;
      this.uploadingName = oc.name;
      try {
        await uploadOCImage({
          user_id: this.userId || "user123",
          oc_name: oc.name,
          image: file,
        });
        await this.fetchOCs();
      } catch (error) {
        alert(error.message || String(error));
      } finally {
        this.uploadingName = "";
      }
    }
  },
  mounted() {
    this.fetchOCs();
  },
};
</script>

<style scoped>
.view-my-oc {
  max-width: 1040px;
  margin: 0 auto;
  padding: 28px 24px;
  color: #242632;
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 22px;
}
.toolbar {
  display: grid;
  grid-template-columns: auto minmax(180px, 280px) auto;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
  padding: 12px;
  border: 1px solid #e4e6ee;
  border-radius: 16px;
  background: white;
}
.toolbar label {
  color: #969baa;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.toolbar input {
  border: 1px solid #e4e6ee;
  border-radius: 11px;
  padding: 10px 12px;
  color: #242632;
  background: #fafbfe;
  font: inherit;
}
.eyebrow {
  color: #6757e8;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
h2 {
  margin: 6px 0 0;
  font-size: 28px;
}
button {
  border: 1px solid #d5d8e4;
  border-radius: 11px;
  padding: 10px 15px;
  background: white;
  color: #242632;
  font-weight: 700;
}
.empty {
  padding: 18px;
  border: 1px solid #e4e6ee;
  border-radius: 16px;
  color: #969baa;
  background: white;
}
.card-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 20px;
}
.card {
  padding: 14px;
  border: 1px solid #e4e6ee;
  border-radius: 18px;
  cursor: pointer;
  background-color: white;
  transition: box-shadow 0.2s;
}
.card:hover {
  border-color: #bfb8ff;
  box-shadow: 0 12px 28px rgba(40, 45, 80, 0.08);
}
.card img {
  width: 100%;
  height: 180px;
  object-fit: cover;
  border-radius: 14px;
}
.avatar-fallback {
  height: 180px;
  display: grid;
  place-items: center;
  border-radius: 14px;
  color: #6757e8;
  background: #efedff;
  font-size: 44px;
  font-weight: 800;
}
.card h3 {
  margin: 12px 0 6px;
}
.card p {
  margin: 0;
  color: #656a78;
  font-size: 13px;
  line-height: 1.5;
}
.upload-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-top: 12px;
  padding: 8px 11px;
  border: 1px solid #d5d8e4;
  border-radius: 10px;
  color: #6757e8;
  background: #f7f5ff;
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
}
.upload-btn input {
  display: none;
}
.detail {
  margin-top: 40px;
  border: 1px solid #e4e6ee;
  border-radius: 18px;
  padding: 20px;
  background: white;
}
.full-image {
  max-width: 400px;
  margin-top: 10px;
  border-radius: 12px;
}
</style>
