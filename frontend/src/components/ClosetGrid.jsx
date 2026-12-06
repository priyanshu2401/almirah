import { CATEGORIES, STYLES, deleteItem, markWorn } from "../api.js";

const CATEGORY_LABEL = Object.fromEntries(CATEGORIES);
const STYLE_LABEL = Object.fromEntries(STYLES);

function label(item) {
  return item.name || item.subcategory || CATEGORY_LABEL[item.category] || "Untitled";
}

export default function ClosetGrid({ items, onChange }) {
  if (items.length === 0) {
    return <p className="muted">Your almirah is empty. Add your first item above.</p>;
  }

  async function wore(id) {
    await markWorn(id);
    onChange?.();
  }

  async function remove(id) {
    if (!window.confirm("Remove this item from your almirah?")) return;
    await deleteItem(id);
    onChange?.();
  }

  return (
    <ul className="grid">
      {items.map((item) => (
        <li key={item.id} className="tile">
          <img src={item.image} alt={label(item)} loading="lazy" />
          <div className="tile-body">
            <strong>{label(item)}</strong>
            <span className="muted small">
              {[CATEGORY_LABEL[item.category], STYLE_LABEL[item.style]]
                .filter(Boolean)
                .join(" · ") || "Not tagged yet"}
            </span>
            <span className="muted small">
              Worn {item.times_worn}×{item.last_worn ? ` · last ${item.last_worn}` : ""}
            </span>
            <div className="tile-actions">
              <button type="button" onClick={() => wore(item.id)}>Wore it</button>
              <button type="button" className="ghost" onClick={() => remove(item.id)}>
                Remove
              </button>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
