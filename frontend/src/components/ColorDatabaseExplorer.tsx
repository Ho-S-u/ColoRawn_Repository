import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { fetchColorsApi } from "../api";
import type { ColorDbItem } from "../types";

interface ColorDatabaseExplorerProps {
  onSelectColor: (hex: string) => void;
}

const TONES = ["전체", "비비드", "파스텔", "딥", "뮤트", "모노톤"];

export const ColorDatabaseExplorer: React.FC<ColorDatabaseExplorerProps> = ({
  onSelectColor,
}) => {
  const [tone, setTone] = useState("전체");
  const [query, setQuery] = useState("");
  const [colors, setColors] = useState<ColorDbItem[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await fetchColorsApi({
          tone: tone === "전체" ? undefined : tone,
          q: query.trim() || undefined,
        });
        if (active) setColors(res.colors);
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [tone, query]);

  return (
    <div className="db-explorer">
      <div className="db-controls">
        <div className="search-input-wrap">
          <Search size={14} />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="색상명, HEX, 계열 검색 (예: 보라, 파랑, #8B)"
            className="text-input"
          />
        </div>
        <div className="tone-filter-row">
          {TONES.map((t) => (
            <button
              key={t}
              type="button"
              className={`chip-btn ${tone === t ? "active" : ""}`}
              onClick={() => setTone(t)}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="empty-state">불러오는 중...</div>
      ) : (
        <div className="db-color-grid">
          {colors.map((c) => (
            <button
              key={c.id}
              type="button"
              className="db-color-card"
              onClick={() => onSelectColor(c.hex)}
            >
              <span className="db-swatch" style={{ backgroundColor: c.hex }} />
              <div className="db-card-info">
                <strong>{c.name_kr}</strong>
                <span className="mono muted-text">{c.hex}</span>
                <span className="badge">
                  {c.tone}{c.category ? ` · ${c.category}` : ""}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
