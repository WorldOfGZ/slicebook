import {
  type BufferGeometry, Color, ExtrudeGeometry, LatheGeometry, Matrix4, OrthographicCamera, Path, Shape, Vector2, Vector3,
} from 'three';

import { LIGHT, Stage, VIEW } from '@/three/stage';
import { normalsOf, type Surface } from '@/three/surface';

/** A spool of 1 kg, in mm, drawn with the light of every other object. */
const RADIUS = 100;
const WIDTH = 62;
const FLANGE = 4;
const HOLE = 27;
const HUB = 40;
const FULL = 92;
const SPOKES = 5;
const INSIDE = WIDTH - 2 * FLANGE;
const GREY = '#7d868a';

/** Open between its spokes: how much is left shows through. */
function flange(): BufferGeometry {
  const side = new Shape().absarc(0, 0, RADIUS, 0, Math.PI * 2, false);
  side.holes.push(new Path().absarc(0, 0, HOLE, 0, Math.PI * 2, true));
  for (let i = 0; i < SPOKES; i += 1) {
    const from = ((i / SPOKES) * 2 + 0.5) * Math.PI + 0.17;
    const to = (((i + 1) / SPOKES) * 2 + 0.5) * Math.PI - 0.15;
    const window = new Path().absarc(0, 0, 88, from, to, false).absarc(0, 0, 47, to - 0.04, from + 0.04, true);
    window.closePath();
    side.holes.push(window);
  }
  return new ExtrudeGeometry(side, { depth: FLANGE, bevelEnabled: false, curveSegments: 48 });
}

/** The section grows with the weight, not the radius. */
function filament(share: number): BufferGeometry {
  const radius = Math.sqrt(HUB ** 2 + share * (FULL ** 2 - HUB ** 2));
  const outline = [new Vector2(HUB - 2, 0)];
  // Turns next to each other, larger than real ones, which would not show.
  for (let y = 0; y <= INSIDE; y += 0.75) {
    outline.push(new Vector2(radius - 0.55 * (1 - Math.abs(Math.sin((y / 3) * Math.PI))), y));
  }
  outline.push(new Vector2(HUB - 2, INSIDE));
  return new LatheGeometry(outline, 160);
}

const hub = () =>
  new LatheGeometry(
    [[HOLE, 0], [HUB, 0], [HUB, INSIDE], [HOLE, INSIDE], [HOLE, 0]].map(([x, y]) => new Vector2(x, y)), 96,
  );

/** Standing on its edge, and turned a little so that its side is seen. */
const PLACE = new Matrix4().makeTranslation(0, 0, RADIUS)
  .multiply(new Matrix4().makeRotationZ(0.42)).multiply(new Matrix4().makeRotationX(Math.PI / 2));

function spool(share: number, color: string): Surface {
  const back = flange().translate(0, 0, WIDTH - FLANGE);
  const along = (part: BufferGeometry) => part.rotateX(Math.PI / 2).translate(0, 0, FLANGE);
  const parts: [BufferGeometry, string][] = [[flange(), GREY], [back, GREY], [along(hub()), GREY]];
  if (share) parts.push([along(filament(share)), color]);
  const positions: number[] = [];
  const colors: number[] = [];
  for (const [part, name] of parts) {
    const { array } = (part.index ? part.toNonIndexed() : part).applyMatrix4(PLACE).getAttribute('position');
    const { r, g, b } = new Color(name);
    for (const value of array) positions.push(value);
    for (let i = 0; i < array.length; i += 3) colors.push(r * 255, g * 255, b * 255, 255);
  }
  const corners = new Float32Array(positions);
  return { positions: corners, normals: normalsOf(corners), colors: new Uint8Array(colors) };
}

const stage = new Stage(document.querySelector('canvas') as HTMLCanvasElement, { color: '#ffffff', change: '#ff0000', dark: false });
const SIZE = { width: 640, height: 480 };

async function pixels(share: number, color: string): Promise<ImageData> {
  stage.resize(800, 600);
  stage.set(spool(share, color));
  const image = await createImageBitmap((await stage.snapshot()).image);
  const context = new OffscreenCanvas(SIZE.width, SIZE.height).getContext('2d');
  if (!context) throw new Error('this browser cannot draw');
  context.imageSmoothingQuality = 'high';
  context.drawImage(image, 0, 0, SIZE.width, SIZE.height);
  return context.getImageData(0, 0, SIZE.width, SIZE.height);
}

async function webp(data: ImageData): Promise<string> {
  const canvas = new OffscreenCanvas(data.width, data.height);
  canvas.getContext('2d')?.putImageData(data, 0, 0);
  const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: 'image/webp', quality: 0.82 })).arrayBuffer());
  return btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(''));
}

/**
 * Two pictures of a spool: with black filament, and where the light falls on its filament. The page
 * puts a colour through the second one, over the first.
 */
async function draw(share: number): Promise<{ spool: string; light: string }> {
  const [black, white] = [await pixels(share, '#000000'), await pixels(share, '#ffffff')];
  const light = new ImageData(SIZE.width, SIZE.height);
  for (let at = 0; at < black.data.length; at += 4) {
    const [dark = 0, lit = 0] = [black.data[at + 1], white.data[at + 1]];
    // The light on the filament alone: the rest is the same in both.
    light.data[at + 3] = lit - dark < 6 ? 0 : (255 * (lit - dark)) / (255 - dark);
  }
  return { spool: await webp(black), light: await webp(light) };
}

/**
 * Where the filament is in these pictures, so that the page can draw on it (src/turns.ts). They have no
 * perspective: a turn is the same ellipse everywhere, only moved.
 */
function frame(): Record<string, number | number[]> {
  stage.set(spool(1, GREY));
  const camera = new OrthographicCamera();
  camera.up.set(0, 0, 1);
  // The one of the pictures above.
  stage['aim'](camera, SIZE.width / SIZE.height);
  const seen = (x: number, y: number, z: number) => {
    const { x: right, y: up } = new Vector3(x, y, z).applyMatrix4(PLACE).project(camera);
    return new Vector2(((right + 1) / 2) * SIZE.width, ((1 - up) / 2) * SIZE.height);
  };
  // The side that faces the camera.
  const front = FLANGE + INSIDE;
  const centre = seen(0, 0, front);
  const from = (point: Vector2) => point.sub(centre).toArray();
  // Turns shine like the grooves of a record: where they run across what is between the light and the eye.
  const half = VIEW.clone().add(LIGHT).normalize().transformDirection(PLACE.clone().invert());
  const round = (value: number) => Math.round(value * 1e4) / 1e4;
  return {
    centre: centre.toArray().map(round),
    // One millimetre to the right and up on that side, then through the width.
    right: from(seen(1, 0, front)).map(round),
    up: from(seen(0, 1, front)).map(round),
    through: from(seen(0, 0, front - 1)).map(round),
    hub: HUB,
    full: FULL,
    width: INSIDE,
    // Where they shine, as an angle, and how much of the light is in their plane.
    shine: round(Math.atan2(half.y, half.x)),
    tilt: round(Math.hypot(half.x, half.y)),
  };
}
Object.assign(window, { draw, frame });
