import { useEffect, useRef, useState } from "react";
import { CATEGORIES, FORMALITY, SEASONS, STYLES, deleteItem, retagItem, updateItem } from "../api.js";

function formFrom(item) {
  return {
    name: item?.name ?? "",
    category: item?.category ?? "",
    subcategory: item?.subcategory ?? "",
    style: item?.style ?? "",
    colors: (item?.colors ?? []).join(", "),
    pattern: item?.pattern ?? "",
    fabric: item?.fabric ?? "",
    formality: item?.formality ?? null,
    seasons: item?.seasons ?? [],
  };
}

function SingleChoice({ label, options, value, onSelect }) {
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
            onClick={() => onSelect(value === v ? (typeof v === "number" ? null : "") : v)}
          >
            {l}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function MultiChoice({ label, options, values, onChange }) {
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      <div className="chip-row wrap">
        {options.map(([v, l]) => {
          const on = values.includes(v);
          return (
            <button
              key={v}
              type="button"
              role="checkbox"
              aria-checked={on}
              className="chip"
              onClick={() => onChange(on ? values.filter((x) => x !== v) : [...values, v])}
            >
              {l}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export default function EditSheet({ item, onClose, onSaved, onRetagged, onRemoved, onToast }) {
  const open = Boolean(item);
  const [form, setForm] = useState(formFrom(item));
  const [busy, setBusy] = useState(""); // "" | saving | tagging | removing
  const [error, setError] = useState("");
  const sheetRef = useRef(null);
  const lastItem = useRef(item);
  if (item) lastItem.current = item; // keep content visible while the panel slides away
  const shown = item ?? lastItem.current;

  useEffect(() => {
    if (item) {
      setForm(formFrom(item));
      setError("");
    }
  }, [item]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    sheetRef.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose, busy]);

  const set = (field) => (value) => setForm((f) => ({ ...f, [field]: value }));
  const setText = (field) => (e) => set(field)(e.target.value);

  async function save(e) {
    e.preventDefault();
    setBusy("saving");
    setError("");
    try {
      const updated = await updateItem(item.id, {
        ...form,
        colors: form.colors
          .split(",")
          .map((c) => c.trim())
          .filter(Boolean),
      });
      onSaved?.(updated);
    } catch (err) {
      setError(`Couldn't save: ${err.message}`);
    } finally {
      setBusy("");
    }
  }

  async function retag() {
    if (!window.confirm("Replace these tags with a fresh reading of the photo?")) return;
    setBusy("tagging");
    setError("");
    try {
      const updated = await retagItem(item.id, { overwrite: true });
      if (updated.ai_status === "done") {
        setForm(formFrom(updated)); // already saved by the server
        onRetagged?.(updated);
        onToast?.("Tags refreshed from the photo");
      } else {
        setError(
          updated.ai_status === "off"
            ? "AI tagging is switched off. Add a GEMINI_API_KEY to backend/.env to use it."
            : `Couldn't read the photo: ${updated.ai_error || "no clothing found"}.`
        );
      }
    } catch (err) {
      setError(`Couldn't re-tag: ${err.message}`);
    } finally {
      setBusy("");
    }
  }

  async function remove() {
    const label = item.name || "this item";
    if (!window.confirm(`Take ${label} out of your almirah? Its photos are deleted too, and this can't be undone.`))
      return;
    setBusy("removing");
    try {
      await deleteItem(item.id);
      onRemoved?.(item);
    } catch (err) {
      setError(`Couldn't remove: ${err.message}`);
      setBusy("");
      return;
    }
    setBusy("");
  }

  return (
    <div className={`sheet-layer ${open ? "is-open" : ""}`} aria-hidden={!open}>
      <div className="backdrop" onClick={() => !busy && onClose()} />
      <form
        ref={sheetRef}
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-title"
        tabIndex={-1}
        onSubmit={save}
        inert={!open || undefined}
      >
        <div className="sheet-head">
          <h2 id="edit-title">Edit tag</h2>
          <button type="button" className="close" onClick={onClose} aria-label="Close" disabled={Boolean(busy)}>
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        {shown && (
          <div className="edit-preview">
            <img src={shown.image} alt="" />
          </div>
        )}

        <label className="field">
          <span>Name</span>
          <input type="text" value={form.name} onChange={setText("name")} placeholder="Navy cotton kurta" />
        </label>

        <SingleChoice label="Type" options={CATEGORIES} value={form.category} onSelect={set("category")} />

        <label className="field">
          <span>Kind</span>
          <input
            type="text"
            value={form.subcategory}
            onChange={setText("subcategory")}
            placeholder="kurta, jeans, sneakers…"
          />
        </label>

        <SingleChoice label="Style" options={STYLES} value={form.style} onSelect={set("style")} />

        <label className="field">
          <span>Colours</span>
          <input type="text" value={form.colors} onChange={setText("colors")} placeholder="navy, white" />
          <small className="hint">Main colour first, separated by commas.</small>
        </label>

        <div className="field-row">
          <label className="field">
            <span>Pattern</span>
            <input type="text" value={form.pattern} onChange={setText("pattern")} placeholder="solid" />
          </label>
          <label className="field">
            <span>Fabric</span>
            <input type="text" value={form.fabric} onChange={setText("fabric")} placeholder="cotton" />
          </label>
        </div>

        <SingleChoice label="How dressy" options={FORMALITY} value={form.formality} onSelect={set("formality")} />
        <MultiChoice label="Seasons" options={SEASONS} values={form.seasons} onChange={set("seasons")} />

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="primary block" disabled={Boolean(busy)}>
          {busy === "saving" ? "Saving…" : "Save changes"}
        </button>

        <div className="edit-more">
          <button type="button" className="secondary" onClick={retag} disabled={Boolean(busy)}>
            {busy === "tagging" ? "Reading the photo…" : "Re-tag with AI"}
          </button>
          <button type="button" className="danger-link" onClick={remove} disabled={Boolean(busy)}>
            {busy === "removing" ? "Removing…" : "Remove from almirah"}
          </button>
        </div>
      </form>
    </div>
  );
}
