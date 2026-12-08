import React, { useState } from "react";
import { BookmarkPlus, Check, Copy, Cpu } from "lucide-react";
import type { ColorAnalysisResponse, Palette } from "../types";

interface ColorAnalysisPanelProps {
  analysis: ColorAnalysisResponse | null;
  loading: boolean;
  palettes: Palette[];
  onSaveColor: (
    paletteId: number,
    color: {
      hex: string;
      r: number;
      g: number;
      b: number;
      name_kr?: string;
      tone?: string;
      saturation?: number;
    }
  ) => Promise<void>;
  onSelectColor: (hex: string) => void;
}

export const ColorAnalysisPanel: React.FC<ColorAnalysisPanelProps> = ({
  analysis,
  loading,
  palettes,
  onSaveColor,
  onSelectColor,
}) => {
  const [copiedHex, setCopiedHex] = useState(false);
  const [selectedPaletteId, setSelectedPaletteId] = useState<number | "">("");
  const [savedFeedback, setSavedFeedback] = useState<string>("");

  const activePaletteId =
    selectedPaletteId !== ""
      ? Number(selectedPaletteId)
      : palettes[0]?.id ?? null;

  const handleCopyHex = async (hex: string) => {
    try {
      await navigator.clipboard.writeText(hex);
      setCopiedHex(true);
      setTimeout(() => setCopiedHex(false), 1400);
    } catch {
      // 클립보드 접근 제한 환경 예외 무시
    }
  };

  const handleQuickSave = async (color: {
    hex: string;
    r: number;
    g: number;
    b: number;
    name_kr?: string;
    tone?: string;
    saturation?: number;
  }) => {
    if (!activePaletteId) return;
    await onSaveColor(activePaletteId, color);
    setSavedFeedback(`${color.hex} 저장 완료`);
    setTimeout(() => setSavedFeedback(""), 1800);
  };

  if (!analysis && loading) {
    return (
      <section className="card">
        <div className="empty-state">색상 분석 엔진 실행 중...</div>
      </section>
    );
  }

  if (!analysis) {
    return (
      <section className="card">
        <div className="empty-state">캔버스에서 색상을 선택하면 ML 분석 결과가 표시됩니다.</div>
      </section>
    );
  }

  return (
    <section className="card analysis-card">
      <div className="card-header">
        <div>
          <h2>
            <Cpu size={18} /> 색상 분석 및 유사 색상 추천
          </h2>
          <p className="muted-text">
            선택한 색상의 HEX · RGB · HSV · 톤 정보와 유사 색상 Top 5를 확인하세요.
          </p>
        </div>
        {savedFeedback && <span className="success-pill">{savedFeedback}</span>}
      </div>

      <div className="analysis-hero">
        <div className="hero-swatch" style={{ backgroundColor: analysis.hex }}>
          <button
            type="button"
            className="copy-hex-btn"
            onClick={() => handleCopyHex(analysis.hex)}
            title="HEX 복사"
          >
            {copiedHex ? <Check size={14} /> : <Copy size={14} />}
            <span className="mono">{analysis.hex}</span>
          </button>
        </div>

        <div className="metrics-grid">
          <div className="metric-box">
            <span className="metric-label">RGB</span>
            <strong className="mono">
              ({analysis.rgb.r}, {analysis.rgb.g}, {analysis.rgb.b})
            </strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">HSV</span>
            <strong className="mono">
              {analysis.hsv.h}° · {analysis.hsv.s}% · {analysis.hsv.v}%
            </strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">HSV 채도 (Saturation)</span>
            <strong className="mono">{analysis.saturation.toFixed(3)}</strong>
          </div>
          <div className="metric-box">
            <span className="metric-label">추출 색상 톤 예측</span>
            <strong>{analysis.tone}</strong>
          </div>
          <div className="metric-box save-metric-box">
            <span className="metric-label">팔레트에 저장</span>
            <div className="save-inline">
              <select
                value={activePaletteId ?? ""}
                onChange={(e) => setSelectedPaletteId(Number(e.target.value))}
                className="select-input"
              >
                {palettes.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={!activePaletteId}
                onClick={() =>
                  handleQuickSave({
                    hex: analysis.hex,
                    r: analysis.rgb.r,
                    g: analysis.rgb.g,
                    b: analysis.rgb.b,
                    tone: analysis.tone,
                    saturation: analysis.saturation,
                  })
                }
              >
                <BookmarkPlus size={14} /> 저장
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* KNN 근접 이웃 분포 */}
      <div className="prob-row">
        <span className="muted-text">추출 색상 근접 분포도:</span>
        {Object.entries(analysis.tone_probabilities).map(([toneName, prob]) => (
          <span key={toneName} className="badge">
            {toneName} {Math.round(prob * 100)}%
          </span>
        ))}
      </div>

      {/* 유클리디안 거리 기반 유사 색상 Top 5 */}
      <div className="recommend-section">
        <h3>유사 색상 추천 Top 5</h3>
        <div className="recommend-grid">
          {analysis.recommended_colors.map((item) => (
            <div key={item.id} className="recommend-item">
              <button
                type="button"
                className="recommend-swatch"
                style={{ backgroundColor: item.hex }}
                onClick={() => onSelectColor(item.hex)}
                title={`${item.name_kr} 분석하기`}
              />
              <div className="recommend-info">
                <div className="recommend-name-row">
                  <strong>{item.name_kr}</strong>
                  <span className="badge">{item.tone}</span>
                </div>
                <div className="mono muted-text">
                  {item.hex} · RGB({item.r},{item.g},{item.b})
                </div>
                <div className="recommend-footer">
                  <span className="muted-text">
                    채도 {item.saturation.toFixed(3)} · 거리 {item.distance}
                  </span>
                  <button
                    type="button"
                    className="icon-action-btn"
                    disabled={!activePaletteId}
                    onClick={() =>
                      handleQuickSave({
                        hex: item.hex,
                        r: item.r,
                        g: item.g,
                        b: item.b,
                        name_kr: item.name_kr,
                        tone: item.tone,
                        saturation: item.saturation,
                      })
                    }
                    title="선택한 팔레트에 저장"
                  >
                    <BookmarkPlus size={14} />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
