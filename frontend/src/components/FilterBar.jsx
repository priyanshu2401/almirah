const TYPE_FILTERS = [
  ["", "Everything"],
  ["top", "Tops"],
  ["bottom", "Bottoms"],
  ["one_piece", "One-pieces"],
  ["outerwear", "Outerwear"],
  ["footwear", "Footwear"],
  ["accessory", "Accessories"],
];

const STYLE_FILTERS = [
  ["", "Any style"],
  ["western", "Western"],
  ["ethnic", "Ethnic"],
  ["fusion", "Fusion"],
];

function ChipGroup({ label, options, value, onSelect, className }) {
  return (
    <div className={`chip-row ${className}`} role="radiogroup" aria-label={label}>
      {options.map(([v, l]) => (
        <button
          key={v || "all"}
          type="button"
          role="radio"
          aria-checked={value === v}
          className="chip"
          onClick={() => onSelect(v)}
        >
          {l}
        </button>
      ))}
    </div>
  );
}

export default function FilterBar({ filters, onChange }) {
  return (
    <div className="filter-bar">
      <ChipGroup
        label="Show type"
        className="types"
        options={TYPE_FILTERS}
        value={filters.category}
        onSelect={(category) => onChange({ ...filters, category })}
      />
      <ChipGroup
        label="Show style"
        className="styles"
        options={STYLE_FILTERS}
        value={filters.style}
        onSelect={(style) => onChange({ ...filters, style })}
      />
    </div>
  );
}
