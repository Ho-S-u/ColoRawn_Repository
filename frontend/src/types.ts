export interface RGB {
  r: number;
  g: number;
  b: number;
}

export interface HSV {
  h: number;
  s: number;
  v: number;
}

export interface SimilarColorItem {
  id: number;
  name_kr: string;
  name_en: string;
  hex: string;
  r: number;
  g: number;
  b: number;
  tone: string;
  category: string;
  cluster_id: number;
  saturation: number;
  distance: number;
}

export interface ClusterPoint {
  id: number;
  name_kr: string;
  hex: string;
  tone: string;
  cluster_id: number;
  pc1: number;
  pc2: number;
}

export interface ClusterCentroid {
  cluster_id: number;
  pc1: number;
  pc2: number;
  dominant_tone: string;
  count: number;
}

export interface ColorAnalysisResponse {
  rgb: RGB;
  hex: string;
  hsv: HSV;
  saturation: number;
  tone: string;
  tone_probabilities: Record<string, number>;
  cluster_id: number;
  cluster_quality: number;
  cluster_quality_label: string;
  query_pca: {
    pc1: number;
    pc2: number;
  };
  recommended_colors: SimilarColorItem[];
  cluster_points: ClusterPoint[];
  cluster_centroids: ClusterCentroid[];
}

export interface DominantColorItem {
  hex: string;
  r: number;
  g: number;
  b: number;
  ratio: number;
  tone: string;
  saturation: number;
}

export interface ImageProcessResponse {
  width: number;
  height: number;
  format: string;
  sampled_pixel: {
    x: number;
    y: number;
    r: number;
    g: number;
    b: number;
    hex: string;
  } | null;
  dominant_colors: DominantColorItem[];
}

export interface ColorDbItem {
  id: number;
  name_kr: string;
  name_en: string;
  hex: string;
  r: number;
  g: number;
  b: number;
  tone: string;
  category: string;
  cluster_id: number | null;
  saturation: number;
  hsv: HSV;
}

export interface PaletteColor {
  id: number;
  palette_id: number;
  hex: string;
  r: number;
  g: number;
  b: number;
  name_kr: string;
  tone: string;
  saturation: number;
  note: string;
  created_at: string;
}

export interface Palette {
  id: number;
  user_id: string;
  name: string;
  description: string;
  created_at: string;
  colors: PaletteColor[];
}

export interface ToolTrace {
  tool: string;
  category: "function_calling" | "rag" | "duckduckgo" | string;
  arguments: Record<string, unknown>;
  summary: string;
}

export interface RagSource {
  id: string;
  section: string;
  title: string;
  content: string;
  score: number;
}

export interface WebSource {
  title: string;
  url: string;
  snippet: string;
}

export interface AiChatResponse {
  reply: string;
  mode: "gemini" | "fallback";
  capabilities_used: string[];
  tool_traces: ToolTrace[];
  rag_sources: RagSource[];
  web_sources: WebSource[];
  suggested_colors: Array<{
    name_kr?: string;
    hex: string;
    r?: number;
    g?: number;
    b?: number;
    tone?: string;
    saturation?: number;
  }>;
}

export interface HealthInfo {
  status: string;
  service: string;
  color_db_count: number;
  rag_chunks: number;
  gemini_configured: boolean;
  gemini_model: string;
  cluster_quality: number;
}
