import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import type { FilamentLook } from '@/api/client';
import SpoolPicture from '@/components/SpoolPicture.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import { barOf, colorsOf, isDrawn, swatchOf } from '@/looks';
import { type Mark, marksOf, PLACE } from '@/turns';

const look = (more: Partial<FilamentLook> = {}): FilamentLook => ({ colors: [], side_by_side: false, finishes: [], ...more });
const PLAIN = { color: '#afc33c', look: null };
const RAINBOW = { color: '#fcb8c6', look: look({ colors: ['#fcb8c6', '#fcda94', '#a5d4ca', '#fab293'] }) };
const DUAL = { color: '#2b6ef1', look: look({ colors: ['#2b6ef1', '#080a0d'], side_by_side: true }) };

describe('the colours of a filament', () => {
  it('are one, or several', () => {
    expect(colorsOf(PLAIN)).toEqual(['#afc33c']);
    expect(colorsOf({ color: null })).toEqual(['#e4e7e8']);
    expect(colorsOf(RAINBOW)).toHaveLength(4);
    // Black would hide the shape of the spool, in the second place too.
    expect(colorsOf(DUAL)).toEqual(['#2b6ef1', '#3b3b3b']);
  });

  it('fill a swatch', () => {
    expect([swatchOf(PLAIN), swatchOf({ color: null }), swatchOf({ color: '' })]).toEqual(['#afc33c', 'none', 'none']);
    // A finish does not show on so little.
    expect(swatchOf({ color: '#afc33c', look: look({ finishes: ['silk'] }) })).toBe('#afc33c');
    expect(swatchOf(RAINBOW)).toBe('linear-gradient(90deg, #fcb8c6, #fcda94, #a5d4ca, #fab293)');
    expect(swatchOf(DUAL)).toBe('linear-gradient(90deg, #2b6ef1 0% 50%, #080a0d 50% 100%)');
  });

  it('fill a bar', () => {
    expect([barOf(PLAIN), barOf({ color: null })]).toEqual(['#afc33c', '#e4e7e8']);
    expect(barOf(RAINBOW)).toBe('linear-gradient(90deg, #fcb8c6, #fcda94, #a5d4ca, #fab293)');
    expect(barOf(DUAL)).toBe('repeating-linear-gradient(90deg, #2b6ef1 0px 6px, #3b3b3b 6px 12px)');
  });

  it('are shown by a swatch of the interface', () => {
    const style = (one: { color: string | null; look?: FilamentLook | null }) =>
      mount(UiSwatch, { props: one }).attributes('style');
    expect(style({ color: '#ff0000' })).toBe('background: rgb(255, 0, 0);');
    expect(style(RAINBOW)).toContain('linear-gradient');
  });
});

/** Where a disc is, and how large: "Mx ya r r ..." starts at its left. */
function disc({ d }: Mark): { x: number; y: number; r: number } {
  const [, left, y, r] = (/^M(-?[\d.]+) (-?[\d.]+)a([\d.]+) /.exec(d) ?? []).map(Number) as [number, number, number, number];
  return { x: left + r, y, r };
}
const discs = (marks: Mark[]) => marks.filter(({ d }) => d.includes(' 0 1 0 '));

