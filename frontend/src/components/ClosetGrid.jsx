import { useState } from "react";
import { deleteItem, markWorn } from "../api.js";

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
  const type = TYPE_NAME[item.category];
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

function Garment({ item, onChange, onToast }) {
  const [busy, setBusy] = useState(false);
  const [justWorn, setJustWorn] = useState(false);
  const wornToday = item.last_worn === today();
  const name = item.name || item.subcategory || kindLine(item);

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

  async function remove() {
    if (!window.confirm(`Take "${name}" out of your almirah? This can't be undone.`)) return;
    await deleteItem(item.id);
    onToast?.(`Removed ${name}`);
    onChange?.();
  }

  return (
    <li className="garment">
      <div className="photo">
        <img src={item.image} alt={name} loading="lazy" />
        {wornToday && (
          <span className={`stamp ${justWorn ? "stamp-in" : ""}`}>Worn today</span>
        )}
      </div>

      <div className="tag">
        <span className="tag-hole" aria-hidden="true" />
        <strong className="tag-name">{name}</strong>
        <span className="tag-kind">{kindLine(item)}</span>
        <span className="tag-worn">{wornLine(item)}</span>
        {lastWornLine(item) && <span className="tag-last">{lastWornLine(item)}</span>}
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
