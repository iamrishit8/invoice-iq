/** One small drawing each for reading, checking and asking. */

import { Box } from "@/components/box";
import { onPlane, point, polygon } from "@/lib/iso";

function Frame({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <svg viewBox="-130 -100 260 224" className="mx-auto h-auto w-full max-w-[260px]" role="img" aria-label={label}>
      {children}
    </svg>
  );
}

export function ReadDrawing() {
  return (
    <Frame label="A scanner passes over an invoice and lifts its fields off the page.">
      <Box at={[0, 0, 0]} size={[100, 130, 6]} tone="paper" />
      <g transform={onPlane(6)} fill="#4a4f5a">
        <rect x="12" y="12" width="42" height="9" fill="#14171d" />
        {[36, 52, 68, 84].map((y) => (
          <g key={y}>
            <rect x="12" y={y} width="44" height="5" />
            <rect x="68" y={y} width="20" height="5" />
          </g>
        ))}
        <rect x="56" y="104" width="32" height="14" fill="var(--color-coral)" />
      </g>
      <g className="read-scan">
        <path
          d={polygon([-6, 20, 6], [106, 20, 6], [106, 20, 40], [-6, 20, 40])}
          fill="var(--color-coral)"
          fillOpacity="0.18"
          stroke="var(--color-coral)"
        />
      </g>
      {[
        [92, 4, 58],
        [102, 40, 44],
        [112, 78, 30],
      ].map(([x, y, z], i) => (
        <g key={y} className={`float float-${i + 1}`}>
          <path d={`M${point(x - 26, y + 7, 8)}L${point(x, y + 7, z)}`} stroke="var(--color-line-strong)" strokeDasharray="2 4" />
          <Box at={[x, y, z]} size={[34, 14, 6]} tone={i === 2 ? "coral" : "slate"} />
        </g>
      ))}
    </Frame>
  );
}

export function CheckDrawing() {
  return (
    <Frame label="Subtotal, tax and other charges stacked up reach the same height as the total.">
      <Box at={[-6, 8, -8]} size={[140, 66, 8]} tone="dim" />
      <Box at={[8, 20, 0]} size={[42, 42, 48]} rows={3} />
      <Box at={[8, 20, 50]} size={[42, 42, 16]} />
      <Box at={[8, 20, 68]} size={[42, 42, 7]} />
      <Box at={[84, 20, 0]} size={[42, 42, 75]} tone="coral" />
      <path
        d={`M${point(8, 62, 75)}L${point(150, 62, 75)}`}
        stroke="var(--color-paper)"
        strokeDasharray="3 4"
        fill="none"
      />
      <g className="float float-1">
        <Box at={[86, 22, 102]} size={[38, 38, 6]} tone="paper" />
        <path
          transform={onPlane(108)}
          d="M95 47H108V29"
          fill="none"
          stroke="var(--color-coral)"
          strokeWidth="5"
        />
      </g>
    </Frame>
  );
}

export function AskDrawing() {
  return (
    <Frame label="A question above three bars of spending, one for each vendor.">
      <Box at={[0, 0, 0]} size={[120, 92, 8]} tone="dim" />
      <Box at={[10, 30, 8]} size={[26, 32, 54]} rows={2} />
      <Box at={[47, 30, 8]} size={[26, 32, 36]} rows={1} />
      <Box at={[84, 30, 8]} size={[26, 32, 18]} />
      <g className="float float-2">
        <Box at={[10, -52, 74]} size={[84, 44, 6]} tone="paper" />
        <g transform={onPlane(80)} fill="#4a4f5a">
          <rect x="20" y="-42" width="62" height="6" />
          <rect x="20" y="-29" width="42" height="6" />
          <rect x="68" y="-29" width="8" height="6" fill="var(--color-coral)" />
        </g>
      </g>
    </Frame>
  );
}
