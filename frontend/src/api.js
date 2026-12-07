// Small wrapper around the Django REST API.
// Logins use Django's session cookie. Requests that change data must also send
// the CSRF token (from the "csrftoken" cookie) in the X-CSRFToken header.
const BASE = "/api";

function csrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function apiFetch(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRFToken", csrfToken());
  return fetch(url, { ...options, headers, credentials: "same-origin" });
}

// Turns DRF error bodies into a readable sentence.
function readableError(body) {
  if (!body || typeof body !== "object") return "";
  if (body.detail) return String(body.detail);
  return Object.values(body)
    .flat()
    .map(String)
    .join(" ");
}

async function handle(res) {
  if (!res.ok) {
    let body = null;
    try {
      body = await res.json();
    } catch {
      /* response had no JSON body */
    }
    if (res.status === 403 && body?.detail?.includes("credentials were not provided")) {
      window.dispatchEvent(new Event("almirah:logged-out")); // session expired
    }
    const error = new Error(readableError(body) || `${res.status} ${res.statusText}`);
    error.status = res.status;
    error.body = body;
    throw error;
  }
  return res.status === 204 ? null : res.json();
}

// ---------- accounts ----------

export async function getMe() {
  return handle(await apiFetch(`${BASE}/auth/me/`));
}

async function postJson(path, data) {
  return handle(
    await apiFetch(`${BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    })
  );
}

export const signUp = (data) => postJson("/auth/signup/", data);
export const logIn = (data) => postJson("/auth/login/", data);
export const logOut = () => postJson("/auth/logout/", {});

// ---------- clothes ----------

export async function listItems(filters = {}) {
  const params = new URLSearchParams(
    Object.entries(filters).filter(([, v]) => v)
  );
  const data = await handle(await apiFetch(`${BASE}/items/?${params}`));
  return data.results ?? data;
}

export async function createItem({ image, name, category, style }) {
  const form = new FormData();
  form.append("image", image);
  if (name) form.append("name", name);
  if (category) form.append("category", category);
  if (style) form.append("style", style);
  return handle(await apiFetch(`${BASE}/items/`, { method: "POST", body: form }));
}

export async function deleteItem(id) {
  return handle(await apiFetch(`${BASE}/items/${id}/`, { method: "DELETE" }));
}

export async function removeBackground(id) {
  return handle(await apiFetch(`${BASE}/items/${id}/remove-background/`, { method: "POST" }));
}

export async function setShowOriginal(id, showOriginal) {
  return handle(
    await apiFetch(`${BASE}/items/${id}/`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ show_original: showOriginal }),
    })
  );
}

export async function retagItem(id, { overwrite = false } = {}) {
  return handle(
    await apiFetch(`${BASE}/items/${id}/retag/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ overwrite }),
    })
  );
}

export async function updateItem(id, fields) {
  return handle(
    await apiFetch(`${BASE}/items/${id}/`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fields),
    })
  );
}

export const FORMALITY = [
  [1, "Lounge"],
  [2, "Casual"],
  [3, "Smart casual"],
  [4, "Office"],
  [5, "Festive"],
];

export const SEASONS = [
  ["summer", "Summer"],
  ["monsoon", "Monsoon"],
  ["winter", "Winter"],
];

export async function markWorn(id) {
  return handle(await apiFetch(`${BASE}/items/${id}/wore/`, { method: "POST" }));
}

export async function getTodayOutfits(occasion) {
  const params = new URLSearchParams({ occasion });
  return handle(await apiFetch(`${BASE}/outfits/today/?${params}`));
}

export async function showOtherOutfits(occasion) {
  return handle(
    await apiFetch(`${BASE}/outfits/today/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ occasion }),
    })
  );
}

export async function rateOutfit(id, value) {
  return handle(
    await apiFetch(`${BASE}/outfits/${id}/feedback/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ value }),
    })
  );
}

export async function wearOutfit(id) {
  return handle(await apiFetch(`${BASE}/outfits/${id}/wear/`, { method: "POST" }));
}

export const CATEGORIES = [
  ["top", "Top"],
  ["bottom", "Bottom"],
  ["one_piece", "One-piece"],
  ["outerwear", "Outerwear"],
  ["footwear", "Footwear"],
  ["accessory", "Accessory"],
];

export const STYLES = [
  ["western", "Western"],
  ["ethnic", "Ethnic"],
  ["fusion", "Fusion"],
];
