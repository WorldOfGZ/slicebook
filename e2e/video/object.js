// The object of the film, drawn like in the application: the same angle, light, plastic and plate.
// It breaks along a rough line, or grows layer by layer. Runs in the page that is filmed.
import {
  AddEquation, BufferGeometry, Color, ConstantAlphaFactor, CustomBlending, DirectionalLight, DoubleSide, Group,
  HalfFloatType, Matrix4, Mesh, MeshDepthMaterial, MeshStandardMaterial, NeutralToneMapping, OneMinusConstantAlphaFactor,
  OrthographicCamera, PCFShadowMap, PerspectiveCamera, PlaneGeometry, RGBADepthPacking, Scene, ShaderMaterial,
  ShadowMaterial, Vector3, WebGLRenderer, WebGLRenderTarget,
} from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

const VIEW = new Vector3(1, -1, 0.82).normalize();
const LIGHT = new Vector3(-0.55, -0.8, 1.15).normalize();
const FIELD = 20;
/** Lights of one picture, averaged: soft shadows, even while something moves. */
const SAMPLES = 64;
const LAYER = 0.8;

/** Where the plastic gives way, in mm: across the wall and its two ribs. */
const CUT = 27;

const PIECE = `
varying vec3 spot;
uniform float side;
uniform float cut;
uniform float rough;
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
        float seen = 1. - smoothstep(.25, .5, fwidth(spot.z / ${LAYER.toFixed(2)}));
        normal = normalize(normal + upward * cos(spot.z * 6.28318 / ${LAYER.toFixed(2)}) * .17 * wall * seen);`)
      .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
        irradiance += studio(geometryNormal, vec3(3.1416, 2.0944, .7854));
        vec3 mirrored = reflect(-geometryViewDir, geometryNormal);
        radiance += studio(normalize(mix(mirrored, geometryNormal, pow4(material.roughness))), vec3(1., .85, .6));`)
      .replace('#include <opaque_fragment>', 'if (!gl_FrontFacing) outgoingLight = infill();\n#include <opaque_fragment>');
  };
  return material;
}

function piece(geometry, color) {
  const uniforms = {
    side: { value: 1 }, cut: { value: -1 }, rough: { value: 0 }, eye: { value: new Vector3() },
    inner: { value: new Color(color).multiplyScalar(1.05) },
  };
  const material = carve(new MeshStandardMaterial({ color, roughness: 0.58, side: DoubleSide, shadowSide: DoubleSide }), uniforms, true);
  const mesh = new Mesh(geometry, material);
  mesh.customDepthMaterial = carve(new MeshDepthMaterial({ depthPacking: RGBADepthPacking, side: DoubleSide }), uniforms, false);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.userData = uniforms;
  mesh.matrixAutoUpdate = false;
  return mesh;
}

/** The plate: a line every 10 mm, that fades far from the object. */
function plate() {
  const mesh = new Mesh(new PlaneGeometry(900, 900), new ShaderMaterial({
    uniforms: { middle: { value: new Vector3() } },
    vertexShader: 'varying vec2 at; void main() { at = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec2 at;
      void main() {
        vec2 near = abs(fract(at / 10. - .5) - .5) * 10. / fwidth(at);
        float line = 1. - min(1., min(near.x, near.y));
        gl_FragColor = vec4(0., 0., 0., line * .11 * (1. - smoothstep(60., 170., length(at))));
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

/** Get ready to draw on a canvas, in one colour. */
export async function open(canvas, address, color) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: false, preserveDrawingBuffer: true });
  renderer.setClearColor(0, 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const [width, height] = [canvas.width, canvas.height];
  renderer.setSize(width, height, false);

  const raw = await new STLLoader().loadAsync(address);
  const bare = new BufferGeometry().setAttribute('position', raw.getAttribute('position'));
  const geometry = toCreasedNormals(bare, 0.42);
  const scene = new Scene();
  const [low, high] = [piece(geometry, color), piece(geometry, color)];
  const ground = new Mesh(new PlaneGeometry(900, 900), new ShadowMaterial({ color: '#000000', opacity: 0.55 }));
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
  all.add(plate(), ground, low, high);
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
      float alpha = mix(max(0., mixed.a - .055), mixed.a, smoothstep(.8, .95, mixed.a));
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
   * `broken` is the time since it gave way, in seconds, and `level` what is printed so far, in mm.
   */
  return function draw({ turn = 0, aside = 0, down = 0, near = 1, broken = -1, level = Infinity }) {
    const middle = new Vector3(-4, -6, 24);
    const way = VIEW.clone().applyAxisAngle(new Vector3(0, 0, 1), (turn * Math.PI) / 180);
    camera.position.copy(middle).addScaledVector(way, 330 / near);
    camera.lookAt(middle);
    camera.setViewOffset(width, height, -aside * width, -down * height, width, height);
    camera.updateMatrixWorld();

    high.visible = broken >= 0;
    high.matrix.copy(broken >= 0 ? fallen(broken) : new Matrix4());
    const grows = level < 64;
    Object.assign(low.userData.side, { value: broken >= 0 || grows ? -1 : 1 });
    Object.assign(low.userData.cut, { value: broken >= 0 ? CUT : grows ? Math.floor(level / LAYER) * LAYER + 0.01 : -1 });
    Object.assign(high.userData.cut, { value: CUT });
    low.visible = level > 0;
    for (const one of [low, high]) {
      one.userData.rough.value = broken >= 0 ? 1 : 0;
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
  };
}
