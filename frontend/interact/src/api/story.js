import http, { baseURL } from "./http";

// 基础查询
export const queryWorlds = (user_id) =>
  http.post("/world/query", { user_id });

export const queryOCs = (user_id) =>
  http.post("/oc/query_all", { user_id });

export const deleteOC = ({ user_id, oc_name }) =>
  http.post("/oc/delete", { user_id, oc_name });

export const seedDemoData = (user_id) =>
  http.post("/api/v1/demo/seed", { user_id });

export const ocAssetUrl = (path) => {
  if (!path) return "";
  if (/^https?:\/\//.test(path) || path.startsWith("/demo-images/")) return path;
  const clean = String(path).replace(/^\/+/, "");
  return `${baseURL}/assets/${clean}`;
};

export const uploadOCImage = async ({ user_id, oc_name, image }) => {
  const form = new FormData();
  form.append("user_id", user_id || "user123");
  form.append("oc_name", oc_name);
  form.append("image", image);

  const response = await fetch(`${baseURL}/oc/upload_image`, {
    method: "POST",
    body: form
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data?.status === "fail" || data?.status === "error") {
    throw new Error(data?.error || data?.message || `HTTP ${response.status}`);
  }
  return { data };
};

// 1) Episode 初始化
export const initEpisode = (payload) =>
  http.post("/episode/init", payload); // {user_id,saga_id,episode_title,world_name,oc_names,outline}

export const addEpisodeCharacter = (payload) => http.post('/api/v1/episodes/characters', payload);
export const updateBeatAttributes = (payload) => http.post('/api/v1/beats/attributes', payload);
export const addEpisodeLocation = (payload) => http.post('/api/v1/episodes/locations', payload);

// 2) Subepisode 初始化
export const initSubepisode = (payload) =>
  http.post("/subepisode/init", payload); // {saga_id,episode_id,description,characters}

// 3) 回合推进（限定）
export const turnConstrained = (payload) =>
  http.post("/subepisode/turn_constrained", payload); // {saga_id,episode_id,subepisode_id,instruction,actors}

// 3.b 自动建议下一步
export const suggestNext = (payload) =>
  http.post("/subepisode/suggest_next", payload); // {saga_id,episode_id,subepisode_id}

// 4) 收尾成文（不更新记忆）
export const finalizeStory = (payload) =>
  http.post("/subepisode/finalize_story", payload); // {saga_id,episode_id,subepisode_id,target_words,style}

// 5) 基于回合写回记忆
export const updateMemory = (payload) =>
  http.post("/subepisode/update_memory", payload); // {saga_id,episode_id,subepisode_id}

// Director 测试面板
export const listSagas = () =>
  http.get("/api/v1/sagas");

export const listEpisodes = (saga_id) =>
  http.get(`/api/v1/sagas/${encodeURIComponent(saga_id)}/episodes`);

export const directorOptions = () =>
  http.get("/api/v1/director/options");

export const directorTimeline = (params) =>
  http.get("/api/v1/director/timeline", { params }); // {saga_id, episode_id?}

export const directorBeats = (params) =>
  http.get("/api/v1/director/beats", { params }); // {saga_id, episode_id?}

export const directorContext = (params) =>
  http.get("/api/v1/director/context", { params }); // {saga_id, episode_id?, subepisode_id?}

export const directorChat = (payload) =>
  http.post("/api/v1/director/chat", payload);

export const directorScenePanel = (payload) =>
  http.post("/api/v1/director/scene_panel", payload);

export const directorRewriteStory = (payload) =>
  http.post("/api/v1/director/rewrite_story", payload);

export const directorAcceptRevision = (payload) =>
  http.post("/api/v1/director/accept_revision", payload);

export const directorRejectRevision = (payload) =>
  http.post("/api/v1/director/reject_revision", payload);

export const directorRevisionBranch = (payload) =>
  http.post("/api/v1/director/revision_branch", payload);

export const directorBranch = (payload) =>
  http.post("/api/v1/director/branch", payload);
