import React, { useEffect, useRef, useState } from "react";
import { Pipette, Sparkles, Upload, Image as ImageIcon } from "lucide-react";
import type { DominantColorItem } from "../types";

interface CanvasPickerProps {
  selectedHex: string;
  onPickRgb: (r: number, g: number, b: number) => void;
  onPickHex: (hex: string) => void;
  onExtractDominant: (blob: Blob) => Promise<void>;
  dominantColors: DominantColorItem[];
  extractingDominant: boolean;
}

interface SampleItem {
  id: string;
  label: string;
  src: string;
}

const SAMPLE_ITEMS: SampleItem[] = [
  { id: "sky_1", label: "샘플1 (하늘1)", src: "/samples/sky_1.png" },
  { id: "sky_2", label: "샘플2 (하늘2)", src: "/samples/sky_2.png" },
  { id: "pastel", label: "샘플3 (파스텔)", src: "/samples/pastel_colors.jpg" },
];

function rgbToHex(r: number, g: number, b: number): string {
  return (
    "#" +
    [r, g, b]
      .map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, "0"))
      .join("")
      .toUpperCase()
  );
}

/** 업로드 이미지 또는 샘플 이미지를 최대 표시 크기에 맞춰 캔버스에 그린다. */
function renderImageToCanvas(canvas: HTMLCanvasElement, img: HTMLImageElement): void {
  const maxW = 900;
  const maxH = 540;
  const scale = Math.min(1, maxW / img.width, maxH / img.height);
  canvas.width = Math.max(1, Math.round(img.width * scale));
  canvas.height = Math.max(1, Math.round(img.height * scale));
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
}

