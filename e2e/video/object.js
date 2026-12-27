// The object of the films, drawn like in the application: the same angle, light, plastic and plate.
// It breaks along a rough line, grows layer by layer, or comes apart. Runs in the page that is filmed.
import {
  AddEquation, BufferGeometry, Color, ConstantAlphaFactor, CustomBlending, DirectionalLight, DoubleSide, Group,
  HalfFloatType, LatheGeometry, Matrix4, Mesh, MeshDepthMaterial, MeshStandardMaterial, NeutralToneMapping, OneMinusConstantAlphaFactor,
  OrthographicCamera, PCFShadowMap, PerspectiveCamera, PlaneGeometry, RGBADepthPacking, Scene, ShaderMaterial,
  ShadowMaterial, Vector2, Vector3, Vector4, WebGLRenderer, WebGLRenderTarget,
} from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

const LIGHT = new Vector3(-0.55, -0.8, 1.15).normalize();
const FIELD = 20;
/** Lights of one picture, averaged: soft shadows, even while something moves. */
const SAMPLES = 64;
const LAYER = 0.8;
/** Lower than anything: nothing is cut. */
const UNDER = -1000;

/** Where the plastic gives way, in mm: across the wall and its two ribs. */
const CUT = 27;

const [METAL, BRASS] = ['#aab1b5', '#c79a3f'];
/** Around the ball joint, for its screws. */
const HOLES = [[-7, -13], [4.26, 6.5], [-18.26, 6.5]];
/**
 * The camera mount and all it takes. `at` is the place of a part, in mm, `up` how far it rises when everything is
 * apart, and `last` when it is in place, while the others still come: 0 is the end.
 */
export const MOUNT = [
  { name: 'arm', from: 'camera-mount/arm.stl/v003_arm.stl', color: '#f0b010' },
  ...HOLES.map(([x, y]) => ({ name: 'insert', make: () => insert(5.7), color: BRASS, metal: true, at: [x, y, 0.5], up: 20, last: 0.5 })),
  { name: 'joint', from: 'camera-mount/ball-joint.stl/v001_ball-joint.stl', color: '#2f6f8f', at: [-7, 0, 6], up: 40, last: 0.25 },
  ...HOLES.map(([x, y]) => ({ name: 'screw', make: () => screw(3, 12), color: METAL, metal: true, at: [x, y, 12], up: 82, last: 0 })),
];

const PIECE = `
varying vec3 spot;
uniform float side;
uniform float cut;
uniform float rough;
uniform float plastic;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float bump(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + 1.), f.x), f.y);
}
/** Above zero: there. */
float kept() {
  float torn = rough * (.16 * spot.y + 5. * bump(spot.xy * .22) + 1.6 * bump(spot.xy * .9) - 3.);
  return side * (spot.z - cut - torn);
}
`;
const STUDIO = `
uniform vec3 eye;
uniform vec3 inner;
vec3 studio(vec3 way, vec3 bands) {
  vec3 n = (vec4(way, 0.) * viewMatrix).xyz;
  float even = .446;
  float side = dot(n, vec3(.0477, -.3217, .3286));
  float fine = .1045 * n.x * n.y - .571 * n.y * n.z + .1558 * n.x * n.z
    + .1034 * (3. * n.z * n.z - 1.) - .2259 * (n.x * n.x - n.y * n.y);
  return vec3(max(0., dot(bands, vec3(even, side, fine))));
}
/** What is inside, where the object is open: a gyroid between solid parts. */
vec3 infill() {
  vec3 at = eye + (spot - eye) * ((cut - eye.z) / (spot.z - eye.z));
  vec3 p = at * 1.05;
  float g = abs(sin(p.x) * cos(p.y) + sin(p.y) * cos(p.z) + sin(p.z) * cos(p.x));
  return inner * mix(1., .52, smoothstep(.22, .42, g));
}
`;

