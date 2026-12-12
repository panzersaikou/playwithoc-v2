<template>
  <div class="create-character" :class="{embedded}">
    <header v-if="!embedded" class="topbar">
      <div class="brand">
        <div class="brand-icon">P</div>
        <div>
          <div class="brand-name">Create OC</div>
          <div class="brand-subtitle">Persistent character profile for narrative workspace</div>
        </div>
      </div>
      <button class="secondary-btn" @click="$router.push('/playwithoc-live')">
        Back to Workspace
      </button>
    </header>

    <main class="page-grid">
      <section class="form-card">
        <div class="section-head">
          <div>
            <div class="eyebrow">OC Library</div>
            <h1>Generate Character Profile</h1>
          </div>
          <span class="status-pill">{{ statusText }}</span>
        </div>

        <template v-if="!embedded"><label>User ID</label>
        <input v-model="userId" placeholder="user123" /></template>

        <label>Character Name</label>
        <input v-model="ocName" maxlength="80" placeholder="Alice" />

        <label>Gender</label>
        <select v-model="ocGender">
          <option value="female">Female</option>
          <option value="male">Male</option>
          <option value="other">Other</option>
          <option value="unknown">Unknown</option>
        </select>

        <label>Character Brief</label>
        <textarea
          v-model="ocDescription"
          rows="7"
          placeholder="Describe appearance, ability, personality, and how this character behaves in story scenes."
        ></textarea>

        <div class="actions">
          <button class="primary-btn" :disabled="!canSubmit || loading || disabled || (embedded && !!generatedOC.name)" @click="generateCharacter">
            <span v-if="loading" class="button-spinner"></span>
            {{ loading ? "Generating OC…" : embedded ? "Generate & add OC" : "Generate OC" }}
          </button>
          <button v-if="!embedded" class="secondary-btn" @click="$router.push('/view')">
            View OC Library
          </button>
        </div>

        <p v-if="error" class="error">{{ error }}</p>
      </section>

      <aside class="preview-card">
        <div class="preview-title">OC Card Preview</div>
        <button class="image-slot" type="button" @click="$refs.imageInput.click()">
          <div v-if="loading" class="portrait-loading">
            <span class="portrait-spinner"></span>
            <strong>Generating profile</strong>
            <span>Saving this OC to your library.</span>
          </div>
          <img v-else-if="imageUrl" :src="imageUrl" alt="AI generated character" />
          <div v-else-if="!loading">
            <strong>Add portrait · optional</strong>
            <span>Choose an image before generation to include it in this OC card.</span>
          </div>
        </button>
        <input ref="imageInput" class="hidden-input" type="file" accept="image/*" @change="onImageSelected" />

        <div class="card-body">
          <h2>{{ generatedOC.name || ocName || "Unnamed OC" }}</h2>
          <p>{{ generatedOC.personality || "Generate a profile to preview personality and scene behavior." }}</p>

          <div class="info-row">
            <span>Appearance</span>
            <strong>{{ generatedOC.appearance || "Waiting for generation" }}</strong>
          </div>
          <div class="info-row">
            <span>Ability</span>
            <strong>{{ generatedOC.ability || "Waiting for generation" }}</strong>
          </div>
          <div class="info-row">
            <span>Image Path</span>
            <strong>{{ imagePath || "No uploaded image yet" }}</strong>
          </div>
        </div>
      </aside>
    </main>
  </div>
</template>

<script>
import http from "@/api/http";
import { ocAssetUrl, uploadOCImage } from "@/api/story";

export default {
  name: "CreateCharacter",
  props: { embedded: Boolean, account: String, disabled: Boolean, taken: {type: Array, default: () => []} },
  emits: ["created", "busy"],
  data() {
    return {
      userId: this.account || "user123",
      ocName: "",
      ocGender: "female",
      ocDescription: "",
      imageFile: null,
      imagePath: "",
      imageUrl: "",
      generatedOC: {},
      loading: false,
      error: ""
    };
  },
  computed: {
    canSubmit() {
      return Boolean(this.userId.trim() && this.ocName.trim() && this.ocDescription.trim());
    },
    statusText() {
      if (this.loading) return "Running AIGC API";
      if (this.generatedOC.name) return "Saved to Neo4j";
      return "Draft";
    }
  },
  methods: {
    onImageSelected(event) {
      this.imageFile = event.target.files?.[0] || null;
      this.imageUrl = this.imageFile ? URL.createObjectURL(this.imageFile) : "";
    },
    async generateCharacter() {
      if(this.embedded && this.taken.some(n=>n.toLowerCase()===this.ocName.trim().toLowerCase())){
        this.error="That name is already in this story. Choose another name.";
        return;
      }
      this.loading = true;
      this.$emit("busy", true);
      this.error = "";
      try {
        const response = await http.post("/oc/full_create", {
          user_id: this.userId,
          name: this.ocName.trim(),
          create_only: this.embedded,
          gender: this.ocGender,
          description: this.ocDescription
        });
        if (response.data.status !== "success") {
          throw new Error(response.data.error || "OC generation failed.");
        }

        this.generatedOC = response.data.oc || response.data.data || {};

        if (this.imageFile) {
          const imageRes = await uploadOCImage({
            user_id: this.userId,
            oc_name: this.generatedOC.name || this.ocName,
            image: this.imageFile
          });
          this.imagePath = imageRes.data.data.image_path;
          this.imageUrl = ocAssetUrl(this.imagePath);
        } else {
          this.imagePath = this.generatedOC.image_path || "";
          this.imageUrl = ocAssetUrl(this.imagePath);
        }
      } catch (error) {
        this.error = error.message || String(error);
        if(this.embedded && this.generatedOC.name) this.error = "OC saved. Portrait upload failed. " + this.error;
      } finally {
        this.loading = false;
        this.$emit("busy", false);
        if(this.embedded && this.generatedOC.name) this.$emit("created", this.generatedOC, this.error);
      }
    }
  }
};
</script>

