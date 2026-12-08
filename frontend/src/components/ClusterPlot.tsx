import React, { useState } from "react";
import { Layers } from "lucide-react";
import type { ClusterCentroid, ClusterPoint } from "../types";

interface ClusterPlotProps {
  points: ClusterPoint[];
  centroids: ClusterCentroid[];
  queryPca: { pc1: number; pc2: number };
  queryHex: string;
  queryClusterId: number;
  clusterQualityLabel: string;
  onSelectColor: (hex: string) => void;
}

const CLUSTER_BORDER_COLORS = ["#F43F5E", "#3B82F6", "#10B981", "#F59E0B", "#A855F7"];

export const ClusterPlot: React.FC<ClusterPlotProps> = ({
  points,
  centroids,
  queryPca,
  queryHex,
  queryClusterId,
  clusterQualityLabel,
  onSelectColor,
}) => {
  const [hovered, setHovered] = useState<ClusterPoint | null>(null);

  if (points.length === 0) return null;

  const width = 560;
  const height = 270;
  const pad = 34;

  const allX = [...points.map((p) => p.pc1), queryPca.pc1];
  const allY = [...points.map((p) => p.pc2), queryPca.pc2];
  const minX = Math.min(...allX);
  const maxX = Math.max(...allX);
  const minY = Math.min(...allY);
  const maxY = Math.max(...allY);

  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;

  const toSvgX = (x: number) => pad + ((x - minX) / spanX) * (width - pad * 2);
  const toSvgY = (y: number) => height - pad - ((y - minY) / spanY) * (height - pad * 2);

  const qx = toSvgX(queryPca.pc1);
  const qy = toSvgY(queryPca.pc2);

  return (
    <div className="cluster-plot-card">
      <div className="section-subheader">
        <div>
          <h3>
            <Layers size={16} /> K-means 군집 시각화 (PCA 2D Projection)
          </h3>
          <p className="muted-text">
            R `clusplot` 기반 5개 군집 분포 · 군집 품질(betweenss/totss): <strong>{clusterQualityLabel}</strong>
          </p>
        </div>
        <span className="badge">현재 군집: Cluster #{queryClusterId}</span>
      </div>

      <div className="svg-plot-wrap">
        <svg viewBox={`0 0 ${width} ${height}`} className="cluster-svg">
          {/* 격자 기준선 */}
          <line x1={pad} y1={height / 2} x2={width - pad} y2={height / 2} className="plot-axis" />
          <line x1={width / 2} y1={pad} x2={width / 2} y2={height - pad} className="plot-axis" />

          {/* 데이터셋 색상 포인트 */}
          {points.map((pt) => {
            const cx = toSvgX(pt.pc1);
            const cy = toSvgY(pt.pc2);
            const ringColor =
              CLUSTER_BORDER_COLORS[(pt.cluster_id - 1) % CLUSTER_BORDER_COLORS.length];
            return (
              <g
                key={pt.id}
                className="plot-point"
                onMouseEnter={() => setHovered(pt)}
                onMouseLeave={() => setHovered(null)}
                onClick={() => onSelectColor(pt.hex)}
              >
                <circle cx={cx} cy={cy} r={6.5} fill={pt.hex} stroke={ringColor} strokeWidth={2} />
              </g>
            );
          })}

          {/* 군집 중심점 */}
          {centroids.map((c) => {
            const cx = toSvgX(c.pc1);
            const cy = toSvgY(c.pc2);
            const ringColor =
              CLUSTER_BORDER_COLORS[(c.cluster_id - 1) % CLUSTER_BORDER_COLORS.length];
            return (
              <g key={`centroid-${c.cluster_id}`} pointerEvents="none">
                <circle
                  cx={cx}
                  cy={cy}
                  r={12}
                  fill="rgba(15, 23, 42, 0.72)"
                  stroke={ringColor}
                  strokeWidth={1.8}
                  strokeDasharray="3 2"
                />
                <text x={cx} y={cy + 3.5} textAnchor="middle" className="centroid-label">
                  C{c.cluster_id}
                </text>
              </g>
            );
          })}

          {/* 선택한 질의 색상 위치 */}
          <g pointerEvents="none">
            <circle cx={qx} cy={qy} r={14} fill="none" stroke="#FFFFFF" strokeWidth={2.5} />
            <circle cx={qx} cy={qy} r={9} fill={queryHex} stroke="#0F172A" strokeWidth={2} />
          </g>
        </svg>

        {hovered && (
          <div className="plot-tooltip">
            <span className="swatch-dot" style={{ backgroundColor: hovered.hex }} />
            <strong>{hovered.name_kr}</strong>
            <span className="mono">{hovered.hex}</span>
            <span className="muted-text">
              {hovered.tone} · C{hovered.cluster_id}
            </span>
          </div>
        )}
      </div>

      <div className="centroid-legend">
        {centroids.map((c) => (
          <span key={c.cluster_id} className="legend-pill">
            <span
              className="legend-dot"
              style={{
                backgroundColor:
                  CLUSTER_BORDER_COLORS[(c.cluster_id - 1) % CLUSTER_BORDER_COLORS.length],
              }}
            />
            C{c.cluster_id}: {c.dominant_tone} ({c.count})
          </span>
        ))}
      </div>
    </div>
  );
};
