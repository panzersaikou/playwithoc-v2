<template>
  <div class="playwithoc">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon">P</div>
        <div>
          <div class="brand-name">PlayWithOC</div>
          <div class="brand-subtitle">Revision-Aware Narrative Workspace</div>
        </div>
      </div>

      <div class="topbar-center">
        <div class="workspace-state">
          <span class="status-dot" :class="{ spinning: loading }"></span>
          <span>{{ statusText }}</span>
          <strong>{{ workspaceVersionLabel }}</strong>
        </div>
      </div>

      <div class="top-actions">
        <button v-if="!demoMode" class="secondary-btn compact-top-btn" :disabled="!selectedEpisodeId" @click="openEventGraph">Event Graph · 图修订</button>
        <button v-if="!demoMode" class="secondary-btn compact-top-btn" @click="$router.push('/')">Home</button>
      </div>
    </header>

    <main class="workspace-layout">
      <aside class="panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">👥 Character Workspace</div>
            <div class="panel-caption">Persistent & evolving representations</div>
          </div>
          <button class="mini-add" title="Workspace setup" aria-label="Workspace setup" @click="showSetup = !showSetup">{{ showSetup ? "−" : demoMode ? "+" : "⚙" }}</button>
        </div>

        <div v-if="!demoMode" class="oc-create-row">
          <button class="primary-btn" :disabled="loading || !userId.trim()" @click="castOpen=true">＋ Add OC</button>
          <span>{{selectedEpisodeId ? 'Add to this path' : 'Create or choose'}}</span>
        </div>
        <div class="setup-block" v-if="showSetup">
          <template v-if="demoMode">
            <div class="setup-kicker">Workspace Setup</div>
            <label>User ID</label>
            <input v-model="userId" placeholder="Enter user id, e.g. demo_author" />

            <label>OC Library</label>
            <div class="setup-actions">
              <button class="secondary-btn" @click="generateDemoProfiles">
                Load My OC Profiles · {{ demoLibraryOCs.length }} available
              </button>
              <button class="secondary-btn" @click="$router.push('/create')">
                Create New OC
              </button>
            </div>
            <div class="profile-picker">
              <button
                v-for="oc in demoLibraryOCs"
                :key="oc.name"
                class="profile-chip"
                :class="{ active: selectedOCNames.includes(oc.name) }"
                @click="toggleDemoProfile(oc.name)"
              >
                {{ oc.name }}
              </button>
            </div>

            <label>World Context</label>
            <select v-model="selectedWorldName">
              <option value="">No world context</option>
              <option value="Revision Warehouse">Revision Warehouse</option>
              <option value="City Archive Mystery">City Archive Mystery</option>
            </select>

            <label>Story Premise</label>
            <textarea
              class="episode-outline-input"
              v-model="episodeForm.outline"
              rows="4"
              placeholder="Instruction: describe only the broad world/story setup for this workspace."
            ></textarea>

            <label>Opening Constraint</label>
            <input
              v-model="demoOpeningConstraint"
              placeholder="Instruction: add constraints for the opening, e.g. keep trust unresolved."
            />

            <button class="primary-btn full" :disabled="!canInitializeDemo" @click="initializeDemoWorkspace">
              Start Workspace
            </button>
          </template>

          <template v-else>
            <label>User ID</label>
            <input v-model="userId" />

            <label>Saga ID</label>
            <input v-model="sagaId" placeholder="arthurian_golden_age" />

            <div class="setup-actions">
              <button class="secondary-btn" @click="loadSagas">
                Load Sagas
              </button>
              <button class="secondary-btn" @click="loadBootstrap">
                Load OC/World
              </button>
              <button class="secondary-btn" :disabled="!sagaId" @click="loadEpisodes">
                Load Episodes
              </button>
            </div>

            <label v-if="sagas.length">Existing Saga</label>
            <select v-if="sagas.length" v-model="sagaId" @change="handleSagaChange">
              <option v-for="saga in sagas" :key="saga.saga_id" :value="saga.saga_id">
                {{ saga.saga_id }}{{ saga.episode_count ? ` · ${saga.episode_count} episodes` : "" }}
              </option>
            </select>

            <label>Main Episode</label>
            <div class="episode-open-row">
              <select v-model="selectedEpisodeId">
                <option value="">Create or select an episode</option>
                <option
                  v-for="episode in episodes"
                  :key="episode.episode_id"
                  :value="episode.episode_id"
                >
                  {{ episode.title || episode.episode_id }} · {{ episode.episode_id }}
                </option>
              </select>
              <button class="secondary-btn" :disabled="!selectedEpisodeId" @click="openEpisode">
                Open
              </button>
            </div>

            <label>Selected OCs For This Episode</label>
            <div class="profile-picker" v-if="libraryOCs.length">
              <div
                v-for="oc in libraryOCs"
                :key="oc.name"
                class="library-chip"
              >
                <button
                  class="profile-chip"
                  :class="{ active: selectedOCNames.includes(oc.name) }"
                  @click="toggleOC(oc.name)"
                >
                  <span class="tiny-avatar">
                    <img v-if="ocImageUrl(oc)" :src="ocImageUrl(oc)" :alt="oc.name" />
                    <span v-else>{{ oc.name ? oc.name[0] : "O" }}</span>
                  </span>
                  {{ selectedOCNames.includes(oc.name) ? "✓ " : "" }}{{ oc.name }}
                </button>
                <button class="delete-mini" title="Delete OC from library" @click.stop="deleteLibraryOC(oc.name)">
                  Delete
                </button>
              </div>
            </div>
            <div class="field-hint" v-if="libraryOCs.length">
              Choose OCs for a new episode here. Use Add OC to bring someone into an open story.
            </div>

            <div class="setup-actions">
              <button class="secondary-btn" @click="castOpen=true">
                Create OC
              </button>
              <button class="secondary-btn" @click="$router.push('/create-world')">
                Create World
              </button>
            </div>

            <label>World Context</label>
            <select v-model="selectedWorldName">
              <option value="">No world context</option>
              <option v-for="world in worlds" :key="world.name" :value="world.name">
                {{ world.name }}
              </option>
            </select>
            <div class="field-hint">
              Optional. Use No world context when the episode should be driven mainly by selected OCs and author intent.
            </div>

            <label>Episode Title</label>
            <input v-model="episodeForm.episode_title" placeholder="The Castle Turmoil" />

            <label>Episode Outline</label>
            <textarea
              class="episode-outline-input"
              v-model="episodeForm.outline"
              rows="4"
              placeholder="A broad story setup for this demo..."
            ></textarea>

            <button class="primary-btn full" :disabled="!canInitEpisode" @click="initBigEpisode">
              Initialize Episode
            </button>
          </template>
        </div>

        <div class="scroll">
          <div class="workspace-seed-card" v-if="demoMode && demoInitialized">
            <div class="seed-label">Story Setup Loaded</div>
            <div class="seed-title">Warehouse Disappearance</div>
            <p>Selected OC profiles are grounded in this mystery setting before the first beat is generated.</p>
            <div class="seed-tags">
              <span>Selected Profiles</span>
              <span>World Context</span>
              <span>Opening Constraint</span>
            </div>
          </div>
          <div class="character-list">
            <article
              v-for="oc in visibleOCs"
              :key="oc.name"
              class="character-card"
              :class="{ active: isCharacterActive(oc) }"
              @click="openOCCard(oc)"
            >
              <div class="character-head">
                <div class="avatar">
                  <span v-if="demoMode">{{ oc.icon || (oc.name ? oc.name[0] : "O") }}</span>
                  <img v-else-if="ocImageUrl(oc)" :src="ocImageUrl(oc)" :alt="oc.name" />
                  <span v-else>{{ oc.name ? oc.name[0] : "O" }}</span>
                </div>
                <div>
                  <div class="character-name">{{ oc.name }}</div>
                  <div class="role">{{ oc.role || oc.gender || "OC" }}</div>
                </div>
              </div>
              <div class="char-description">
                {{ oc.description || oc.personality || oc.appearance || "No description yet." }}
              </div>
              <div class="state-section">
                <div class="state-row">
                  <div class="state-key">Goal</div>
                  <div class="state-value">{{ oc.goal || oc.ability || "-" }}</div>
                </div>
                <div class="state-row">
                  <div class="state-key">Emotion</div>
                  <div class="state-value">
                    <span v-if="oc.emotion" class="state-dot"></span>
                    {{ oc.emotion || "-" }}
                  </div>
                </div>
                <div class="state-row">
                  <div class="state-key">Relation</div>
                  <div class="state-value">{{ oc.relationship || oc.relation || "-" }}</div>
                </div>
                <div class="state-row">
                  <div class="state-key">Location</div>
                  <div class="state-value">{{ oc.location || "-" }}</div>
                </div>
                <div class="state-row" v-if="limitedCollectedInfo(oc).length">
                  <div class="state-key">Collected</div>
                  <div class="state-value">{{ limitedCollectedInfo(oc).join(" / ") }}</div>
                </div>
                <div class="memory-badge" v-if="oc.memory_applied">{{ oc.memory_source || "Episode memory updated" }}</div>
              </div>
            </article>

            <div v-if="!ocs.length" class="empty-card">
              {{ demoMode ? "Select OC profiles and initialize a workspace to begin." : "No OCs loaded. Use the button above after backend starts." }}
            </div>
          </div>
        </div>
      </aside>

      <section class="panel center-panel">
        <div class="authoring-header">
          <div>
            <div class="panel-title">✦ Authoring Workspace</div>
            <div class="panel-caption">Intent → proposed transition → realization → review</div>
          </div>

          <div class="operation-tabs">
            <button
              v-for="op in operations"
              :key="op"
              class="operation-btn"
              :class="{ active: operation === op }"
              @click="setOperation(op)"
            >
              {{ op }}
            </button>
          </div>
        </div>

        <div class="scroll center-scroll">
          <div class="workspace-status-card">
            <div class="workspace-status-icon">◎</div>
            <div class="workspace-status-main">
              <div class="workspace-status-title">
                {{ selectedNode ? selectedNode.title : "No story beat selected" }}
              </div>
              <div class="workspace-status-text">
                {{ workspaceSummary }}
              </div>
            </div>
            <div class="version-badge">{{ workspaceVersionLabel }}</div>
          </div>

          <div class="intent-card">
            <div class="intent-card-head">
              <div class="intent-title">Author Intent</div>
              <div class="operation-indicator">{{ operation.toUpperCase() }}</div>
            </div>

            <div class="intent-controls">
              <div class="field">
                <label>FOCAL CHARACTER</label>
                <div class="actor-checks">
                  <label
                    v-for="name in focalCharacterNames"
                    :key="name"
                    class="actor-check"
                  >
                    <input type="checkbox" :value="name" v-model="selectedActors" />
                    {{ name }}
                  </label>
                </div>
                <div class="field-hint">
                  Checked characters are passed to this operation. Unchecked OCs stay in the episode library but should not drive this beat.
                </div>
                <div v-if="!demoMode && !selectedEpisodeId" class="field-hint">
                  Use Add OC on the left. AI will choose a setting for the opening beat.
                </div>
              </div>

              <StorySetupTools v-if="!demoMode && selectedEpisodeId && ['Generate', 'Continue', 'Branch'].includes(operation)"
                :key="`${sagaId}:${selectedEpisodeId}:${activeBranchId}`"
                :saga-id="sagaId" :episode-id="selectedEpisodeId"
                :locations="timeline.locations || []" :location-choice="locationChoice" :disabled="loading"
                @location-added="onLocationAdded" @location-change="locationChoice = $event" />

              <div class="field" v-if="operation === 'Revise' || operation === 'Branch'">
                <label>Target Beat</label>
                <select v-model="selectedNodeId">
                  <option value="">Select from timeline</option>
                  <option
                    v-for="beat in timelineItems"
                    :key="beat.id"
                    :value="beat.id"
                  >
                    {{ beat.display_label || beat.title }} · {{ beat.title }}
                  </option>
                </select>
              </div>

              <div class="field" v-else-if="operation === 'Continue'">
                <label>Continue From</label>
                <div class="readonly-target">
                  {{ latestVisibleBeat ? `${latestVisibleBeat.display_label || "Beat"} · ${latestVisibleBeat.title}` : "No previous beat yet" }}
                </div>
                <div class="field-hint">
                  Continue always extends the current visible path from its latest beat.
                </div>
              </div>
            </div>

            <div class="intent-input-wrap">
              <textarea
                class="intent-input"
                v-model="intentText"
                rows="4"
                :placeholder="intentPlaceholder"
              ></textarea>
              <div class="intent-buttons">
                <button
                  class="secondary-btn suggest-inline"
                  v-if="showContinueAssistant"
                  :disabled="!canLoadScene"
                  @click="askDirector"
                >
                  Suggest Continue Prompt
                </button>
                <button class="send-btn" :disabled="!canRunOperation" @click="runOperation">
                  <span v-if="loading" class="button-spinner"></span>
                  <span>{{ actionButtonLabel }}</span>
                </button>
              </div>
            </div>
          </div>

          <div class="reasoning-card" v-if="demoMode && stagedSteps.length">
            <div
              v-for="step in stagedSteps"
              :key="step.key"
              class="reasoning-step"
              :class="step.kind"
            >
              <span class="reasoning-dot"></span>
              <span>{{ step.text }}</span>
            </div>
          </div>

          <div class="proposed-panel" v-if="showRevisionReview">
            <div class="proposed-head">
              <div class="proposed-title">◈ Proposed Workspace Transition</div>
              <div class="proposed-badge">{{ workspaceVersionLabel }} → Ŵ{{ workspaceVersion + 1 }}</div>
            </div>
            <div class="transition-grid">
              <div class="transition-box target">
                <div class="transition-label">Direct Target</div>
                <div class="transition-value">
                  <strong>{{ selectedNode?.title || "Current workspace" }}</strong><br />
                  {{ operationTargetText }}
                </div>
              </div>
              <div class="transition-box affected">
                <div class="transition-label">Very Need to Revise</div>
                <div class="transition-value">
                  <template v-if="!demoMode && veryNeedItems.length">
                    <label v-for="item in veryNeedItems" :key="item.beat_id || item.title" class="scope-line scope-check">
                      <input type="checkbox" :value="item.beat_id" v-model="selectedPropagationIds" />
                      <button class="scope-summary" type="button" @click.stop="openScopeDetail(item, 'Very Need to Revise')">
                        <strong>{{ beatLabelFor(item.beat_id) }}</strong>
                        <span>{{ item.title || "Later beat" }}</span>
                        <em>Auto revise on accept</em>
                      </button>
                    </label>
                  </template>
                  <template v-else>
                    {{ demoMode ? demoReconsiderText : (directorReply || rewriteResult?.change_notes || affectedText) }}
                  </template>
                </div>
              </div>
              <div class="transition-box less-needed">
                <div class="transition-label">Less Needed</div>
                <div class="transition-value">
                  <template v-if="!demoMode && lessNeededItems.length">
                    <label v-for="item in lessNeededItems" :key="item.beat_id || item.title" class="scope-line scope-check">
                      <input type="checkbox" :value="item.beat_id" v-model="selectedPropagationIds" />
                      <button class="scope-summary" type="button" @click.stop="openScopeDetail(item, 'Less Needed')">
                        <strong>{{ beatLabelFor(item.beat_id) }}</strong>
                        <span>{{ item.title || "Later beat" }}</span>
                        <em>Optional, not selected by default</em>
                      </button>
                    </label>
                  </template>
                  <template v-else>
                    No optional downstream beat.
                  </template>
                </div>
              </div>
              <div class="transition-box preserved">
                <div class="transition-label">Preserve</div>
                <div class="transition-value">
                  <template v-if="!demoMode && preserveItems.length">
                    <div v-for="item in preserveItems" :key="item.beat_id || item.title" class="scope-line">
                      <button class="scope-summary preserve-summary" type="button" @click="openScopeDetail(item, 'Preserve')">
                        <strong>{{ beatLabelFor(item.beat_id) }}</strong>
                        <span>{{ item.title || "Later beat" }}</span>
                        <em>Will stay unchanged</em>
                      </button>
                    </div>
                  </template>
                  <template v-else>
                    {{ demoMode ? demoPreserveText : preserveText }}
                  </template>
                </div>
              </div>
            </div>
            <div class="scope-review" v-if="demoMode && demoProposalReady">
              <div class="scope-review-title">Proposed dependency scope</div>
              <button
                class="scope-choice"
                :class="{ active: demoRevisionScope.beat3 }"
                @click="updateDemoScope('beat3', !demoRevisionScope.beat3)"
              >
                Beat 3 {{ demoRevisionScope.beat3 ? "included for reconsideration" : "preserved by author" }}
              </button>
              <button
                class="scope-choice"
                :class="{ active: demoRevisionScope.beat5 }"
                @click="updateDemoScope('beat5', !demoRevisionScope.beat5)"
              >
                Beat 5 {{ demoRevisionScope.beat5 ? "included for reconsideration" : "preserved by proposal" }}
              </button>
            </div>
          </div>

          <div class="comparison-card" v-if="showStoryComparison">
            <div class="comparison-head">
              <div>
                <div class="comparison-title">Before / After Story Comparison</div>
                <div class="comparison-caption">Open the full before/after narrative for close-up shots.</div>
              </div>
              <button class="secondary-btn" @click="storyModalOpen = true">Open Full Text</button>
            </div>
            <div class="comparison-grid">
              <section>
                <div class="compare-label">Before Revision</div>
                <p class="diff-text">
                  <template v-for="part in previewDiffParts.before" :key="part.key">
                    <span :class="part.className">{{ part.text }}</span>
                  </template>
                </p>
              </section>
              <section>
                <div class="compare-label after">After Revision</div>
                <p class="diff-text">
                  <template v-for="part in previewDiffParts.after" :key="part.key">
                    <span :class="part.className">{{ part.text }}</span>
                  </template>
                </p>
              </section>
            </div>
          </div>

          <div class="branch-visual" v-if="demoMode && demoBranched">
            <div class="branch-stem">Shared history: Beat 1 → Beat 2 revision point</div>
            <div class="branch-grid">
              <article>
                <div class="branch-code">W{{ demoBranchVersion }}A</div>
                <h3>Concealed Suspicion</h3>
                <p>Alice hides her suspicion and continues observing Viktor while following the evidence.</p>
              </article>
              <article>
                <div class="branch-code">W{{ demoBranchVersion }}B</div>
                <h3>Open Confrontation</h3>
                <p>Alice openly confronts Viktor about the inconsistency in his explanation.</p>
              </article>
            </div>
          </div>

          <article class="realization-card">
            <div class="realization-head">
              <div class="realization-title">Narrative View</div>
              <div class="candidate-badge">{{ candidateStateText }}</div>
            </div>

            <div class="story-image-grid story-only">
              <div class="story-content">
                <div class="story-title">{{ storyTitle }}</div>
                <div class="story-text">
                  <template v-for="part in storyParts" :key="part.key">
                    <mark v-if="part.highlight" class="story-highlight">{{ part.text }}</mark>
                    <span v-else>{{ part.text }}</span>
                  </template>
                </div>
                <div class="state-delta-card" v-if="selectedCharacterUpdates.length">
                  <div class="state-delta-title">Character State Update</div>
                  <div
                    v-for="item in selectedCharacterUpdates"
                    :key="item.name"
                    class="state-delta-row"
                  >
                    <strong>{{ item.name }}</strong>
                    <span>{{ item.summary }}</span>
                  </div>
                </div>
              </div>
            </div>

            <div class="review-bar" v-if="showRevisionReview">
              <button class="secondary-btn" v-if="demoMode && showRevisionReview" :disabled="!demoProposalReady" @click="setOperation('Revise')">
                Revise Again
              </button>
              <button class="secondary-btn" v-if="showRevisionReview" :disabled="demoMode ? !demoProposalReady : !hasPendingCandidate" @click="rejectCandidate">
                Reject
              </button>
              <button class="branch-btn" v-if="showRevisionReview" :disabled="demoMode ? !demoProposalReady : !hasPendingCandidate" @click="reviseAsBranch">
                Set as New Branch
              </button>
              <button class="accept-btn" v-if="showRevisionReview" :disabled="demoMode ? !demoProposalReady : !hasPendingCandidate" @click="acceptChanges">
                Apply to Current Path
              </button>
            </div>
          </article>

          <p v-if="error" class="error">{{ error }}</p>
        </div>
      </section>

      <aside class="panel right-panel">
        <div class="panel-header">
          <div>
            <div class="panel-title">▤ Narrative Timeline</div>
            <div class="panel-caption">Accepted beats & revision dependencies</div>
          </div>
          <span class="version-badge">{{ beatNodes.length }} beats</span>
        </div>

        <div class="branch-switcher" v-if="branchOptions.length > 1">
          <label>Visible Path</label>
          <select v-model="activeBranchId">
            <option
              v-for="branch in branchOptions"
              :key="branch.branch_id"
              :value="branch.branch_id"
            >
              {{ branchOptionLabel(branch) }}
            </option>
          </select>
        </div>

        <div class="timeline-summary">
          <div class="summary-grid">
            <div class="summary-item">
              <div class="summary-value">{{ episodeNodes.length }}</div>
              <div class="summary-label">EPISODES</div>
            </div>
            <div class="summary-item">
              <div class="summary-value">{{ visibleBeatNodes.length }}</div>
              <div class="summary-label">BEATS</div>
            </div>
            <div class="summary-item">
              <div class="summary-value">{{ finalizedCount }}</div>
              <div class="summary-label">FINAL</div>
            </div>
          </div>
        </div>

        <div class="scroll">
          <div class="timeline">
            <div v-if="demoMode && loading && operation === 'Continue'" class="fast-forward">
              Generating next accepted beat...
            </div>
            <div
              v-for="(node, index) in timelineItems"
              :key="node.id"
              class="beat"
              :class="{
                selected: selectedNodeId === node.id,
                target: node.status === 'target',
                affected: node.status === 'in_progress' || node.status === 'reconsider',
                preserved: node.status === 'finalized' || node.status === 'preserve',
                autoRevised: node.status === 'auto_revised',
                checked: node.status === 'checked'
              }"
              @click="selectNode(node)"
            >
              <div class="beat-dot">{{ index + 1 }}</div>
              <div class="beat-card">
                <div class="beat-title">
                  <span class="beat-name">
                    <span class="beat-label" v-if="node.display_label">{{ node.display_label }}</span>
                    {{ node.title }}
                  </span>
                  <span class="beat-type">{{ node.type }}</span>
                </div>
                <div class="beat-text">{{ node.summary || "No summary yet." }}</div>
                <div class="participant-row" v-if="node.participants">
                  <span v-for="name in node.participants" :key="name">{{ name }}</span>
                </div>
                <div v-if="!demoMode && node.attributes && selectedNodeId !== node.id" class="beat-facts">
                  <span>{{node.attributes.location?.name || 'Place unknown'}}</span>
                  <span>{{node.attributes.time?.label || 'Time unknown'}}</span>
                  <span v-if="node.attributes.props.length">{{node.attributes.props.length}} {{node.attributes.props.length===1?'prop':'props'}}</span>
                </div>
                <BeatInspector v-if="!demoMode && selectedNodeId===node.id && node.type==='beat'"
                  :key="node.id" :beat="node" :branch-id="activeBranchId" :disabled="loading" @updated="onBeatAttributes" />
                <div class="dependency-note" v-if="node.dependency">
                  {{ node.dependency }}
                </div>
                <div class="dependency-note branch-note" v-if="node.branch_from">
                  Branch from {{ beatLabelFor(node.branch_from) || node.branch_from }}
                </div>
                <div class="branch-point" v-if="branchesForBeat(node).length">
                  <div class="branch-point-label">Branches from here</div>
                  <button
                    v-for="branch in branchesForBeat(node)"
                    :key="branch.branch_id"
                    class="branch-pill"
                    :class="{ active: activeBranchId === branch.branch_id }"
                    @click.stop="switchBranch(branch.branch_id)"
                  >
                    {{ branch.branch_label }}
                  </button>
                </div>
                <div v-if="node.before && node.after && demoProposalReady" class="beat-revision">
                  <strong>Before:</strong> {{ node.before }}<br />
                  <strong>After:</strong> {{ node.after }}
                </div>
                <div class="beat-footer">
                  <span class="tag">{{ node.status }}</span>
                  <span class="tag blue" v-if="node.turn_count !== undefined">
                    {{ node.turn_count }} turns
                  </span>
                  <span class="tag branch-tag" v-if="node.branch_id && node.branch_id !== 'main'">
                    {{ node.branch_label || node.display_label || "Branch" }}
                  </span>
                </div>
              </div>
            </div>

            <div v-if="!timelineItems.length" class="empty-card">
              No beats yet. Use Generate to create Beat 1.
            </div>
          </div>
        </div>
      </aside>
    </main>

    <div class="commit-strip" :class="{ show: showCommit }">
      <div class="commit-message">
        <strong>{{ commitMessageTitle }}</strong><br />
        {{ commitMessageBody }}
      </div>
      <div class="commit-actions">
        <button class="dismiss" @click="showCommit = false">Dismiss</button>
        <button class="commit-now" @click="showCommit = false">View Changes</button>
      </div>
    </div>

    <div v-if="loading" class="loading-banner">
      <div class="loading-spinner"></div>
      <div class="loading-copy">
        <strong>{{ loadingTitle }}</strong>
        <span>{{ loadingDetail }}</span>
      </div>
    </div>

    <CastDialog v-if="castOpen && !demoMode" :user-id="userId" :saga-id="sagaId" :episode-id="selectedEpisodeId"
      :branch-id="activeBranchId" :beats="visibleBeatNodes" :names="focalCharacterNames" :library="libraryOCs"
      :taken="selectedEpisodeId ? (timeline.episode_profiles || []).map(p=>p.name) : selectedOCNames"
      @saved="onOCSaved" @added="onCharacterAdded" @close="castOpen=false" />

    <div v-if="selectedOCDetail" class="oc-modal-backdrop" @click.self="selectedOCDetail = null">
      <article class="oc-modal">
        <button class="modal-close" @click="selectedOCDetail = null">×</button>
        <div class="modal-portrait">
          <img v-if="ocImageUrl(selectedOCDetail)" :src="ocImageUrl(selectedOCDetail)" :alt="selectedOCDetail.name" />
          <div v-else class="portrait-placeholder">
            {{ selectedOCDetail.name ? selectedOCDetail.name[0] : "O" }}
          </div>
        </div>
        <div class="modal-body">
          <div class="modal-kicker">Persistent OC Card / Actor Constitution</div>
          <h2>{{ selectedOCDetail.name }}</h2>
          <p class="modal-summary">{{ selectedOCDetail.backstory || selectedOCDetail.personality }}</p>

          <div class="modal-grid">
            <div class="modal-field">
              <span>Role</span>
              <strong>{{ selectedOCDetail.gender || selectedOCDetail.role || "OC" }}</strong>
            </div>
            <div class="modal-field">
              <span>Goal</span>
              <strong>{{ selectedOCDetail.ability || selectedOCDetail.goal || "-" }}</strong>
            </div>
            <div class="modal-field">
              <span>Emotion</span>
              <strong>{{ selectedOCDetail.emotion || "-" }}</strong>
            </div>
            <div class="modal-field">
              <span>Location</span>
              <strong>{{ selectedOCDetail.location || "-" }}</strong>
            </div>
          </div>

          <div class="structure-panel">
            <div class="structure-title">Backend Structure Used By Agents</div>
            <div class="structure-row">
              <span>OC Card</span>
              <strong>identity, traits, visual profile</strong>
            </div>
            <div class="structure-row">
              <span>Actor Agent</span>
              <strong>checks action against personality and memory</strong>
            </div>
            <div class="structure-row">
              <span>Memory</span>
              <strong>{{ selectedOCDetail.memory || "critical decisions and emotional shifts" }}</strong>
            </div>
            <div class="structure-row">
              <span>Visual Anchor</span>
              <strong>{{ selectedOCDetail.visual || "portrait reference + scene style" }}</strong>
            </div>
          </div>
        </div>
      </article>
    </div>

    <div v-if="storyModalOpen" class="story-modal-backdrop" @click.self="storyModalOpen = false">
      <article class="story-modal">
        <div class="story-modal-head">
          <div>
            <div class="modal-kicker">Full Narrative Text</div>
            <h2>Revision Comparison</h2>
          </div>
          <button class="modal-close static" @click="storyModalOpen = false">×</button>
        </div>
        <div class="story-modal-grid">
          <section>
            <div class="compare-label">Before Revision</div>
            <div class="article-text diff-text">
              <template v-for="part in fullDiffParts.before" :key="part.key">
                <span :class="part.className">{{ part.text }}</span>
              </template>
            </div>
          </section>
          <section>
            <div class="compare-label after">After Revision</div>
            <div class="article-text diff-text">
              <template v-for="part in fullDiffParts.after" :key="part.key">
                <span :class="part.className">{{ part.text }}</span>
              </template>
            </div>
          </section>
        </div>
      </article>
    </div>

    <div v-if="scopeDetail" class="story-modal-backdrop" @click.self="scopeDetail = null">
      <article class="scope-modal">
        <div class="story-modal-head">
          <div>
            <div class="modal-kicker">{{ scopeDetail.group }}</div>
            <h2>{{ beatLabelFor(scopeDetail.item.beat_id) }} {{ scopeDetail.item.title || "Later beat" }}</h2>
          </div>
          <button class="modal-close static" @click="scopeDetail = null">×</button>
        </div>
        <div class="scope-modal-body">
          <div class="modal-field">
            <span>Recommendation</span>
            <strong>{{ scopeDetail.item.recommendation || "preserve" }}</strong>
          </div>
          <div class="modal-field">
            <span>Shared Characters</span>
            <strong>{{ (scopeDetail.item.shared_characters || []).join(", ") || "None" }}</strong>
          </div>
          <div class="modal-field full">
            <span>Reason</span>
            <strong>{{ scopeDetail.item.reason || "No additional reason." }}</strong>
          </div>
        </div>
      </article>
    </div>

    <input
      ref="ocImageInput"
      class="hidden-file-input"
      type="file"
      accept="image/png,image/jpeg,image/webp,image/gif"
      @change="uploadSelectedOCImage"
    />
  </div>
