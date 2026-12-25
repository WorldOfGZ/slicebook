import {
  AddEquation, BufferAttribute, BufferGeometry, Color, ConstantAlphaFactor, CustomBlending,
  DirectionalLight, DoubleSide, Group, HalfFloatType, HemisphereLight, LinearMipmapLinearFilter,
  LineBasicMaterial, LineSegments, type Material,
  Mesh, MeshStandardMaterial, NeutralToneMapping, type Object3D, OneMinusConstantAlphaFactor, OrthographicCamera,
  PCFShadowMap, PerspectiveCamera, PlaneGeometry, Scene, ShaderMaterial,
  ShadowMaterial, Sphere, Vector2, Vector3, WebGLRenderer, WebGLRenderTarget,
} from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

import { paint, type Surface, visible } from './surface';

/** The same angle and the same light for every object: docs/DESIGN.md. */
export const VIEW = new Vector3(1, -1, 0.82).normalize();
export const LIGHT = new Vector3(-0.55, -0.8, 1.15).normalize();
const FIELD = 20;
/** Lights drawn one after the other, to soften what they show of the object once nothing moves. */
const SAMPLES = 40;
/** The same for the shadow on the ground, which is drawn once for each object. */
const GROUND_SAMPLES = 64;
const GROUND_PIXELS = 1024;
/** Lights of the shadow before the object appears. */
const FIRST = 3;
/** Time without a move before the object is drawn with care, then to pass to that picture, in ms. */
const REST = 160;
const FADE = 220;
/** A slow device stops earlier: longest time spent on a picture, in ms, and fewest lights. */
const PATIENCE = 1200;
const FEWEST = 6;
/** When one light takes this long, in ms, there is no graphics card: everything is drawn less finely. */
const SLOW = 40;
/** Fewest lights for a heavy object: with less, its shadows show their steps. */
const HEAVY = 12;
/** Time given to the lights of the object, and to those of the ground, in ms. */
const OBJECT_TIME = 500;
const GROUND_TIME = 350;
const GRID = 10;
const PICTURE = { width: 800, height: 600 };
/** Triangles that a picture may draw. A heavy object gets fewer lights, not a graphics card at work. */
const EFFORT = 60e6;
/** Each light draws the object again, for its shadow, and once more what it lights. */
const PASSES = 3;

export interface Look {
  /** Colour of the object, as #rrggbb. */
  color: string;
  /** Added and removed matter. */
  change: string;
  dark: boolean;
}

export interface Snapshot {
  image: Blob;
  /** Size of a pixel, in mm. */
  scale: number;
}