/** Leaves out what is on the other side of the cut, and lights the rest like the application. */
function carve(material, uniforms, lit) {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 spot;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nspot = position;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>${PIECE}`)
      .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\nif (kept() < 0.) discard;');
    if (!lit) return;
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <lights_physical_pars_fragment>', `#include <lights_physical_pars_fragment>${STUDIO}`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        vec3 upward = (viewMatrix * vec4(0., 0., 1., 0.)).xyz;
        float wall = 1. - abs(dot(normal, upward));
        float seen = plastic * (1. - smoothstep(.25, .5, fwidth(spot.z / ${LAYER.toFixed(2)})));
        normal = normalize(normal + upward * cos(spot.z * 6.28318 / ${LAYER.toFixed(2)}) * .17 * wall * seen);`)
      .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
        irradiance += studio(geometryNormal, vec3(3.1416, 2.0944, .7854));
        vec3 mirrored = reflect(-geometryViewDir, geometryNormal);
        radiance += studio(normalize(mix(mirrored, geometryNormal, pow4(material.roughness))), vec3(1., .85, .6));`)
      .replace('#include <opaque_fragment>', 'if (!gl_FrontFacing) outgoingLight = infill();\n#include <opaque_fragment>');
  };
  return material;
}

function piece(geometry, { color, metal }) {
  const uniforms = {
    side: { value: 1 }, cut: { value: UNDER }, rough: { value: 0 }, plastic: { value: metal ? 0 : 1 }, eye: { value: new Vector3() },
    inner: { value: new Color(color).multiplyScalar(1.05) },
  };
  const material = carve(new MeshStandardMaterial({
    color, roughness: metal ? 0.34 : 0.58, metalness: metal ? 0.55 : 0, side: DoubleSide, shadowSide: DoubleSide,
  }), uniforms, true);
  const mesh = new Mesh(geometry, material);
  mesh.customDepthMaterial = carve(new MeshDepthMaterial({ depthPacking: RGBADepthPacking, side: DoubleSide }), uniforms, false);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.userData = uniforms;
  mesh.matrixAutoUpdate = false;
  return mesh;
}

const turned = (points) => new LatheGeometry(points.map(([x, y]) => new Vector2(x, y)), 48).rotateX(Math.PI / 2);

/** A cap screw, its head up. Its thread is under zero. */
function screw(size, length) {
  const [radius, head] = [size / 2, size * 0.915];
  const thread = [];
  for (let at = 0; at * 0.25 < length - 0.9; at += 1) thread.push([radius - (at % 2 ? 0 : 0.28), at * 0.25 - length + 0.3]);
  return turned([
    [0, -length], [radius * 0.8, -length], ...thread, [radius, -0.3], [radius, 0],
    [head, 0], [head, size * 0.88], [head * 0.9, size], [radius, size], [radius, size * 0.45], [0, size * 0.45],
  ]);
}

/** An insert for a screw of 3 mm: two knurled rings, and a groove between them. */
function insert(length) {
  const ridges = [];
  for (let at = 1; at * 0.2 < length - 0.1; at += 1) {
    const share = (at * 0.2) / length;
    ridges.push([share > 0.42 && share < 0.58 ? 1.85 : at % 2 ? 2.35 : 2.1, at * 0.2]);
  }
  return turned([[1.5, 0], [2, 0], ...ridges, [2, length], [1.5, length], [1.5, 0]]);
}

