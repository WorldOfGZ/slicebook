import { describe, expect, it } from 'vitest';

import css from '@/styles/tokens.css?raw';

/** The value of a colour token in a theme. */
function colour(name: string, theme: 'light' | 'dark'): string {
  const value = new RegExp(`--${name}: ([^;]+);`).exec(css)?.[1] ?? '';
  const [light, dark] = value.match(/#[0-9a-f]{6}/g) ?? [];
  const found = theme === 'dark' ? (dark ?? light) : light;
  if (!found) throw new Error(`no colour for --${name}`);
  return found;
}

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((at) => {
    const channel = parseInt(hex.slice(at, at + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [high = 0, low = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

describe.each(['light', 'dark'] as const)('contrasts of the %s theme', (theme) => {
  const ratio = (a: string, b: string) => contrast(colour(a, theme), colour(b, theme));

  it.each(['surface-page', 'surface-raised'])('keeps text readable on %s', (surface) => {
    for (const text of ['text', 'text-muted', 'success', 'warning', 'danger']) {
      expect(ratio(text, surface), text).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('keeps buttons readable, at rest and under the pointer', () => {
    expect(ratio('on-action', 'action')).toBeGreaterThanOrEqual(4.5);
    expect(ratio('on-action', 'action-hover')).toBeGreaterThanOrEqual(4.5);
    expect(ratio('on-danger', 'danger')).toBeGreaterThanOrEqual(4.5);
    expect(ratio('on-danger', 'danger-hover')).toBeGreaterThanOrEqual(4.5);
    expect(ratio('text', 'surface-hover')).toBeGreaterThanOrEqual(4.5);
  });

  it.each(['surface-page', 'surface-raised'])('keeps outlines and changes visible on %s', (surface) => {
    expect(ratio('line-control', surface)).toBeGreaterThanOrEqual(3);
  });

  it('keeps the red of a change visible on the stage', () => {
    expect(ratio('change', 'surface-page')).toBeGreaterThanOrEqual(3);
  });
});