/** Draws an object on its plate. The camera only moves when someone moves it. */
export class Stage {
  private readonly renderer: WebGLRenderer;
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FIELD, 1, 1, 10_000);
  private readonly controls: OrbitControls;
  private readonly key = new DirectionalLight('#ffffff', 2.1);
  private readonly sky = new DirectionalLight('#ffffff', 1.5);
  /** The whole sky at once, while something moves. Works out like the average of the light above. */
  private readonly dome = new HemisphereLight(new Color(1, 1, 1), new Color(-0.36, -0.36, -0.36), 1);
  /** Only there while the shadow is drawn, then the picture of the shadow takes its place. */
  private readonly ground = new Mesh(
    new PlaneGeometry(1, 1), new ShadowMaterial({ color: '#000000', opacity: 1 }),
  );
  private readonly shadow = new Mesh(new PlaneGeometry(1, 1), lying());
  private readonly fallen = new WebGLRenderTarget(GROUND_PIXELS, GROUND_PIXELS, {
    type: HalfFloatType, depthBuffer: false, generateMipmaps: true, minFilter: LinearMipmapLinearFilter,
  });
  private readonly objects = new Group();
  private readonly plate = new Group();
  private readonly sphere = new Sphere();
  private readonly frame = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: 4 });
  private readonly sum = new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false });
  private readonly scratch = new WebGLRenderTarget(GROUND_PIXELS, GROUND_PIXELS, { type: HalfFloatType });
  private readonly above = new OrthographicCamera();
  /** Lights that the shadow on the ground has so far. */
  private cast = 0;
  /** What is on screen while something moves: one light, one drawing. */
  private readonly quick = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: 4 });
  private readonly add = screen({ share: false });
  private readonly show = screen({ share: true });
  private readonly quad = new Mesh(new PlaneGeometry(2, 2));
  private readonly flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private drawn = 0;
  /** Fewer lights for a heavy object, or on a slow device. */
  private lights = SAMPLES;
  private groundLights = GROUND_SAMPLES;
  /** How long one of the object takes, once it was measured. */
  private cost = 0;
  /** When the last move was, and when the careful picture was ready. */
  private stirred = 0;
  private settled = 0;
  /** The place of the object changes: show it whole again once the new size is known. */
  private reframe = false;
  /** Someone chose the angle: it stays when the window changes. */
  private moved = false;
  private timer = 0;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private look: Look,
  ) {
    this.renderer = new WebGLRenderer({ canvas, alpha: true, antialias: false });
    this.renderer.setClearColor(0, 0);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    for (const [light, size] of [[this.key, 2048], [this.sky, 1024]] as const) {
      light.castShadow = true;
      light.shadow.mapSize.set(size, size);
      light.shadow.normalBias = 0.25;
      light.shadow.bias = -0.0006;
      this.scene.add(light, light.target);
    }
    this.ground.receiveShadow = true;
    this.ground.visible = false;
    this.ground.position.z = this.shadow.position.z = -0.05;
    this.dome.position.set(0, 0, 1);
    this.scene.add(this.dome, this.ground, this.shadow, this.plate, this.objects);

    this.camera.up.set(0, 0, 1);
    this.controls = new OrbitControls(this.camera, canvas);
    // Not under the plate.
    this.controls.maxPolarAngle = Math.PI / 2 - 0.02;
    this.controls.addEventListener('change', () => this.redraw());
    this.controls.addEventListener('start', () => (this.moved = true));
    this.setFree(false);
  }

  /**
   * In the page, a finger that goes up or down scrolls, and one that goes sideways turns the
   * object. When the object has the whole screen, every gesture is for it.
   */
  setFree(free: boolean): void {
    this.canvas.style.touchAction = free ? 'none' : 'pan-y';
    this.controls.enableZoom = this.controls.enablePan = free;
    this.reframe = true;
  }

  /** Back to the angle of the start. */
  reset(): void {
    if (!this.objects.children.length) return;
    this.frameObject();
    this.redraw();
  }

  /** Put an object on the plate, in place of the one before. */
  set(surface: Surface, options: { marks?: Uint8Array; gone?: Surface; keepView?: boolean } = {}) {
    this.clear(this.objects);
    const geometry = geometryOf(surface);
    const { marks, gone } = options;
    // Pale grey for what did not change, because red would be lost on a red filament.
    const colors = marks ? paint(marks, '#cdd1d2', this.look.change) : surface.colors;
    if (colors) geometry.setAttribute('color', new BufferAttribute(colors, 4, true));
    geometry.computeBoundingSphere();
    this.sphere.copy(geometry.boundingSphere ?? this.sphere);
    const painted = !!colors;
    const material = new MeshStandardMaterial({
      color: painted ? '#ffffff' : visible(this.look.color),
      vertexColors: painted,
      roughness: 0.58,
      side: DoubleSide,
      shadowSide: DoubleSide,
    });
    finish(material, Math.max(0.6, this.sphere.radius / 90));
    const object = new Mesh(geometry, material);
    object.castShadow = object.receiveShadow = true;
    this.objects.add(object);
    if (gone?.positions.length) {
      const ghost = new MeshStandardMaterial({
        color: this.look.change,
        transparent: true,
        opacity: 0.32,
        roughness: 0.8,
        depthWrite: false,
      });
      finish(ghost);
      const shape = new Mesh(geometryOf(gone), ghost);
      shape.renderOrder = 1;
      this.objects.add(shape);
    }
    const triangles = (surface.positions.length + (gone?.positions.length ?? 0)) / 9;
    const wanted = Math.max(HEAVY, Math.floor(EFFORT / PASSES / triangles));
    this.lights = Math.min(SAMPLES, wanted);
    this.cost = 0;
    this.grid();
    this.castShadow();
    if (!options.keepView) this.frameObject();
    this.redraw();
  }

  setLook(look: Look): void {
    this.look = look;
    const object = this.objects.children[0] as Mesh | undefined;
    const material = object?.material as MeshStandardMaterial | undefined;
    if (material && !material.vertexColors) material.color.copy(visible(look.color));
    this.grid();
    this.redraw();
  }

  resize(width: number, height: number): void {
    if (!width || !height) return;
    this.renderer.setPixelRatio(sharpness());
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if ((this.reframe || !this.moved) && this.objects.children.length) this.frameObject();
    this.reframe = false;
    this.redraw();
  }

  /** Turn around the object, for those who do not use a pointer. */
  turn(angle: number): void {
    this.moved = true;
    const { target } = this.controls;
    this.camera.position.sub(target).applyAxisAngle(new Vector3(0, 0, 1), angle).add(target);
    this.controls.update();
    this.redraw();
  }

  /**
   * A picture for the library: straight, without perspective, so that sizes compare. Drawn one light at
   * a time while nothing else is: without a graphics card it takes seconds, and the page goes on.
   */
  async snapshot(): Promise<Snapshot> {
    const { width, height } = PICTURE;
    const [object] = this.objects.children;
    const camera = new OrthographicCamera();
    camera.up.set(0, 0, 1);
    const scale = this.aim(camera, width / height) / width;
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('this browser cannot draw');

    // Only known once the object was drawn with care.
    await this.rest(object);
    const fine = this.cost > SLOW ? 1 : 2;
    const size = [width * fine, height * fine] as const;
    const frame = new WebGLRenderTarget(...size, { type: HalfFloatType, samples: 4 });
    const sum = new WebGLRenderTarget(...size, { type: HalfFloatType, depthBuffer: false });
    try {
      let spent = 0;
      for (let done = 0; done < this.lights && (done < FEWEST || spent < PATIENCE); ) {
        await this.rest(object);
        this.plate.visible = false;
        spent += this.timed(() => this.expose(camera, frame, sum, done));
        this.plate.visible = true;
        done += 1;
      }
      const shown = this.renderer.getSize(new Vector2());
      const ratio = this.renderer.getPixelRatio();
      this.renderer.setPixelRatio(1);
      this.renderer.setSize(...size, false);
      // At once: the browser forgets the content of the canvas afterwards.
      this.present(1, sum);
      context.imageSmoothingQuality = 'high';
      context.drawImage(this.canvas, 0, 0, width, height);
      this.renderer.setPixelRatio(ratio);
      this.renderer.setSize(shown.x, shown.y, false);
      this.present();
    } finally {
      frame.dispose();
      sum.dispose();
    }
    const image = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/webp', 0.9));
    if (!image) throw new Error('this browser cannot save a picture');
    return { image, scale };
  }

  /** Let the page go on, and wait until what is on screen is drawn: it comes first. */
  private async rest(object?: Object3D): Promise<void> {
    do {
      await new Promise((resolve) => requestAnimationFrame(resolve));
      if (this.objects.children[0] !== object) throw new Error('another object is there');
    } while (this.timer);
  }

  dispose(): void {
    cancelAnimationFrame(this.timer);
    this.controls.dispose();
    this.clear(this.objects);
    this.clear(this.plate);
    for (const target of [this.frame, this.sum, this.quick, this.fallen, this.scratch]) target.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }

  private grid(): void {
    this.clear(this.plate);
    const reach = Math.ceil((this.sphere.radius * 2.2) / GRID) * GRID;
    const points: number[] = [];
    for (let at = -reach; at <= reach; at += GRID) {
      points.push(at, -reach, 0, at, reach, 0, -reach, at, 0, reach, at, 0);
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(new Float32Array(points), 3));
    const lines = new LineBasicMaterial({
      color: this.look.dark ? '#ffffff' : '#000000',
      transparent: true,
      opacity: this.look.dark ? 0.07 : 0.1,
    });
    const grid = new LineSegments(geometry, lines);
    grid.position.z = -0.12;
    this.plate.add(grid);
    (this.shadow.material as ShaderMaterial).uniforms.strength = { value: this.look.dark ? 0.75 : 0.55 };
  }

  private frameObject(): void {
    this.moved = false;
    const { center, radius } = this.sphere;
    const half = (FIELD * Math.PI) / 360;
    const narrow = Math.min(1, this.camera.aspect);
    const distance = (radius * 1.12) / Math.sin(half) / narrow;
    this.controls.target.copy(center);
    this.camera.position.copy(center).addScaledVector(VIEW, distance);
    this.camera.near = distance / 50;
    this.camera.far = distance * 20;
    this.camera.updateProjectionMatrix();
    this.controls.minDistance = radius * 1.2;
    this.controls.maxDistance = distance * 3;
    this.controls.update();
  }

  /** Point a camera at the object and its shadow. Returns the width it sees, in mm. */
  private aim(camera: OrthographicCamera, aspect: number): number {
    const { center, radius } = this.sphere;
    camera.position.copy(center).addScaledVector(VIEW, radius * 10);
    camera.lookAt(center);
    camera.updateMatrixWorld();
    const [min, max] = [new Vector2(Infinity, Infinity), new Vector2(-Infinity, -Infinity)];
    const box = (this.objects.children[0] as Mesh).geometry;
    box.computeBoundingBox();
    const corners = box.boundingBox;
    const point = new Vector3();
    for (let i = 0; i < 8 && corners; i += 1) {
      point.set(
        (i & 1 ? corners.max : corners.min).x,
        (i & 2 ? corners.max : corners.min).y,
        (i & 4 ? corners.max : corners.min).z,
      );
      const fallen = point.clone().addScaledVector(LIGHT, -point.z / LIGHT.z);
      for (const seen of [point, fallen]) {
        seen.applyMatrix4(camera.matrixWorldInverse);
        min.min(new Vector2(seen.x, seen.y));
        max.max(new Vector2(seen.x, seen.y));
      }
    }
    const width = Math.max(max.x - min.x, (max.y - min.y) * aspect) * 1.12;
    const height = width / aspect;
    const [x, y] = [(min.x + max.x) / 2, (min.y + max.y) / 2];
    Object.assign(camera, {
      left: x - width / 2, right: x + width / 2, top: y + height / 2, bottom: y - height / 2,
      near: 0, far: radius * 40,
    });
    camera.updateProjectionMatrix();
    return width;
  }

  private redraw(): void {
    this.drawn = 0;
    this.stirred = performance.now();
    if (!this.timer) this.timer = requestAnimationFrame(() => this.next());
  }

  private next(): void {
    this.timer = 0;
    if (!this.objects.children.length) return;
    let more = true;
    if (!this.drawn && performance.now() - this.stirred < REST) {
      // Something moves, or did a moment ago: one drawing, always with the same light.
      if (this.stirred > this.settled) this.rush();
      this.settled = this.stirred;
    } else if (this.drawn < this.lights) {
      if (this.cast < this.groundLights) {
        this.castMore(this.lights === SAMPLES ? 2 : 1);
        this.timer = requestAnimationFrame(() => this.next());
        return;
      }
      if (this.drawn && !this.cost) {
        this.cost = this.timed(() => this.sample());
        this.lights = Math.min(this.lights, Math.max(FEWEST, Math.round(OBJECT_TIME / this.cost)));
      } else this.sample();
      // A small object is done twice as fast.
      if (this.lights === SAMPLES) this.sample();
      if (this.drawn >= this.lights) this.settled = performance.now();
    } else {
      // The careful picture takes the place of the other little by little, so that nothing jumps.
      const share = Math.min(1, (performance.now() - this.settled) / FADE);
      this.present(share);
      more = share < 1;
    }
    if (more) this.timer = requestAnimationFrame(() => this.next());
  }

  /**
   * Wait until everything asked for is drawn. The browser only takes notes otherwise, and a slow
   * device would still be drawing long after someone went on to another page.
   */
  private finish(): void {
    this.renderer.readRenderTargetPixels(this.fallen, 0, 0, 1, 1, new Uint16Array(4));
  }

  /** What a drawing really takes, in ms. Never measured on the first one, which builds programs. */
  private timed(draw: () => void): number {
    this.finish();
    const start = performance.now();
    draw();
    this.finish();
    return Math.max(0.1, performance.now() - start);
  }

  /** Draw at once, with the light in the middle and the whole sky together. */
  private rush(): void {
    const size = this.renderer.getDrawingBufferSize(new Vector2());
    this.quick.setSize(size.x, size.y);
    this.lightUp(0, true);
    this.renderer.setRenderTarget(this.quick);
    this.renderer.clear();
    this.renderer.render(this.scene, this.camera);
    this.renderer.setRenderTarget(null);
    this.present(0);
  }

  /** Draw once more with the lights a little further, and mix with what is there. */
  private sample(): void {
    const size = this.renderer.getDrawingBufferSize(new Vector2());
    this.frame.setSize(size.x, size.y);
    this.sum.setSize(size.x, size.y);
    this.expose(this.camera, this.frame, this.sum, this.drawn);
    this.drawn += 1;
  }

  /** One more light, on a picture that has some already. */
  private expose(
    camera: PerspectiveCamera | OrthographicCamera, frame: WebGLRenderTarget, sum: WebGLRenderTarget, lights: number,
  ): void {
    this.lightUp(lights, false);
    this.renderer.setRenderTarget(frame);
    this.renderer.clear();
    this.renderer.render(this.scene, camera);
    this.mix(frame, sum, lights + 1);
  }

  /** Add a drawing to the average of those before. */
  private mix(from: WebGLRenderTarget, into: WebGLRenderTarget, count: number): void {
    this.add.uniforms.map = { value: from.texture };
    this.add.blendAlpha = 1 / count;
    this.quad.material = this.add;
    this.renderer.autoClear = false;
    this.renderer.setRenderTarget(into);
    this.renderer.render(this.quad, this.flat);
    this.renderer.setRenderTarget(null);
    this.renderer.autoClear = true;
  }

  /** Put on screen the quick drawing, the careful one, or something in between. */
  private present(share = 1, careful = this.sum): void {
    this.show.uniforms.map = { value: careful.texture };
    this.show.uniforms.quick = { value: this.quick.texture };
    this.show.uniforms.share = { value: share };
    this.quad.material = this.show;
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.render(this.quad, this.flat);
    // Only here: the pictures that are mixed stay as they were measured.
    this.renderer.toneMapping = 0;
  }

  /**
   * The shadow on the ground, seen from above. Neither the object nor the lights move, so it is the
   * same from everywhere: drawn once, with care, it costs nothing afterwards.
   */
  private castShadow(): void {
    const { center, radius } = this.sphere;
    const reach = radius * 3.2;
    for (const plane of [this.ground, this.shadow]) {
      plane.scale.set(reach * 2, reach * 2, 1);
      plane.position.x = center.x;
      plane.position.y = center.y;
    }
    Object.assign(this.above, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0, far: radius * 20 });
    this.above.position.set(center.x, center.y, radius * 10);
    this.above.lookAt(center.x, center.y, 0);
    this.above.updateProjectionMatrix();
    (this.shadow.material as ShaderMaterial).uniforms.map = { value: this.fallen.texture };
    this.cast = 0;
    // Enough to start with. The rest comes once nothing moves.
    this.castMore(1);
    const cost = this.timed(() => this.castMore(1));
    if (cost < SLOW) this.castMore(FIRST - 2);
    // More than for the object: this is where steps would show.
    const most = Math.min(GROUND_SAMPLES, this.lights * 3);
    this.groundLights = Math.min(most, Math.max(FEWEST, Math.round(GROUND_TIME / cost)));
  }

  /** Draw the shadow on the ground for a few more lights. */
  private castMore(count: number): void {
    // The object casts its shadow without being drawn.
    const materials = this.objects.children.map((child) => (child as Mesh).material as Material);
    const kept = materials.map(({ depthWrite }) => depthWrite);
    for (const material of materials) material.colorWrite = material.depthWrite = false;
    const plate = this.plate.visible;
    this.plate.visible = this.shadow.visible = false;
    this.ground.visible = true;
    for (let i = 0; i < count; i += 1) {
      this.lightUp(this.cast, false);
      this.renderer.setRenderTarget(this.scratch);
      this.renderer.clear();
      this.renderer.render(this.scene, this.above);
      this.cast += 1;
      this.mix(this.scratch, this.fallen, this.cast);
    }
    for (const [i, material] of materials.entries()) {
      material.colorWrite = true;
      material.depthWrite = kept[i] as boolean;
    }
    this.shadow.visible = true;
    this.plate.visible = plate;
    this.ground.visible = false;
  }

  /** The lights of one drawing, or those that stand for all of them. */
  private lightUp(sample: number, together: boolean): void {
    this.sky.visible = !together;
    this.dome.visible = together;
    // The shadow of a light that did not move is still there.
    const still = together && this.key.shadow.map !== null && this.key.userData.centred === true;
    this.key.shadow.autoUpdate = !still;
    if (!still) this.moveLights(sample, together);
    this.key.userData.centred = together;
  }

  /** One light like the sun, and one that visits the whole sky. */
  private moveLights(sample: number, centred: boolean): void {
    const { center, radius } = this.sphere;
    // Spread evenly from the first ones on, wherever the drawing stops.
    const share = (0.5 + sample * 0.7548776662466927) % 1;
    const turn = sample * 2.399963;
    const spread = centred ? 0 : Math.sqrt(share) * 0.16;
    const side = new Vector3(0, 0, 1).cross(LIGHT).normalize();
    const other = LIGHT.clone().cross(side);
    this.key.position
      .copy(LIGHT)
      .addScaledVector(side, spread * Math.cos(turn))
      .addScaledVector(other, spread * Math.sin(turn));
    const height = Math.sqrt(1 - share * 0.97);
    const away = Math.sqrt(1 - height * height);
    this.sky.position.set(away * Math.cos(turn), away * Math.sin(turn), height);
    for (const light of [this.key, this.sky]) {
      light.position.multiplyScalar(radius * 6).add(center);
      light.target.position.copy(center);
      const reach = radius * 1.9;
      Object.assign(light.shadow.camera, {
        left: -reach, right: reach, top: reach, bottom: -reach, near: radius, far: radius * 14,
      });
      light.shadow.camera.updateProjectionMatrix();
    }
  }

  private clear(group: Group): void {
    for (const child of [...group.children] as Mesh[]) {
      child.geometry.dispose();
      (child.material as Material).dispose();
      group.remove(child);
    }
  }
}

