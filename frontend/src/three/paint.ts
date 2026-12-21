/**
 * Colours painted on a triangle by Bambu Studio and OrcaSlicer (`paint_color`).
 *
 * A triangle is cut in smaller ones, each with the number of a filament. The text holds the tree
 * of these cuts, backwards, four bits at a time: see TriangleSelector::deserialize in the slicers.
 */
type Point = readonly [number, number, number];
type Leaf = (a: Point, b: Point, c: Point, filament: number) => void;

const MAX_DEPTH = 20;
const middle = (a: Point, b: Point): Point => [
  (a[0] + b[0]) / 2,
  (a[1] + b[1]) / 2,
  (a[2] + b[2]) / 2,
];

/** Call `leaf` for each painted piece. Filament 0 means "the one of the part". */
export function unpaint(code: string, corners: readonly [Point, Point, Point], leaf: Leaf): void {
  let position = code.length;
  const next = (): number => {
    position -= 1;
    const digit = parseInt(code[position] ?? '', 16);
    if (Number.isNaN(digit)) throw new Error('painted colour cut short');
    return digit;
  };

  function visit(triangle: readonly [Point, Point, Point], depth: number): void {
    if (depth > MAX_DEPTH) throw new Error('painted colour too deep');
    const bits = next();
    const cuts = bits & 3;
    if (cuts === 0) {
      let filament = bits >> 2;
      if (filament === 3) {
        const more = next();
        filament = more === 15 ? next() + 18 : more + 3;
      }
      leaf(...triangle, filament);
      return;
    }
    const side = cuts === 3 ? 0 : bits >> 2;
    const [a, b, c] = [0, 1, 2].map((i) => triangle[(side + i) % 3] as Point) as [
      Point,
      Point,
      Point,
    ];
    // The last child comes first.
    for (const child of children(cuts, a, b, c).reverse()) visit(child, depth + 1);
  }
  visit(corners, 0);
}

/** The same order as TriangleSelector::perform_split. */
function children(cuts: number, a: Point, b: Point, c: Point): [Point, Point, Point][] {
  if (cuts === 1) {
    const m = middle(b, c);
    return [
      [a, b, m],
      [m, c, a],
    ];
  }
  const ab = middle(a, b);
  const ca = middle(c, a);
  if (cuts === 2) {
    return [
      [a, ab, ca],
      [ab, b, ca],
      [b, c, ca],
    ];
  }
  const bc = middle(b, c);
  return [
    [a, ab, ca],
    [ab, b, bc],
    [bc, c, ca],
    [ab, bc, ca],
  ];
}
