import type {
  AiChatResponse,
  ColorAnalysisResponse,
  ColorDbItem,
  HealthInfo,
  ImageProcessResponse,
  Palette,
  PaletteColor,
} from "./types";

const API_BASE = "/api";

function buildHeaders(userId: string, extra?: Record<string, string>): HeadersInit {
  return {
    "X-User-Id": userId || "default",
    ...extra,
  };
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch(`${API_BASE}/health`);
  return handleResponse<HealthInfo>(res);
}

export async function analyzeColorApi(
  payload: { r?: number; g?: number; b?: number; hex?: string; save_history?: boolean },
  userId: string
): Promise<ColorAnalysisResponse> {
  const res = await fetch(`${API_BASE}/analyze`, {
    method: "POST",
    headers: buildHeaders(userId, { "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  return handleResponse<ColorAnalysisResponse>(res);
}

export async function processImageWithPillowApi(
  file: Blob,
  userId: string,
  nColors = 5
): Promise<ImageProcessResponse> {
  const form = new FormData();
  form.append("file", file, "canvas-upload.png");
  form.append("n_colors", String(nColors));
  const res = await fetch(`${API_BASE}/image/process`, {
    method: "POST",
    headers: buildHeaders(userId),
    body: form,
  });
  return handleResponse<ImageProcessResponse>(res);
}

export async function fetchColorsApi(params?: {
  tone?: string;
  cluster_id?: number;
  q?: string;
}): Promise<{ count: number; colors: ColorDbItem[] }> {
  const search = new URLSearchParams();
  if (params?.tone) search.set("tone", params.tone);
  if (params?.cluster_id) search.set("cluster_id", String(params.cluster_id));
  if (params?.q) search.set("q", params.q);
  const qs = search.toString();
  const res = await fetch(`${API_BASE}/colors${qs ? `?${qs}` : ""}`);
  return handleResponse<{ count: number; colors: ColorDbItem[] }>(res);
}

export async function fetchPalettesApi(userId: string): Promise<Palette[]> {
  const res = await fetch(`${API_BASE}/palettes`, {
    headers: buildHeaders(userId),
  });
  return handleResponse<Palette[]>(res);
}

export async function createPaletteApi(
  userId: string,
  name: string,
  description: string
): Promise<Palette> {
  const res = await fetch(`${API_BASE}/palettes`, {
    method: "POST",
    headers: buildHeaders(userId, { "Content-Type": "application/json" }),
    body: JSON.stringify({ name, description }),
  });
  return handleResponse<Palette>(res);
}

export async function deletePaletteApi(userId: string, paletteId: number): Promise<void> {
  const res = await fetch(`${API_BASE}/palettes/${paletteId}`, {
    method: "DELETE",
    headers: buildHeaders(userId),
  });
  await handleResponse(res);
}

export async function addColorToPaletteApi(
  userId: string,
  paletteId: number,
  color: {
    hex: string;
    r?: number;
    g?: number;
    b?: number;
    name_kr?: string;
    tone?: string;
    saturation?: number;
    note?: string;
  }
): Promise<PaletteColor> {
  const res = await fetch(`${API_BASE}/palettes/${paletteId}/colors`, {
    method: "POST",
    headers: buildHeaders(userId, { "Content-Type": "application/json" }),
    body: JSON.stringify(color),
  });
  return handleResponse<PaletteColor>(res);
}

export async function removeColorFromPaletteApi(
  userId: string,
  paletteId: number,
  colorId: number
): Promise<void> {
  const res = await fetch(`${API_BASE}/palettes/${paletteId}/colors/${colorId}`, {
    method: "DELETE",
    headers: buildHeaders(userId),
  });
  await handleResponse(res);
}

export async function sendAiChatApi(
  userId: string,
  payload: {
    message: string;
    selected_color?: Record<string, unknown> | null;
    history?: Array<{ role: string; content: string }>;
    use_web_search?: boolean;
    use_rag?: boolean;
  },
  geminiApiKey?: string
): Promise<AiChatResponse> {
  const extra: Record<string, string> = { "Content-Type": "application/json" };
  if (geminiApiKey && geminiApiKey.trim()) {
    extra["X-Gemini-Api-Key"] = geminiApiKey.trim();
  }
  const res = await fetch(`${API_BASE}/ai/chat`, {
    method: "POST",
    headers: buildHeaders(userId, extra),
    body: JSON.stringify(payload),
  });
  return handleResponse<AiChatResponse>(res);
}