/** The picture of the shadow, lying on the ground. */
function lying(): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: { map: { value: null }, strength: { value: 0.55 } },
    vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `uniform sampler2D map; uniform float strength; varying vec2 at;
      void main() {
        // It ends before the picture does.
        float edge = 1. - smoothstep(.7, 1., 2. * distance(at, vec2(.5)));
        gl_FragColor = vec4(vec3(0.), texture2D(map, at).a * strength * edge);
      }`,
    transparent: true,
    depthWrite: false,
  });
}

/** Beyond two, a phone draws many pixels that nobody sees. */
const sharpness = () => Math.min(2, window.devicePixelRatio);

function geometryOf({ positions, normals }: Surface): BufferGeometry {
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(positions, 3));
  geometry.setAttribute('normal', new BufferAttribute(normals, 4, true));
  return geometry;
}

/**
 * The light of a small studio, which shows the shape of what is in the shade. All around is far and
 * soft, and plastic is matte: nine numbers say as much as a picture of that studio (RoomEnvironment of
 * three.js, lying down), which takes seconds to prepare without a graphics card. The bands say how much
 * is left of what is even, of what comes from one side, and of what is finer.
 */
const STUDIO = `
vec3 studio(vec3 way, vec3 bands) {
  vec3 n = (vec4(way, 0.) * viewMatrix).xyz;
  float even = .446;
  float side = dot(n, vec3(.0477, -.3217, .3286));
  float fine = .1045 * n.x * n.y - .571 * n.y * n.z + .1558 * n.x * n.z
    + .1034 * (3. * n.z * n.z - 1.) - .2259 * (n.x * n.x - n.y * n.y);
  return vec3(max(0., dot(bands, vec3(even, side, fine))));
}
`;
/** Once for what the plastic scatters, and once for its sheen. */
const STUDIO_LIGHT = `#include <lights_fragment_maps>
irradiance += studio(geometryNormal, vec3(3.1416, 2.0944, .7854));
vec3 mirrored = reflect(-geometryViewDir, geometryNormal);
radiance += studio(normalize(mix(mirrored, geometryNormal, pow4(material.roughness))), vec3(1., .85, .6));
`;

