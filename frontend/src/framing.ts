import type { Photo } from '@/api/client';

/** The shape of small pictures. Those of the print journal are square, and stay centred. */
const SHAPE = 4 / 3;
/** A photo of nearly that shape loses nothing that is worth a setting. */
const NEARLY = 0.97;

/** Until someone moves it. */
export const CENTRED = 50;

type Size = Pick<Photo, 'width' | 'height'>;

/** What small pictures keep of a photo: the part of its height if it stands upright, or its width. */
export function cut({ width, height }: Size): { upright: boolean; share: number } {
  const ratio = width / height;
  return { upright: ratio < SHAPE, share: Math.min(ratio / SHAPE, SHAPE / ratio) };
}

/** Whether there is something to choose. */
export const isCut = (photo: Size) => cut(photo).share < NEARLY;

/** Shows the same part of a photo everywhere. Only the side that is cut follows it. */
export const framed = (framing = CENTRED) => ({ objectPosition: `${framing}% ${framing}%` });
