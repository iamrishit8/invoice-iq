import { boxFaces } from "@/lib/iso";

const TONES = {
  slate: { top: "#2b303b", left: "#1b1f27", right: "#14171d", edge: "#616a7b" },
  dim: { top: "#171a21", left: "#111319", right: "#0d0f13", edge: "#3b414d" },
  coral: { top: "#ff9182", left: "#ff6a55", right: "#cf4a39", edge: "#ffb3a8" },
  paper: { top: "#edece7", left: "#c3c2bc", right: "#a3a29d", edge: "#ffffff" },
};

export type Tone = keyof typeof TONES;

/** One isometric box. `rows` rules its two sides like the rows of a table. */
export function Box({
  at: [x, y, z],
  size: [w, d, h],
  tone = "slate",
  rows = 0,
}: {
  at: [number, number, number];
  size: [number, number, number];
  tone?: Tone;
  rows?: number;
}) {
  const colour = TONES[tone];
  const faces = boxFaces(x, y, z, w, d, h);

  return (
    <g stroke={colour.edge} strokeWidth="1" strokeLinejoin="round">
      <path d={faces.left} fill={colour.left} />
      <path d={faces.right} fill={colour.right} />
      <path d={faces.top} fill={colour.top} />
      {Array.from({ length: rows }, (_, row) => {
        const level = z + (h * (row + 1)) / (rows + 1);
        const line = boxFaces(x, y, z, w, d, level - z).top.split("L");
        // The top outline's last three corners are the two front edges.
        return (
          <path
            key={row}
            d={`M${line[3].replace("Z", "")}L${line[2]}L${line[1]}`}
            fill="none"
            strokeOpacity="0.45"
          />
        );
      })}
    </g>
  );
}
