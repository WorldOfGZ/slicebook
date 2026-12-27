import { type ChildProcess, execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

import type { Browser, Locator, Page } from '@playwright/test';

import { HERE, ROOT, sheetOfTokens } from '../screenshots/instance';
import { IMPORTS, serve } from './stand';

/** What comes out, in pixels, and how many of them the band of words takes. */
const WIDTH = 1920;
const HEIGHT = 1080;
const FOOT = 138;
/** What is seen of the application: smaller than the picture, so that its words are read on a phone. */
const WINDOW = { width: 1280, height: 628 };
/** The application goes on below, for the camera to go down. */
export const APP = { width: 1280, height: 900 };
const SCALE = WIDTH / WINDOW.width;
/** Sharp even when the camera is close. */
export const DENSITY = 3;
const FPS = Number(process.env.FPS ?? 60);

const OUT = join(ROOT, 'e2e', 'video', 'out');
const ENCODER = 'slicebook-film';

type Point = readonly [x: number, y: number];
export interface Scene {
  turn: number;
  aside: number;
  down: number;
  near: number;
  tall: number;
  middle: readonly [x: number, y: number, z: number];
  broken: number;
  level: number;
  apart: number;
}

export const smooth = (x: number) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
export const out = (x: number) => 1 - (1 - x) ** 3;
export const between = (from: number, to: number, share: number) => from + (to - from) * share;

/** The object alone, in the middle of the picture. */
const ALONE: Scene = { turn: 0, aside: 0, down: 0, near: 1, tall: 0.82, middle: [-4, -6, 24], broken: -1, level: 100, apart: -1 };

/** Nothing here is the application: it is what is around it, in its own colours and fonts. */
const SET = (sheet: string) => `<!doctype html><link rel="stylesheet" href="${sheet}">
${IMPORTS}
<style>
  html { font-size: 16px; }
  body { margin: 0; width: ${WIDTH}px; height: ${HEIGHT}px; overflow: hidden; position: relative; background: var(--surface-page); color: var(--text); font-family: var(--font); }
  body > *, #window > * { position: absolute; }
  #object { inset: 0; }
  #window { left: 0; top: 0; width: ${WIDTH}px; height: ${HEIGHT - FOOT}px; overflow: hidden; background: var(--surface-page); }
  #window img { left: 0; top: 0; width: ${APP.width}px; height: ${APP.height}px; transform-origin: 0 0; }
  #ring { width: 88px; height: 88px; margin: -44px; border-radius: 50%; border: 5px solid var(--text); box-sizing: border-box; }
  #cursor { width: 46px; height: 46px; transform-origin: 6px 4px; filter: drop-shadow(0 3px 5px rgb(0 0 0 / 35%)); }
  #foot { left: 0; bottom: 0; width: ${WIDTH}px; height: ${FOOT}px; background: var(--surface-raised); }
  #thread { position: absolute; left: 0; top: -6px; height: 6px; width: ${WIDTH}px; background: var(--action); transform-origin: 0 0; }
  #foot p { position: absolute; left: 64px; top: 0; margin: 0; line-height: ${FOOT}px; font-size: 54px; white-space: nowrap; }
  #foot b { position: absolute; right: 64px; line-height: ${FOOT}px; font-size: 34px; color: var(--text-muted); }
  #foot p, #foot b, h1 { font-weight: var(--weight-title); font-stretch: var(--stretch-display); letter-spacing: var(--tracking-display); }
  #big, #end { left: 130px; top: 0; height: ${HEIGHT}px; width: 780px; display: grid; align-content: center; gap: 34px; }
  h1 { margin: 0; font-size: 124px; line-height: 1.02; }
  #end h1 { font-size: 160px; white-space: nowrap; }
  #end p { margin: 0; font-size: 46px; line-height: 1.3; }
  #end small { font-size: 34px; line-height: 1.35; color: var(--text-muted); }
  #end small b { color: var(--text); font-weight: var(--weight-strong); }
</style>
<canvas id="object" width="${WIDTH}" height="${HEIGHT}"></canvas>
<div id="big"><h1></h1></div>
<div id="end"><h1>slicebook</h1><p></p><small></small></div>
<div id="window"><img id="below" alt=""><img id="above" alt=""></div>
<div id="ring"></div>
<svg id="cursor" viewBox="0 0 24 24"><path d="M3 2v17.2l4.6-4.3 2.9 6.6 3-1.3-2.9-6.5h6.3z" fill="#15181a" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>
<div id="foot"><i id="thread"></i><p id="before"></p><p id="after"></p><b>slicebook</b></div>`;

/** Everything that one picture shows. */
interface State {
  scene: Scene | null;
  /** The big words, and those of the end: how much of them is there. */
  big: string;
  bigShown: number;
  endShown: number;
  /** The window of the application, and what it shows, in its own pixels. */
  window: number;
  dissolve: number;
  camera: readonly [x: number, y: number, zoom: number];
  cursor: Point;
  cursorShown: number;
  pressed: number;
  ring: number;
  words: readonly [before: string, after: string];
  turned: number;
  thread: number;
}

/**
 * Films the application one picture at a time. Time only goes on when a picture is taken: nothing is ever
 * late, whatever the computer, and the result is the same every time.
 */
export class Film {
  private at = 0;
  private readonly moves = new Set<{ from: number; to: number; set: (share: number) => void }>();
  private below = '';
  private above = '';
  private sent: readonly [string, string] = ['', ''];
  private rest = 0;
  /** When the application came, if it is there, and how long it was there before. */
  private shown: number | null = null;
  private past = 0;
  private readonly state: State = {
    scene: null, big: '', bigShown: 0, endShown: 0, window: 0, dissolve: 1,
    camera: [WINDOW.width / 2, WINDOW.height / 2, 1], cursor: [WINDOW.width * 0.62, WINDOW.height + 40], cursorShown: 0, pressed: 0, ring: 0,
    words: ['', ''], turned: 1, thread: 0,
  };

  private constructor(
    private readonly set: Page,
    /** The application. */
    readonly app: Page,
    private readonly name: string,
    /** How long the application stays, in seconds: the yellow line says how far it is. */
    private readonly length: number,
    private readonly encoder: ChildProcess,
  ) {}

  static async open(browser: Browser, app: Page, options: { name: string; length: number; end: { words: string; more: string } }): Promise<Film> {
    const set = await browser.newPage({ viewport: { width: WIDTH, height: HEIGHT }, colorScheme: 'light' });
    set.on('pageerror', (error) => console.error(error));
    // From the address of the application, for its fonts.
    await serve(set, HERE, async () => SET(await sheetOfTokens()));
    await set.goto(`${HERE}/film/`);
    await set.evaluate(async ({ words, more }) => {
      const [p, small] = [document.querySelector('#end p'), document.querySelector('#end small')];
      if (p) p.textContent = words;
      if (small) small.innerHTML = more;
      const { open } = (await import('/film/object.js' as string)) as { open: (...all: unknown[]) => Promise<(scene: object) => void> };
      Object.assign(window, { draw: await open(document.querySelector('canvas'), '/film/') });
      await Promise.all(['650 100px "Archivo Variable"', '600 30px "Archivo Variable"', '30px "Archivo Variable"'].map((font) => document.fonts.load(font)));
    }, options.end);

    execFileSync('docker', ['build', '--quiet', '--tag', ENCODER, '-'], {
      input: 'FROM debian:stable-slim\nRUN apt-get update -qq && apt-get install -qq --no-install-recommends ffmpeg >/dev/null\nENTRYPOINT ["ffmpeg"]\n',
    });
    mkdirSync(OUT, { recursive: true });
    const encoder = spawn('docker', [
      'run', '--rm', '--interactive', '--volume', `${OUT}:/out`, ENCODER, '-hide_banner', '-loglevel', 'error', '-y',
      '-f', 'image2pipe', '-framerate', `${FPS}`, '-c:v', 'mjpeg', '-i', '-',
      // What every browser plays, and what starts before the whole file is there.
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-tune', 'animation', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
      '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', `/out/${options.name}.mp4`,
    ], { stdio: ['pipe', 'inherit', 'inherit'] });
    return new Film(set, app, options.name, options.length, encoder);
  }

  get seconds(): number {
    return this.at;
  }

  /** How long the application was there so far. */
  private get spent(): number {
    return this.past + (this.shown === null ? 0 : this.at - this.shown);
  }

  // What happens while the pictures are taken

  private move(seconds: number, set: (share: number) => void, wait = 0): void {
    this.moves.add({ from: this.at + wait, to: this.at + wait + seconds, set });
  }

  /** What the object of the film does. Null once it is not there any more. */
  play(seconds: number, scene: (share: number) => Partial<Scene>): void {
    this.move(seconds, (share) => (this.state.scene = { ...ALONE, ...this.state.scene, ...scene(share) }));
  }

  /** The object and its words are behind the application: they are not there when it goes. */
  clear(): void {
    this.state.scene = null;
    this.state.bigShown = 0;
  }

  /** Big words next to the object. Without any, those that are there go. */
  shout(words: string): void {
    if (words) this.state.big = words;
    this.move(words ? 0.5 : 0.3, (share) => (this.state.bigShown = words ? out(share) : 1 - share));
  }

  /** What stays on the screen when it is over. */
  close(): void {
    this.move(0.8, (share) => (this.state.endShown = out(share)));
  }

  /** The window of the application comes from below, or goes. */
  show(there: boolean): void {
    this.past = this.spent;
    this.shown = there ? this.at : null;
    this.move(0.7, (share) => (this.state.window = there ? smooth(share) : 1 - smooth(share)));
    this.move(0.3, (share) => (this.state.cursorShown = there ? share : 1 - share), there ? 0.6 : 0);
  }

  /** What the band says. */
  say(words: string): void {
    this.state.words = [this.state.words[1], words];
    this.state.turned = 0;
    this.move(0.5, (share) => (this.state.turned = smooth(share)));
  }

  /** Look at a part of the application from closer, or at its top. */
  async look(part?: Locator | Point, zoom = 1, seconds = 1.1): Promise<void> {
    const [x, y] = part ? await this.middle(part) : [WINDOW.width / 2, WINDOW.height / 2];
    // Never past the edges.
    const [w, h] = [WINDOW.width / zoom / 2, WINDOW.height / zoom / 2];
    const to = [Math.min(APP.width - w, Math.max(w, x)), Math.min(APP.height - h, Math.max(h, y)), zoom] as const;
    const from = this.state.camera;
    this.move(seconds, (share) => {
      const s = smooth(share);
      this.state.camera = [between(from[0], to[0], s), between(from[1], to[1], s), between(from[2], to[2], s)];
    });
  }

  /** Go down the page, until this is at its top. */
  async scroll(part: Locator, seconds = 1): Promise<void> {
    const from = await this.app.evaluate(() => window.scrollY);
    const to = from + ((await part.boundingBox())?.y ?? 0) - 60;
    await this.run(seconds, (share) => this.app.evaluate((y) => window.scrollTo({ top: y, behavior: 'instant' }), between(from, to, smooth(share))));
  }

  private async middle(part: Locator | Point): Promise<Point> {
    if (!('boundingBox' in part)) return part;
    const box = await part.boundingBox();
    if (!box) throw new Error(`nothing to film at ${part}`);
    return [box.x + box.width / 2, box.y + box.height / 2];
  }

  // Taking them

  /** Go on for a while. When it is alive, the application goes on too. */
  async run(seconds: number, alive?: (share: number) => Promise<unknown>): Promise<void> {
    const frames = Math.max(1, Math.round(seconds * FPS));
    for (let frame = 1; frame <= frames; frame += 1) {
      if (alive) {
        await alive(frame / frames);
        await this.pass(1000 / FPS);
        this.below = this.above = await this.take();
      }
      await this.frame();
    }
  }

  private async frame(): Promise<void> {
    this.at += 1 / FPS;
    for (const move of this.moves) {
      const share = Math.min(1, Math.max(0, (this.at - move.from) / (move.to - move.from)));
      if (this.at > move.from) move.set(share);
      if (share >= 1) this.moves.delete(move);
    }
    this.state.thread = Math.min(1, this.spent / this.length);
    // A picture is large: it only goes there when it is another one.
    const pictures = [this.below, this.above].map((one, i) => (one === this.sent[i] ? null : one));
    this.sent = [this.below, this.above];
    await this.set.evaluate(apply, { ...this.state, pictures, screen: [WIDTH, HEIGHT - FOOT, SCALE, FOOT] as const });
    const picture = await this.set.screenshot({ type: 'jpeg', quality: 97 });
    if (!this.encoder.stdin?.write(picture)) await once(this.encoder.stdin as NodeJS.WritableStream, 'drain');
  }

  private async take(): Promise<string> {
    return (await this.app.screenshot({ type: 'jpeg', quality: 95, caret: 'hide' })).toString('base64');
  }

  /** Time goes on in the application, its transitions included. */
  private async pass(ms: number): Promise<void> {
    this.rest += ms;
    const whole = Math.floor(this.rest);
    this.rest -= whole;
    await this.app.clock.runFor(whole);
    await this.app.evaluate((ms) => {
      const known = ((window as unknown as { known?: Set<Animation> }).known ??= new Set());
      for (const one of document.getAnimations()) {
        if (!known.has(one)) {
          known.add(one);
          one.pause();
          one.currentTime = 0;
        }
        const next = Number(one.currentTime) + ms;
        if (next >= Number(one.effect?.getComputedTiming().endTime ?? 0)) one.finish();
        else one.currentTime = next;
      }
    }, ms);
  }

  /** Let the application finish what it does, without filming it. */
  async wait(ready?: () => Promise<unknown>): Promise<void> {
    const ticking = { on: !!ready };
    const ticks = (async () => {
      while (ticking.on) {
        await this.pass(40);
        await new Promise((resolve) => setTimeout(resolve, 15));
      }
    })();
    try {
      await ready?.();
    } finally {
      ticking.on = false;
      await ticks;
    }
    await this.app.evaluate(() => Promise.all([...document.images].map((image) => image.decode().catch(() => undefined))));
    // The shadows of an object get softer little by little.
    for (let i = 0; i < 40; i += 1) await this.pass(50);
  }

  /** What the application shows now takes the place of what it showed, softly. */
  async turn(ready?: () => Promise<unknown>, seconds = 0.35): Promise<void> {
    await this.wait(ready);
    this.below = this.above || (await this.take());
    this.above = await this.take();
    this.state.dissolve = 0;
    this.move(seconds, (share) => (this.state.dissolve = share));
  }

  // The hand

  /** Go to something, like a hand does: in a curve, and slower at the end. */
  async go(part: Locator | Point, seconds = 0.8): Promise<void> {
    const from = this.state.cursor;
    const to = await this.middle(part);
    const bend = Math.min(40, Math.hypot(to[0] - from[0], to[1] - from[1]) * 0.12);
    const away = Math.atan2(to[1] - from[1], to[0] - from[0]) - Math.PI / 2;
    this.move(seconds, (share) => {
      const s = smooth(share);
      const off = Math.sin(s * Math.PI) * bend;
      this.state.cursor = [between(from[0], to[0], s) + Math.cos(away) * off, between(from[1], to[1], s) + Math.sin(away) * off];
    });
    await this.run(seconds);
    await this.app.mouse.move(...to);
    await this.run(0.12, async () => undefined);
  }

  async press(part: Locator | Point, seconds = 0.8): Promise<void> {
    await this.go(part, seconds);
    this.move(0.16, (share) => (this.state.pressed = Math.sin(share * Math.PI)));
    this.move(0.45, (share) => (this.state.ring = share < 1 ? share : 0));
    await this.run(0.1);
    await this.app.mouse.down();
    await this.app.mouse.up();
  }

  async type(words: string): Promise<void> {
    for (const letter of words) {
      await this.app.keyboard.type(letter);
      await this.run(0.1, async () => undefined);
    }
  }

  /** Hold something and take it elsewhere. */
  async drag(part: Locator | Point, by: Point, seconds: number): Promise<void> {
    await this.go(part);
    const from = this.state.cursor;
    await this.app.mouse.down();
    this.move(0.2, (share) => (this.state.pressed = share));
    await this.run(seconds, async (share) => {
      const s = smooth(share);
      const to = [from[0] + by[0] * s, from[1] + by[1] * s] as const;
      this.state.cursor = to;
      await this.app.mouse.move(...to);
    });
    await this.app.mouse.up();
    this.move(0.2, (share) => (this.state.pressed = 1 - share));
    // The object is then drawn with care.
    await this.run(1.1, async () => undefined);
  }

  /** Write a picture of this moment, to look at it. */
  async still(name: string): Promise<void> {
    await this.set.screenshot({ path: join(OUT, `${this.name}-${name}.jpg`), type: 'jpeg', quality: 90 });
  }

  async end(): Promise<void> {
    if (Math.abs(this.spent - this.length) > 0.2) console.log(`  the application is there for ${this.spent.toFixed(1)} s, and not ${this.length}`);
    this.encoder.stdin?.end();
    const [code] = (await once(this.encoder, 'close')) as [number];
    if (code) throw new Error(`the film was not written: ${code}`);
    await this.set.close();
  }
}

/** Runs in the page of the film: everything at its place, for one picture. */
async function apply(state: State & { pictures: (string | null)[]; screen: readonly [number, number, number, number] }): Promise<void> {
  const [width, height, scale, foot] = state.screen;
  const find = <T extends HTMLElement>(query: string) => document.querySelector(query) as T;
  const put = (query: string, style: Partial<CSSStyleDeclaration>) => Object.assign(find(query).style, style);
  await Promise.all(
    ['#below', '#above'].map(async (query, i) => {
      const picture = state.pictures[i];
      if (!picture) return;
      const image = find<HTMLImageElement>(query);
      image.src = `data:image/jpeg;base64,${picture}`;
      await image.decode();
    }),
  );
  const [x, y, zoom] = state.camera;
  const size = scale * zoom;
  const [left, top] = [width / 2 - x * size, height / 2 - y * size];
  for (const query of ['#below', '#above']) put(query, { transform: `translate(${left}px, ${top}px) scale(${size})` });
  put('#above', { opacity: `${state.dissolve}` });
  const down = (1 - state.window) * (height + foot + 12);
  put('#window', { transform: `translateY(${down}px)`, visibility: state.window ? 'visible' : 'hidden' });
  put('#foot', { transform: `translateY(${(1 - state.window) * (foot + 12)}px)` });
  put('#thread', { transform: `scaleX(${state.thread})` });

  const at = [left + state.cursor[0] * size, top + state.cursor[1] * size + down] as const;
  put('#cursor', { transform: `translate(${at[0] - 6}px, ${at[1] - 4}px) scale(${(1 - state.pressed * 0.16) * zoom ** 0.4})`, opacity: `${state.cursorShown}` });
  put('#ring', { transform: `translate(${at[0]}px, ${at[1]}px) scale(${0.25 + state.ring})`, opacity: `${state.ring ? (1 - state.ring) * 0.6 : 0}` });

  const [before, after] = state.words;
  find('#before').textContent = before;
  find('#after').textContent = after;
  put('#before', { transform: `translateY(${-state.turned * 46}px)`, opacity: `${Math.max(0, 1 - state.turned * 2)}` });
  put('#after', { transform: `translateY(${(1 - state.turned) * 46}px)`, opacity: `${Math.max(0, state.turned * 2 - 1)}` });

  find('#big h1').textContent = state.big;
  put('#big', { transform: `translateY(${(1 - state.bigShown) * 40}px)`, opacity: `${state.bigShown}` });
  put('#end', { transform: `translateY(${(1 - state.endShown) * 40}px)`, opacity: `${state.endShown}` });
  put('#object', { visibility: state.scene ? 'visible' : 'hidden' });
  if (state.scene) (window as unknown as { draw: (scene: object) => void }).draw(state.scene);
}