</template>

<script>
import CastDialog from '@/components/CastDialog.vue';
import BeatInspector from '@/components/BeatInspector.vue';
import StorySetupTools from '@/components/StorySetupTools.vue';
import { baseURL } from "../api/http";
import {
  queryOCs,
  queryWorlds,
  deleteOC,
  uploadOCImage,
  seedDemoData,
  initEpisode,
  initSubepisode,
  finalizeStory,
  listSagas,
  listEpisodes,
  directorTimeline,
  directorChat,
  directorRewriteStory,
  directorAcceptRevision,
  directorRejectRevision,
  directorRevisionBranch,
  directorBranch
} from "@/api/story";

const DEMO_OCS = [
  {
    name: "Alice",
    role: "Protagonist",
    gender: "Investigator",
    age: "27",
    icon: "🕵️",
    description: "A young detective pursuing an unresolved disappearance while struggling to decide whom she can trust.",
    personality: "Self-feature: determined, observant, careful with trust.",
    ability: "Investigate unresolved cases",
    location: "Unassigned",
    emotion: "Focused",
    image: "/demo-images/alice.png",
    backstory: "Alice is an investigator following a missing evidence trail. Her decisions are grounded in caution, observation, and a need to verify every claim.",
    memory: "Viktor gave a lead; a recent photograph contradicts his account.",
    visual: "dark coat, hidden photograph, tense investigative posture"
  },
  {
    name: "Marcus",
    role: "Mentor",
    gender: "Protector",
    age: "31",
    icon: "👨",
    description: "A retired detective profile with a protective instinct and unresolved professional history.",
    personality: "Self-feature: protective, skeptical, experienced.",
    ability: "Assess investigative risk",
    relation: "Unspecified",
    emotion: "Reserved",
    location: "Unassigned",
    image: "/demo-images/marcus.png",
    backstory: "Marcus supports Alice but questions risky decisions when the evidence trail becomes dangerous.",
    memory: "Receives partial information from Alice after the trust revision.",
    visual: "practical jacket, phone in hand, protective stance"
  },
  {
    name: "Viktor",
    role: "Unknown Ally",
    gender: "Witness",
    age: "unknown",
    icon: "🧥",
    description: "An ambiguous outsider profile whose motive is intentionally unresolved.",
    personality: "Self-feature: reserved, watchful, difficult to read.",
    ability: "Withhold or reveal information",
    relation: "Unspecified",
    trust: "Unknown",
    emotion: "Neutral",
    location: "Unassigned",
    image: "/demo-images/viktor.png",
    backstory: "Viktor appears to know more about the missing files than he admits, making him useful but unstable as a source.",
    memory: "His explanation about the files becomes inconsistent with the photograph.",
    visual: "dim corridor silhouette, controlled expression, formal coat"
  }
];

const DEMO_BEATS = [
  {
    id: "demo-beat-1",
    type: "beat",
    beat_id: "beat_1",
    beat_index: 1,
    title: "Beat 1 Arrival",
    summary: "Alice enters the abandoned industrial district and notices a subtle clue near the warehouse gate.",
    status: "accepted",
    participants: ["Alice"],
    story: `Alice arrived at the abandoned industrial district just after the rain began to thin.

The factories stood in rows of broken windows and rusted loading doors, each building carrying the same silence as an unanswered question. She had come to investigate a disappearance, but the district offered no witness, only small signs of interruption: fresh tire marks in old dust, a security light still warm, and a torn corner of a photograph caught beneath the edge of a drain.

Alice did not know yet whether the clue had been left for her or hidden from someone else. She put it in her notebook and kept walking.`,
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_1", beat_id: "beat_1" }
  },
  {
    id: "demo-beat-2",
    type: "beat",
    beat_id: "beat_2",
    beat_index: 2,
    title: "Beat 2 Alice Meets Viktor",
    summary: "Viktor offers information that appears credible; Alice decides to trust him for now.",
    status: "accepted",
    participants: ["Alice", "Viktor"],
    story: `Inside the old shipping office, Alice found Viktor waiting near the archive door with a folder already open in his hands.

He claimed the missing files had disappeared three years ago during a routine transfer, and the detail matched enough of what Alice had already uncovered to sound credible. For now, she decided to treat Viktor as a useful source rather than another obstacle.

When he warned her not to stay after dark, she listened.`,
    revisedStory: `Inside the old shipping office, Alice found Viktor waiting near the archive door with a folder already open in his hands.

He claimed the missing files had disappeared three years ago during a routine transfer, but the photograph in Alice's pocket made the timeline feel wrong. She still let him speak, and she still answered politely, but she no longer treated his explanation as stable ground.

Something in his explanation no longer settled cleanly. Alice kept the photograph hidden inside her coat and decided that Viktor's information would be tested before it was trusted.`,
    highlightTargets: [
      "she no longer treated his explanation as stable ground",
      "Something in his explanation no longer settled cleanly."
    ],
    dependency: "Direct target: Alice and Viktor are both present. Relationship state changes Trust -> Suspicion.",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_2", beat_id: "beat_2" }
  },
  {
    id: "demo-beat-3",
    type: "beat",
    beat_id: "beat_3",
    beat_index: 3,
    title: "Beat 3 The Warning",
    summary: "Alice shares Viktor's information with Marcus and asks whether to follow his lead.",
    status: "accepted",
    participants: ["Alice", "Marcus"],
    story: `Alice called Marcus from beneath the warehouse awning.

She told him everything Viktor had said: the transfer date, the missing archive box, the warning about staying after dark. Marcus did not like how quickly the pieces seemed to fit, but Alice argued that Viktor's lead was the only direction they had.

"Then we verify it carefully," Marcus said. "Not blindly."`,
    before: "Alice tells Marcus everything Viktor told her and asks whether they should follow Viktor's lead.",
    after: "Alice tells Marcus that Viktor approached her, but deliberately withholds part of Viktor's information until she can verify his motives.",
    revisedStory: `Alice called Marcus from beneath the warehouse awning.

This time she did not repeat everything Viktor had told her. She said only that Viktor had approached her, that his story contained a contradiction, and that she needed Marcus to help verify it before they treated his lead as real.

Marcus heard the restraint in her voice. "So we don't follow him?"

"We follow the evidence," Alice said. "Not him."`,
    highlightTargets: [
      "This time she did not repeat everything Viktor had told her.",
      "We follow the evidence"
    ],
    dependency: "Reconsider: Alice overlaps with revised Beat 2, and her disclosure behavior depends on whether she trusts Viktor.",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_3", beat_id: "beat_3" }
  },
  {
    id: "demo-beat-4",
    type: "beat",
    beat_id: "beat_4",
    beat_index: 4,
    title: "Beat 4 A New Lead",
    summary: "The photograph gives Alice an independent trail to follow.",
    status: "accepted",
    participants: ["Alice"],
    story: `The torn photograph showed a loading dock number that did not belong to the first warehouse.

Alice compared it with the district map and found a match across the river, where the city had abandoned a second industrial block after the flood. The clue did not come from Viktor's promise or Marcus's warning. It came from the photograph itself, and that made it harder to dismiss.`,
    revisedStory: `The torn photograph still showed a loading dock number that did not belong to the first warehouse.

Alice compared it with the district map and found a match across the river, where the city had abandoned a second industrial block after the flood. Her suspicion of Viktor changed how she interpreted his words, but it did not erase the physical clue in her hand.`,
    dependency: "Lightly checked: Alice overlaps, but this beat is anchored by the photograph rather than Viktor's trust.",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_4", beat_id: "beat_4" }
  },
  {
    id: "demo-beat-5",
    type: "beat",
    beat_id: "beat_5",
    beat_index: 5,
    title: "Beat 5 Warehouse Discovery",
    summary: "Alice independently traces the photograph to an abandoned warehouse and discovers evidence beneath the floor.",
    status: "accepted",
    participants: ["Alice"],
    story: `By midnight, Alice reached the second warehouse.

The same loading dock number was painted above a side entrance almost hidden by rust. Inside, beneath a loose floorboard, she found a sealed envelope marked with the missing case number.

Whatever Viktor knew, the evidence was real.`,
    revisedStory: `By midnight, Alice reached the second warehouse.

The same loading dock number was painted above a side entrance almost hidden by rust. Inside, beneath a loose floorboard, she found a sealed envelope marked with the missing case number.

Whatever Viktor knew, the evidence was real.`,
    dependency: "Preserve: Alice appears here, but the event depends on the photograph lead, not on trusting Viktor.",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_5", beat_id: "beat_5" }
  },
  {
    id: "demo-beat-6",
    type: "beat",
    beat_id: "beat_6",
    beat_index: 6,
    title: "Beat 6 Marcus's Call",
    summary: "Marcus warns Alice that someone else is tracking the evidence.",
    status: "pending",
    participants: ["Alice", "Marcus"],
    story: `Continuing from the revised story, Alice follows the warehouse evidence while remaining cautious about Viktor.

She returns to the second warehouse with Marcus waiting on the phone and Viktor's warning replaying in her mind. The case no longer moves through trust; it moves through verification. Every door she opens, every number she copies, and every shadow behind the loading dock is measured against the photograph rather than Viktor's word.`,
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_6", beat_id: "beat_6" }
  },
  {
    id: "demo-beat-7",
    type: "beat",
    beat_id: "beat_7",
    beat_index: 7,
    title: "Beat 7 The Key",
    summary: "Alice finds a key that connects the photograph to Viktor's old case.",
    status: "pending",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_7", beat_id: "beat_7" }
  },
  {
    id: "demo-beat-8",
    type: "beat",
    beat_id: "beat_8",
    beat_index: 8,
    title: "Beat 8 Watching",
    summary: "Viktor watches Alice leave, uncertain how much she has discovered.",
    status: "pending",
    ref: { saga_id: "demo_saga", episode_id: "demo_episode", subepisode_id: "beat_8", beat_id: "beat_8" }
  }
];

