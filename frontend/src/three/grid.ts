/** Side of a square of the plate, in mm. */
const GRID = 10;
/** Lines on each side of the middle, at most. Beyond two metres, the squares are ten times larger. */
const LINES = 200;

/** The lines of the plate under an object of this radius, two points each. */
export function gridUnder(radius: number): Float32Array {
  const wanted = radius * 2.2;
  let step = GRID;
  while (wanted / step > LINES) step *= 10;
  const lines = Math.ceil(wanted / step);
  const reach = lines * step;
  const points: number[] = [];
  // Counted, and not added up: far enough, one more step would change nothing.
  for (let line = -lines; line <= lines; line += 1) {
    const at = line * step;
    points.push(at, -reach, 0, at, reach, 0, -reach, at, 0, reach, at, 0);
  }
  return new Float32Array(points);
}