/** The plate: a line every 10 mm, that fades far from the object. */
function plate(dark) {
  const mesh = new Mesh(new PlaneGeometry(900, 900), new ShaderMaterial({
    uniforms: { ink: { value: dark ? new Vector4(1, 1, 1, 0.07) : new Vector4(0, 0, 0, 0.11) } },
    vertexShader: 'varying vec2 at; void main() { at = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec2 at;
      uniform vec4 ink;
      void main() {
        vec2 near = abs(fract(at / 10. - .5) - .5) * 10. / fwidth(at);
        float line = 1. - min(1., min(near.x, near.y));
        gl_FragColor = vec4(ink.rgb, line * ink.a * (1. - smoothstep(60., 170., length(at))));
      }`,
    transparent: true, depthWrite: false,
  }));
  mesh.position.z = -0.12;
  return mesh;
}

const cover = (fragmentShader, more) => new ShaderMaterial({
  uniforms: { map: { value: null } },
  vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0., 1.); }',
  fragmentShader, depthTest: false, depthWrite: false, ...more,
});

const clamp = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => clamp(x) ** 2 * (3 - 2 * clamp(x));

/** Where the part that broke off is, some seconds after it gave way: it tips over, slips, and lands on its side. */
function fallen(seconds) {
  const pivot = [0, -22, CUT];
  const tilt = 90 * clamp(((seconds - 0.35) / 0.75) ** 2.4 || 0);
  const slip = clamp((seconds - 0.8) / 0.34);
  // It bounces twice, a little.
  const after = seconds - 1.14;
  const bounce = after > 0 && after < 0.22 ? 5 * (1 - ((after - 0.11) / 0.11) ** 2) : after >= 0.22 && after < 0.34 ? 1.2 * (1 - ((after - 0.28) / 0.06) ** 2) : 0;
  const crack = smooth(seconds / 0.06) * 0.7;
  const angle = (tilt + (after > 0 && after < 0.22 ? -bounce * 1.1 : 0)) * (Math.PI / 180);
  const place = new Matrix4().makeTranslation(0, pivot[1] - 9 * smooth(slip), (CUT + crack) * (1 - slip ** 2) + bounce);
  return place
    .multiply(new Matrix4().makeRotationX(angle))
    .multiply(new Matrix4().makeTranslation(0, -pivot[1], -pivot[2]));
}

/** Without the edges between its triangles, but with those that one sees. */
async function shapeOf({ from, make }, base) {
  const raw = make ? make().toNonIndexed() : await new STLLoader().loadAsync(base + from);
  return toCreasedNormals(new BufferGeometry().setAttribute('position', raw.getAttribute('position')), 0.42);
}

/**
 * Get ready to draw some parts on a canvas. The first one is the one that breaks, or grows. `base` is where the examples are.
 * On a dark page, the lines of the plate are light and its shadow is stronger, like in the application.
 */
export async function open(canvas, base, parts = MOUNT, { dark = false } = {}) {
  const shade = dark ? 0.75 : 0.55;
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: false, preserveDrawingBuffer: true });
  renderer.setClearColor(0, 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const [width, height] = [canvas.width, canvas.height];
  renderer.setSize(width, height, false);

  const shapes = await Promise.all(parts.map((part) => shapeOf(part, base)));
  const scene = new Scene();
  const [low, high] = [piece(shapes[0], parts[0]), piece(shapes[0], parts[0])];
  const others = parts.slice(1).map((part, at) => ({ ...part, mesh: piece(shapes[at + 1], part) }));
  const ground = new Mesh(new PlaneGeometry(900, 900), new ShadowMaterial({ color: '#000000', opacity: shade }));
  ground.receiveShadow = true;
  ground.position.z = -0.05;
  const [key, sky] = [new DirectionalLight('#ffffff', 2.1), new DirectionalLight('#ffffff', 1.5)];
  for (const light of [key, sky]) {
    light.castShadow = true;
    light.shadow.mapSize.set(2048, 2048);
    light.shadow.normalBias = 0.25;
    light.shadow.bias = -0.0006;
    Object.assign(light.shadow.camera, { left: -110, right: 110, top: 110, bottom: -110, near: 60, far: 700 });
    light.shadow.camera.updateProjectionMatrix();
    scene.add(light, light.target);
  }
  const all = new Group();
  all.add(plate(dark), ground, low, high, ...others.map(({ mesh }) => mesh));
  scene.add(all);

  const camera = new PerspectiveCamera(FIELD, width / height, 10, 3000);
  camera.up.set(0, 0, 1);
  const target = { type: HalfFloatType, depthBuffer: false };
  const [frame, sum] = [new WebGLRenderTarget(width, height, { type: HalfFloatType, samples: 4 }), new WebGLRenderTarget(width, height, target)];
  const add = cover('uniform sampler2D map; varying vec2 at; void main() { gl_FragColor = texture2D(map, at); }', {
    blending: CustomBlending, blendEquation: AddEquation, blendSrc: ConstantAlphaFactor, blendDst: OneMinusConstantAlphaFactor,
  });
  const show = cover(`uniform sampler2D map; varying vec2 at;
    void main() {
      vec4 mixed = texture2D(map, at);
      gl_FragColor = vec4(mixed.a > 0. ? mixed.rgb / mixed.a : vec3(0.), 1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
      // The object is opaque. Around it, the faint veil of a light that comes from everywhere is taken away.
      float alpha = mix(max(0., mixed.a - ${(shade / 10).toFixed(3)}), mixed.a, smoothstep(.8, .95, mixed.a));
      gl_FragColor = vec4(gl_FragColor.rgb * alpha, alpha);
    }`, { blending: 0 });
  const quad = new Mesh(new PlaneGeometry(2, 2));
  const flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const pass = (material, map, into) => {
    material.uniforms.map.value = map.texture;
    quad.material = material;
    renderer.setRenderTarget(into);
    renderer.render(quad, flat);
  };

  /**
   * Draw it. `turn` is in degrees, `aside` in shares of the width, `near` a number of times.
   * `tall` is how much it is seen from above, and `middle` what is in the middle of the picture, in mm.
   * `broken` is the time since it gave way, in seconds, and `level` what is printed so far, in mm.
   * `apart` is 1 when everything is apart, 0 once it is assembled, and more to come from further. Without it, the other parts
   * are not there. Answers with the place of each part in the picture, for whoever writes next to them.
   */
  return function draw({ turn = 0, aside = 0, down = 0, near = 1, tall = 0.82, middle: seen = [-4, -6, 24], broken = -1, level = Infinity, apart = -1 }) {
    const middle = new Vector3(...seen);
    const way = new Vector3(1, -1, tall).normalize().applyAxisAngle(new Vector3(0, 0, 1), (turn * Math.PI) / 180);
    camera.position.copy(middle).addScaledVector(way, 330 / near);
    camera.lookAt(middle);
    camera.setViewOffset(width, height, -aside * width, -down * height, width, height);
    camera.updateMatrixWorld();

    high.visible = broken >= 0;
    high.matrix.copy(broken >= 0 ? fallen(broken) : new Matrix4());
    const grows = level < 64;
    Object.assign(low.userData.side, { value: broken >= 0 || grows ? -1 : 1 });
    Object.assign(low.userData.cut, { value: broken >= 0 ? CUT : grows ? Math.floor(level / LAYER) * LAYER + 0.01 : UNDER });
    Object.assign(high.userData.cut, { value: CUT });
    low.visible = level > 0;
    for (const one of [low, high]) one.userData.rough.value = broken >= 0 ? 1 : 0;
    const spots = parts.slice(0, 1).map(({ name }) => ({ name, spot: [0, 0, 0] }));
    for (const { name, mesh, at: [x, y, z], up, last } of others) {
      const spot = [x, y, z + up * (apart > 1 ? apart : clamp((apart - last) / (1 - last)))];
      mesh.visible = apart >= 0;
      mesh.matrix.makeTranslation(...spot);
      spots.push({ name, spot });
    }
    for (const one of [low, high, ...others.map(({ mesh }) => mesh)]) {
      one.updateMatrixWorld(true);
      one.userData.eye.value.copy(camera.position).applyMatrix4(one.matrixWorld.clone().invert());
    }

    const side = new Vector3(0, 0, 1).cross(LIGHT).normalize();
    const other = LIGHT.clone().cross(side);
    renderer.toneMapping = 0;
    for (let at = 0; at < SAMPLES; at += 1) {
      const share = (0.5 + at * 0.7548776662466927) % 1;
      const round = at * 2.399963;
      const spread = Math.sqrt(share) * 0.16;
      key.position.copy(LIGHT).addScaledVector(side, spread * Math.cos(round)).addScaledVector(other, spread * Math.sin(round));
      const up = Math.sqrt(1 - share * 0.97);
      sky.position.set(Math.sqrt(1 - up * up) * Math.cos(round), Math.sqrt(1 - up * up) * Math.sin(round), up);
      for (const light of [key, sky]) {
        light.position.multiplyScalar(330).add(middle);
        light.target.position.copy(middle);
      }
      renderer.autoClear = true;
      renderer.setRenderTarget(frame);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.autoClear = false;
      add.blendAlpha = 1 / (at + 1);
      pass(add, frame, sum);
    }
    renderer.toneMapping = NeutralToneMapping;
    renderer.autoClear = true;
    pass(show, sum, null);
    return spots.map(({ name, spot }) => {
      const { x, y } = new Vector3(...spot).project(camera);
      return { name, x: ((x + 1) / 2) * width, y: ((1 - y) / 2) * height };
    });
  };
}
