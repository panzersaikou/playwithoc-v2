<template>
  <div class="home-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon">P</div>
        <div>
          <div class="brand-name">PlayWithOC</div>
          <div class="brand-subtitle">Revision-Aware Narrative Workspace</div>
        </div>
      </div>
      <router-link class="primary-btn" to="/playwithoc-live">
        Open Workspace
      </router-link>
    </header>

    <main class="home-grid">
      <section class="hero-card">
        <div class="eyebrow">OC-grounded authoring</div>
        <h1>Revision-Aware Narrative Workspace</h1>
        <p>
          Create persistent OC profiles, initialize lightweight world context,
          and develop story beats through generate, continue, revise, and branch operations.
        </p>
        <div class="hero-actions">
          <router-link class="primary-btn large" to="/playwithoc-live">
            Start Authoring
          </router-link>
          <router-link class="secondary-btn large" to="/create">
            Create OC
          </router-link>
        </div>
      </section>

      <aside class="status-card">
        <div class="status-title">Workspace Flow</div>
        <div class="flow-step active">
          <span>1</span>
          <div>
            <strong>OC Library</strong>
            <p>Persistent characters with profile, memory, and portrait anchor.</p>
          </div>
        </div>
        <div class="flow-step">
          <span>2</span>
          <div>
            <strong>Episode Setup</strong>
            <p>Select OCs and world context before generating story beats.</p>
          </div>
        </div>
        <div class="flow-step">
          <span>3</span>
          <div>
            <strong>Revision Operations</strong>
            <p>Revise selected beats, propagate affected beats, or create branches.</p>
          </div>
        </div>
      </aside>

      <section class="launch-grid">
        <router-link class="launch-card" to="/create">
          <div class="card-icon">OC</div>
          <div>
            <h2>Create OC</h2>
            <p>Generate a structured character profile and attach a portrait.</p>
          </div>
        </router-link>

        <router-link class="launch-card" to="/view">
          <div class="card-icon">LIB</div>
          <div>
            <h2>OC Library</h2>
            <p>Review saved characters and update their display images.</p>
          </div>
        </router-link>

        <router-link class="launch-card" to="/create-world">
          <div class="card-icon">WRD</div>
          <div>
            <h2>Create World</h2>
            <p>Save compact world context for episode initialization.</p>
          </div>
        </router-link>

        <router-link class="launch-card" to="/view-world">
          <div class="card-icon">CTX</div>
          <div>
            <h2>World Library</h2>
            <p>Browse available settings before starting a narrative workspace.</p>
          </div>
        </router-link>

        <router-link class="launch-card featured" to="/playwithoc-live">
          <div class="card-icon">REV</div>
          <div>
            <h2>Narrative Workspace</h2>
            <p>Run generate, continue, revise, branch, and accepted workspace updates.</p>
          </div>
        </router-link>
      </section>
    </main>
  </div>
</template>

<script>
export default {
  name: "OcHelper",
};
</script>

<style scoped>
.home-shell {
  min-height: 100vh;
  background: #f5f6fb;
  color: #242632;
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  text-align: left;
}

.topbar {
  height: 72px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 28px;
  background: rgba(255, 255, 255, 0.96);
  border-bottom: 1px solid #e4e6ee;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-icon {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  color: white;
  font-weight: 850;
  background: linear-gradient(135deg, #7867f0, #5443d5);
}

.brand-name {
  font-size: 22px;
  font-weight: 800;
}

.brand-subtitle {
  margin-top: 2px;
  color: #969baa;
  font-size: 13px;
}

.home-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 20px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 34px 26px;
}

.hero-card,
.status-card,
.launch-card {
  background: white;
  border: 1px solid #e4e6ee;
  border-radius: 22px;
  box-shadow: 0 14px 32px rgba(40, 45, 80, 0.07);
}

.hero-card {
  min-height: 330px;
  padding: 38px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.eyebrow {
  color: #6757e8;
  font-size: 12px;
  font-weight: 850;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  max-width: 740px;
  margin-top: 10px;
  font-size: clamp(38px, 5vw, 62px);
  line-height: 1.02;
  letter-spacing: -0.04em;
}

.hero-card p {
  max-width: 660px;
  margin-top: 18px;
  color: #656a78;
  font-size: 17px;
  line-height: 1.65;
}

.hero-actions {
  display: flex;
  gap: 12px;
  margin-top: 28px;
}

.primary-btn,
.secondary-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  padding: 11px 16px;
  text-decoration: none;
  font-weight: 750;
}

.primary-btn {
  color: white;
  background: #6757e8;
}

.secondary-btn {
  color: #242632;
  background: white;
  border: 1px solid #d5d8e4;
}

.large {
  min-width: 150px;
  min-height: 46px;
}

.status-card {
  padding: 22px;
}

.status-title {
  margin-bottom: 16px;
  font-size: 16px;
  font-weight: 850;
}

.flow-step {
  display: grid;
  grid-template-columns: 34px 1fr;
  gap: 12px;
  padding: 14px 0;
  border-top: 1px solid #edf0f6;
}

.flow-step:first-of-type {
  border-top: none;
}

.flow-step > span {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: #6757e8;
  background: #efedff;
  font-weight: 850;
}

.flow-step.active > span {
  color: white;
  background: #6757e8;
}

.flow-step strong {
  display: block;
  font-size: 14px;
}

.flow-step p {
  margin-top: 5px;
  color: #656a78;
  font-size: 12px;
  line-height: 1.45;
}

.launch-grid {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.launch-card {
  min-height: 180px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  text-decoration: none;
  color: inherit;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}

.launch-card:hover {
  transform: translateY(-2px);
  border-color: #b9abff;
  box-shadow: 0 18px 36px rgba(40, 45, 80, 0.1);
}

.launch-card.featured {
  background: #fbfaff;
  border-color: #dcd3ff;
}

.card-icon {
  width: 42px;
  height: 42px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  color: #6757e8;
  background: #efedff;
  font-size: 12px;
  font-weight: 900;
}

.launch-card h2 {
  margin-top: 18px;
  font-size: 17px;
}

.launch-card p {
  margin-top: 8px;
  color: #656a78;
  font-size: 13px;
  line-height: 1.45;
}

@media (max-width: 980px) {
  .home-grid {
    grid-template-columns: 1fr;
  }

  .launch-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
