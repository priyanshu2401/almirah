import { useCallback, useEffect, useState } from "react";
import { getTodayOutfits, showOtherOutfits, wearOutfit } from "../api.js";

const STORAGE_KEY = "almirah:occasion";

function savedOccasion() {
  try {
    return localStorage.getItem(STORAGE_KEY) || "casual";
  } catch {
    return "casual";
  }
}

function weatherLine(w) {
  if (!w) return "Weather isn't available right now, so these follow the season.";
  const sky = w.summary ? ` and ${w.summary}` : "";
  const feels = w.feels_like !== w.temp ? `, feels like ${w.feels_like}°` : "";
  const rain = w.rain_chance >= 40 ? `. ${w.rain_chance}% chance of rain` : "";
  return `${w.temp}°${sky} in ${w.city}${feels}${rain}.`;
}

function pieceName(item) {
  return item.name || item.subcategory || item.category;
}

function Look({ outfit, wornAnother, onWear, busy }) {
  const main = outfit.items.filter((i) => ["top", "bottom", "one_piece"].includes(i.category));
  const extras = outfit.items.filter((i) => !main.includes(i));
  const worn = outfit.status === "worn";

  return (
    <article className={`look ${worn ? "is-worn" : ""}`}>
      <span className="hook" aria-hidden="true" />
      <div className={`look-pieces ${extras.length ? "" : "no-extras"}`}>
        <div className="look-main">
          {main.map((item) => (
            <img key={item.id} src={item.image} alt={pieceName(item)} loading="lazy" />
          ))}
        </div>
        {extras.length > 0 && (
          <div className="look-extras">
            {extras.map((item) => (
              <img key={item.id} src={item.image} alt={pieceName(item)} loading="lazy" />
            ))}
          </div>
        )}
        {worn && <span className="stamp">Wearing today</span>}
      </div>

      <p className="look-reason">{outfit.reason}</p>
      <p className="look-names">{outfit.items.map(pieceName).join(", ")}</p>

      {!worn && !wornAnother && (
        <button type="button" className="primary block" onClick={() => onWear(outfit)} disabled={busy}>
          {busy ? "Logging…" : "Wear this"}
        </button>
      )}
    </article>
  );
}

export default function TodayPanel({ refreshKey, onWorn, onToast }) {
  const [occasion, setOccasion] = useState(savedOccasion);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [swapping, setSwapping] = useState(false);
  const [wearingId, setWearingId] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await getTodayOutfits(occasion));
    } catch (e) {
      setError(`Couldn't load today's outfits: ${e.message}`);
    } finally {
      setLoading(false);
    }
  }, [occasion]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  function pickOccasion(value) {
    setOccasion(value);
    try {
      localStorage.setItem(STORAGE_KEY, value);
    } catch {
      /* storage unavailable: the choice just won't be remembered */
    }
  }

  async function showOthers() {
    setSwapping(true);
    setError("");
    try {
      const next = await showOtherOutfits(occasion);
      setData(next);
      if (next.message) onToast?.(next.message);
    } catch (e) {
      setError(`Couldn't find other outfits: ${e.message}`);
    } finally {
      setSwapping(false);
    }
  }

  async function wear(outfit) {
    setWearingId(outfit.id);
    try {
      await wearOutfit(outfit.id);
      onToast?.("Logged today's outfit");
      await load();
      onWorn?.();
    } catch (e) {
      onToast?.(`Couldn't log the outfit: ${e.message}`);
    } finally {
      setWearingId(null);
    }
  }

  const outfits = data?.outfits ?? [];
  const wornOne = outfits.some((o) => o.status === "worn");
  const occasions = data?.occasions ?? [
    { value: "casual", label: "Casual" },
    { value: "office", label: "Office" },
    { value: "evening", label: "Evening out" },
    { value: "festive", label: "Festive" },
  ];

  return (
    <section className="today" aria-labelledby="today-title">
      <div className="today-head">
        <h2 id="today-title">What to wear today</h2>
        <p className="weather-line">{data ? weatherLine(data.weather) : " "}</p>
      </div>

      <div className="chip-row occasions" role="radiogroup" aria-label="Occasion">
        {occasions.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={occasion === o.value}
            className="chip"
            onClick={() => pickOccasion(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p className="muted today-status">Picking outfits for today…</p>
      ) : outfits.length === 0 ? (
        <p className="today-status">{data?.message}</p>
      ) : (
        <>
          <div className="rail">
            <div className="looks">
              {outfits.map((o) => (
                <Look
                  key={o.id}
                  outfit={o}
                  wornAnother={wornOne && o.status !== "worn"}
                  onWear={wear}
                  busy={wearingId === o.id}
                />
              ))}
            </div>
          </div>
          {!wornOne && (
            <button type="button" className="link others" onClick={showOthers} disabled={swapping}>
              {swapping ? "Finding other ideas…" : "Show me other ideas"}
            </button>
          )}
        </>
      )}
    </section>
  );
}
