import { useEffect, useRef, useState } from "react";
import { CATEGORIES, STYLES, createItem } from "../api.js";

function Choice({ label, options, value, onSelect }) {
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      <div className="chip-row wrap" role="radiogroup" aria-label={label}>
        {options.map(([v, l]) => (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={value === v}
            className="chip"
            onClick={() => onSelect(value === v ? "" : v)}
          >
            {l}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export default function AddSheet({ open, onClose, onAdded }) {
  const [image, setImage] = useState(null);
  const [preview, setPreview] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [style, setStyle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const sheetRef = useRef(null);
  const fileRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    sheetRef.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);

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
    setError("");
    if (fileRef.current) fileRef.current.value = "";
  }

  async function submit(e) {
    e.preventDefault();
    if (!image) return;
    setSaving(true);
    setError("");
    try {
      const item = await createItem({ image, name, category, style });
      reset();
      onAdded?.(item);
    } catch (err) {
      setError(`Couldn't add this item: ${err.message}`);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className={`sheet-layer ${open ? "is-open" : ""}`} aria-hidden={!open}>
      <div className="backdrop" onClick={onClose} />
      <form
        ref={sheetRef}
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-title"
        tabIndex={-1}
        onSubmit={submit}
        inert={!open || undefined}
      >
        <div className="sheet-head">
          <h2 id="add-title">Add clothes</h2>
          <button type="button" className="close" onClick={onClose} aria-label="Close">
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <path
                d="M5 5l10 10M15 5L5 15"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        <label className={`photo-picker ${preview ? "has-photo" : ""}`}>
          {preview ? (
            <>
              <img src={preview} alt="Your selected clothing" />
              <span className="retake">Change photo</span>
            </>
          ) : (
            <span className="picker-hint">
              <svg viewBox="0 0 24 24" width="34" height="34" aria-hidden="true">
                <path
                  d="M4 8h3l2-3h6l2 3h3v11H4z M12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinejoin="round"
                />
              </svg>
              <strong>Take a photo</strong>
              <span>or choose one from your gallery. Lay the piece flat on a plain surface.</span>
            </span>
          )}
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            capture="environment"
            onChange={pickFile}
            className="visually-hidden"
          />
        </label>

        <label className="field">
          <span>Name</span>
          <input
            type="text"
            placeholder="Navy cotton kurta"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>

        <Choice label="Type" options={CATEGORIES} value={category} onSelect={setCategory} />
        <Choice label="Style" options={STYLES} value={style} onSelect={setStyle} />

        <p className="hint">
          Leave anything blank and Almirah fills it in from the photo: name, type, style, colours
          and fabric.
        </p>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="primary block" disabled={!image || saving}>
          {saving ? "Cleaning up and reading your photo…" : "Add to almirah"}
        </button>
      </form>
    </div>
  );
}