/** How the plastic looks: the light around it, and a trace of the layers on the sides of an object. */
function finish(material: MeshStandardMaterial, height?: number): void {
  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <lights_physical_pars_fragment>', `#include <lights_physical_pars_fragment>${STUDIO}`)
      .replace('#include <lights_fragment_maps>', STUDIO_LIGHT);
    if (!height) return;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying float layerZ;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nlayerZ = position.z;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float layerZ;')
      .replace(
        '#include <normal_fragment_maps>',
        `#include <normal_fragment_maps>
        vec3 upward = (viewMatrix * vec4(0., 0., 1., 0.)).xyz;
        float wall = 1. - abs(dot(normal, upward));
        // Too small to be seen, lines would only shimmer.
        float seen = 1. - smoothstep(.25, .5, fwidth(layerZ / ${height.toFixed(3)}));
        normal = normalize(normal + upward * cos(layerZ * 6.28318 / ${height.toFixed(3)}) * .17 * wall * seen);`,
      );
  };
}

/** A material that covers the screen: it either mixes a drawing in, or shows the result. */
function screen({ share }: { share: boolean }): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: { map: { value: null }, quick: { value: null }, share: { value: 1 } },
    vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0., 1.); }',
    fragmentShader: share
      ? `uniform sampler2D map; uniform sampler2D quick; uniform float share; varying vec2 at;
        void main() {
          vec4 mixed = mix(texture2D(quick, at), texture2D(map, at), share);
          gl_FragColor = vec4(mixed.a > 0. ? mixed.rgb / mixed.a : vec3(0.), 1.);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
          // The object is opaque. Around it, the shadow and the plate fade before the edge, and the
          // faint veil of a light that comes from everywhere is taken away.
          vec2 near = min(at, 1. - at);
          float soft = max(0., mixed.a - .035) * smoothstep(0., .14, min(near.x, near.y));
          float alpha = mix(soft, mixed.a, smoothstep(.8, .95, mixed.a));
          gl_FragColor = vec4(gl_FragColor.rgb * alpha, alpha);
        }`
      : 'uniform sampler2D map; varying vec2 at; void main() { gl_FragColor = texture2D(map, at); }',
    depthTest: false,
    depthWrite: false,
    ...(share
      ? { blending: 0 }
      : {
          blending: CustomBlending,
          blendEquation: AddEquation,
          blendSrc: ConstantAlphaFactor,
          blendDst: OneMinusConstantAlphaFactor,
        }),
  });
}