const DEMO_STEPS = [
  { key: "intent", kind: "active", text: "Interpreting revision intent..." },
  { key: "target", kind: "target", text: "Target identified: Beat 2 — Alice Meets Viktor." },
  { key: "actors", kind: "target", text: "Changed character set: Alice + Viktor. Downstream propagation checks only beats that share involved characters." },
  { key: "relationship", kind: "target", text: "Relationship update: Trust -> Suspicion." },
  { key: "trace", kind: "active", text: "Tracing downstream dependencies..." },
  { key: "beat3", kind: "affected", text: "Beat 3 — Reconsider: Alice shares Viktor's information with Marcus, which may depend on her prior trust." },
  { key: "beat4", kind: "preserved", text: "Beat 4 — Checked: Alice overlaps, but the causal anchor is the photograph." },
  { key: "beat5", kind: "preserved", text: "Beat 5 — Preserve: Alice overlaps, but warehouse discovery is motivated by the photograph lead, not trust in Viktor." },
  { key: "proposal", kind: "ready", text: "Proposed Workspace Transition is ready for review." }
];

const DEMO_BEAT5_REVISED_STORY = `By midnight, Alice reached the second warehouse, but she no longer treated the route as clean.

The loading dock number still matched the photograph, and the loose floorboard still concealed the sealed envelope marked with the missing case number. The discovery remained real, but Alice now photographed the room before touching anything, aware that Viktor might have wanted her to arrive here.

Whatever Viktor knew, the evidence was real. What changed was Alice's caution around how it had reached her.`;

const DEMO_ORIGINAL_STORY = `Rain pressed against the warehouse windows as Alice entered the old shipping office.

Viktor was waiting near the archive door with a folder already open in his hands. He spoke before she could ask why he was there, explaining that the missing files had disappeared three years ago during a routine transfer. His tone was calm, and Alice chose to treat him as a useful source rather than another obstacle.

"If the files are gone," Alice asked, "why would someone still be watching this place?"

Viktor told her that the old warehouse had been used as a temporary evidence room, then warned her not to stay after dark. Alice accepted the warning and repeated most of his explanation to Marcus over the phone. Marcus was uneasy, but Alice argued that Viktor's information gave them the only lead they had.

Later, Alice followed a photograph tucked inside the file folder to a second warehouse across the river. Beneath a loose floorboard, she found a sealed envelope marked with the same case number.`;

const DEMO_CANDIDATE_STORY = `Rain pressed against the warehouse windows as Alice entered the old shipping office, one hand tucked inside the pocket of her coat where the photograph pressed like a second pulse against her ribs.

Viktor was waiting near the archive door with a folder already open in his hands. In the earlier version of the scene, Alice had treated his explanation as the first stable clue in a case that kept collapsing under her. Now she watched the pause before his answer, the careful way he lowered his eyes to the date stamp, and the practiced smoothness of his voice when he said the transfer records were unreliable.

"You said these files disappeared three years ago," she said. "So why does this photograph look recent?"

Viktor hesitated for half a second.

Something in his explanation no longer settled cleanly. Alice answered politely, but kept the photograph hidden inside her coat.

"You should leave before the storm gets worse," Viktor said.

Alice nodded as if the warning had helped her. She even thanked him. But when she called Marcus, she did not repeat everything Viktor had told her. She said only that Viktor had approached her at the warehouse and that his story contained a contradiction she needed to verify before trusting the lead.

Marcus heard the restraint in her voice. "So we don't follow him?"

"We follow the evidence," Alice said. "Not him."

That distinction preserved what came later. The photograph still led her across the river to the abandoned warehouse. The loose floorboard was still there. The sealed envelope still carried the same case number. But the reason Alice arrived there had changed: she was no longer acting because she trusted Viktor. She was acting because the physical evidence had survived his explanation.

By the time Viktor watched her leave through the rain, Alice had already decided that every future answer from him would be treated as a claim to test, not a fact to inherit.`;

