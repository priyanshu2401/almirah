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

const fileKey = (f) => `${f.name}:${f.size}:${f.lastModified}`;

const STATUS_LABEL = {
  waiting: "Waiting",
  adding: "Adding",
  done: "Added",
  failed: "Couldn't add",
};

export default function AddSheet({ open, onClose, onAdded }) {
  // Each photo: { key, file, url, status: waiting | adding | done | failed, error }
  const [photos, setPhotos] = useState([]);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [style, setStyle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const sheetRef = useRef(null);
  const fileRef = useRef(null);

  const single = photos.length === 1;
  const pending = photos.filter((p) => p.status !== "done");
  const finished = photos.filter((p) => p.status === "done" || p.status === "failed").length;
  const failed = photos.filter((p) => p.status === "failed");

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && !saving && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    sheetRef.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose, saving]);

  function pickFiles(e) {
    const chosen = Array.from(e.target.files || []);
    e.target.value = ""; // allow choosing the same photo again later
    if (!chosen.length) return;
    setError("");
    setPhotos((current) => {
      const seen = new Set(current.map((p) => p.key));
      const added = chosen
        .filter((f) => !seen.has(fileKey(f)))
        .map((f) => ({ key: fileKey(f), file: f, url: URL.createObjectURL(f), status: "waiting" }));
      return [...current.filter((p) => p.status !== "done"), ...added];
    });
  }

  function removePhoto(key) {
    setPhotos((current) => {
      const gone = current.find((p) => p.key === key);
      if (gone) URL.revokeObjectURL(gone.url);
      return current.filter((p) => p.key !== key);
    });
  }

  function reset() {
    photos.forEach((p) => URL.revokeObjectURL(p.url));
    setPhotos([]);
    setName("");
    setCategory("");
    setStyle("");
    setError("");
  }

  function setStatus(key, status, extra = {}) {
    setPhotos((current) => current.map((p) => (p.key === key ? { ...p, status, ...extra } : p)));
  }

  async function submit(e) {
    e.preventDefault();
    const queue = photos.filter((p) => p.status !== "done");
    if (!queue.length) return;
    setSaving(true);
    setError("");

    const added = [];
    let failures = 0;
    // One at a time: each photo goes through background removal and AI tagging.
    for (const photo of queue) {
      setStatus(photo.key, "adding", { error: "" });
      try {
        const fields = single ? { name, category, style } : {};
        const item = await createItem({ image: photo.file, ...fields });
        added.push(item);
        setStatus(photo.key, "done");
      } catch (err) {
        failures += 1;
        setStatus(photo.key, "failed", { error: err.message });
      }
    }
    setSaving(false);

    if (failures === 0) {
      reset();
      onAdded?.(added, { close: true });
    } else {
      setError(
        failures === queue.length
          ? "None of the photos could be added. Check that the server is running, then try again."
          : `${failures} of ${queue.length} photos couldn't be added. The rest are in your almirah.`
      );
      if (added.length) onAdded?.(added, { close: false });
    }
  }

  const buttonLabel = saving
    ? photos.length > 1
      ? `Adding ${Math.min(finished + 1, photos.length)} of ${photos.length}…`
      : "Cleaning up and reading your photo…"
    : failed.length && failed.length === pending.length
      ? `Try ${failed.length === 1 ? "it" : `the ${failed.length}`} again`
      : pending.length > 1
        ? `Add ${pending.length} to almirah`
        : "Add to almirah";

  return (
    <div className={`sheet-layer ${open ? "is-open" : ""}`} aria-hidden={!open}>
      <div className="backdrop" onClick={() => !saving && onClose()} />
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
          <button type="button" className="close" onClick={onClose} aria-label="Close" disabled={saving}>
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <input
          ref={fileRef}
          id="photo-input"
          type="file"
          accept="image/*"
          multiple
          onChange={pickFiles}
          className="visually-hidden"
          disabled={saving}
        />

        {photos.length === 0 && (
          <label htmlFor="photo-input" className="photo-picker">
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
              <strong>Choose photos</strong>
              <span>
                Pick one or several from your gallery, or take a photo. Lay each piece flat on a plain
                surface.
              </span>
            </span>
          </label>
        )}

        {single && (
          <div className="photo-picker has-photo">
            <img src={photos[0].url} alt="Your selected clothing" />
            {!saving && (
              <span className="single-actions">
                <label htmlFor="photo-input" className="retake">
                  Add more photos
                </label>
                <button type="button" className="retake" onClick={() => removePhoto(photos[0].key)}>
                  Remove
                </button>
              </span>
            )}
          </div>
        )}

        {photos.length > 1 && (
          <>
            <ul className="batch" aria-label="Selected photos">
              {photos.map((p) => (
                <li key={p.key} className={`batch-photo is-${p.status}`}>
                  <img src={p.url} alt={p.file.name} />
                  <span className="batch-status" title={p.error || ""}>
                    {STATUS_LABEL[p.status]}
                  </span>
                  {!saving && p.status !== "done" && (
                    <button
                      type="button"
                      className="batch-remove"
                      onClick={() => removePhoto(p.key)}
                      aria-label={`Remove ${p.file.name}`}
                    >
                      <svg viewBox="0 0 20 20" width="12" height="12" aria-hidden="true">
                        <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
                      </svg>
                    </button>
                  )}
                </li>
              ))}
              {!saving && (
                <li>
                  <label htmlFor="photo-input" className="batch-add">
                    <span aria-hidden="true">+</span>
                    Add more
                  </label>
                </li>
              )}
            </ul>

            {saving && (
              <div
                className="progress"
                role="progressbar"
                aria-label="Adding photos"
                aria-valuemin={0}
                aria-valuemax={photos.length}
                aria-valuenow={finished}
              >
                <span style={{ width: `${(finished / photos.length) * 100}%` }} />
              </div>
            )}

            <p className="hint">
              Almirah names and tags each piece from its photo. They're added one at a time, a few
              seconds each.
            </p>
          </>
        )}

        {single && (
          <>
            <label className="field">
              <span>Name</span>
              <input
                type="text"
                placeholder="Navy cotton kurta"
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={saving}
              />
            </label>

            <Choice label="Type" options={CATEGORIES} value={category} onSelect={setCategory} />
            <Choice label="Style" options={STYLES} value={style} onSelect={setStyle} />

            <p className="hint">
              Leave anything blank and Almirah fills it in from the photo: name, type, style, colours
              and fabric.
            </p>
          </>
        )}

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="primary block" disabled={!pending.length || saving}>
          {buttonLabel}
        </button>
      </form>
    </div>
  );
}