<style scoped>
.create-character {
  min-height: 100vh;
  background: #f5f6fb;
  color: #242632;
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

.topbar {
  height: 68px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  background: rgba(255, 255, 255, 0.95);
  border-bottom: 1px solid #e4e6ee;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-icon {
  width: 35px;
  height: 35px;
  border-radius: 11px;
  display: grid;
  place-items: center;
  color: white;
  font-weight: 800;
  background: linear-gradient(135deg, #7867f0, #5443d5);
}

.brand-name {
  font-size: 20px;
  font-weight: 750;
}

.brand-subtitle {
  margin-top: 2px;
  color: #969baa;
  font-size: 12px;
}

.page-grid {
  display: grid;
  grid-template-columns: minmax(480px, 1fr) 360px;
  gap: 18px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 28px 24px;
}

.form-card,
.preview-card {
  background: white;
  border: 1px solid #e4e6ee;
  border-radius: 20px;
  box-shadow: 0 12px 28px rgba(40, 45, 80, 0.06);
}

.form-card {
  padding: 24px;
}

.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.eyebrow {
  color: #6757e8;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  margin-top: 6px;
  font-size: 26px;
}

label {
  display: block;
  margin: 14px 0 6px;
  color: #969baa;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

input,
textarea,
select {
  width: 100%;
  border: 1px solid #e4e6ee;
  border-radius: 12px;
  padding: 11px 12px;
  outline: none;
  color: #242632;
  background: #fafbfe;
  font: inherit;
}

textarea {
  resize: vertical;
  line-height: 1.55;
}

button {
  font: inherit;
  cursor: pointer;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.actions {
  display: flex;
  gap: 10px;
  margin-top: 18px;
}

.primary-btn,
.secondary-btn {
  border-radius: 11px;
  padding: 10px 15px;
  border: none;
  font-weight: 700;
}

.primary-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: white;
  background: #6757e8;
}

.button-spinner,
.portrait-spinner {
  display: inline-block;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.35);
  border-top-color: white;
  animation: spin 0.75s linear infinite;
}

.button-spinner {
  width: 14px;
  height: 14px;
}

.secondary-btn {
  color: #242632;
  background: white;
  border: 1px solid #d5d8e4;
}

.status-pill {
  padding: 6px 10px;
  border-radius: 999px;
  color: #6757e8;
  background: #efedff;
  font-size: 12px;
  font-weight: 800;
}

.error {
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  color: #b00020;
  background: #fff2f2;
  border: 1px solid #ffd0d0;
}

.preview-card {
  overflow: hidden;
}

.preview-title {
  padding: 16px 18px;
  border-bottom: 1px solid #e4e6ee;
  font-size: 15px;
  font-weight: 800;
}

.image-slot {
  width: calc(100% - 36px);
  min-height: 260px;
  margin: 18px;
  border: 1px dashed #d5d8e4;
  border-radius: 18px;
  display: grid;
  place-items: center;
  overflow: hidden;
  color: #969baa;
  background: #fafbfe;
  text-align: center;
}

.image-slot img {
  width: 100%;
  height: 260px;
  object-fit: cover;
}

.image-slot strong {
  display: block;
  color: #242632;
  font-size: 18px;
}

.image-slot span {
  display: block;
  max-width: 230px;
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.5;
}

.portrait-loading {
  display: grid;
  place-items: center;
  padding: 24px;
}

.portrait-loading strong {
  margin-top: 14px;
}

.portrait-loading .portrait-spinner {
  width: 34px;
  height: 34px;
  border-color: rgba(103, 87, 232, 0.18);
  border-top-color: #6757e8;
}

.hidden-input {
  display: none;
}

.card-body {
  padding: 0 18px 20px;
}

.card-body h2 {
  font-size: 24px;
}

.card-body p {
  margin-top: 8px;
  color: #656a78;
  font-size: 13px;
  line-height: 1.6;
}

.info-row {
  margin-top: 12px;
  padding: 12px;
  border-radius: 12px;
  background: #fafbfe;
  border: 1px solid #e4e6ee;
}

.info-row span {
  display: block;
  color: #969baa;
  font-size: 10px;
  font-weight: 800;
  text-transform: uppercase;
}

.info-row strong {
  display: block;
  margin-top: 5px;
  color: #242632;
  font-size: 12px;
  line-height: 1.45;
  word-break: break-word;
}

@media (max-width: 900px) {
  .page-grid {
    grid-template-columns: 1fr;
  }
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.embedded { min-height:0; background:transparent; }
.embedded .page-grid { grid-template-columns:minmax(0,1.5fr) minmax(0,1fr); padding:0; gap:14px; }
.embedded .form-card, .embedded .preview-card { box-shadow:none; min-width:0; padding:16px; }
.embedded .image-slot { height:150px; min-height:100px; }
.embedded h1 { font-size:18px; }
.embedded input,.embedded select,.embedded textarea { box-sizing:border-box; }
.embedded textarea { min-height:90px; height:110px; }
@media(max-width:670px){.embedded .page-grid { grid-template-columns:minmax(0,1fr); }}
</style>