export default {
  name: "PlayWithOCWorkspace",
  components: { StorySetupTools, CastDialog, BeatInspector },
  props: {
    initialDemoMode: {
      type: Boolean,
      default: true
    }
  },
  data() {
    return {
      demoMode: this.initialDemoMode,
      showSetup: false,
      castOpen: false,
      demoInitialized: false,
      demoLibraryOCs: DEMO_OCS,
      demoBeats: [],
      stagedSteps: [],
      demoProposalReady: false,
      demoAccepted: false,
      demoBranched: false,
      demoBranchVersion: 0,
      demoRevisionScope: {
        beat3: true,
        beat5: false
      },
      demoPhase: "start",
      storyModalOpen: false,
      typedStory: "",
      stageTimers: [],
      userId: "user123",
      sagaId: "",
      worlds: [],
      sagas: [],
      libraryOCs: [],
      ocs: [],
      episodes: [],
      selectedWorldName: "",
      selectedEpisodeId: "",
      selectedOCNames: [],
      selectedActors: [],
      locationChoice: { id: '', confirmed: false },
      episodeForm: {
        episode_title: "",
        outline: ""
      },
      demoOpeningConstraint: "",
      operations: ["Generate", "Continue", "Revise", "Branch"],
      operation: "Generate",
      intentText: "",
      timeline: { nodes: [], beats: [], edges: [] },
      activeBranchId: "main",
      selectedNodeId: "",
      selectedOCDetail: null,
      scopeDetail: null,
      pendingImageOCName: "",
      directorReply: "",
      rewriteResult: null,
      activeCandidateRef: null,
      selectedPropagationIds: [],
      showCommit: false,
      workspaceVersion: 0,
      lastCommitAction: "",
      loading: false,
      error: ""
    };
  },
  computed: {
    statusText() {
      if (this.demoMode && !this.demoInitialized) return "Workspace Setup";
      if (this.demoMode && this.loading && this.operation === "Revise") return "Tracing revision dependencies...";
      if (this.demoMode && this.loading) return "Running workspace operation...";
      if (this.loading) return "Running backend request...";
      if (this.error) return "Needs attention";
      return "Workspace version";
    },
    workspaceVersionLabel() {
      const version = this.timeline?.workspace_version;
      return `W${version !== undefined && version !== null ? version : this.workspaceVersion}`;
    },
    episodeNodes() {
      if (this.demoMode) {
        return [{
          id: "demo-episode",
          type: "episode",
          title: "Alice - Viktor - Marcus Demo",
          summary: "Revision-aware narrative workspace",
          status: "episode"
        }];
      }
      return this.timeline.nodes.filter((node) => node.type === "episode");
    },
    subepisodeNodes() {
      return this.timeline.nodes.filter((node) => node.type === "subepisode");
    },
    beatNodes() {
      if (this.demoMode) return this.demoBeats;
      const beats = Array.isArray(this.timeline.beats) ? this.timeline.beats : [];
      if (beats.length) return beats;
      return this.subepisodeNodes.map((node, index) => ({
        ...node,
        type: "beat",
        beat_id: node.beat_id || node.ref?.subepisode_id,
        beat_index: node.beat_index || index + 1,
        node_id: node.id
      }));
    },
    branchOptions() {
      const backendBranches = Array.isArray(this.timeline.branches) ? this.timeline.branches : [];
      if (!this.demoMode && backendBranches.length) {
        return backendBranches;
      }
      const map = {
        main: {
          branch_id: "main",
          branch_label: "Main",
          branch_root: "",
          branch_root_label: ""
        }
      };
      this.beatNodes.forEach((beat) => {
        if (beat.branch_id && beat.branch_id !== "main") {
          map[beat.branch_id] = {
            branch_id: beat.branch_id,
            branch_label: beat.branch_label || "Branch",
            branch_root: beat.branch_root || beat.branch_from || "",
            branch_root_label: this.beatLabelFor(beat.branch_root || beat.branch_from || "")
          };
        }
      });
      return Object.values(map);
    },
    visibleBeatNodes() {
      if (this.activeBranchId === "main") {
        return this.beatNodes.filter((beat) => !beat.branch_id || beat.branch_id === "main");
      }
      const branch = this.branchOptions.find((item) => item.branch_id === this.activeBranchId) || {};
      const rootId = branch.branch_root || "";
      const rootBeat = this.beatNodes.find((beat) => beat.beat_id === rootId || beat.subepisode_id === rootId || beat.ref?.subepisode_id === rootId);
      const rootIndex = rootBeat ? Number(rootBeat.beat_index || 0) : 0;
      const sharedHistory = this.beatNodes.filter((beat) => {
        const isMain = !beat.branch_id || beat.branch_id === "main";
        return isMain && Number(beat.beat_index || 0) < rootIndex;
      });
      const branchBeats = this.beatNodes.filter((beat) => beat.branch_id === this.activeBranchId);
      return [...sharedHistory, ...branchBeats];
    },
    timelineItems() {
      if (this.beatNodes.length) return this.visibleBeatNodes;
      return this.timeline.nodes;
    },
    visibleOCs(){
      if(this.demoMode || !this.timeline.available_cast_by_branch?.[this.activeBranchId])return this.ocs;
      return this.ocs.filter(oc=>this.focalCharacterNames.includes(oc.name));
    },
    focalCharacterNames() {
      const available = this.timeline.available_cast_by_branch?.[this.activeBranchId];
      if (!this.demoMode && available) return available;
      const names = this.ocs.map((oc) => oc.name).filter(Boolean);
      return names.length ? names : this.selectedOCNames;
    },
    finalizedCount() {
      return this.beatNodes.filter((node) => ["finalized", "accepted", "accepted_branch", "preserve"].includes(node.status)).length;
    },
    canInitializeDemo() {
      return Boolean(
        this.selectedOCNames.length &&
        this.episodeForm.outline.trim() &&
        this.demoOpeningConstraint.trim()
      );
    },
    selectedNode() {
      return this.timelineItems.find((node) => node.id === this.selectedNodeId) || null;
    },
    latestVisibleBeat() {
      const beats = this.timelineItems.filter((node) => node.type === "beat");
      return beats.length ? beats[beats.length - 1] : null;
    },
    selectedRef() {
      return this.selectedNode?.ref || {};
    },
    continueRef() {
      return this.latestVisibleBeat?.ref || this.selectedRef || {};
    },
    selectedNodeHasFuture() {
      if (!this.selectedNode || this.selectedNode.type !== "beat") return false;
      const selectedIndex = Number(this.selectedNode.beat_index || 0);
      const branchId = this.selectedNode.branch_id || "main";
      return this.beatNodes.some((beat) => {
        const sameBranch = (beat.branch_id || "main") === branchId;
        return sameBranch && Number(beat.beat_index || 0) > selectedIndex;
      });
    },
    revisionScope() {
      return this.rewriteResult?.dependency_analysis || this.selectedNode?.candidate_revision?.dependency_analysis || {};
    },
    hasPendingCandidate() {
      return Boolean(this.rewriteResult || this.selectedNode?.candidate_story || this.selectedNode?.candidate_revision?.story);
    },
    showRevisionReview() {
      if (this.demoMode) return this.operation === "Revise" && this.demoProposalReady;
      return this.operation === "Revise" && this.hasPendingCandidate;
    },
    showContinueAssistant() {
      return !this.demoMode && this.operation === "Continue" && this.canLoadScene && !this.hasPendingCandidate;
    },
    reconsiderItems() {
      const items = Array.isArray(this.revisionScope.reconsider) ? this.revisionScope.reconsider : [];
      return items.filter((item) => this.scopeItemHasTargetOverlap(item));
    },
    veryNeedItems() {
      return this.reconsiderItems.filter((item) => item.recommendation === "very_need_to_revise");
    },
    lessNeededItems() {
      return this.reconsiderItems.filter((item) => item.recommendation !== "very_need_to_revise");
    },
    editableScopeItems() {
      return [...this.veryNeedItems, ...this.lessNeededItems];
    },
    checkedPropagationIds() {
      const allowed = new Set(this.editableScopeItems.map((item) => item.beat_id).filter(Boolean));
      return this.selectedPropagationIds.filter((id) => allowed.has(id));
    },
    preserveItems() {
      const preserved = Array.isArray(this.revisionScope.preserve) ? this.revisionScope.preserve : [];
      const forcedPreserve = (Array.isArray(this.revisionScope.reconsider) ? this.revisionScope.reconsider : [])
        .filter((item) => !this.scopeItemHasTargetOverlap(item))
        .map((item) => ({
          ...item,
          recommendation: "preserve",
          selected_by_default: false,
          reason: "No focal character overlap with the revised beat."
        }));
      const seen = new Set();
      return [...preserved, ...forcedPreserve].filter((item) => {
        const id = item.beat_id || item.title;
        if (!id || seen.has(id)) return false;
        seen.add(id);
        return true;
      });
    },
    workspaceSummary() {
      return `${this.focalCharacterNames.length} characters · ${this.beatNodes.length} beats · ${this.timeline.edges.length} dependency links`;
    },
    loadingTitle() {
      const labels = {
        Generate: "Generating story beat",
        Continue: "Continuing narrative",
        Revise: "Tracing revision impact",
        Branch: "Creating branch"
      };
      return labels[this.operation] || "Running backend request";
    },
    loadingDetail() {
      if (this.operation === "Revise") {
        return "Rewriting the selected beat and checking downstream dependencies.";
      }
      if (this.operation === "Branch") {
        return "Creating an alternative path from the selected beat.";
      }
      if (this.operation === "Generate" || this.operation === "Continue") {
        return "Calling the LLM and saving the result into the backend workspace.";
      }
      return "Loading workspace data from the backend.";
    },
    operationTargetText() {
      if (this.demoMode) {
        if (this.operation === "Generate") return "Create Beat 1: Alice enters the industrial district and finds the first clue.";
        if (this.operation === "Continue") return "Create the next accepted beat from the current narrative state.";
        if (this.operation === "Branch") return "Split future writing into two plausible trajectories after the revised Beat 2.";
        return "Revise Beat 2 so Alice's trust in Viktor becomes suspicion.";
      }
      const map = {
        Generate: "Initialize the first story beat from selected OCs and author intent.",
        Continue: "New actor-agent turn and regenerated narrative realization.",
        Revise: "Story wording and local scene emphasis.",
        Branch: "Alternative branch from the selected episode."
      };
      return map[this.operation] || "Current narrative workspace.";
    },
    affectedText() {
      if (this.operation === "Branch") return "A new branch will start from the selected beat. The current path is preserved.";
      if (this.operation === "Continue") {
        return this.selectedNodeHasFuture
          ? "Selected beat already has later beats, so Continue will create an alternative branch instead of overwriting."
          : "The current path will be extended with one new accepted beat.";
      }
      if (this.operation === "Generate") return "A new beat will be added to the current episode timeline.";
      return "Dependent beats may need rereading for character consistency.";
    },
    preserveText() {
      return "Existing OC cards, prior accepted turns, and unrelated timeline beats.";
    },
    demoReconsiderText() {
      return this.demoRevisionScope.beat3
        ? "Beat 3 will be revised: Alice's disclosure behavior depends on her earlier trust in Viktor."
        : "Beat 3 will be preserved by author choice, even though the system flagged it for reconsideration.";
    },
    demoPreserveText() {
      return this.demoRevisionScope.beat5
        ? "Beat 5 will also be revised by author choice: the discovery remains, but Alice treats the route as potentially manipulated."
        : "Beat 5 stays unchanged: Warehouse discovery <- photograph lead, not trust in Viktor.";
    },
    demoOriginalStory() {
      return DEMO_ORIGINAL_STORY;
    },
    demoCandidateStory() {
      return DEMO_CANDIDATE_STORY;
    },
    demoFullBeforeStory() {
      return this.selectedNode?.story || DEMO_ORIGINAL_STORY;
    },
    demoFullAfterStory() {
      return this.selectedNode?.revisedStory || DEMO_CANDIDATE_STORY;
    },
    beforeStoryText() {
      if (this.demoMode) return this.demoFullBeforeStory;
      return this.selectedNode?.draft_story || this.selectedNode?.story || "";
    },
    afterStoryText() {
      if (this.demoMode) return this.demoFullAfterStory;
      return (
        this.rewriteResult?.story ||
        this.selectedNode?.candidate_story ||
        this.selectedNode?.final_story ||
        this.selectedNode?.story ||
        ""
      );
    },
    showStoryComparison() {
      if (this.demoMode) return this.demoProposalReady;
      if (this.operation !== "Revise") return false;
      const before = this.beforeStoryText.trim();
      const after = this.afterStoryText.trim();
      return Boolean(before && after && before !== after && (this.rewriteResult || this.selectedNode?.candidate_story || this.selectedNode?.final_story));
    },
    beforeStoryPreview() {
      const story = this.beforeStoryText || "";
      return story.length > 430 ? `${story.slice(0, 430)}...` : story;
    },
    afterStoryPreview() {
      const story = this.afterStoryText || "";
      return story.length > 430 ? `${story.slice(0, 430)}...` : story;
    },
    fullDiffParts() {
      return this.buildStoryDiff(this.beforeStoryText, this.afterStoryText);
    },
    previewDiffParts() {
      return this.buildStoryDiff(this.beforeStoryPreview, this.afterStoryPreview);
    },
    demoOriginalPreview() {
      const story = this.selectedNode?.story || DEMO_ORIGINAL_STORY;
      return `${story.slice(0, 430)}...`;
    },
    demoRevisedPreview() {
      const story = this.selectedNode?.revisedStory || DEMO_CANDIDATE_STORY;
      return `${story.slice(0, 430)}...`;
    },
    canInitEpisode() {
      return Boolean(
        this.userId &&
        this.sagaId &&
        this.episodeForm.episode_title &&
        this.episodeForm.outline &&
        this.selectedOCNames.length
      );
    },
    canGenerateBeat() {
      return Boolean(
        this.intentText.trim() &&
        this.sagaId &&
        this.selectedOCNames.length &&
        (this.selectedEpisodeId || this.canInitEpisode)
      );
    },
    canLoadScene() {
      if (this.operation === "Continue") {
        return Boolean(
          this.continueRef.saga_id &&
          this.continueRef.episode_id &&
          this.continueRef.subepisode_id
        );
      }
      return Boolean(
        this.selectedRef.saga_id &&
        this.selectedRef.episode_id &&
        this.selectedRef.subepisode_id
      );
    },
    canBranch() {
      if (this.demoMode) return this.demoProposalReady;
      return Boolean(
        this.sagaId &&
        this.selectedRef.episode_id &&
        this.selectedRef.subepisode_id &&
        this.intentText.trim() &&
        (this.selectedActors.length || this.selectedOCNames.length)
      );
    },
    canRunOperation() {
      if (this.demoMode) {
        if (!this.demoInitialized) return false;
        if (this.operation === "Branch") return this.demoProposalReady;
        if (this.operation === "Revise") {
          return Boolean(
            this.intentText.trim() &&
            this.selectedNodeId === "demo-beat-2" &&
            this.demoBeats.some((beat) => beat.beat_id === "beat_5")
          );
        }
        if (this.operation === "Continue" && !this.demoAccepted) {
          return Boolean(this.intentText.trim() && !this.demoBeats.some((beat) => beat.beat_id === "beat_5"));
        }
        return Boolean(this.intentText.trim());
      }
      if (this.operation === "Branch") return this.canBranch && !this.loading && (!this.locationChoice.id || this.locationChoice.confirmed);
      if (this.operation === "Revise") return this.canLoadScene && this.intentText.trim();
      if (this.loading || (this.locationChoice.id && !this.locationChoice.confirmed)) return false;
      if (this.operation === "Continue") return this.canLoadScene && this.intentText.trim();
      return this.canGenerateBeat;
    },
    intentPlaceholder() {
      if (this.demoMode) {
        const demoMap = {
          Generate: "Generate the first story beat from the initialized workspace.",
          Continue: "Continue with the next accepted story beat.",
          Revise: "Revise the selected beat while preserving unaffected downstream material.",
          Branch: "Create an alternative future from the selected workspace state."
        };
        return demoMap[this.operation];
      }
      const map = {
        Generate: "Start the first story beat from selected OCs, world context, and author intent.",
        Continue: "Continue this scene with a high-level director instruction.",
        Revise: "Rewrite this story beat while preserving important events.",
        Branch: "Create a new branch from the selected beat without changing the current path."
      };
      return map[this.operation];
    },
    actionButtonLabel() {
      if (!this.demoMode) return "Run";
      const labels = {
        Generate: "Generate",
        Continue: "Continue",
        Revise: "Propose",
        Branch: "Create"
      };
      return labels[this.operation] || "Run";
    },
    storyTitle() {
      if (this.demoMode) {
        if (this.demoProposalReady && this.selectedNode) return `${this.selectedNode.title} Candidate`;
        return this.selectedNode?.title || "Narrative View";
      }
      return this.rewriteResult?.title || this.selectedNode?.title || "Narrative View";
    },
    storyText() {
      if (this.demoMode) {
        if (this.typedStory) return this.typedStory;
        if (this.demoProposalReady && this.selectedNode?.revisedStory) return this.selectedNode.revisedStory;
        if (this.selectedNode?.story) return this.selectedNode.story;
        return "Click Generate, type the opening directive, then continue the story into later beats.";
      }
      return (
        this.rewriteResult?.story ||
        this.selectedNode?.candidate_story ||
        this.selectedNode?.story ||
        this.selectedNode?.summary ||
        "Initialize an episode, then use Generate to create the first story beat."
      );
    },
    candidateStateText() {
      if (this.demoMode) {
        if (this.loading) return "streaming";
        if (this.demoAccepted) return "committed";
        if (this.demoBranched) return "branched";
        if (this.demoProposalReady) return "candidate";
        return this.demoPhase;
      }
      if (this.rewriteResult) return "candidate";
      return this.selectedNode?.story_source || "waiting";
    },
    storyParts() {
      const text = this.storyText || "";
      if (!this.demoMode || !this.demoProposalReady) {
        return [{ key: "plain", text, highlight: false }];
      }
      const targets = this.selectedNode?.highlightTargets || [];
      const target = targets.find((item) => text.includes(item));
      const index = target ? text.indexOf(target) : -1;
      if (index < 0) return [{ key: "plain", text, highlight: false }];
      return [
        { key: "before", text: text.slice(0, index), highlight: false },
        { key: "highlight", text: target, highlight: true },
        { key: "after", text: text.slice(index + target.length), highlight: false }
      ];
    },
    selectedCharacterUpdates() {
      const delta = this.rewriteResult?.character_state_delta || this.selectedNode?.character_state_delta || {};
      if (!delta || typeof delta !== "object") return [];
      return Object.entries(delta).map(([name, update]) => {
        if (!update || typeof update !== "object") {
          return { name, summary: String(update || "") };
        }
        const parts = Object.entries(update)
          .filter(([, value]) => value !== undefined && value !== null && String(value).trim())
          .map(([key, value]) => `${key}: ${value}`);
        return { name, summary: parts.join(" · ") || "No visible state change." };
      });
    },
    commitMessageTitle() {
      if (this.demoMode && this.demoAccepted) return `Workspace ${this.workspaceVersionLabel} committed.`;
      if (this.lastCommitAction === "accept") return "Candidate accepted.";
      if (this.lastCommitAction === "branch") return "Branch created.";
      if (this.lastCommitAction === "revision_branch") return "Revision branch created.";
      if (this.lastCommitAction === "reject") return "Candidate rejected.";
      return "Workspace updated.";
    },
    commitMessageBody() {
      if (this.demoMode && this.demoAccepted) {
        const beat3 = this.demoRevisionScope.beat3 ? "Beat 3 updated" : "Beat 3 preserved";
        const beat5 = this.demoRevisionScope.beat5 ? "Beat 5 updated" : "Beat 5 preserved";
        return `Beat 2 updated, ${beat3}, ${beat5}. Future writing continues from suspicion, not old trust.`;
      }
      if (this.demoMode && this.demoBranched) return `Two future trajectories are available: W${this.demoBranchVersion}A concealed suspicion and W${this.demoBranchVersion}B open confrontation.`;
      if (this.lastCommitAction === "accept") return "The revised beat is now the accepted version. The original draft remains available in Before / After comparison.";
      if (this.lastCommitAction === "branch") return "A new alternative beat was added from the selected revision point, without overwriting the main path.";
      if (this.lastCommitAction === "revision_branch") return "The candidate revision was saved into a separate branch. Main path remains unchanged.";
      if (this.lastCommitAction === "reject") return "The candidate was discarded. The timeline is back to the previous accepted story.";
      return "Timeline and character state have been refreshed.";
    }
  },
  mounted() {
    if (this.demoMode) {
      this.seedDemoWorkspace();
    } else {
      this.loadBootstrap();
    }
  },
  unmounted() {
    this.clearDemoTimers();
  },
  watch: {
    selectedEpisodeId() { this.locationChoice = { id: '', confirmed: false }; },
    selectedNodeId(id) {
      const node = this.timelineItems.find((item) => item.id === id);
      if (node) this.selectNode(node, false);
    },
    activeBranchId() {
      this.locationChoice = { id: '', confirmed: false };
      this.selectedActors = this.selectedActors.filter(name => this.focalCharacterNames.includes(name));
      const current = this.timelineItems.find((item) => item.id === this.selectedNodeId);
      if (!current && this.timelineItems.length) {
        this.selectNode(this.timelineItems[0]);
      }
    }
  },
  methods: {
    onBeatAttributes(id, attrs){
      const node=this.beatNodes.find(b=>b.id===id);
      if(!node)return;
      node.attributes=attrs;
      node.scene_location=attrs.location||{};
      if(attrs.location && !(this.timeline.locations||[]).some(p=>p.id===attrs.location.id)){
        this.timeline.locations=[...(this.timeline.locations||[]),attrs.location];
      }
    },
    onOCSaved(profile){
      this.libraryOCs=[...this.libraryOCs.filter(oc=>oc.name!==profile.name), {...profile,base_profile:{...profile}}];
    },
    async onCharacterAdded(profile) {
      this.castOpen=false;
      if(this.selectedEpisodeId) await this.loadTimeline(this.selectedEpisodeId, { preserveCandidate: true });
      else {
        this.selectedOCNames=[...new Set([...this.selectedOCNames, profile.name])];
        this.syncSelectedOCs();
      }
      this.selectedActors = [...new Set([...this.selectedActors, profile.name])];
    },
    onLocationAdded(place) {
      this.timeline.locations = [...(this.timeline.locations || []).filter(p => p.id !== place.id), place];
      this.locationChoice = { id: place.id, confirmed: false };
    },
    async openEventGraph() {
      const tab=window.open('about:blank','_blank');
      if(tab)tab.opener=null;
      const beatId=this.selectedNode?.beat_id||'';
      const context={saga_id:this.sagaId,episode_id:this.selectedEpisodeId,branch_id:this.activeBranchId||'main'};
      try{
        const config=await (await fetch(baseURL+'/api/config')).json();
        const key='playwithoc-graph:'+JSON.stringify(context);
        const res=await fetch(baseURL+'/api/legacy/import',{method:'POST',
          headers:{'Content-Type':'application/json','X-Workspace-Token':config.token},
          body:JSON.stringify({...context,reuse_id:localStorage.getItem(key)})});
        const project=await res.json();
        if(!res.ok)throw Error(project.error||'Failed to load the story graph.');
        localStorage.setItem(key,project.id);
        const url=baseURL+'/graph/?'+new URLSearchParams({...context,project:project.id,beat_id:beatId});
        if(tab) tab.location.replace(url);
        else window.location.assign(url);
      }catch(error){if(tab)tab.close();this.error=error.message;}
    },
    beatLabelFor(beatId) {
      const beat = this.beatNodes.find((item) => item.beat_id === beatId || item.subepisode_id === beatId || item.ref?.subepisode_id === beatId);
      return beat?.display_label || "";
    },
    scopeItemHasTargetOverlap(item) {
      const targetCharacters = new Set(this.selectedNode?.participants || this.selectedActors || []);
      if (!targetCharacters.size) return (item?.shared_characters || []).length > 0;
      const beatId = item?.beat_id || item?.subepisode_id;
      const beat = this.beatNodes.find((node) => node.beat_id === beatId || node.subepisode_id === beatId || node.ref?.subepisode_id === beatId);
      const beatCharacters = beat?.participants || item?.shared_characters || [];
      return beatCharacters.some((name) => targetCharacters.has(name));
    },
    openScopeDetail(item, group) {
      this.scopeDetail = { item, group };
    },
    branchOptionLabel(branch) {
      if (!branch) return "Main";
      return branch.branch_root_label
        ? `${branch.branch_label} · from ${branch.branch_root_label}`
        : branch.branch_label;
    },
    branchesForBeat(node) {
      if (!node || node.type !== "beat") return [];
      const beatId = node.beat_id || node.subepisode_id || node.ref?.subepisode_id;
      return this.branchOptions.filter((branch) => branch.branch_root === beatId);
    },
    switchBranch(branchId) {
      this.activeBranchId = branchId || "main";
      const first = this.timelineItems.find((item) => item.type === "beat");
      if (first) this.selectNode(first);
    },
    buildStoryDiff(before = "", after = "") {
      const beforeWords = String(before || "").split(/(\s+)/);
      const afterWords = String(after || "").split(/(\s+)/);
      let start = 0;
      while (start < beforeWords.length && start < afterWords.length && beforeWords[start] === afterWords[start]) {
        start += 1;
      }
      let beforeEnd = beforeWords.length - 1;
      let afterEnd = afterWords.length - 1;
      while (beforeEnd >= start && afterEnd >= start && beforeWords[beforeEnd] === afterWords[afterEnd]) {
        beforeEnd -= 1;
        afterEnd -= 1;
      }
      const makeParts = (words, diffStart, diffEnd, className, prefix) => words.map((text, index) => ({
        key: `${prefix}-${index}`,
        text,
        className: index >= diffStart && index <= diffEnd && text.trim() ? className : ""
      }));
      return {
        before: makeParts(beforeWords, start, beforeEnd, "diff-removed", "before"),
        after: makeParts(afterWords, start, afterEnd, "diff-added", "after")
      };
    },
    clearDemoTimers() {
      this.stageTimers.forEach((timer) => clearTimeout(timer));
      this.stageTimers = [];
    },
    seedDemoWorkspace() {
      this.clearDemoTimers();
      this.userId = "demo_author";
      this.sagaId = "demo_saga";
      this.selectedWorldName = "Revision Warehouse";
      this.demoLibraryOCs = DEMO_OCS;
      this.ocs = [];
      this.selectedOCNames = DEMO_OCS.map((oc) => oc.name);
      this.selectedActors = [];
      this.demoInitialized = false;
      this.showSetup = true;
      this.operation = "Generate";
      this.workspaceVersion = 0;
      this.timeline = {
        nodes: [],
        beats: [],
        edges: []
      };
      this.episodes = [];
      this.selectedEpisodeId = "";
      this.demoBeats = [];
      this.selectedNodeId = "";
      this.stagedSteps = [];
      this.demoProposalReady = false;
      this.demoAccepted = false;
      this.demoBranched = false;
      this.demoBranchVersion = 0;
      this.demoRevisionScope = {
        beat3: true,
        beat5: false
      };
      this.demoPhase = "start";
      this.storyModalOpen = false;
      this.typedStory = "";
      this.directorReply = "";
      this.rewriteResult = null;
      this.error = "";
      this.episodeForm = {
        episode_title: "",
        outline: ""
      };
      this.demoOpeningConstraint = "";
      this.intentText = "";
    },
    generateDemoProfiles() {
      this.demoLibraryOCs = DEMO_OCS;
      this.selectedOCNames = DEMO_OCS.map((oc) => oc.name);
      this.stagedSteps = [
        {
          key: "load-profiles",
          kind: "ready",
          text: `Loaded ${DEMO_OCS.length} OC profiles for user ${this.userId || "demo_author"}.`
        }
      ];
    },
    toggleDemoProfile(name) {
      if (this.selectedOCNames.includes(name)) {
        this.selectedOCNames = this.selectedOCNames.filter((item) => item !== name);
      } else {
        this.selectedOCNames.push(name);
      }
    },
    updateDemoOCState(updates) {
      this.ocs = this.ocs.map((oc) => ({
        ...oc,
        ...(updates[oc.name] || {})
      }));
    },
    initializeDemoWorkspace() {
      if (!this.canInitializeDemo) return;
      const selected = this.demoLibraryOCs.filter((oc) => this.selectedOCNames.includes(oc.name));
      this.ocs = selected.length ? selected : DEMO_OCS;
      this.selectedOCNames = this.ocs.map((oc) => oc.name);
      this.selectedActors = ["Alice"];
      this.demoInitialized = true;
      this.showSetup = false;
      this.operation = "Generate";
      this.workspaceVersion = 0;
      this.demoPhase = "workspace initialized";
      this.stagedSteps = [
        { key: "init-workspace", kind: "ready", text: "Workspace W0 started from selected OC profiles, world context, and opening constraints." }
      ];
      this.intentText = "";
    },
    syncDemoTimeline() {
      this.timeline = {
        nodes: [],
        beats: this.demoBeats,
        edges: this.demoBeats.slice(1).map((beat, index) => ({
          from: this.demoBeats[index].id,
          to: beat.id,
          type: "next_beat"
        }))
      };
    },
    addDemoBeat(index) {
      const beat = { ...DEMO_BEATS[index] };
      if (!this.demoBeats.find((item) => item.id === beat.id)) {
        this.demoBeats.push(beat);
        this.syncDemoTimeline();
        if (this.demoMode && !this.demoAccepted) {
          this.workspaceVersion = this.demoBeats.length;
        }
      }
      this.selectedNodeId = beat.id;
      this.typedStory = beat.story || beat.summary;
    },
    markRevisionStates() {
      this.demoBeats = this.demoBeats.map((beat) => {
        if (beat.beat_id === "beat_2") return { ...beat, status: "target" };
        if (beat.beat_id === "beat_3") {
          return {
            ...beat,
            status: this.demoRevisionScope.beat3 ? "reconsider" : "preserve",
            revisedStory: this.demoRevisionScope.beat3 ? DEMO_BEATS[2].revisedStory : beat.story,
            after: this.demoRevisionScope.beat3
              ? DEMO_BEATS[2].after
              : "Author preserves Beat 3, so Alice still shares Viktor's information with Marcus in the accepted path.",
            dependency: this.demoRevisionScope.beat3
              ? DEMO_BEATS[2].dependency
              : "Preserved by author choice after review, despite being flagged as potentially dependent."
          };
        }
        if (beat.beat_id === "beat_4") return { ...beat, status: "checked" };
        if (beat.beat_id === "beat_5") {
          return {
            ...beat,
            status: this.demoRevisionScope.beat5 ? "reconsider" : "preserve",
            before: "Alice independently discovers physical evidence beneath the warehouse floor.",
            after: this.demoRevisionScope.beat5
              ? "Alice still discovers the evidence, but treats the route as potentially shaped by Viktor."
              : "Warehouse discovery is preserved unchanged because it does not depend on trust in Viktor.",
            revisedStory: this.demoRevisionScope.beat5 ? DEMO_BEAT5_REVISED_STORY : beat.story,
            highlightTargets: this.demoRevisionScope.beat5
              ? ["she no longer treated the route as clean", "Viktor might have wanted her to arrive here"]
              : [],
            dependency: this.demoRevisionScope.beat5
              ? "Revised by author choice: the discovery remains, but Alice's interpretation becomes more cautious."
              : DEMO_BEATS[4].dependency
          };
        }
        return beat;
      });
      this.syncDemoTimeline();
      this.selectedNodeId = "demo-beat-2";
    },
    updateDemoScope(beatId, include) {
      this.demoRevisionScope = {
        ...this.demoRevisionScope,
        [beatId]: include
      };
      if (this.demoProposalReady) {
        const currentId = this.selectedNodeId;
        this.markRevisionStates();
        this.selectedNodeId = currentId;
        const currentNode = this.timelineItems.find((node) => node.id === currentId);
        if (currentNode) this.selectNode(currentNode, false);
      }
    },
    async runDemoGenerate() {
      if (!this.demoInitialized) {
        this.showSetup = true;
        this.error = "Initialize the workspace before generating Beat 1.";
        return;
      }
      this.clearDemoTimers();
      this.loading = true;
      this.error = "";
      this.stagedSteps = [];
      this.demoProposalReady = false;
      this.demoAccepted = false;
      this.demoBranched = false;
      this.demoPhase = "generating Beat 1";
      this.typedStory = "";
      this.demoBeats = [];
      this.syncDemoTimeline();
      this.stagedSteps.push({ key: "generate-start", kind: "active", text: "Generating Beat 1 from the author's opening directive..." });
      const timer = setTimeout(() => {
        this.addDemoBeat(0);
        this.updateDemoOCState({
          Alice: {
            ability: "Find missing evidence",
            location: "Industrial district",
            emotion: "Determined"
          }
        });
        this.stagedSteps.push({ key: "generate-ready", kind: "ready", text: "Beat 1 created: Arrival. The first clue is present, but trust remains unresolved." });
        this.loading = false;
        this.demoPhase = "beat 1 ready";
        this.operation = "Continue";
        this.selectedActors = ["Alice", "Viktor"];
        this.intentText = "";
      }, 2200);
      this.stageTimers.push(timer);
    },
    toggleDemoMode() {
      this.demoMode = !this.demoMode;
      if (this.demoMode) {
        this.seedDemoWorkspace();
      } else {
        this.clearDemoTimers();
        this.stagedSteps = [];
        this.demoProposalReady = false;
        this.demoAccepted = false;
        this.typedStory = "";
        this.loadBootstrap();
        if (this.sagaId) this.loadTimeline();
      }
    },
    async runDemoProposal() {
      if (!this.demoBeats.some((beat) => beat.beat_id === "beat_5")) {
        this.error = "Continue through Beat 5 before revising Beat 2, so downstream dependencies are visible.";
        return;
      }
      if (this.selectedNodeId !== "demo-beat-2") {
        this.error = "Select Beat 2 as the revision target before proposing a workspace transition.";
        return;
      }
      this.clearDemoTimers();
      this.loading = true;
      this.error = "";
      this.stagedSteps = [];
      this.demoProposalReady = false;
      this.demoAccepted = false;
      this.demoBranched = false;
      this.typedStory = "";
      this.directorReply = "";
      this.rewriteResult = null;
      this.selectedNodeId = "demo-beat-2";
      this.markRevisionStates();

      DEMO_STEPS.forEach((step, index) => {
        const timer = setTimeout(() => {
          this.stagedSteps.push(step);
          if (step.key === "proposal") {
            this.demoProposalReady = true;
            this.typeDemoStory();
          }
        }, (index + 1) * 1400);
        this.stageTimers.push(timer);
      });
    },
    async runDemoContinue() {
      const wasAccepted = this.demoAccepted;
      this.clearDemoTimers();
      this.loading = true;
      this.stagedSteps = [];
      this.demoProposalReady = false;
      this.demoAccepted = wasAccepted;
      this.demoPhase = "continuing";

      if (wasAccepted) {
        this.stagedSteps.push({ key: "continue-accepted", kind: "ready", text: `Continuing from ${this.workspaceVersionLabel}: Alice remains cautious about Viktor.` });
      } else {
        this.stagedSteps.push({ key: "continue-start", kind: "active", text: "Continuing the story from Beat 1..." });
      }

      const firstTimer = setTimeout(() => {
        if (this.demoBeats.length < 1) this.addDemoBeat(0);
        if (wasAccepted) {
          this.addDemoBeat(5);
          this.workspaceVersion += 1;
          this.typedStory = DEMO_BEATS[5].story;
          this.stagedSteps.push({ key: "continue-after-accept", kind: "ready", text: `New beat generated from revised ${this.workspaceVersionLabel} state, not from the old trust state.` });
          this.loading = false;
          this.demoPhase = `continued from ${this.workspaceVersionLabel}`;
          return;
        }
        const nextIndex = Math.min(this.demoBeats.length, 4);
        this.addDemoBeat(nextIndex);
        const added = DEMO_BEATS[nextIndex];
        const messages = {
          beat_2: "Beat 2 added: Alice meets Viktor. Relationship State: Unknown -> Trust.",
          beat_3: "Beat 3 added: Alice discusses Viktor's information with Marcus.",
          beat_4: "Beat 4 added: the photograph gives Alice an independent lead.",
          beat_5: "Beat 5 added: warehouse discovery is accepted and available for later preservation."
        };
        this.stagedSteps.push({
          key: `continue-${added.beat_id}`,
          kind: added.beat_id === "beat_2" ? "target" : "ready",
          text: messages[added.beat_id] || `${added.title} added.`
        });
        this.loading = false;
        this.demoPhase = added.beat_id === "beat_5" ? "revision ready" : `${added.title} ready`;
        if (added.beat_id === "beat_2") {
          this.updateDemoOCState({
            Alice: { relationship: "Alice → Viktor: Tentative trust", emotion: "Interested" },
            Viktor: { relationship: "Viktor → Alice: Useful source", emotion: "Composed" }
          });
          this.selectedActors = ["Alice", "Viktor"];
          this.intentText = "";
        } else if (added.beat_id === "beat_3") {
          this.updateDemoOCState({
            Marcus: {
              relationship: "Marcus → Alice: Protective mentor",
              emotion: "Concerned",
              location: "Remote call"
            }
          });
          this.selectedActors = ["Alice"];
          this.intentText = "";
        } else if (added.beat_id === "beat_4") {
          this.updateDemoOCState({
            Alice: { emotion: "Focused", location: "Second lead" }
          });
          this.selectedActors = ["Alice"];
          this.intentText = "";
        } else if (added.beat_id === "beat_5") {
          this.updateDemoOCState({
            Alice: { emotion: "Resolved", location: "Second warehouse" }
          });
          this.selectedActors = ["Alice"];
          this.intentText = "";
        }
      }, 1800);
      this.stageTimers.push(firstTimer);
    },
    typeDemoStory() {
      const candidate = this.selectedNode?.revisedStory || DEMO_CANDIDATE_STORY;
      const chars = candidate.split("");
      let index = 0;
      const tick = () => {
        this.typedStory += chars.slice(index, index + 2).join("");
        index += 2;
        if (index < chars.length) {
          const timer = setTimeout(tick, 32);
          this.stageTimers.push(timer);
        } else {
          this.loading = false;
        }
      };
      tick();
    },
    async request(task) {
      this.loading = true;
      this.error = "";
      try {
        await task();
      } catch (error) {
        this.error = error.message || String(error);
      } finally {
        this.loading = false;
      }
    },
    async loadBootstrap() {
      if (this.demoMode) {
        this.seedDemoWorkspace();
        return;
      }
      await this.request(async () => {
        const [ocResult, worldResult, sagaResult] = await Promise.allSettled([
          queryOCs(this.userId),
          queryWorlds(this.userId),
          listSagas()
        ]);
        if(sagaResult.status==='rejected')throw sagaResult.reason;
        const sagaRes=sagaResult.value;
        const ocRes=ocResult.value||{data:{data:this.libraryOCs}};
        const worldRes=worldResult.value||{data:{data:this.worlds}};
        if(ocResult.status==='rejected'||worldResult.status==='rejected'){
          this.error='OC or world library unavailable. Check the Neo4j connection. Saved episodes can still be opened.';
        }
        this.libraryOCs = (ocRes.data.oc_list || ocRes.data.data || []).map((oc) => ({
          ...oc,
          base_profile: { ...oc }
        }));
        this.worlds = worldRes.data.world_list || worldRes.data.data || [];
        this.sagas = sagaRes.data.data || sagaRes.data.sagas || [];
        if (this.selectedWorldName && !this.worlds.some((world) => world.name === this.selectedWorldName)) {
          this.selectedWorldName = "";
        }
        if(!this.selectedEpisodeId && ocResult.status==="fulfilled")this.selectedOCNames = this.selectedOCNames.filter((name) => this.libraryOCs.some((oc) => oc.name === name));
        this.syncSelectedOCs();
        if (this.sagaId) {
          await this.loadEpisodes(false);
        }
      });
    },
    async loadSagas() {
      await this.request(async () => {
        const res = await listSagas();
        this.sagas = res.data.data || res.data.sagas || [];
      });
    },
    async loadEpisodes(useRequestWrapper = true) {
      const task = async () => {
        const res = await listEpisodes(this.sagaId);
        this.episodes = res.data.episodes || res.data.data || [];
      };
      if (useRequestWrapper) {
        await this.request(task);
      } else {
        await task();
      }
    },
    async handleSagaChange() {
      this.selectedEpisodeId = "";
      this.selectedNodeId = "";
      this.selectedActors = [];
      this.selectedOCNames = [];
      this.ocs = [];
      this.timeline = { nodes: [], beats: [], edges: [], branches: [], agent_memory: {} };
      this.rewriteResult = null;
      this.activeCandidateRef = null;
      this.directorReply = "";
      this.activeBranchId = "main";
      if (!this.sagaId) return;
      await this.loadEpisodes();
      if (this.episodes.length) {
        this.selectedEpisodeId = this.episodes[0].episode_id;
        await this.openEpisode();
      }
    },
    async openEpisode() {
      if (!this.selectedEpisodeId) return;
      localStorage.setItem("saga_id", this.sagaId);
      localStorage.setItem("episode_id", this.selectedEpisodeId);
      localStorage.removeItem("subepisode_id");
      this.selectedNodeId = "";
      this.rewriteResult = null;
      this.directorReply = "";
      this.activeBranchId = "main";
      await this.loadTimeline(this.selectedEpisodeId);
    },
    async seedLiveDemoData() {
      await this.request(async () => {
        await seedDemoData(this.userId);
        await this.loadBootstrap();
      });
    },
    toggleOC(name) {
      if (this.selectedOCNames.includes(name)) {
        this.selectedOCNames = this.selectedOCNames.filter((item) => item !== name);
      } else {
        this.selectedOCNames.push(name);
      }
      this.syncSelectedOCs();
      this.selectedActors = this.selectedActors.filter((actor) => this.selectedOCNames.includes(actor));
    },
    async deleteLibraryOC(name) {
      if (!name) return;
      const confirmed = window.confirm(`Delete ${name} from this OC library? Existing episodes that already copied this OC will not be edited.`);
      if (!confirmed) return;
      await this.request(async () => {
        await deleteOC({
          user_id: this.userId,
          oc_name: name
        });
        this.libraryOCs = this.libraryOCs.filter((oc) => oc.name !== name);
        this.selectedOCNames = this.selectedOCNames.filter((item) => item !== name);
        this.selectedActors = this.selectedActors.filter((item) => item !== name);
        this.syncSelectedOCs();
        if (this.selectedOCDetail?.name === name) {
          this.selectedOCDetail = null;
        }
      });
    },
    syncSelectedOCs() {
      const byName = Object.fromEntries([...this.libraryOCs, ...(this.timeline.episode_profiles || [])].map((oc) => [oc.name, oc]));
      const selected = this.selectedOCNames.map((name) => byName[name] || { name, role: "OC" });
      this.ocs = selected.map((oc) => ({
        ...oc,
        base_profile: { ...(oc.base_profile || oc) }
      }));
    },
    syncEpisodeOCsFromTimeline() {
      if (this.demoMode) return;
      const memoryNames = Object.keys(this.timeline.agent_memory || {});
      const episodeNames = this.timeline.episode_context?.selected_characters || [];
      const profileNames = (this.timeline.episode_profiles || []).map(oc => oc.name);
      const beatNames = this.beatNodes.flatMap((beat) => beat.participants || []);
      const names = [...new Set([...episodeNames, ...profileNames, ...memoryNames, ...beatNames])].filter(Boolean);
      if (!names.length) return;
      this.selectedOCNames = names;
      this.syncSelectedOCs();
    },
    openOCCard(oc) {
      this.selectedOCDetail = oc;
    },
    limitedCollectedInfo(oc) {
      const items = Array.isArray(oc?.collected_info) ? oc.collected_info : [];
      return items.filter(Boolean).slice(-3);
    },
    chooseOCImage(name) {
      if (!name) return;
      this.pendingImageOCName = name;
      const input = this.$refs.ocImageInput;
      if (input) {
        input.value = "";
        input.click();
      }
    },
    async uploadSelectedOCImage(event) {
      const file = event.target.files?.[0];
      const ocName = this.pendingImageOCName;
      if (!file || !ocName) return;
      await this.request(async () => {
        const res = await uploadOCImage({
          user_id: this.userId,
          oc_name: ocName,
          image: file
        });
        const imagePath = res.data?.data?.image_path || res.data?.image_path || "";
        const applyImage = (oc) => oc.name === ocName ? { ...oc, image_path: imagePath, image: imagePath } : oc;
        this.libraryOCs = this.libraryOCs.map(applyImage);
        this.ocs = this.ocs.map(applyImage);
        if (this.selectedOCDetail?.name === ocName) {
          this.selectedOCDetail = applyImage(this.selectedOCDetail);
        }
      });
      this.pendingImageOCName = "";
    },
    isCharacterActive(oc) {
      if (!oc?.name) return false;
      if (this.selectedActors.includes(oc.name)) return true;
      return !this.demoInitialized && this.selectedOCNames.includes(oc.name);
    },
    ocImageUrl(oc) {
      const path = oc?.image || oc?.image_path || "";
      if (!path) return "";
      if (/^https?:\/\//.test(path) || path.startsWith("/demo-images/")) return path;
      const clean = String(path).replace(/^\/+/, "");
      const base = baseURL;
      return `${base}/assets/${clean}`;
    },
    applyCharacterState(stateByName = {}, collectedByName = {}, sourceLabel = "Episode memory updated") {
      if (!stateByName || typeof stateByName !== "object") return;
      this.ocs = this.ocs.map((oc) => {
        const base = oc.base_profile || oc;
        const state = stateByName[oc.name] || {};
        if (!state || typeof state !== "object") {
          return {
            ...base,
            base_profile: { ...base }
          };
        }
        return {
          ...base,
          base_profile: { ...base },
          goal: state.goal || base.goal,
          emotion: state.emotion || base.emotion,
          location: state.location || base.location,
          relationship: state.relationship || base.relationship || base.relation,
          attitude: state.attitude || base.attitude,
          knowledge: state.knowledge || base.knowledge,
          intent: state.intent || base.intent,
          collected_info: Array.isArray(collectedByName[oc.name])
            ? collectedByName[oc.name].filter(Boolean).slice(-3)
            : [],
          memory: [state.knowledge, state.intent].filter(Boolean).join(" / ") || base.memory,
          memory_source: sourceLabel,
          memory_applied: true
        };
      });
    },
    applyAgentMemory(agentMemory = {}) {
      const states = {};
      const collected = {};
      Object.entries(agentMemory || {}).forEach(([name, memory]) => {
        states[name] = memory?.last_state || {};
        collected[name] = Array.isArray(memory?.short_term_memory)
          ? memory.short_term_memory.slice(-3)
          : [];
      });
      this.applyCharacterState(states, collected, "Episode memory updated");
    },
    applyBeatCharacterState(node) {
      if (this.demoMode || !node) return;
      const snapshot = node.character_state_snapshot || {};
      const collected = node.collected_info || {};
      if (Object.keys(snapshot).length) {
        this.applyCharacterState(snapshot, collected, `${node.display_label || "Beat"} state`);
      } else {
        this.applyAgentMemory(this.timeline.agent_memory || {});
      }
    },
    async initBigEpisode() {
      await this.request(async () => {
        const res = await initEpisode({
          user_id: this.userId,
          saga_id: this.sagaId,
          episode_title: this.episodeForm.episode_title,
          world_name: this.selectedWorldName,
          oc_names: this.selectedOCNames,
          outline: this.episodeForm.outline
        });
        const ep = res.data.data;
        localStorage.setItem("saga_id", ep.saga_id);
        localStorage.setItem("episode_id", ep.episode_id);
        this.selectedEpisodeId = ep.episode_id;
        await this.loadEpisodes(false);
        await this.loadTimeline();
      });
    },
    async loadTimeline(episodeId = "", options = {}) {
      if (this.demoMode) {
        this.seedDemoWorkspace();
        return;
      }
      await this.request(async () => {
        const activeEpisodeId = episodeId || this.selectedEpisodeId || "";
        const res = await directorTimeline({ saga_id: this.sagaId, episode_id: activeEpisodeId });
        this.timeline = res.data.data || { nodes: [], beats: [], edges: [] };
        if (activeEpisodeId) this.selectedEpisodeId = activeEpisodeId;
        if (!Array.isArray(this.timeline.nodes)) this.timeline.nodes = [];
        if (!Array.isArray(this.timeline.beats)) this.timeline.beats = [];
        if (!Array.isArray(this.timeline.edges)) this.timeline.edges = [];
        if (!Array.isArray(this.timeline.branches)) this.timeline.branches = [];
        if (!this.branchOptions.some((branch) => branch.branch_id === this.activeBranchId)) {
          this.activeBranchId = "main";
        }
        const version = this.timeline.workspace_version;
        if (version !== undefined && version !== null) this.workspaceVersion = Number(version) || 0;
        this.syncEpisodeOCsFromTimeline();
        this.applyAgentMemory(this.timeline.agent_memory || {});
        if (!this.selectedNodeId && this.beatNodes.length) {
          this.selectNode(this.beatNodes[0], true, options);
        } else if (this.selectedNode) {
          this.applyBeatCharacterState(this.selectedNode);
        }
      });
    },
    selectNode(node, updateId = true, options = {}) {
      if (updateId) this.selectedNodeId = node.id;
      if (!options.preserveCandidate) {
        this.rewriteResult = null;
        this.activeCandidateRef = null;
        this.selectedPropagationIds = [];
        this.directorReply = "";
      }
      if (this.demoMode) {
        if (Array.isArray(node.participants) && node.participants.length) {
          this.selectedActors = [...node.participants];
        }
        this.typedStory = this.demoProposalReady && node.revisedStory
          ? node.revisedStory
          : (node.story || node.summary || "");
      } else {
        this.applyBeatCharacterState(node);
      }
      if (node.ref?.saga_id) localStorage.setItem("saga_id", node.ref.saga_id);
      if (node.ref?.episode_id) localStorage.setItem("episode_id", node.ref.episode_id);
      if (node.ref?.subepisode_id) localStorage.setItem("subepisode_id", node.ref.subepisode_id);
    },
    setOperation(op) {
      this.operation = op;
      if (this.demoMode) {
        const focalByOperation = {
          Generate: ["Alice"],
          Continue: ["Alice", "Viktor"],
          Revise: ["Alice", "Viktor"],
          Branch: ["Alice", "Viktor"]
        };
        this.selectedActors = focalByOperation[op] || this.selectedActors;
        this.intentText = "";
        return;
      }
      const examples = {
        Generate: "Begin a new story beat from the selected OC profiles and current world context.",
        Continue: "Let the characters react to the last reveal without resolving the conflict too quickly.",
        Revise: "Rewrite this beat with stronger suspicion, but preserve the main event.",
        Branch: "Create a new branch where the characters choose a different next move."
      };
      if (!this.intentText.trim()) this.intentText = examples[op];
    },
    async runOperation() {
      if (this.demoMode) {
        if (this.operation === "Generate") await this.runDemoGenerate();
        else if (this.operation === "Continue") await this.runDemoContinue();
        else if (this.operation === "Branch") this.createDemoBranch();
        else await this.runDemoProposal();
        return;
      }
      if (this.operation === "Generate") {
        await this.generateStoryBeat();
      } else if (this.operation === "Continue") {
        await this.continueScene();
      } else if (this.operation === "Revise") {
        await this.reviseScene();
      } else if (this.operation === "Branch") {
        await this.createBranch();
      }
    },
    async generateStoryBeat() {
      await this.request(async () => {
        let episodeId = this.selectedRef.episode_id || this.selectedEpisodeId;
        if (!episodeId) {
          const epRes = await initEpisode({
            user_id: this.userId,
            saga_id: this.sagaId,
            episode_title: this.episodeForm.episode_title,
            world_name: this.selectedWorldName,
            oc_names: this.selectedOCNames,
            outline: this.episodeForm.outline
          });
          const ep = epRes.data.data;
          episodeId = ep.episode_id;
          localStorage.setItem("saga_id", ep.saga_id);
          localStorage.setItem("episode_id", ep.episode_id);
        }
        this.selectedEpisodeId = episodeId;

        const subRes = await initSubepisode({
          saga_id: this.sagaId,
          episode_id: episodeId,
          description: this.intentText,
          characters: this.selectedActors.length ? this.selectedActors : this.focalCharacterNames,
          location_id: this.locationChoice.id,
          location_confirmed: this.locationChoice.confirmed,
          parent_beat_id: this.latestVisibleBeat?.beat_id || '',
          branch_id: this.activeBranchId
        });
        const subepisodeId = subRes.data.data.subepisode_id;
        localStorage.setItem("subepisode_id", subepisodeId);

        await finalizeStory({
          saga_id: this.sagaId,
          episode_id: episodeId,
          subepisode_id: subepisodeId,
          target_words: 700,
          style: "dialogue_forward"
        });
        this.rewriteResult = null;
        await this.loadTimeline();
        this.locationChoice = { id: '', confirmed: false };
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === subepisodeId);
        if (node) this.selectNode(node);
        this.rewriteResult = null;
      });
    },
    async continueScene() {
      await this.request(async () => {
        const ref = this.continueRef;
        const parentNode = this.latestVisibleBeat || this.selectedNode;
        const parentBeatId = ref.subepisode_id;
        const subRes = await initSubepisode({
          saga_id: ref.saga_id,
          episode_id: ref.episode_id,
          description: this.intentText,
          characters: this.selectedActors.length ? this.selectedActors : this.focalCharacterNames,
          location_id: this.locationChoice.id,
          location_confirmed: this.locationChoice.confirmed,
          parent_beat_id: parentBeatId,
          branch_id: parentNode?.branch_id || "main",
          branch_label: parentNode?.branch_label || "",
          is_branch: false
        });
        const subepisodeId = subRes.data.data.subepisode_id;
        localStorage.setItem("subepisode_id", subepisodeId);

        await finalizeStory({
          saga_id: this.continueRef.saga_id,
          episode_id: this.continueRef.episode_id,
          subepisode_id: subepisodeId,
          target_words: 700,
          style: "dialogue_forward"
        });
        this.rewriteResult = null;
        if (subRes.data.data.branch_id && subRes.data.data.branch_id !== "main") {
          this.activeBranchId = subRes.data.data.branch_id;
        }
        await this.loadTimeline();
        this.locationChoice = { id: '', confirmed: false };
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === subepisodeId);
        if (node) this.selectNode(node);
      });
    },
    async reviseScene() {
      await this.request(async () => {
        const res = await directorRewriteStory({
          saga_id: this.selectedRef.saga_id,
          episode_id: this.selectedRef.episode_id,
          subepisode_id: this.selectedRef.subepisode_id,
          instruction: this.intentText,
          characters: this.selectedActors.length ? this.selectedActors : this.selectedNode?.participants || [],
          target_words: 800,
          style: "dialogue_forward"
        });
        this.rewriteResult = res.data.data;
        this.selectedPropagationIds = (this.rewriteResult.dependency_analysis?.reconsider || [])
          .filter((item) => item.recommendation === "very_need_to_revise")
          .filter((item) => item.selected_by_default !== false)
          .map((item) => item.beat_id)
          .filter(Boolean);
        this.activeCandidateRef = { ...this.selectedRef };
        this.directorReply = this.rewriteResult.change_notes || "";
        await this.loadTimeline(this.selectedRef.episode_id, { preserveCandidate: true });
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === this.activeCandidateRef?.subepisode_id);
        if (node) this.selectNode(node, true, { preserveCandidate: true });
      });
    },
    async createBranch() {
      if (this.demoMode) {
        this.createDemoBranch();
        return;
      }
      await this.request(async () => {
        const branchRef = { ...this.selectedRef };
        const episodeId = branchRef.episode_id || this.selectedEpisodeId;
        if (!episodeId) return;
        const res = await directorBranch({
          saga_id: branchRef.saga_id || this.sagaId,
          episode_id: episodeId,
          parent_beat_id: branchRef.subepisode_id,
          description: this.intentText,
          characters: this.selectedActors.length ? this.selectedActors : this.selectedNode?.participants || this.focalCharacterNames,
          location_id: this.locationChoice.id,
          location_confirmed: this.locationChoice.confirmed
        });
        const data = res.data.data;
        localStorage.setItem("subepisode_id", data.subepisode_id);
        await this.loadTimeline();
        this.activeBranchId = data.branch_id || 'main';
        this.locationChoice = { id: '', confirmed: false };
        const node = this.beatNodes.find((item) => item.ref.subepisode_id === data.subepisode_id);
        if (node) this.selectNode(node);
        this.rewriteResult = null;
        this.activeCandidateRef = null;
        this.lastCommitAction = "branch";
        this.showCommit = true;
      });
    },
    async askDirector() {
      if (this.demoMode) {
        await this.runDemoProposal();
        return;
      }
      await this.request(async () => {
        const res = await directorChat({
          saga_id: this.selectedRef.saga_id || this.sagaId,
          episode_id: this.selectedRef.episode_id || "",
          subepisode_id: this.selectedRef.subepisode_id || "",
          message: this.intentText || "Suggest the next continue prompt from the current beat.",
          mode: "continue_prompt"
        });
        this.operation = "Continue";
        this.intentText = res.data.data?.prompt || res.data.data?.reply || "";
        this.directorReply = "";
      });
    },
    async acceptChanges() {
      if (this.demoMode) {
        const accepted = window.confirm("Accept this candidate into the main timeline? Cancel will reject and roll back to the current accepted story.");
        if (!accepted) {
          this.rejectDemoCandidate();
          return;
        }
        this.demoAccepted = true;
        this.workspaceVersion += 1;
        this.updateDemoOCState({
          Alice: { relationship: "Alice → Viktor: Suspicion", emotion: "Cautious" },
          Viktor: { relationship: "Viktor → Alice: Questioned source", emotion: "Guarded" },
          Marcus: { relationship: "Marcus → Alice: Protective mentor", emotion: "Alert" }
        });
        this.showCommit = true;
        this.operation = "Continue";
        this.intentText = "";
        this.stagedSteps.push({
          key: `accept-${Date.now()}`,
          kind: "ready",
          text: `Accepted: ${this.workspaceVersionLabel} becomes the current narrative state for future writing.`
        });
        return;
      }
      const accepted = window.confirm("Accept this candidate into the current timeline? Cancel will reject the candidate and keep the existing story.");
      if (!accepted) {
        await this.rejectCandidate();
        return;
      }
      await this.request(async () => {
        const targetRef = this.activeCandidateRef || this.selectedRef;
        const acceptedSubepisodeId = targetRef.subepisode_id;
        if (targetRef.saga_id && targetRef.episode_id && targetRef.subepisode_id) {
          const res = await directorAcceptRevision({
            saga_id: targetRef.saga_id,
            episode_id: targetRef.episode_id,
            subepisode_id: targetRef.subepisode_id,
            propagate_beat_ids: this.checkedPropagationIds
          });
          this.rewriteResult = res.data.data;
        }
        this.lastCommitAction = "accept";
        this.showCommit = true;
        await this.loadTimeline(targetRef.episode_id);
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === acceptedSubepisodeId);
        if (node) this.selectNode(node);
        this.activeCandidateRef = null;
        this.rewriteResult = null;
        this.selectedPropagationIds = [];
      });
    },
    async rejectCandidate() {
      if (this.demoMode) {
        this.rejectDemoCandidate();
        return;
      }
      await this.request(async () => {
        const targetRef = this.activeCandidateRef || this.selectedRef;
        if (!targetRef.saga_id || !targetRef.episode_id || !targetRef.subepisode_id) return;
        await directorRejectRevision({
          saga_id: targetRef.saga_id,
          episode_id: targetRef.episode_id,
          subepisode_id: targetRef.subepisode_id
        });
        this.lastCommitAction = "reject";
        this.rewriteResult = null;
        this.activeCandidateRef = null;
        this.selectedPropagationIds = [];
        this.directorReply = "";
        await this.loadTimeline(targetRef.episode_id);
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === targetRef.subepisode_id);
        if (node) this.selectNode(node);
        this.showCommit = true;
      });
    },
    async reviseAsBranch() {
      if (this.demoMode) {
        this.createDemoBranch();
        return;
      }
      await this.request(async () => {
        const targetRef = this.activeCandidateRef || this.selectedRef;
        if (!targetRef.saga_id || !targetRef.episode_id || !targetRef.subepisode_id) return;
        const res = await directorRevisionBranch({
          saga_id: targetRef.saga_id,
          episode_id: targetRef.episode_id,
          subepisode_id: targetRef.subepisode_id,
          propagate_beat_ids: this.checkedPropagationIds
        });
        const data = res.data.data;
        this.activeBranchId = data.branch_id || "main";
        this.lastCommitAction = "revision_branch";
        this.rewriteResult = null;
        this.activeCandidateRef = null;
        this.selectedPropagationIds = [];
        this.directorReply = "";
        await this.loadTimeline(targetRef.episode_id);
        const firstId = data.first_subepisode_id || (data.created_subepisodes || [])[0];
        const node = this.beatNodes.find((item) => item.ref?.subepisode_id === firstId);
        if (node) this.selectNode(node);
        this.showCommit = true;
      });
    },
    rejectDemoCandidate() {
      this.clearDemoTimers();
      this.loading = false;
      this.demoProposalReady = false;
      this.demoAccepted = false;
      this.demoBranched = false;
      this.typedStory = DEMO_ORIGINAL_STORY;
      this.stagedSteps = [
        { key: "reject", kind: "preserved", text: `Rejected: the candidate workspace is discarded, and ${this.workspaceVersionLabel} remains the accepted state.` }
      ];
    },
    createDemoBranch() {
      this.demoProposalReady = true;
      this.demoBranched = true;
      this.demoBranchVersion = this.workspaceVersion + 1;
      if (!this.typedStory) this.typedStory = DEMO_CANDIDATE_STORY;
      this.stagedSteps.push(
        {
          key: `branch-a-${Date.now()}`,
          kind: "affected",
          text: `Branch ${this.demoBranchVersion}A created: Concealed Suspicion. Alice hides her suspicion and continues observing Viktor.`
        },
        {
          key: `branch-b-${Date.now()}`,
          kind: "target",
          text: `Branch ${this.demoBranchVersion}B created: Open Confrontation. Alice openly challenges Viktor about the contradiction.`
        },
        {
          key: `branch-review-${Date.now()}`,
          kind: "ready",
          text: `The accepted ${this.workspaceVersionLabel} path remains available; branches are alternative futures from the selected revision point.`
        }
      );
      this.showCommit = true;
    }
  }
};
</script>

