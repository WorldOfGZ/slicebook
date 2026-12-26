import { api, type Project, unwrap } from '@/api/client';
import { follow } from '@/browser';
import type { Chosen } from '@/views/project/files';

/**
 * Slicers that can fetch a file by themselves, as their source code said in December 2026
 * (docs/adr/0022). PrusaSlicer is not one of them: it only accepts two sites.
 */
export interface Slicer {
  id: string;
  name: string;
  /** How it signs the files that it writes. */
  signs: RegExp;
  opens: RegExp;
  /** It asks whether the site is trusted, since it only knows its own. */
  asks?: boolean;
  link: (address: string) => string;
}

const MESHES = /\.(3mf|stl|obj|step|stp)$/i;
const PROJECTS = /\.3mf$/i;
const open = (scheme: string) => (address: string) =>
  `${scheme}://open?file=${encodeURIComponent(address)}`;

export const SLICERS: readonly Slicer[] = [
  { id: 'snapmaker-orca', name: 'Snapmaker Orca', signs: /snapmaker/i, opens: MESHES, link: open('snapmaker-orca') },
  { id: 'orcaslicer', name: 'OrcaSlicer', signs: /^orca/i, opens: MESHES, link: open('orcaslicer') },
  {
    id: 'bambu-studio', name: 'Bambu Studio', signs: /^bambu/i, opens: PROJECTS, asks: true,
    // On a Mac, it only registers this other one.
    link: (address) =>
      /Mac/.test(navigator.userAgent)
        ? `bambustudioopen://${encodeURIComponent(address)}`
        : open('bambustudio')(address),
  },
  { id: 'cura', name: 'Cura', signs: /cura/i, opens: /^(?!.*\.gcode\.3mf$).*\.(3mf|stl|obj)$/i, link: open('cura') },
  { id: 'elegoo-slicer', name: 'ElegooSlicer', signs: /elegoo/i, opens: PROJECTS, link: open('elegooslicer') },
  { id: 'qidi-studio', name: 'QIDI Studio', signs: /qidi/i, opens: PROJECTS, asks: true, link: open('qidistudio') },
];

/**
 * Slicers that can send here what they slice, as their source code said in December 2026
 * (docs/adr/0044). Each step repeats the words that the slicer itself shows.
 */
export interface Sender {
  id: string;
  name: string;
  /** The kind of printer to choose in it. */
  host: string;
  /** Where its settings are: those of PrusaSlicer are elsewhere. */
  steps: 'orca' | 'prusa';
  /** Its own names for the same buttons. */
  says: 'orca' | 'bambu' | 'prusa';
  /** With some printers, it hides these settings. */
  limit?: 'orca' | 'snapmaker' | 'bambu';
}

export const SENDERS: readonly [Sender, ...Sender[]] = [
  { id: 'orcaslicer', name: 'OrcaSlicer', host: 'Octo/Klipper', steps: 'orca', says: 'orca', limit: 'orca' },
  { id: 'prusaslicer', name: 'PrusaSlicer', host: 'OctoPrint', steps: 'prusa', says: 'prusa' },
  { id: 'snapmaker-orca', name: 'Snapmaker Orca', host: 'Octo/Klipper', steps: 'orca', says: 'orca', limit: 'snapmaker' },
  { id: 'bambu-studio', name: 'Bambu Studio', host: 'OctoPrint', steps: 'orca', says: 'bambu', limit: 'bambu' },
];

/** Slicers are programs for computers. An iPad says that it is a Mac, but a Mac has no touch screen. */
export function hasSlicers(browser: Pick<Navigator, 'userAgent' | 'maxTouchPoints'> = navigator): boolean {
  const { userAgent, maxTouchPoints } = browser;
  if (/Android|iPhone|iPad|iPod|Mobile/i.test(userAgent)) return false;
  return !(/Mac/.test(userAgent) && maxTouchPoints > 1);
}

/** Whether a slicer could open a file. One that is sliced already goes to a printer. */
export const canOpen = (name: string) => SLICERS.some(({ opens }) => opens.test(name));

/** The slicers of this computer that open a file: first the one that wrote it, then the last used. */
export function fitting({ file, version }: Chosen, own: readonly string[]): Slicer[] {
  const writer = version.details?.slicer ?? '';
  const found = own.flatMap((id) => SLICERS.filter((one) => one.id === id && one.opens.test(file.name)));
  return found.sort((a, b) => Number(b.signs.test(writer)) - Number(a.signs.test(writer)));
}

/** The slicer that wrote a file, to propose it to who has not chosen any. */
export const writerOf = ({ version }: Chosen) =>
  SLICERS.find(({ signs }) => signs.test(version.details?.slicer ?? ''));

/**
 * Give a version to a slicer: it comes to fetch it at an address that works for a few minutes. The
 * address is the one in use, which is also the one that this computer reaches.
 */
export async function openIn(slicer: Slicer, project: Project, { file, version }: Chosen): Promise<void> {
  const { path } = await unwrap(
    api.POST('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/handover', {
      params: { path: { project_id: project.id, file_id: file.id, number: version.number } },
    }),
  );
  follow(slicer.link(`${window.location.origin}${path}`));
}