describe('the turns of a spool', () => {
  it('are drawn when one colour does not say it all', () => {
    expect([isDrawn(PLAIN), isDrawn({ color: '#fff000' }), isDrawn(RAINBOW)]).toEqual([false, false, true]);
    const alone = (finish: FilamentLook['finishes'][number]) => isDrawn({ color: '#fff000', look: look({ finishes: [finish] }) });
    expect([alone('silk'), alone('glossy'), alone('sparkle'), alone('marble')]).toEqual([true, true, true, true]);
    // Every spool looks matte. The two others change the light, not the drawing.
    expect([alone('matte'), alone('translucent'), alone('glow')]).toEqual([false, false, false]);
  });

  it('melt into each other when one colour comes after the other', () => {
    const marks = marksOf(RAINBOW, 1);
    expect(marks).toHaveLength(24 + 36);
    expect(new Set(marks.map(({ fill }) => fill)).size).toBeGreaterThan(20);
    expect(marks.every(({ fill }) => /^rgb\(\d+ \d+ \d+\)$/.test(fill ?? ''))).toBe(true);
    // Each colour has its place somewhere, unmixed.
    for (const color of ['252 184 198', '252 218 148', '165 212 202', '250 178 147']) {
      expect(marks.map(({ fill }) => fill)).toContain(`rgb(${color})`);
    }
  });

  it('are striped when the colours are side by side', () => {
    const marks = marksOf(DUAL, 1);
    expect(marks.map(({ fill }) => fill)).toEqual(Array.from({ length: 9 }, () => ['#2b6ef1', '#3b3b3b']).flat());
    // Few turns are left: their stripes stay as large.
    expect(marksOf(DUAL, 0.1)).toHaveLength(2 * 5 + 2 * 2);
  });

  it('go from the back to the front, then from the last one to the first', () => {
    const all = marksOf(DUAL, 1).map(disc);
    const [outside, side] = [all.slice(0, 10), all.slice(10)];
    expect(outside.every(({ r }) => r === 92)).toBe(true);
    expect(outside.map(({ x }) => x)).toEqual(outside.map(({ x }) => x).toSorted((a, b) => b - a));
    expect(side.every(({ x, y }) => x === 0 && y === 0)).toBe(true);
    expect(side.map(({ r }) => r)).toEqual(side.map(({ r }) => r).toSorted((a, b) => b - a));
    expect(side.at(-1)?.r).toBeGreaterThan(40);
    // The weight goes with the section: at half of it, the radius is far from the middle.
    expect(Math.max(...marksOf(DUAL, 0.5).map((one) => disc(one).r))).toBeCloseTo(70.94, 1);
  });

  it('shine when they are of silk, a little less when they are glossy', () => {
    const shine = (finish: 'silk' | 'glossy') =>
      marksOf({ color: '#c8202a', look: look({ finishes: [finish] }) }, 1).filter(({ opacity }) => opacity);
    expect(shine('silk')).toHaveLength(32);
    expect(shine('silk').every(({ fill }) => fill === '#fff')).toBe(true);
    expect(shine('silk')[0]?.opacity).toBeGreaterThan(shine('glossy')[0]?.opacity ?? 1);
    // A single colour covers what is drawn on the outside, on the side that faces us.
    expect(discs(marksOf({ color: '#c8202a', look: look({ finishes: ['silk'] }) }, 1))).toHaveLength(1);
  });

  it('have their flecks and their stains always in the same place', () => {
    const grains = (finish: 'sparkle' | 'marble', share = 1) =>
      marksOf({ color: '#483d8b', look: look({ finishes: [finish] }) }, share).filter(({ stroke }) => stroke);
    expect(grains('sparkle')).toEqual(grains('sparkle'));
    expect(grains('sparkle').map(({ stroke }) => stroke)).toEqual(Array.from({ length: 6 }, () => '#fff'));
    const count = (marks: Mark[]) => marks.map(({ d }) => d.split('M').length - 1).reduce((sum, one) => sum + one);
    expect(count(grains('sparkle'))).toBeGreaterThan(count(grains('sparkle', 0.2)));
    // A fleck is a point, a stain runs a little.
    expect(grains('sparkle')[0]?.d).toMatch(/^M-?[\d.]+ -?[\d.]+h0M/);
    expect(grains('marble')[0]?.d).toMatch(/^M-?[\d.]+ -?[\d.]+(l-?[\d.]+ -?[\d.]+){3}M/);
  });

  it('are placed without anything that a browser cannot read', () => {
    expect(PLACE).toMatch(/^matrix\((-?[\d.]+ ){5}-?[\d.]+\)$/);
    const finishes: FilamentLook['finishes'] = ['silk', 'glossy', 'sparkle', 'marble'];
    for (const share of [0.1, 0.5, 1]) {
      for (const one of [RAINBOW, DUAL]) {
        const marks = marksOf({ ...one, look: { ...one.look, finishes } }, share);
        expect(marks.map(({ d }) => d).join()).not.toMatch(/NaN|undefined|Infinity|e-/);
      }
    }
  });
});

describe('the picture of a spool', () => {
  const draw = (one: { color: string | null; look?: FilamentLook | null }, left: number | null = 800) =>
    mount(SpoolPicture, { props: { spool: { ...one, left, full: 1000 } } });
  const filament = (picture: ReturnType<typeof draw>) => picture.get('.filament').attributes('style') ?? '';

  it('only has its colour when it is plain', () => {
    const picture = draw(PLAIN);
    expect(picture.find('svg').exists()).toBe(false);
    expect(filament(picture)).toContain('background: rgb(175, 195, 60)');
    expect(picture.get('img').attributes('src')).toContain('spool-8.webp');
    expect(filament(picture).match(/light-8\.webp/g)).toHaveLength(1);
  });

  it('has its turns otherwise', () => {
    const picture = draw(RAINBOW);
    expect(picture.findAll('svg path')).toHaveLength(60);
    expect(picture.get('svg').attributes('aria-hidden')).toBe('true');
    expect(picture.get('g').attributes('transform')).toBe(PLACE);
    // Nothing is left to draw on.
    expect(draw(RAINBOW, 0).find('.filament').exists()).toBe(false);
  });

  it('lets see through what is translucent', () => {
    const picture = draw({ color: '#009fa1', look: look({ finishes: ['translucent'] }) });
    expect(picture.get('img').attributes('src')).toContain('spool-0.webp');
    expect(picture.get('.filament').classes()).toContain('clear');
    expect(filament(picture)).toContain('light-8.webp');
  });

  it('has hardly any shade on what glows', () => {
    const picture = draw({ color: '#0762c8', look: look({ finishes: ['glow'] }) });
    expect(filament(picture).match(/light-8\.webp/g)).toHaveLength(3);
  });
});