<style scoped>
:global(body:has(.playwithoc)) { margin: 0; }

* {
  box-sizing: border-box;
}

.playwithoc {
  --bg: #f5f6fb;
  --surface: #ffffff;
  --surface-soft: #fafbfe;
  --surface-blue: #f5f8ff;
  --surface-purple: #f7f5ff;
  --surface-orange: #fff8f0;
  --surface-green: #f3faf6;
  --primary: #6757e8;
  --primary-dark: #5544d6;
  --primary-soft: #efedff;
  --blue: #4d82d8;
  --orange: #dc8a3c;
  --green: #52a36a;
  --purple: #8164c5;
  --text: #242632;
  --text-2: #656a78;
  --text-3: #969baa;
  --border: #e4e6ee;
  --border-strong: #d5d8e4;
  --shadow-sm: 0 2px 8px rgba(40, 45, 80, 0.05);
  --shadow-md: 0 12px 28px rgba(40, 45, 80, 0.08);
  --radius-sm: 10px;
  --radius: 14px;
  --radius-lg: 20px;

  position: relative;
  height: 100vh;
  display: grid;
  grid-template-rows: 68px 1fr;
  overflow: hidden;
  background: var(--bg);
  color: var(--text);
  text-align: left;
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  background: rgba(255, 255, 255, 0.95);
  border-bottom: 1px solid var(--border);
}

