import { useCallback, useEffect, useState } from "react";
import { listItems } from "./api.js";
import Doors from "./components/Doors.jsx";
import FilterBar from "./components/FilterBar.jsx";
import ClosetGrid from "./components/ClosetGrid.jsx";
import AddSheet from "./components/AddSheet.jsx";
import Toast from "./components/Toast.jsx";
import TodayPanel from "./components/TodayPanel.jsx";

const NO_FILTERS = { category: "", style: "" };

export default function App() {
  const [items, setItems] = useState([]);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [toast, setToast] = useState("");
  // Bumped when clothes are added or removed, so today's outfits can catch up.
  const [closetVersion, setClosetVersion] = useState(0);

  const filtered = Boolean(filters.category || filters.style);

  const refresh = useCallback(async () => {
    setError("");
    try {
      setItems(await listItems(filters));
    } catch (e) {
      setError(
        `Can't reach the Almirah server. Start Django with "python manage.py runserver" and refresh. (${e.message})`
      );
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  function handleAdded(added, { close = true } = {}) {
    refresh();
    setClosetVersion((v) => v + 1);
    // If the panel stays open (some photos failed), its own message explains what happened.
    if (!close) return;
    setSheetOpen(false);
    const untagged = added.filter((i) => i.ai_status === "failed" || i.ai_status === "not_clothing");
    if (added.length > 1) {
      const note = untagged.length
        ? ` ${untagged.length} couldn't be tagged; tap "Tag with AI" on them to retry.`
        : "";
      setToast(`Added ${added.length} pieces to your almirah.${note}`);
    } else {
      const item = added[0];
      if (item?.ai_status === "failed") {
        setToast("Added. Couldn't read the photo, so the tag is blank for now.");
      } else if (item?.ai_status === "not_clothing") {
        setToast("Added, but Almirah couldn't spot clothing in that photo.");
      } else {
        setToast(item?.name ? `Added ${item.name}` : "Added to your almirah");
      }
    }
  }

  function handleClosetChange() {
    refresh();
    setClosetVersion((v) => v + 1);
  }

  const count = items.length;
  const countText = filtered
    ? `${count} ${count === 1 ? "match" : "matches"}`
    : `${count} ${count === 1 ? "thing" : "things"} inside`;

  return (
    <div className="page">
      <header className="cabinet-top">
        <div className="nameplate">
          <h1>Almirah</h1>
        </div>
        {!loading && !error && <p className="count">{countText}</p>}
      </header>

      <main className="cabinet">
        <Doors />
        <div className="interior">
          {!error && (
            <TodayPanel refreshKey={closetVersion} onWorn={refresh} onToast={setToast} />
          )}

          <h2 className="section-title">In your almirah</h2>
          <FilterBar filters={filters} onChange={setFilters} />

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          {loading ? (
            <p className="muted loading">Opening your almirah…</p>
          ) : (
            !error && (
              <ClosetGrid
                items={items}
                filtered={filtered}
                onChange={handleClosetChange}
                onAdd={() => setSheetOpen(true)}
                onClearFilters={() => setFilters(NO_FILTERS)}
                onToast={setToast}
              />
            )
          )}
        </div>
      </main>

      <button type="button" className="fab" onClick={() => setSheetOpen(true)}>
        <span aria-hidden="true">+</span> Add clothes
      </button>

      <AddSheet open={sheetOpen} onClose={() => setSheetOpen(false)} onAdded={handleAdded} />
      <Toast message={toast} onDone={() => setToast("")} />
    </div>
  );
}
