import { useState } from "react";
import { CATEGORIES, STYLES, createItem } from "../api.js";

export default function UploadItem({ onCreated }) {
  const [image, setImage] = useState(null);
  const [preview, setPreview] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [style, setStyle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  function pickFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImage(file);
    setPreview(URL.createObjectURL(file));
  }

  function reset() {
    setImage(null);
    setPreview("");
    setName("");
    setCategory("");
    setStyle("");
  }

  async function submit(e) {
    e.preventDefault();
    if (!image) return;
    setSaving(true);
    setError("");
    try {
      await createItem({ image, name, category, style });
      reset();
      onCreated?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="upload card" onSubmit={submit}>
      <h2>Add to your almirah</h2>

      <label className="photo-picker">
        {preview ? (
          <img src={preview} alt="Selected clothing" />
        ) : (
          <span>📷 Take or choose a photo</span>
        )}
        <input type="file" accept="image/*" capture="environment" onChange={pickFile} hidden />
      </label>

      <input
        type="text"
        placeholder="Name (optional), e.g. Navy cotton kurta"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />

      <div className="row">
        <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
          <option value="">Type</option>
          {CATEGORIES.map(([v, l]) => (
            <option key={v} value={v}>{l}</option>
          ))}
        </select>
        <select value={style} onChange={(e) => setStyle(e.target.value)} aria-label="Style">
          <option value="">Style</option>
          {STYLES.map(([v, l]) => (
            <option key={v} value={v}>{l}</option>
          ))}
        </select>
      </div>

      <p className="hint">Soon AI will fill in type, colours and style for you.</p>

      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={!image || saving}>
        {saving ? "Saving…" : "Add item"}
      </button>
    </form>
  );
}