.brand, .workspace-state, .top-actions, .character-head, .review-bar, .beat-title, .beat-footer, .toggle {
  display: flex;
  align-items: center;
}

.brand {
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
  font-weight: 750;
  font-size: 20px;
}

.brand-subtitle, .panel-caption, .workspace-status-text, .role, .char-description, .state-key, .beat-text {
  color: var(--text-3);
}

.workspace-state {
  gap: 7px;
  font-size: 12px;
  color: var(--text-2);
}

.topbar-center {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  background: var(--surface-soft);
  border: 1px solid var(--border);
  border-radius: 12px;
}

.status-dot {
  width: 7px;
  height: 7px;
  background: var(--green);
  border-radius: 100%;
}

.status-dot.spinning {
  width: 13px;
  height: 13px;
  background: transparent;
  border: 2px solid rgba(103, 87, 232, 0.2);
  border-top-color: var(--primary);
  animation: spin 0.75s linear infinite;
}

.top-actions {
  gap: 8px;
}

button, input, textarea, select {
  font: inherit;
}

button {
  cursor: pointer;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.icon-btn, .secondary-btn, .primary-btn, .operation-btn, .send-btn, .accept-btn, .branch-btn {
  border: none;
  transition: all 0.18s ease;
}

.icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--surface-soft);
  color: var(--text-2);
  border: 1px solid var(--border);
}

.icon-btn:hover {
  background: var(--primary-soft);
  color: var(--primary);
}

.secondary-btn {
  padding: 9px 14px;
  border-radius: 10px;
  background: white;
  border: 1px solid var(--border-strong);
  color: var(--text);
}

.primary-btn {
  padding: 10px 16px;
  border-radius: 10px;
  background: var(--primary);
  color: white;
  font-weight: 650;
}

.primary-btn:hover {
  background: var(--primary-dark);
}

