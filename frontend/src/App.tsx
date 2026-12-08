import React, { useCallback, useEffect, useState } from "react";
import { Bot, Database, Palette as PaletteIcon } from "lucide-react";
import {
  addColorToPaletteApi,
  analyzeColorApi,
  createPaletteApi,
  deletePaletteApi,
  fetchPalettesApi,
  processImageWithPillowApi,
  removeColorFromPaletteApi,
} from "./api";
import { AiAssistantPanel } from "./components/AiAssistantPanel";
import { CanvasPicker } from "./components/CanvasPicker";
import { ColorAnalysisPanel } from "./components/ColorAnalysisPanel";
import { ColorDatabaseExplorer } from "./components/ColorDatabaseExplorer";
import { PaletteManager } from "./components/PaletteManager";
import type {
  ColorAnalysisResponse,
  DominantColorItem,
  Palette,
} from "./types";

type RightTab = "ai" | "palettes" | "database";

const DEFAULT_USER_ID = "default";

export const App: React.FC = () => {
  const userId = DEFAULT_USER_ID;
  const [selectedHex, setSelectedHex] = useState<string>("#8B5CF6");
  const [analysis, setAnalysis] = useState<ColorAnalysisResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [dominantColors, setDominantColors] = useState<DominantColorItem[]>([]);
  const [extractingDominant, setExtractingDominant] = useState(false);
  const [palettes, setPalettes] = useState<Palette[]>([]);
  const [rightTab, setRightTab] = useState<RightTab>("ai");
  const [errorBanner, setErrorBanner] = useState<string>("");

  const refreshPalettes = useCallback(async () => {
    try {
      const list = await fetchPalettesApi(userId);
      setPalettes(list);
    } catch (err) {
      setErrorBanner(
        err instanceof Error ? err.message : "팔레트를 불러오지 못했습니다."
      );
    }
  }, [userId]);

  const runAnalyzeRgb = useCallback(
    async (r: number, g: number, b: number) => {
      setAnalyzing(true);
      setErrorBanner("");
      try {
        const res = await analyzeColorApi({ r, g, b, save_history: true }, userId);
        setAnalysis(res);
        setSelectedHex(res.hex);
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "색상 분석 실패");
      } finally {
        setAnalyzing(false);
      }
    },
    [userId]
  );

  const runAnalyzeHex = useCallback(
    async (hex: string) => {
      setAnalyzing(true);
      setErrorBanner("");
      try {
        const res = await analyzeColorApi({ hex, save_history: true }, userId);
        setAnalysis(res);
        setSelectedHex(res.hex);
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "색상 분석 실패");
      } finally {
        setAnalyzing(false);
      }
    },
    [userId]
  );

  useEffect(() => {
    void refreshPalettes();
  }, [refreshPalettes]);

  useEffect(() => {
    void runAnalyzeHex("#8B5CF6");
  }, [runAnalyzeHex]);

  const handleExtractDominant = async (blob: Blob) => {
    setExtractingDominant(true);
    setErrorBanner("");
    try {
      const res = await processImageWithPillowApi(blob, userId, 5);
      setDominantColors(res.dominant_colors);
      if (res.dominant_colors.length > 0) {
        const top = res.dominant_colors[0];
        await runAnalyzeRgb(top.r, top.g, top.b);
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Pillow 추출 실패");
    } finally {
      setExtractingDominant(false);
    }
  };

  const handleSaveColor = async (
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
  ) => {
    await addColorToPaletteApi(userId, paletteId, color);
    await refreshPalettes();
  };

  const handleCreatePalette = async (name: string, description: string) => {
    await createPaletteApi(userId, name, description);
    await refreshPalettes();
  };

  const handleDeletePalette = async (paletteId: number) => {
    await deletePaletteApi(userId, paletteId);
    await refreshPalettes();
  };

  const handleRemoveColor = async (paletteId: number, colorId: number) => {
    await removeColorFromPaletteApi(userId, paletteId, colorId);
    await refreshPalettes();
  };

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="brand-group">
          <div
            className="brand-logo"
            style={{
              background: `linear-gradient(135deg, ${selectedHex}, #06B6D4)`,
            }}
          />
          <div>
            <h1>ColoRawn</h1>
            <span className="muted-text">
              AI 기반 색상 추출 · 배색 스튜디오
            </span>
          </div>
        </div>
      </header>

      {errorBanner && (
        <div className="error-banner">
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner("")}>
            닫기
          </button>
        </div>
      )}

      <main className="studio-layout">
        <div className="workspace-column">
          <CanvasPicker
            selectedHex={selectedHex}
            onPickRgb={(r, g, b) => void runAnalyzeRgb(r, g, b)}
            onPickHex={(hex) => void runAnalyzeHex(hex)}
            onExtractDominant={handleExtractDominant}
            dominantColors={dominantColors}
            extractingDominant={extractingDominant}
          />

          <ColorAnalysisPanel
            analysis={analysis}
            loading={analyzing}
            palettes={palettes}
            onSaveColor={handleSaveColor}
            onSelectColor={(hex) => void runAnalyzeHex(hex)}
          />
        </div>

        <aside className="side-column card">
          <nav className="side-tabs">
            <button
              type="button"
              className={`side-tab ${rightTab === "ai" ? "active" : ""}`}
              onClick={() => setRightTab("ai")}
            >
              <Bot size={15} /> AI 어시스턴트
            </button>
            <button
              type="button"
              className={`side-tab ${rightTab === "palettes" ? "active" : ""}`}
              onClick={() => setRightTab("palettes")}
            >
              <PaletteIcon size={15} /> 내 팔레트 ({palettes.length})
            </button>
            <button
              type="button"
              className={`side-tab ${rightTab === "database" ? "active" : ""}`}
              onClick={() => setRightTab("database")}
            >
              <Database size={15} /> 색상 DB
            </button>
          </nav>

          <div className="side-tab-body">
            {rightTab === "ai" && (
              <AiAssistantPanel
                userId={userId}
                analysis={analysis}
                palettes={palettes}
                onSelectColor={(hex) => void runAnalyzeHex(hex)}
                onRefreshPalettes={refreshPalettes}
                onSaveColor={handleSaveColor}
              />
            )}

            {rightTab === "palettes" && (
              <PaletteManager
                palettes={palettes}
                onCreatePalette={handleCreatePalette}
                onDeletePalette={handleDeletePalette}
                onRemoveColor={handleRemoveColor}
                onSelectColor={(hex) => void runAnalyzeHex(hex)}
              />
            )}

            {rightTab === "database" && (
              <ColorDatabaseExplorer
                onSelectColor={(hex) => void runAnalyzeHex(hex)}
              />
            )}
          </div>
        </aside>
      </main>
    </div>
  );
};

export default App;