export const CanvasPicker: React.FC<CanvasPickerProps> = ({
  selectedHex,
  onPickRgb,
  onPickHex,
  onExtractDominant,
  dominantColors,
  extractingDominant,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [activeSampleId, setActiveSampleId] = useState<string>(SAMPLE_ITEMS[0].id);
  const [isCustomFile, setIsCustomFile] = useState(false);
  const [imageLabel, setImageLabel] = useState<string>(SAMPLE_ITEMS[0].label);
  const [hoverInfo, setHoverInfo] = useState<{
    x: number;
    y: number;
    r: number;
    g: number;
    b: number;
    hex: string;
  } | null>(null);
  const [manualHex, setManualHex] = useState<string>(selectedHex);
  const [isDragging, setIsDragging] = useState(false);

  const eyeDropperSupported =
    typeof window !== "undefined" && "EyeDropper" in window;

  useEffect(() => {
    setManualHex(selectedHex);
  }, [selectedHex]);

  useEffect(() => {
    if (isCustomFile) return;
    const sample = SAMPLE_ITEMS.find((s) => s.id === activeSampleId);
    if (!sample) return;

    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (cancelled || !canvasRef.current) return;
      renderImageToCanvas(canvasRef.current, img);
    };
    img.src = sample.src;

    return () => {
      cancelled = true;
    };
  }, [activeSampleId, isCustomFile]);

  const loadFileOntoCanvas = (file: File) => {
    if (!file.type.startsWith("image/")) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        if (!canvasRef.current) return;
        renderImageToCanvas(canvasRef.current, img);
        setIsCustomFile(true);
        setImageLabel(file.name);
      };
      if (typeof reader.result === "string") {
        img.src = reader.result;
      }
    };
    reader.readAsDataURL(file);
  };

  const getPixelAtEvent = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const x = Math.max(0, Math.min(canvas.width - 1, Math.floor((e.clientX - rect.left) * scaleX)));
    const y = Math.max(0, Math.min(canvas.height - 1, Math.floor((e.clientY - rect.top) * scaleY)));
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return null;
    const pixel = ctx.getImageData(x, y, 1, 1).data;
    const r = pixel[0];
    const g = pixel[1];
    const b = pixel[2];
    return { x, y, r, g, b, hex: rgbToHex(r, g, b) };
  };

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const info = getPixelAtEvent(e);
    if (!info) return;
    onPickRgb(info.r, info.g, info.b);
  };

  const handleCanvasMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const info = getPixelAtEvent(e);
    setHoverInfo(info);
  };

  const handleEyeDropper = async () => {
    if (!eyeDropperSupported) return;
    try {
      // @ts-expect-error EyeDropper는 Chromium 계열 브라우저 실험 API
      const eyeDropper = new window.EyeDropper();
      const result = await eyeDropper.open();
      if (result?.sRGBHex) {
        onPickHex(result.sRGBHex.toUpperCase());
      }
    } catch {
      // 사용자가 스포이드 선택을 취소한 경우
    }
  };

  const handlePillowExtract = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.toBlob((blob) => {
      if (blob) {
        void onExtractDominant(blob);
      }
    }, "image/png");
  };

  const handleManualHexChange = (value: string) => {
    setManualHex(value);
    const cleaned = value.trim().replace(/^#/, "");
    if (/^[0-9A-Fa-f]{6}$/.test(cleaned)) {
      onPickHex(`#${cleaned.toUpperCase()}`);
    }
  };

  return (
    <section className="card canvas-card">
      <div className="card-header">
        <div>
          <h2>
            <ImageIcon size={18} /> 이미지 Canvas 색상 추출
          </h2>
          <p className="muted-text">
            이미지를 업로드하거나 샘플 캔버스에서 원하는 픽셀을 클릭해 RGB · HEX · HSV를 추출하세요.
          </p>
        </div>
        <div className="toolbar-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload size={15} /> 이미지 업로드
          </button>
          {eyeDropperSupported && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleEyeDropper}
              title="브라우저 EyeDropper API로 화면 색상 추출"
            >
              <Pipette size={15} /> 스포이드
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary has-tooltip"
            onClick={handlePillowExtract}
            disabled={extractingDominant}
            data-tooltip="현재 이미지에서 핵심 색상 5가지를 자동 추출합니다."
          >
            <Sparkles size={15} /> {extractingDominant ? "추출 중..." : "Pillow 대표색 5개"}
          </button>
        </div>
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) loadFileOntoCanvas(file);
        }}
      />

      <div className="preset-row">
        <span className="preset-label">샘플 이미지:</span>
        {SAMPLE_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`chip-btn ${!isCustomFile && activeSampleId === item.id ? "active" : ""}`}
            onClick={() => {
              setIsCustomFile(false);
              setActiveSampleId(item.id);
              setImageLabel(item.label);
            }}
          >
            {item.label}
          </button>
        ))}
        <span className="file-pill">{imageLabel}</span>
      </div>

      <div
        className={`canvas-stage ${isDragging ? "dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          const file = e.dataTransfer.files?.[0];
          if (file) loadFileOntoCanvas(file);
        }}
      >
        <canvas
          ref={canvasRef}
          onClick={handleCanvasClick}
          onMouseMove={handleCanvasMove}
          onMouseLeave={() => setHoverInfo(null)}
          className="picker-canvas"
        />

        {hoverInfo && (
          <div className="hover-hud">
            <span className="swatch-dot" style={{ backgroundColor: hoverInfo.hex }} />
            <span className="mono">{hoverInfo.hex}</span>
            <span className="muted-text mono">
              ({hoverInfo.r}, {hoverInfo.g}, {hoverInfo.b}) @ {hoverInfo.x},{hoverInfo.y}
            </span>
          </div>
        )}
      </div>

      <div className="manual-picker-row">
        <div className="manual-hex-form">
          <label htmlFor="native-color-input" className="muted-text">
            직접 색상 지정:
          </label>
          <input
            id="native-color-input"
            type="color"
            value={selectedHex}
            onChange={(e) => onPickHex(e.target.value.toUpperCase())}
            className="native-color-input"
          />
          <input
            type="text"
            value={manualHex}
            onChange={(e) => handleManualHexChange(e.target.value)}
            placeholder="#8B5CF6"
            className="text-input mono"
            maxLength={7}
          />
        </div>
      </div>

      {dominantColors.length > 0 && (
        <div className="dominant-strip">
          <div className="dominant-title">
            Python Pillow K-means 대표 색상 (클릭하여 분석)
          </div>
          <div className="dominant-list">
            {dominantColors.map((dc) => (
              <button
                key={dc.hex}
                type="button"
                className="dominant-chip"
                onClick={() => onPickRgb(dc.r, dc.g, dc.b)}
              >
                <span className="swatch-box" style={{ backgroundColor: dc.hex }} />
                <div className="dominant-meta">
                  <strong className="mono">{dc.hex}</strong>
                  <span>
                    {Math.round(dc.ratio * 100)}% · {dc.tone}
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