.workspace-layout {
  display: grid;
  grid-template-columns: 290px minmax(540px, 1fr) 340px;
  min-height: 0;
}

.panel {
  min-height: 0;
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
}

.right-panel {
  border-right: none;
}

.panel-header, .authoring-header {
  min-height: 58px;
  padding: 0 16px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.panel-title {
  font-size: 14px;
  font-weight: 750;
}

.mini-add {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  border: none;
  color: white;
  background: var(--primary);
  font-size: 20px;
  line-height: 1;
}

.panel-caption, .brand-subtitle {
  font-size: 11px;
}

.scroll {
  min-height: 0;
  overflow-y: auto;
}

.setup-block {
  padding: 12px;
  display: grid;
  gap: 8px;
  border-bottom: 1px solid var(--border);
  max-height: calc(100vh - 116px);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.setup-block label, .field label {
  font-size: 10px;
  color: var(--text-3);
  text-transform: uppercase;
  font-weight: 700;
}

.setup-kicker {
  color: var(--primary);
  font-size: 11px;
  font-weight: 850;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.episode-outline-input {
  min-height: 116px;
  line-height: 1.45;
  resize: vertical;
}

.profile-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.setup-actions {
  display: grid;
  grid-template-columns: 1fr;
  gap: 7px;
}

.setup-actions .secondary-btn {
  width: 100%;
  justify-content: center;
  padding: 8px 10px;
  font-size: 11px;
}

.profile-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 7px 10px;
  background: white;
  color: var(--text-2);
  cursor: pointer;
  font-size: 11px;
  font-weight: 750;
}

.profile-chip.active {
  border-color: #b9abff;
  background: var(--primary-soft);
  color: var(--primary);
}

.library-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.delete-mini {
  border: 1px solid #f0c7c7;
  border-radius: 999px;
  padding: 6px 8px;
  background: #fff7f7;
  color: #b44747;
  font-size: 10px;
  font-weight: 750;
}

.delete-mini:hover {
  border-color: #e69a9a;
  background: #ffecec;
}

.tiny-avatar {
  width: 18px;
  height: 18px;
  display: inline-grid;
  place-items: center;
  overflow: hidden;
  border-radius: 50%;
  background: #eeeaff;
  color: var(--primary);
  font-size: 10px;
  font-weight: 800;
}

.tiny-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

input, textarea, select {
  width: 100%;
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 8px 9px;
  outline: none;
  color: var(--text);
  background: var(--surface-soft);
}

.full {
  width: 100%;
}

.workspace-seed-card {
  margin: 12px 12px 0;
  padding: 13px 14px;
  border: 1px solid #dfd9ff;
  border-radius: var(--radius);
  background: #fbfaff;
}

.seed-label {
  color: var(--primary);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.seed-title {
  margin-top: 5px;
  color: var(--text);
  font-size: 14px;
  font-weight: 800;
}

.workspace-seed-card p {
  margin: 7px 0 0;
  color: var(--text-2);
  font-size: 12px;
  line-height: 1.45;
}

.seed-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}

.seed-tags span {
  padding: 5px 7px;
  border-radius: 999px;
  background: white;
  color: var(--primary);
  font-size: 10px;
  font-weight: 750;
}

.character-list, .timeline {
  padding: 12px;
}

.character-card, .empty-card {
  margin-bottom: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: white;
  padding: 14px;
}

.character-card {
  cursor: pointer;
}

.character-card:hover, .character-card.active {
  border-color: #bfb8ff;
  box-shadow: var(--shadow-sm);
}

.character-card.active {
  background: #fbfaff;
}

.character-head {
  gap: 10px;
}

.avatar {
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #eeeaff;
  color: var(--primary);
  font-weight: 800;
  overflow: hidden;
}

.avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.hidden-file-input {
  display: none;
}

.character-name {
  font-weight: 720;
  font-size: 14px;
}

.role, .state-value {
  font-size: 11px;
}

.char-description {
  margin-top: 12px;
  font-size: 12px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.state-section {
  margin-top: 11px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
}

.state-row {
  display: grid;
  grid-template-columns: 70px 1fr;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.state-key,
.state-value {
  min-width: 0;
}

.state-value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-action {
  margin-top: 8px;
  color: var(--primary);
  font-size: 10px;
  font-weight: 700;
}

.memory-badge {
  display: inline-flex;
  margin-top: 9px;
  padding: 4px 8px;
  border-radius: 999px;
  color: var(--green);
  background: var(--surface-green);
  font-size: 10px;
  font-weight: 750;
}

.center-panel {
  min-width: 0;
  background: #fbfcff;
}

.operation-tabs {
  display: flex;
  gap: 5px;
  padding: 4px;
  border-radius: 11px;
  background: var(--surface-soft);
  border: 1px solid var(--border);
}

.operation-btn {
  padding: 7px 13px;
  border-radius: 8px;
  background: transparent;
  color: var(--text-2);
  font-size: 12px;
  font-weight: 650;
}

.operation-btn.active {
  color: white;
  background: var(--primary);
  box-shadow: 0 3px 10px rgba(103, 87, 232, 0.22);
}

.center-scroll {
  padding: 18px;
}

.workspace-status-card {
  display: flex;
  align-items: center;
  gap: 12px;
  background: white;
  border: 1px solid var(--border);
  padding: 11px 14px;
  border-radius: var(--radius);
  margin-bottom: 14px;
}

.workspace-status-icon {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: var(--primary-soft);
  color: var(--primary);
}

.workspace-status-main {
  flex: 1;
}

.workspace-status-title {
  font-size: 12px;
  font-weight: 700;
}

.version-badge {
  font-size: 10px;
  padding: 5px 8px;
  border-radius: 7px;
  color: var(--primary);
  background: var(--primary-soft);
}

.intent-card, .realization-card {
  border-radius: var(--radius-lg);
  background: white;
  border: 1px solid var(--border);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}

.intent-card-head, .proposed-head, .realization-head {
  padding: 14px 16px 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.intent-title, .realization-title, .proposed-title {
  font-size: 13px;
  font-weight: 750;
}

.operation-indicator, .candidate-badge, .proposed-badge {
  padding: 5px 8px;
  border-radius: 7px;
  background: var(--surface-orange);
  color: var(--orange);
  font-size: 10px;
  font-weight: 700;
}

.intent-controls {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  padding: 0 16px 10px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.actor-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.actor-check {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: auto;
  padding: 7px 9px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-soft);
  color: var(--text-2);
  font-size: 11px;
  font-weight: 700;
  text-transform: none;
}

.actor-check input {
  width: auto;
}

.intent-input-wrap {
  padding: 4px 16px 16px;
  display: flex;
  gap: 9px;
}

.intent-input {
  min-height: 66px;
  resize: vertical;
  flex: 1;
  background: white;
}

.send-btn {
  width: 86px;
  border-radius: 11px;
  background: var(--primary);
  color: white;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.button-spinner,
.loading-spinner {
  flex: none;
  border-radius: 50%;
  border: 3px solid rgba(255, 255, 255, 0.35);
  border-top-color: white;
  animation: spin 0.75s linear infinite;
}

.button-spinner {
  width: 18px;
  height: 18px;
}

.loading-banner {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 80;
  display: flex;
  align-items: center;
  gap: 14px;
  max-width: 390px;
  padding: 16px 18px;
  border-radius: 18px;
  color: white;
  background: linear-gradient(135deg, var(--primary), var(--primary-dark));
  box-shadow: 0 18px 38px rgba(68, 55, 180, 0.24);
}

.loading-spinner {
  width: 34px;
  height: 34px;
}

.loading-copy {
  display: grid;
  gap: 3px;
}

.loading-copy strong {
  font-size: 15px;
}

.loading-copy span {
  font-size: 12px;
  line-height: 1.4;
  opacity: 0.82;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.proposed-panel {
  margin-top: 14px;
  border-radius: var(--radius-lg);
  border: 1px solid #eadfcf;
  background: #fff8f0;
  overflow: hidden;
}

.reasoning-card {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border);
  background: white;
  box-shadow: var(--shadow-sm);
}

.reasoning-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 0;
  color: var(--text-2);
  font-size: 12px;
  line-height: 1.45;
  animation: fadeInUp 0.24s ease both;
}

.reasoning-dot {
  width: 8px;
  height: 8px;
  margin-top: 5px;
  border-radius: 50%;
  background: var(--primary);
  flex: none;
}

.reasoning-step.target .reasoning-dot {
  background: var(--orange);
}

.reasoning-step.affected .reasoning-dot {
  background: var(--blue);
}

.reasoning-step.preserved .reasoning-dot {
  background: var(--green);
}

.reasoning-step.ready {
  color: var(--text);
  font-weight: 650;
}

@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.transition-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 9px;
  padding: 0 15px 14px;
}

.transition-box {
  background: white;
  border: 1px solid rgba(0, 0, 0, 0.055);
  border-radius: 11px;
  padding: 11px;
}

.transition-label {
  text-transform: uppercase;
  font-size: 9px;
  color: var(--text-3);
  font-weight: 750;
}

.transition-value {
  margin-top: 5px;
  font-size: 11px;
  line-height: 1.45;
}

.scope-line + .scope-line {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(0, 0, 0, 0.06);
}

.scope-check {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: 8px;
  align-items: start;
  cursor: pointer;
}

.scope-check input {
  width: auto;
  margin-top: 3px;
}

.scope-check em {
  color: var(--orange);
  font-size: 10px;
  font-style: normal;
  font-weight: 800;
}

.scope-line span {
  color: var(--text-2);
}

.scope-summary {
  width: 100%;
  min-width: 0;
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--text-2);
  text-align: left;
  cursor: pointer;
}

.scope-summary strong,
.scope-summary span,
.scope-summary em {
  display: inline;
}

.scope-summary span {
  display: -webkit-box;
  margin-top: 2px;
  overflow: hidden;
  color: var(--text-2);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 1;
}

.scope-summary em {
  display: block;
  margin-top: 5px;
  color: var(--orange);
  font-size: 10px;
  font-style: normal;
  font-weight: 800;
}

.preserve-summary em {
  color: var(--green);
}

.transition-box.target {
  border-left: 3px solid var(--orange);
}

.transition-box.affected {
  border-left: 3px solid var(--blue);
}

.transition-box.less-needed {
  border-left: 3px solid #a78bfa;
}

.transition-box.preserved {
  border-left: 3px solid var(--green);
}

.scope-review {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 15px 14px;
}

.scope-review-title {
  color: var(--text-3);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.scope-choice {
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 7px 10px;
  background: white;
  color: var(--text-2);
  cursor: pointer;
  font-size: 11px;
  font-weight: 750;
}

.scope-choice.active {
  border-color: #b9ccff;
  background: #f5f8ff;
  color: var(--blue);
}

.comparison-card {
  margin-top: 14px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border);
  background: white;
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}

.comparison-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
}

.comparison-title {
  font-size: 13px;
  font-weight: 800;
}

.comparison-caption {
  margin-top: 3px;
  color: var(--text-3);
  font-size: 11px;
}

.comparison-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0;
}

.comparison-grid section {
  padding: 15px 16px;
}

.comparison-grid section + section {
  border-left: 1px solid var(--border);
  background: #fbfcff;
}

.compare-label {
  display: inline-flex;
  margin-bottom: 9px;
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--surface-orange);
  color: var(--orange);
  font-size: 10px;
  font-weight: 800;
  text-transform: uppercase;
}

.compare-label.after {
  background: var(--surface-green);
  color: var(--green);
}

.comparison-grid p {
  margin: 0;
  color: var(--text-2);
  font-family: Georgia, serif;
  font-size: 12px;
  line-height: 1.7;
}

.diff-text {
  white-space: pre-wrap;
}

.diff-added {
  background: rgba(82, 163, 106, 0.18);
  color: #267342;
  border-radius: 4px;
  padding: 0 2px;
}

.diff-removed {
  background: rgba(220, 72, 72, 0.14);
  color: #9f3434;
  border-radius: 4px;
  padding: 0 2px;
  text-decoration: line-through;
}

.branch-visual {
  margin-top: 14px;
  padding: 15px;
  border: 1px solid #dcd3f3;
  border-radius: var(--radius-lg);
  background: var(--surface-purple);
}

.branch-stem {
  width: fit-content;
  margin: 0 auto 12px;
  padding: 6px 12px;
  border-radius: 999px;
  color: var(--purple);
  background: white;
  font-size: 11px;
  font-weight: 800;
}

.branch-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.branch-grid article {
  position: relative;
  padding: 14px;
  border-radius: 14px;
  background: white;
  border: 1px solid rgba(129, 100, 197, 0.22);
}

.branch-code {
  display: inline-flex;
  padding: 4px 8px;
  border-radius: 7px;
  color: white;
  background: var(--purple);
  font-size: 10px;
  font-weight: 800;
}

.branch-grid h3 {
  margin: 10px 0 6px;
  font-size: 14px;
}

.branch-grid p {
  margin: 0;
  color: var(--text-2);
  font-size: 12px;
  line-height: 1.55;
}

.realization-card {
  margin-top: 14px;
}

.realization-head {
  border-bottom: 1px solid var(--border);
}

.story-image-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(260px, 0.9fr);
  min-height: 360px;
}

.story-content, .image-content {
  padding: 19px 20px;
}

.image-content {
  border-left: 1px solid var(--border);
  background: var(--surface-soft);
}

.story-title, .image-title {
  font-family: Georgia, serif;
  text-align: center;
  font-weight: 700;
  font-size: 20px;
  margin-bottom: 15px;
}

.story-text {
  white-space: pre-wrap;
  font-family: Georgia, serif;
  line-height: 1.78;
  font-size: 13px;
  color: #3e414b;
}

.story-highlight {
  padding: 2px 4px;
  border-radius: 5px;
  background: #fff1a8;
  color: #2f2a10;
}

.image-frame {
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid var(--border);
  background: white;
}

.demo-image-frame {
  min-height: 260px;
}

.image-frame img {
  display: block;
  width: 100%;
}

.demo-image-frame img {
  min-height: 260px;
  object-fit: cover;
}

.image-placeholder {
  min-height: 220px;
  border: 1px dashed var(--border-strong);
  border-radius: 14px;
  display: grid;
  place-items: center;
  text-align: center;
  padding: 18px;
  color: var(--text-3);
  background: white;
}

.image-placeholder.embedded {
  min-height: 260px;
  border: none;
  border-radius: 0;
}

.image-placeholder p {
  margin: 6px 0 0;
  font-size: 11px;
  line-height: 1.5;
}

.prompt-box {
  margin-top: 12px;
  font-size: 12px;
}

.prompt-box pre {
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 140px;
  overflow: auto;
}

.review-bar {
  background: #f9fafc;
  border-top: 1px solid var(--border);
  padding: 11px 14px;
  gap: 8px;
  justify-content: flex-end;
}

.toggle {
  gap: 6px;
  font-size: 12px;
  color: var(--text-2);
  margin-right: auto;
}

.accept-btn {
  background: var(--green);
  color: white;
  border-radius: 9px;
  padding: 9px 14px;
  font-weight: 650;
}

.branch-btn {
  background: var(--surface-purple);
  color: var(--purple);
  border: 1px solid #dcd3f3;
  border-radius: 9px;
  padding: 9px 14px;
  font-weight: 650;
}

.timeline-summary {
  padding: 13px 14px;
  border-bottom: 1px solid var(--border);
}

.branch-switcher {
  padding: 12px 14px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-soft);
}

.branch-switcher label {
  display: block;
  margin-bottom: 6px;
  color: var(--text-3);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.summary-item {
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 8px 5px;
  text-align: center;
  background: var(--surface-soft);
}

.summary-value {
  font-size: 14px;
  font-weight: 750;
}

.summary-label {
  font-size: 9px;
  color: var(--text-3);
}

.beat {
  position: relative;
  margin-left: 19px;
  padding: 0 0 13px 21px;
}

.beat::before {
  content: "";
  position: absolute;
  left: 0;
  top: 18px;
  bottom: -8px;
  width: 1px;
  background: #dedfe8;
}

.beat:last-child::before {
  display: none;
}

.beat-dot {
  position: absolute;
  left: -8px;
  top: 11px;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: var(--primary);
  color: white;
  display: grid;
  place-items: center;
  font-size: 8px;
  z-index: 2;
}

.beat-card {
  border: 1px solid var(--border);
  border-radius: 11px;
  background: white;
  padding: 11px 12px;
  cursor: pointer;
  transition: all 0.18s ease;
}

.beat-card:hover {
  border-color: #bdb7ef;
  transform: translateY(-1px);
}

.beat.selected .beat-card {
  border-color: var(--orange);
  background: #fffaf4;
}

.beat.target .beat-card {
  border-color: #e9bd7e;
  background: #fffaf4;
}

.beat.affected .beat-card {
  border-color: #b5d0f6;
  background: #f7fbff;
}

.beat.autoRevised .beat-card {
  border-color: #e0a35d;
  background: #fff8f0;
}

.beat.preserved .beat-card {
  border-color: #c9e4d0;
}

.beat.checked .beat-card {
  border-color: #dcd3f3;
  background: #fbfaff;
}

.beat.preserved .beat-dot {
  border-color: var(--green);
  color: var(--green);
}

.beat.affected .beat-dot {
  border-color: var(--blue);
  color: var(--blue);
}

.beat.target .beat-dot {
  background: var(--orange);
}

.beat.affected .beat-dot {
  background: var(--blue);
}

.beat.autoRevised .beat-dot {
  background: var(--orange);
}

.beat.preserved .beat-dot {
  background: var(--green);
}

.beat.checked .beat-dot {
  background: var(--purple);
}

.beat-title {
  justify-content: space-between;
  gap: 8px;
}

.beat-name {
  font-size: 12px;
  font-weight: 720;
}

.beat-label {
  display: inline-flex;
  margin-right: 6px;
  color: var(--primary);
  font-weight: 800;
}

.beat-type, .tag {
  font-size: 9px;
  border-radius: 999px;
  padding: 3px 7px;
  background: var(--primary-soft);
  color: var(--primary);
  white-space: nowrap;
}

.beat-text {
  margin-top: 7px;
  font-size: 11px;
  line-height: 1.45;
}

.participant-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 7px;
}

.participant-row span {
  padding: 2px 6px;
  border-radius: 999px;
  background: var(--surface-soft);
  color: var(--text-2);
  font-size: 9px;
  font-weight: 750;
}

