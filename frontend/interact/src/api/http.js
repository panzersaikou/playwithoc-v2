export const baseURL = process.env.VUE_APP_API_BASE_URL || (process.env.NODE_ENV === "production" ? window.location.origin : "http://127.0.0.1:5001");

function buildUrl(path, params) {
  const url = new URL(path, baseURL);
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, value);
    }
  });
  return url.toString();
}

async function request(method, path, payload, config = {}) {
  const response = await fetch(buildUrl(path, config.params), {
    method,
    headers: {
      "Content-Type": "application/json"
    },
    body: method === "GET" ? undefined : JSON.stringify(payload || {})
  });

  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    data = {};
  }

  if (!response.ok || data?.status === "error") {
    throw new Error(data?.error || data?.message || `HTTP ${response.status}`);
  }

  return { data };
}

export default {
  get(path, config) {
    return request("GET", path, null, config);
  },
  post(path, payload, config) {
    return request("POST", path, payload, config);
  }
};
