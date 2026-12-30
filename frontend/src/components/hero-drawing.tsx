/**
 * An invoice comes down into a checking layer and leaves it as rows in database blocks.
 * Drawn here, animated in globals.css. Without animation it is a complete still picture.
 */

import { Box, type Tone } from "@/components/box";
import { boxFaces, onPlane, point } from "@/lib/iso";

const SHEET_Z = 290;
const LAYER_Z = 150;

// Back to front, so nearer blocks are painted over farther ones.
const BLOCKS: { x: number; y: number; h: number; tone?: Tone; lands?: number }[] = [
  { x: 16, y: 16, h: 30 },
  { x: 76, y: 16, h: 44, lands: 1 },
  { x: 16, y: 76, h: 22 },
  { x: 136, y: 16, h: 24 },
  { x: 76, y: 76, h: 34, tone: "coral" },
  { x: 16, y: 136, h: 40, lands: 2 },
  { x: 136, y: 76, h: 42, lands: 3 },
  { x: 76, y: 136, h: 20 },
  { x: 136, y: 136, h: 30 },
];

const FLOOR = [-40, 20, 80, 140, 200, 260];

export function HeroDrawing() {
  const slab = boxFaces(20, 20, LAYER_Z, 160, 160, 6);

  return (
    <svg
      viewBox="-236 -282 472 552"
      className="hero mx-auto h-auto w-full max-w-[470px]"
      role="img"
      aria-label="An invoice passes through a checking layer and is stored as rows in database blocks."
    >
      {/* Floor grid */}
      <g stroke="var(--color-line)" fill="none">
        {FLOOR.map((v) => (
          <path key={v} d={`M${point(v, -40, 0)}L${point(v, 260, 0)}M${point(-40, v, 0)}L${point(260, v, 0)}`} />
        ))}
      </g>

      {/* Guides joining the three layers */}
      <g stroke="var(--color-line-strong)" strokeDasharray="2 5">
        {[
          [20, 180],
          [180, 20],
          [180, 180],
        ].map(([x, y]) => (
          <path key={`${x}-${y}`} d={`M${point(x, y, 14)}L${point(x, y, SHEET_Z - 30)}`} />
        ))}
      </g>

      <Box at={[0, 0, 0]} size={[196, 196, 14]} tone="dim" />
      {BLOCKS.map((block) => (
        <g key={`${block.x}-${block.y}`}>
          <Box at={[block.x, block.y, 14]} size={[44, 44, block.h]} tone={block.tone} rows={2} />
          {block.lands && (
            <path
              className={`hero-lid hero-lid-${block.lands}`}
              d={boxFaces(block.x, block.y, 14, 44, 44, block.h).top}
              fill="var(--color-coral)"
              opacity="0"
            />
          )}
        </g>
      ))}

      {/* Rows on their way down, each above the block it lands on. */}
      {BLOCKS.filter((block) => block.lands).map((block) => (
        <g key={block.lands} className={`hero-row hero-row-${block.lands}`}>
          <Box at={[block.x + 4, block.y + 15, 96]} size={[36, 14, 5]} tone="coral" />
        </g>
      ))}

      {/* The checking layer */}
      <g>
        <g stroke="var(--color-coral)" strokeLinejoin="round">
          <path d={slab.left} fill="var(--color-coral)" fillOpacity="0.28" />
          <path d={slab.right} fill="var(--color-coral)" fillOpacity="0.18" />
          <path d={slab.top} fill="var(--color-coral)" fillOpacity="0.09" />
          <path className="hero-flash" d={slab.top} fill="var(--color-coral)" fillOpacity="0.25" opacity="0" />
        </g>
        <g transform={onPlane(LAYER_Z + 6)} fill="none" stroke="var(--color-coral)">
          <rect x="32" y="32" width="136" height="136" strokeDasharray="3 5" strokeOpacity="0.7" />
          <path d="M66 32v136M100 32v136M134 32v136M32 66h136M32 100h136M32 134h136" strokeOpacity="0.18" />
          <g className="hero-scan">
            <path d="M24 100h152" strokeWidth="2.5" />
          </g>
          <path className="hero-tick" pathLength="1" d="M76 112H106V60" strokeWidth="7" />
        </g>
      </g>

      {/* The invoice */}
      <g className="hero-sheet">
        <Box at={[42, 22, SHEET_Z]} size={[116, 156, 5]} tone="paper" />
        <g transform={onPlane(SHEET_Z + 5)}>
          <rect x="54" y="34" width="46" height="9" fill="#14171d" />
          <rect x="54" y="48" width="30" height="4" fill="#9a9a95" />
          <rect x="122" y="34" width="24" height="4" fill="#9a9a95" />
          <rect x="122" y="42" width="24" height="4" fill="#9a9a95" />
          <path d="M54 62h92M54 76h92M54 130h92" stroke="#8b8b86" />
          {[82, 96, 110].map((y, i) => (
            <g key={y} fill="#4a4f5a">
              <rect x="54" y={y} width={[46, 36, 52][i]} height="5" />
              <rect x="126" y={y} width="20" height="5" />
            </g>
          ))}
          <rect x="94" y="140" width="52" height="24" fill="var(--color-coral)" />
          <rect x="102" y="149" width="36" height="6" fill="#fff" />
          <rect x="54" y="150" width="26" height="4" fill="#9a9a95" />
        </g>
      </g>
    </svg>
  );
}