.dependency-note {
  margin-top: 7px;
  color: var(--purple);
  font-size: 10px;
  line-height: 1.35;
}

.branch-note {
  color: var(--orange);
}

.branch-point {
  margin-top: 8px;
  padding: 8px;
  border-radius: 9px;
  background: #fffaf4;
  border: 1px solid #efd7b4;
}

.branch-point-label {
  margin-bottom: 6px;
  color: var(--orange);
  font-size: 9px;
  font-weight: 850;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.branch-pill {
  margin: 0 5px 5px 0;
  padding: 5px 8px;
  border-radius: 999px;
  border: 1px solid #dfc39d;
  background: white;
  color: var(--orange);
  font-size: 10px;
  font-weight: 800;
}

.branch-pill.active {
  background: var(--orange);
  color: white;
}

.beat-revision {
  margin-top: 8px;
  padding: 8px;
  border-radius: 8px;
  background: white;
  border: 1px solid #d9e8fb;
  color: var(--text-2);
  font-size: 10px;
  line-height: 1.45;
}

.beat-footer {
  gap: 5px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.tag.blue {
  color: var(--blue);
  background: var(--surface-blue);
}

.tag.orange {
  background: #fff1e2;
  color: var(--orange);
}

.tag.green {
  background: #eff8f2;
  color: var(--green);
}

.commit-strip {
  display: none;
  position: absolute;
  left: 310px;
  right: 360px;
  bottom: 16px;
  background: #252832;
  color: white;
  border-radius: 14px;
  padding: 12px 14px;
  align-items: center;
  justify-content: space-between;
  box-shadow: 0 15px 35px rgba(0, 0, 0, 0.16);
}

.commit-strip.show {
  display: flex;
}

.commit-message {
  font-size: 11px;
}

.commit-message strong {
  font-size: 12px;
}

.commit-actions {
  display: flex;
  gap: 7px;
}

.commit-actions button {
  border: none;
  cursor: pointer;
  border-radius: 8px;
  padding: 8px 12px;
}

.commit-now {
  background: white;
  color: var(--text);
}

.dismiss {
  color: white;
  background: rgba(255, 255, 255, 0.13);
}

.empty-card {
  color: var(--text-3);
  font-size: 12px;
}

.oc-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(24, 27, 39, 0.42);
}

.oc-modal {
  position: relative;
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  width: min(820px, 92vw);
  overflow: hidden;
  border-radius: 24px;
  background: white;
  border: 1px solid rgba(255, 255, 255, 0.7);
  box-shadow: 0 24px 70px rgba(20, 22, 35, 0.26);
}

.modal-close {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.82);
  color: var(--text-2);
  font-size: 22px;
  line-height: 1;
}

.modal-portrait {
  min-height: 430px;
  background: linear-gradient(145deg, #eeeaff, #f9fafc);
}

.modal-portrait img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.portrait-placeholder {
  height: 100%;
  display: grid;
  place-items: center;
  color: var(--primary);
  font-size: 72px;
  font-weight: 800;
}

.modal-body {
  padding: 34px 34px 28px;
}

.modal-kicker {
  color: var(--primary);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.modal-body h2 {
  margin: 8px 0 10px;
  font-size: 32px;
}

.modal-summary {
  margin: 0 0 18px;
  color: var(--text-2);
  line-height: 1.65;
  font-size: 13px;
}

.modal-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.modal-field, .structure-panel {
  border: 1px solid var(--border);
  border-radius: 13px;
  background: var(--surface-soft);
}

.modal-field {
  padding: 11px 12px;
}

.modal-field span, .structure-row span {
  display: block;
  color: var(--text-3);
  font-size: 10px;
  font-weight: 800;
  text-transform: uppercase;
}

.modal-field strong {
  display: block;
  margin-top: 5px;
  font-size: 12px;
  line-height: 1.35;
}

.structure-panel {
  margin-top: 14px;
  padding: 13px;
  background: #fbfaff;
}

.structure-title {
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 800;
}

.structure-row {
  display: grid;
  grid-template-columns: 115px 1fr;
  gap: 10px;
  padding: 8px 0;
  border-top: 1px solid var(--border);
}

.structure-row strong {
  color: var(--text-2);
  font-size: 11px;
  line-height: 1.45;
}

.story-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 45;
  display: grid;
  place-items: center;
  padding: 28px;
  background: rgba(24, 27, 39, 0.48);
}

.story-modal {
  width: min(1120px, 94vw);
  max-height: 88vh;
  overflow: hidden;
  border-radius: 24px;
  background: white;
  box-shadow: 0 24px 70px rgba(20, 22, 35, 0.26);
}

.scope-modal {
  width: min(620px, 94vw);
  max-height: 88vh;
  overflow: auto;
  border-radius: 24px;
  background: white;
  box-shadow: 0 24px 70px rgba(20, 22, 35, 0.26);
}

.scope-modal-body {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
  padding: 0 22px 22px;
}

.modal-field.full {
  grid-column: 1 / -1;
}

.story-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 22px 26px 16px;
  border-bottom: 1px solid var(--border);
}

.story-modal-head h2 {
  margin: 6px 0 0;
}

.modal-close.static {
  position: static;
}

.story-modal-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  max-height: calc(88vh - 88px);
  overflow: auto;
}

.story-modal-grid section {
  padding: 24px 28px 34px;
}

.story-modal-grid section + section {
  border-left: 1px solid var(--border);
  background: #fbfcff;
}

.article-text {
  white-space: pre-wrap;
  color: #363946;
  font-family: Georgia, serif;
  font-size: 15px;
  line-height: 1.9;
}

/* Screenshot-aligned demo surface */
.playwithoc {
  grid-template-rows: 68px 1fr;
  min-width: 1180px;
}

.topbar {
  padding: 0 20px;
}

.brand-icon {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  font-size: 20px;
}

.brand-name {
  font-size: 23px;
}

.brand-subtitle {
  font-size: 13px;
}

.topbar-center {
  padding: 8px 14px;
  border-radius: 13px;
}

.workspace-state {
  font-size: 13px;
}

.workspace-layout {
  grid-template-columns: clamp(280px, 19.8vw, 405px) minmax(560px, 1fr) clamp(320px, 23.2vw, 475px);
}

.panel-header, .authoring-header {
  min-height: 58px;
  padding: 0 18px;
}

.panel-title {
  font-size: 15px;
}

.panel-caption {
  font-size: 11px;
}

.mini-add {
  width: 34px;
  height: 34px;
  border-radius: 11px;
  font-size: 21px;
}

.character-list {
  padding: 12px 16px 20px;
}

.character-card {
  padding: 14px;
  margin-bottom: 11px;
  border-radius: 16px;
}

.character-card.active {
  border-color: #bba8ff;
  background: #fbfaff;
}

.character-head {
  gap: 12px;
}

.avatar {
  width: 40px;
  height: 40px;
  font-size: 19px;
}

.character-name {
  font-size: 15px;
}

.role {
  margin-top: 3px;
  color: var(--primary);
  font-size: 12px;
}

.char-description {
  margin-top: 12px;
  color: #737789;
  font-size: 12px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.state-section {
  margin-top: 15px;
  padding-top: 14px;
}

.state-row {
  grid-template-columns: 82px 1fr;
  margin-top: 6px;
  min-width: 0;
}

.state-key {
  font-size: 11px;
  letter-spacing: 0.03em;
}

.state-value {
  font-size: 12px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.state-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--purple);
}

.card-action {
  display: none;
}

.center-scroll {
  padding: 14px 18px 24px;
}

.workspace-status-card {
  display: none;
}

.intent-card {
  padding: 12px 18px 16px;
  border-radius: 0 0 20px 20px;
  box-shadow: 0 14px 28px rgba(40, 45, 80, 0.06);
}

.intent-card-head {
  display: none;
}

.intent-controls {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) 190px;
  gap: 10px;
  padding: 0 0 10px;
}

.field label {
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--text-3);
}

.actor-checks {
  gap: 8px;
}

.actor-check {
  padding: 6px 9px;
  border-radius: 999px;
  background: #f7f6ff;
  font-size: 11px;
}

.intent-input-wrap {
  padding: 0;
  gap: 10px;
}

.intent-input {
  min-height: 66px;
  padding: 12px 14px;
  border-radius: 14px;
  background: white;
  font-size: 15px;
  line-height: 1.35;
}

.send-btn {
  width: 94px;
  border-radius: 15px;
  font-size: 15px;
}

.operation-tabs {
  gap: 6px;
  padding: 5px;
  border-radius: 14px;
}

.operation-btn {
  min-width: 78px;
  padding: 9px 11px;
  border-radius: 11px;
  font-size: 12px;
}

.proposed-panel {
  margin-top: 16px;
  border-radius: 20px;
}

.proposed-head {
  padding: 18px 20px 14px;
}

.proposed-title {
  font-size: 15px;
}

.transition-grid {
  gap: 10px;
  padding: 0 18px 18px;
}

.transition-box {
  min-height: 98px;
  padding: 13px;
  border-radius: 12px;
}

.transition-label {
  font-size: 11px;
  letter-spacing: 0.08em;
}

.transition-value {
  font-size: 13px;
  line-height: 1.4;
}

.realization-card {
  margin-top: 16px;
  border-radius: 20px;
}

.realization-head {
  padding: 16px 20px;
}

.realization-title {
  font-size: 17px;
}

.candidate-badge {
  font-size: 12px;
  color: var(--blue);
  background: var(--surface-blue);
}

.story-image-grid.demo-story-only,
.story-image-grid.story-only {
  display: block;
}

.story-content {
  padding: 22px 28px;
}

.story-title {
  font-size: 23px;
  margin-bottom: 18px;
}

.story-text {
  font-size: 14px;
  line-height: 1.75;
}

.story-highlight {
  background: #fff0b8;
}

.review-bar {
  padding: 14px 18px;
  gap: 10px;
}

.secondary-btn, .branch-btn, .accept-btn {
  padding: 10px 15px;
  border-radius: 11px;
  font-size: 13px;
}

.right-panel .panel-header {
  align-items: center;
}

.version-badge {
  padding: 7px 11px;
  border-radius: 10px;
  font-size: 12px;
}

.timeline-summary {
  padding: 14px 18px 12px;
}

.branch-switcher {
  padding: 13px 18px;
}

.summary-grid {
  gap: 10px;
}

.summary-item {
  padding: 11px 8px;
  border-radius: 12px;
}

.summary-value {
  font-size: 18px;
}

.summary-label {
  font-size: 11px;
}

.timeline {
  padding: 14px 18px 26px;
}

.beat {
  margin-left: 16px;
  padding: 0 0 14px 22px;
}

.beat-dot {
  left: -10px;
  width: 21px;
  height: 21px;
  font-size: 12px;
}

.beat-card {
  padding: 13px 14px;
  border-radius: 14px;
}

.beat-name {
  font-size: 13px;
}

.beat-text {
  font-size: 12px;
}

.beat-type, .tag {
  font-size: 10px;
  padding: 5px 9px;
}

.participant-row span {
  padding: 5px 9px;
  color: var(--primary);
  background: var(--primary-soft);
  font-size: 11px;
}

.dependency-note, .beat-revision {
  font-size: 12px;
}

.error {
  color: #b00020;
  background: #fff2f2;
  border: 1px solid #ffd0d0;
  border-radius: 10px;
  padding: 10px;
}

/* Reference HTML layout lock: keep Vue close to playwithoc_ui_video_demo.html */
.playwithoc {
  grid-template-rows: 78px 1fr;
  min-width: 0;
}

.topbar {
  padding: 0 30px;
}

.brand-icon {
  width: 44px;
  height: 44px;
  border-radius: 14px;
  font-size: 21px;
}

.brand-name {
  font-size: 26px;
}

.brand-subtitle,
.panel-caption {
  font-size: 14px;
}

.topbar-center {
  padding: 9px 14px;
  border-radius: 14px;
}

.workspace-state {
  font-size: 14px;
}

.top-actions {
  gap: 8px;
}

.top-actions .secondary-btn,
.top-actions .primary-btn {
  padding: 11px 18px;
  font-size: 15px;
}

.compact-top-btn {
  min-width: 86px;
}

.workspace-layout {
  grid-template-columns: 330px minmax(650px, 1fr) 390px;
}

.panel-header,
.authoring-header {
  min-height: 68px;
  padding: 0 20px;
}

.panel-title {
  font-size: 18px;
}

.mini-add {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  font-size: 25px;
}

.character-list,
.timeline {
  padding: 18px;
}

.character-card {
  padding: 17px;
  margin-bottom: 15px;
  border-radius: 17px;
}

.avatar {
  width: 48px;
  height: 48px;
  font-size: 21px;
}

.character-name {
  font-size: 17px;
}

.role,
.state-value {
  font-size: 13px;
}

.char-description {
  font-size: 14px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.state-row {
  grid-template-columns: 82px 1fr;
  min-width: 0;
}

.state-key {
  font-size: 12px;
}

.state-value {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.center-scroll {
  padding: 22px;
}

.intent-card {
  padding: 0;
  border-radius: 20px;
}

.intent-card-head {
  display: flex;
}

.intent-controls {
  grid-template-columns: 1fr 1fr;
  padding: 0 20px 12px;
}

.intent-input-wrap {
  padding: 5px 20px 20px;
  align-items: stretch;
}

.intent-input {
  min-height: 86px;
  font-size: 18px;
  line-height: 1.45;
}

.episode-outline-input {
  min-height: 128px;
  line-height: 1.45;
  resize: vertical;
}

.intent-buttons {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 170px;
}

.suggest-inline {
  width: 100%;
  min-height: 44px;
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.15;
  white-space: normal;
}

.send-btn {
  width: 100%;
  flex: 1;
  min-height: 62px;
  font-size: 18px;
  gap: 9px;
}

.button-spinner {
  width: 20px;
  height: 20px;
}

.operation-btn {
  min-width: 0;
  padding: 10px 18px;
  font-size: 15px;
}

.transition-box {
  min-height: 0;
  padding: 14px;
}

.transition-label {
  font-size: 11px;
}

.transition-value {
  font-size: 14px;
  line-height: 1.5;
}

.story-content {
  padding: 28px 32px;
}

.story-title {
  font-size: 27px;
}

.story-text {
  font-size: 17px;
  line-height: 1.78;
}

.review-bar {
  padding: 16px 20px;
  gap: 12px;
}

.secondary-btn,
.branch-btn,
.accept-btn {
  padding: 12px 18px;
  font-size: 16px;
}

.version-badge {
  padding: 7px 11px;
  font-size: 13px;
}

.summary-item {
  padding: 12px 8px;
}

.summary-value {
  font-size: 21px;
}

.summary-label {
  font-size: 11px;
}

.beat {
  margin-left: 22px;
  padding: 0 0 16px 25px;
}

.beat-dot {
  left: -11px;
  width: 24px;
  height: 24px;
  font-size: 12px;
}

.beat-card {
  padding: 15px 16px;
  border-radius: 15px;
}

.beat-name {
  font-size: 15px;
}

.beat-text {
  font-size: 13px;
  line-height: 1.45;
}

.beat-type,
.tag {
  padding: 5px 9px;
  font-size: 11px;
}

@media (max-width: 1390px) {
  .workspace-layout { grid-template-columns: 22% minmax(0, 1fr) 27%; }
  .panel-header, .authoring-header { padding: 0 12px; }
  .panel-title { font-size: 16px; }
  .panel-caption { font-size: 12px; }
  .authoring-header { flex-wrap: wrap; gap: 6px; padding-block: 10px; }
  .center-scroll, .character-list, .timeline { padding: 12px; }
  .character-card { padding: 12px; }
  .commit-strip { left: 23%; right: 28%; }
}
@media (max-width: 1050px) {
  .playwithoc { height: auto; min-height: 100vh; overflow: visible; grid-template-rows: auto 1fr; }
  .topbar { flex-wrap: wrap; gap: 10px; padding: 14px; }
  .workspace-layout { grid-template-columns: minmax(0, 1fr) minmax(290px, 36%); }
  .workspace-layout > .panel:first-child { grid-column: 1 / -1; max-height: 380px; }
  .panel { border: none; border-bottom: 1px solid var(--border); }
  .commit-strip { left: 12px; right: 12px; }
  .story-image-grid { grid-template-columns: 1fr; }
  .image-content { border-left: none; border-top: 1px solid var(--border); }
}
@media (max-width: 800px) {
  .workspace-layout, .intent-controls { grid-template-columns: minmax(0, 1fr); }
  .topbar-center, .top-actions, .operation-tabs, .intent-input-wrap { flex-wrap: wrap; }
  .operation-tabs { gap: 3px; }
  .operation-tabs .operation-btn { min-width: 0; padding: 9px 7px; font-size: 13px; }
  .workspace-layout > .panel:first-child { max-height: 460px; }
  .intent-input, .workspace-status-main, .field, .scroll { min-width: 0; }
  .intent-input { font-size: 16px; }
  .top-actions .secondary-btn { font-size: 13px; padding: 9px 12px; }
}

.field-hint {
  color: var(--text-3);
  font-size: 11px;
  line-height: 1.35;
}

.readonly-target {
  padding: 10px 11px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface-soft);
  color: var(--text);
  font-size: 12px;
  font-weight: 750;
}

.episode-open-row {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
  align-items: center;
}

.episode-open-row .secondary-btn {
  height: 38px;
  padding: 0 14px;
}

.state-delta-card {
  margin-top: 18px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--surface-soft);
  font-family: Inter, system-ui, sans-serif;
}

.state-delta-title {
  margin-bottom: 8px;
  color: var(--text-2);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .08em;
  text-transform: uppercase;
}

.state-delta-row {
  display: grid;
  grid-template-columns: 86px 1fr;
  gap: 8px;
  padding: 7px 0;
  color: var(--text-2);
  font-size: 12px;
  line-height: 1.45;
  border-top: 1px solid var(--border);
}

.state-delta-row:first-of-type {
  border-top: 0;
}
.oc-create-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 16px;border-bottom:1px solid var(--border);font-size:11px;color:#767389}
.oc-create-row .primary-btn{font-size:13px;padding:8px 12px}
.beat-facts{display:flex;flex-wrap:wrap;gap:5px;margin-top:9px;color:#595272;font-size:11px}
.beat-facts span{border:1px solid #dedbeb;border-radius:6px;padding:3px 6px;overflow-wrap:anywhere;background:#fff}
</style>
