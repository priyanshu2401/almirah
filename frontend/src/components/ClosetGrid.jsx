import { useState } from "react";
import { deleteItem, markWorn, removeBackground, retagItem, setShowOriginal } from "../api.js";

const TYPE_NAME = {
  top: "top",
  bottom: "bottom",
  one_piece: "one-piece",
  outerwear: "outerwear",
  footwear: "footwear",
  accessory: "accessory",
};

const STYLE_NAME = { western: "Western", ethnic: "Ethnic", fusion: "Fusion" };

function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function kindLine(item) {
  const style = STYLE_NAME[item.style];
  const type = item.subcategory || TYPE_NAME[item.category];
  if (style && type) return `${style} ${type}`;
  if (style) return style;
  if (type) return type.charAt(0).toUpperCase() + type.slice(1);
  return "Not tagged yet";
}

function wornLine(item) {
  if (!item.times_worn) return "Not worn yet";
  const times = item.times_worn === 1 ? "once" : `${item.times_worn} times`;
  return `Worn ${times}`;
}

function lastWornLine(item) {
  if (!item.last_worn || item.last_worn === today()) return null;
  const date = new Date(`${item.last_worn}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
  });
  return `Last on ${date}`;
}

function colorsLine(item) {
  if (!item.colors?.length) return null;
  const list = item.colors.join(", ");
  return list.charAt(0).toUpperCase() + list.slice(1);
}

const AI_PROBLEM = {
  failed: "Couldn't read this photo",
  not_clothing: "No clothing found in photo",
};

function Garment({ item, onChange, onToast }) {
  const [busy, setBusy] = useState(false);
  const [tagging, setTagging] = useState(false);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [justWorn, setJustWorn] = useState(false);
  const showingCutout = Boolean(item.cutout_image && !item.show_original);
  const wornToday = item.last_worn === today();
  const tagged = Boolean(item.category || item.style || item.subcategory);
  const name = item.name || item.subcategory || (tagged ? kindLine(item) : "New item");
  const aiProblem = AI_PROBLEM[item.ai_status];

  async function retag() {
    setTagging(true);
    try {
      const updated = await retagItem(item.id);
      onToast?.(
        updated.ai_status === "done"
          ? `Tagged ${updated.name || "your item"}`
          : "Still couldn't read the photo. Try a brighter photo on a plain background."
      );
      onChange?.();
    } finally {
      setTagging(false);
    }
  }

  async function wore() {
    setBusy(true);
    try {
      await markWorn(item.id);
      setJustWorn(true);
      onToast?.(`Logged: wore ${name} today`);
      onChange?.();
    } finally {
      setBusy(false);
    }
  }

  async function photoAction() {
    setPhotoBusy(true);
    try {
      if (!item.cutout_image) {
        const updated = await removeBackground(item.id);
        onToast?.(
          updated.bg_status === "done"
            ? "Background removed"
            : "Couldn't separate this one from its background. Try a photo on a plain surface."
        );
      } else {
        await setShowOriginal(item.id, !item.show_original);
      }
      onChange?.();
    } catch (err) {
      onToast?.(`Couldn't update the photo: ${err.message}`);
    } finally {
      setPhotoBusy(false);
    }
  }

  const photoLabel = photoBusy
    ? item.cutout_image
      ? "Switching…"
      : "Removing…"
    : !item.cutout_image
      ? "Remove background"
      : showingCutout
        ? "Show original"
        : "Show cut-out";

  async function remove() {
    if (!window.confirm(`Take "${name}" out of your almirah? This can't be undone.`)) return;
    await deleteItem(item.id);
    onToast?.(`Removed ${name}`);
    onChange?.();
  }

  return (
    <li className="garment">
      <div className={`photo ${showingCutout ? "is-cutout" : ""}`}>
        <img src={item.image} alt={name} loading="lazy" />
        <button type="button" className="photo-switch" onClick={photoAction} disabled={photoBusy}>
          {photoLabel}
        </button>
        {wornToday && (
          <span className={`stamp ${justWorn ? "stamp-in" : ""}`}>Worn today</span>
        )}
      </div>

      <div className="tag">
        <span className="tag-hole" aria-hidden="true" />
        <strong className="tag-name">{name}</strong>
        <span className="tag-kind">{kindLine(item)}</span>
        {colorsLine(item) && <span className="tag-colors">{colorsLine(item)}</span>}
        <span className="tag-worn">{wornLine(item)}</span>
        {lastWornLine(item) && <span className="tag-last">{lastWornLine(item)}</span>}
        {aiProblem && (
          <span className="tag-problem">
            {aiProblem}.{" "}
            <button type="button" className="link" onClick={retag} disabled={tagging}>
              {tagging ? "Reading…" : "Tag with AI"}
            </button>
          </span>
        )}
      </div>

      <div className="garment-actions">
        <button type="button" className="wear" onClick={wore} disabled={busy || wornToday}>
          {wornToday ? "Worn today" : "Wore it today"}
        </button>
        <button type="button" className="remove" onClick={remove} aria-label={`Remove ${name}`}>
          <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
            <path
              d="M5 5l10 10M15 5L5 15"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </div>
    </li>
  );
}

export default function ClosetGrid({ items, filtered, onChange, onAdd, onClearFilters, onToast }) {
  if (items.length === 0) {
    return filtered ? (
      <div className="empty">
        <h2>Nothing here matches</h2>
        <p>Try another type or style, or see everything in your almirah.</p>
        <button type="button" className="secondary" onClick={onClearFilters}>
          Show everything
        </button>
      </div>
    ) : (
      <div className="empty">
        <h2>Your almirah is empty</h2>
        <p>Start with the five or six things you wear most. Each one takes a single photo.</p>
        <button type="button" className="primary" onClick={onAdd}>
          Add clothes
        </button>
      </div>
    );
  }

  return (
    <ul className="shelves">
      {items.map((item) => (
        <Garment key={item.id} item={item} onChange={onChange} onToast={onToast} />
      ))}
    </ul>
  );
}
