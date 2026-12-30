/** Isometric projection for the drawings. x runs down to the right, y down to the left, z up. */

const COS = 0.866;
const SIN = 0.5;

export function point(x: number, y: number, z: number): string {
  return `${((x - y) * COS).toFixed(1)},${((x + y) * SIN - z).toFixed(1)}`;
}

export function polygon(...corners: [number, number, number][]): string {
  return `M${corners.map((corner) => point(...corner)).join("L")}Z`;
}

/** The three faces of a box that can be seen. */
export function boxFaces(x: number, y: number, z: number, w: number, d: number, h: number) {
  const [X, Y, Z] = [x + w, y + d, z + h];
  return {
    top: polygon([x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]),
    left: polygon([x, Y, Z], [X, Y, Z], [X, Y, z], [x, Y, z]),
    right: polygon([X, y, Z], [X, Y, Z], [X, Y, z], [X, y, z]),
  };
}

/** An SVG transform that lays a flat drawing, in (x, y), onto the horizontal plane at height z. */
export function onPlane(z: number): string {
  return `matrix(${COS} ${SIN} ${-COS} ${SIN} 0 ${-z})`;
}
