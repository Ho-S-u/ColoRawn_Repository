import React, { useState } from "react";
import { Copy, FolderPlus, Palette as PaletteIcon, Trash2 } from "lucide-react";
import type { Palette } from "../types";

interface PaletteManagerProps {
  palettes: Palette[];
  onCreatePalette: (name: string, description: string) => Promise<void>;
  onDeletePalette: (paletteId: number) => Promise<void>;
  onRemoveColor: (paletteId: number, colorId: number) => Promise<void>;
  onSelectColor: (hex: string) => void;
}

export const PaletteManager: React.FC<PaletteManagerProps> = ({
  palettes,
  onCreatePalette,
  onDeletePalette,
  onRemoveColor,
  onSelectColor,
}) => {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [copiedId, setCopiedId] = useState<number | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await onCreatePalette(name.trim(), description.trim());
    setName("");
    setDescription("");
  };

  const handleCopyCss = async (palette: Palette) => {
    const cssVars = palette.colors
      .map((c, idx) => `  --color-${idx + 1}: ${c.hex}; /* ${c.name_kr} */`)
      .join("\n");
    const snippet = `:root {\n${cssVars}\n}`;
    try {
      await navigator.clipboard.writeText(snippet);
      setCopiedId(palette.id);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // 클립보드 접근 제한 환경 예외 무시
    }
  };

  return (
    <div className="palette-manager">
      <form className="palette-create-form" onSubmit={handleCreate}>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="새 팔레트 이름 (예: 봄 일러스트)"
          className="text-input"
          required
        />
        <input
          type="text"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="설명 (선택)"
          className="text-input"
        />
        <button type="submit" className="btn btn-primary btn-sm">
          <FolderPlus size={14} /> 팔레트 생성
        </button>
      </form>

      <div className="palette-list">
        {palettes.length === 0 ? (
          <div className="empty-state">저장된 팔레트가 없습니다.</div>
        ) : (
          palettes.map((palette) => (
            <div key={palette.id} className="palette-item">
              <div className="palette-item-header">
                <div>
                  <h4>
                    <PaletteIcon size={14} /> {palette.name}
                  </h4>
                  {palette.description && (
                    <p className="muted-text small-note">{palette.description}</p>
                  )}
                </div>
                <div className="palette-actions">
                  {palette.colors.length > 0 && (
                    <button
                      type="button"
                      className="chip-btn"
                      onClick={() => handleCopyCss(palette)}
                      title="CSS 변수로 복사"
                    >
                      <Copy size={12} />{" "}
                      {copiedId === palette.id ? "복사됨" : "CSS"}
                    </button>
                  )}
                  <button
                    type="button"
                    className="icon-danger-btn"
                    onClick={() => onDeletePalette(palette.id)}
                    title="팔레트 삭제"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>

              {palette.colors.length === 0 ? (
                <p className="muted-text small-note">
                  분석 결과나 AI 추천에서 색상을 저장해 보세요.
                </p>
              ) : (
                <div className="palette-swatches">
                  {palette.colors.map((c) => (
                    <div key={c.id} className="saved-swatch-card">
                      <button
                        type="button"
                        className="saved-swatch-btn"
                        style={{ backgroundColor: c.hex }}
                        onClick={() => onSelectColor(c.hex)}
                        title={`${c.name_kr} (${c.hex}) 분석하기`}
                      />
                      <div className="saved-swatch-meta">
                        <span className="mono">{c.hex}</span>
                        <span className="muted-text">{c.name_kr}</span>
                      </div>
                      <button
                        type="button"
                        className="remove-swatch-x"
                        onClick={() => onRemoveColor(palette.id, c.id)}
                        title="색상 제거"
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
