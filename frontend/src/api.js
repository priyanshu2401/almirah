// Small wrapper around the Django REST API.
const BASE = "/api";

async function handle(res) {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      detail = JSON.stringify(await res.json());
    } catch {
      /* response had no JSON body */
    }
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

export async function listItems(filters = {}) {
  const params = new URLSearchParams(
    Object.entries(filters).filter(([, v]) => v)
  );
  const data = await handle(await fetch(`${BASE}/items/?${params}`));
  return data.results ?? data;
}

export async function createItem({ image, name, category, style }) {
  const form = new FormData();
  form.append("image", image);
  if (name) form.append("name", name);
  if (category) form.append("category", category);
  if (style) form.append("style", style);
  return handle(await fetch(`${BASE}/items/`, { method: "POST", body: form }));
}

export async function deleteItem(id) {
  return handle(await fetch(`${BASE}/items/${id}/`, { method: "DELETE" }));
}

export async function removeBackground(id) {
  return handle(await fetch(`${BASE}/items/${id}/remove-background/`, { method: "POST" }));
}

export async function setShowOriginal(id, showOriginal) {
  return handle(
    await fetch(`${BASE}/items/${id}/`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ show_original: showOriginal }),
    })
  );
}

export async function retagItem(id) {
  return handle(await fetch(`${BASE}/items/${id}/retag/`, { method: "POST" }));
}

export async function markWorn(id) {
  return handle(await fetch(`${BASE}/items/${id}/wore/`, { method: "POST" }));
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
