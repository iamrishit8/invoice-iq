/** One cube for each test invoice: lit if every field was right, sunk and coral if not. */

import { Box } from "@/components/box";

export function ScoreDrawing({ correct, total }: { correct: number; total: number }) {
  return (
    <svg viewBox={`-18 -22 ${total * 34 + 2} 44`} className="h-auto w-full" aria-hidden>
      {Array.from({ length: total }, (_, i) => (
        <g key={i} transform={`translate(${i * 34} 0)`}>
          {i < correct ? (
            <Box at={[-7.5, -7.5, 0]} size={[17, 17, 13]} tone="paper" />
          ) : (
            <Box at={[-7.5, -7.5, -4]} size={[17, 17, 5]} tone="coral" />
          )}
        </g>
      ))}
    </svg>
  );
}
