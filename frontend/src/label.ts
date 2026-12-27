import type { RouteLocationRaw } from 'vue-router';

/** Labels to stick on a box or on an object, in mm. */
export const LABELS = {
  small: { width: 50, height: 30, margin: 2 },
  wide: { width: 62, height: 29, margin: 2 },
  // Of a sheet without margins, where printers leave a few millimetres white.
  sheet: { width: 70, height: 37, margin: 4.5 },
} as const;
export type LabelFormat = keyof typeof LABELS;
export const LABEL_FORMATS = Object.keys(LABELS) as LabelFormat[];

/** The labels of an A4 sheet. */
export const SHEET = { across: 3, down: 8 } as const;
export const PLACES = SHEET.across * SHEET.down;

/** A shorter address has a code with larger dots, which an old phone reads from further away. */
const packed = (id: string) =>
  btoa(String.fromCharCode(...(id.replaceAll('-', '').match(/../g) ?? []).map((pair) => parseInt(pair, 16))))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replaceAll('=', '');

function unpacked(text: string): string | undefined {
  try {
    const bytes = atob(text.replaceAll('-', '+').replaceAll('_', '/'));
    const digits = Array.from(bytes, (one) => one.charCodeAt(0).toString(16).padStart(2, '0')).join('');
    return digits.length === 32 ? digits.replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-') : undefined;
  } catch {
    return undefined;
  }
}

/** The version to print again, and its plate when it has several: "3", "3.2". */
export const placeOf = (number: number, plate?: number | null) => [number, plate].filter(Boolean).join('.');

/** What the code of a label holds. It says nothing of what it leads to. */
export const addressOf = (base: string, project: string, file: string, place: string) =>
  `${base}/p/${packed(project)}/${packed(file)}/${place}`;

/** Where it leads: to the window that prints again. */
export function leadsTo(params: Record<string, string | string[]>): RouteLocationRaw {
  const [project, file] = [params.project, params.file].map((one) => unpacked(String(one)));
  // As any other address that leads nowhere.
  if (!project || !file) return { path: '/unknown' };
  return { path: `/projects/${project}`, query: { file, print: String(params.place) } };
}

/** What the code of a sheet holds (views/project/SheetPaper.vue), and where it leads. */
export const sheetAddressOf = (base: string, project: string) => `${base}/b/${packed(project)}`;
export function leadsToSheet(params: Record<string, string | string[]>): RouteLocationRaw {
  const project = unpacked(String(params.project));
  return { path: project ? `/projects/${project}/sheet` : '/unknown' };
}

/** Whether an address only means something on the computer that shows it. */
export const isLocal = (address: string) => /^(localhost|127\.[\d.]+|\[::1\])$/.test(new URL(address).hostname);
