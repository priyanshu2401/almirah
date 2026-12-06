import { useCallback, useEffect, useState } from "react";
import { CATEGORIES, STYLES, listItems } from "./api.js";
import UploadItem from "./components/UploadItem.jsx";
import ClosetGrid from "./components/ClosetGrid.jsx";

export default function App() {
  const [items, setItems] = useState([]);
  const [filters, setFilters] = useState({ category: "", style: "" });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setItems(await listItems(filters));
    } catch (e) {
      setError(`Couldn't reach the API. Is Django running on port 8000? (${e.message})`);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div className="app">
      <header className="header">
        <h1>Almirah</h1>
        <p className="tagline">Your wardrobe, sorted.</p>
      </header>

      <UploadItem onCreated={refresh} />

      <section className="closet">
        <div className="closet-head">
          <h2>My closet {items.length > 0 && <span>({items.length})</span>}</h2>
          <div className="filters">
            <select
              value={filters.category}
              onChange={(e) => setFilters({ ...filters, category: e.target.value })}
              aria-label="Filter by category"
            >
              <option value="">All types</option>
              {CATEGORIES.map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
            <select
              value={filters.style}
              onChange={(e) => setFilters({ ...filters, style: e.target.value })}
              aria-label="Filter by style"
            >
              <option value="">All styles</option>
              {STYLES.map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          </div>
        </div>

        {error && <p className="error">{error}</p>}
        {loading ? (
          <p className="muted">Loading…</p>
        ) : (
          <ClosetGrid items={items} onChange={refresh} />
        )}
      </section>
    </div>
  );
}
