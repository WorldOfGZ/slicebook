import type { ObjectPicture, Plate, Print, Project, ProjectFile, Version } from '@/api/client';
import type { FilePhoto } from '@/components/ProjectPicture.vue';
import { formatOf } from '@/three/read';
import type { Source } from '@/three/worker';

/** A version with the file it belongs to. */
export interface Chosen {
  file: ProjectFile;
  version: Version;
}

/** The good version of a file, or the last one until someone chooses. */
export const currentOf = ({ versions, good }: ProjectFile): Version | undefined =>
  versions.find(({ number }) => number === good) ?? versions.at(-1);

export const contentOf = (project: Project, { file, version }: Chosen) =>
  `/api/v1/projects/${project.id}/files/${file.id}/versions/${version.number}/content`;

/** Where the light copy of a plate is, or goes. 0 is the whole object. */
const lightOf = (project: Project, { file, version }: Chosen, plate = 0) =>
  `/api/v1/projects/${project.id}/files/${file.id}/versions/${version.number}/light?plate=${plate}`;

/** What the viewer needs to show a version, or nothing if it has no shape to show. */
export function sourceOf(project: Project, chosen: Chosen, plate?: number): Source | undefined {
  const format = formatOf(chosen.file.name);
  if (!format) return undefined;
  const light = chosen.version.light.includes(plate ?? 0) ? lightOf(project, chosen, plate) : undefined;
  const { number, side } = chosen.version;
  return { url: contentOf(project, chosen), format, plate, light, number, side };
}

/** The picture of a version: its object, or one of its plates. */
export function pictureOf({ file, version }: Chosen, plate?: number): ObjectPicture | undefined {
  const at = { file_id: file.id, number: version.number };
  if (version.picture && !plate) return { ...at, plate: null, picture: version.picture };
  const plates = version.details?.plates ?? [];
  const drawn = plates.find((one) => one.picture && (!plate || one.number === plate));
  return drawn && { ...at, plate: drawn.number, picture: null };
}

/** What can stand for a project in lists. */
export interface StandIn {
  id: string;
  name: string;
  object?: ObjectPicture;
  photoId?: string;
  framing?: number;
}

/**
 * Objects, plates, then photos: the first one with a picture stands for the project until someone
 * chooses. A file that nobody looked at yet has no picture, and gets it once it is opened.
 */
export function standIns(project: Project): StandIn[] {
  const files = project.files.map((file) => ({
    id: file.id,
    name: file.name,
    object: [currentOf(file) ?? [], file.versions.toReversed()]
      .flat()
      .map((version) => pictureOf({ file, version }))
      .find((picture) => picture),
    shape: !!formatOf(file.name),
  }));
  return [
    ...files.filter(({ object, shape }) => (object ? !object.plate : shape)),
    ...files.filter(({ object }) => object?.plate),
  ]
    .map(({ id, name, object }): StandIn => ({ id, name, object }))
    .concat(project.photos.map(({ id, caption, framing }) => ({ id, name: caption, photoId: id, framing })));
}

/** The photos that the author of a model put in its file, the last version that has some. */
export function photosIn(file: ProjectFile): FilePhoto[] {
  const version = file.versions.findLast(({ details }) => details?.photos);
  return Array.from({ length: version?.details?.photos ?? 0 }, (_, index) => ({
    file_id: file.id,
    number: version?.number ?? 0,
    photo: index + 1,
  }));
}

/** The versions before this one, the last one first. */
export const olderThan = ({ file, version }: Chosen): Version[] =>
  file.versions.slice(0, file.versions.indexOf(version)).toReversed();

/** What a version is compared with: the older one that someone picked, or else the one just before. */
export function before(chosen: Chosen, picked?: number): Version | undefined {
  const older = olderThan(chosen);
  return older.find(({ number }) => number === picked) ?? older[0];
}

const total = (plates: Plate[], of: 'seconds' | 'grams') =>
  plates.reduce((sum, plate) => sum + (plate[of] ?? 0), 0);

/** Time and weight of every plate together. */
export function totals(version: Version): { seconds: number; grams: number } {
  const plates = version.details?.plates ?? [];
  return { seconds: total(plates, 'seconds'), grams: total(plates, 'grams') };
}

/** The prints of a version, the last one first. */
export const printsOf = (project: Project, { file, version }: Chosen): Print[] =>
  project.prints
    .filter(({ version: of }) => of?.file_id === file.id && of.number === version.number)
    .toReversed();

/** The plate that a print is about. Among several, only when the print names it. */
export const plateOf = (plates: Plate[], print: Print): Plate | undefined =>
  plates.length > 1 ? plates.find(({ number }) => number === print.plate) : plates[0];

/** A version of the project, to follow what a plate was made from. */
export function find(project: Project, fileId: string, number: number): Chosen | undefined {
  const file = project.files.find(({ id }) => id === fileId);
  const version = file?.versions.find((one) => one.number === number);
  return file && version && { file, version };
}

/** What a print was made of, while it is there. */
export const printed = (project: Project, { version }: Print): Chosen | undefined =>
  version ? find(project, version.file_id, version.number) : undefined;

/** The picture of it: its plate, or else the version. */
export function objectOf(project: Project, print: Print): ObjectPicture | undefined {
  const of = printed(project, print);
  return of && (pictureOf(of, print.plate ?? undefined) ?? pictureOf(of));
}

/** Names a version in a list to choose from. */
export const keyOf = ({ file, version }: Chosen) => `${file.id}/${version.number}`;

/** Every version, to say which one was printed. Sliced files first: a printer receives them. */
export function versionsOf(project: Project): Chosen[] {
  const sliced = ({ file }: Chosen) => Number(file.role !== 'sliced');
  return project.files
    .flatMap((file) => file.versions.toReversed().map((version) => ({ file, version })))
    .sort((a, b) => sliced(a) - sliced(b));
}

/** The files that another one can come from. */
export const originsOf = (project: Project, file: ProjectFile) =>
  project.files.filter(({ id, role }) => id !== file.id && (file.role === 'sliced' ? role !== 'sliced' : role === 'source'));

/** What a version was made from. */
export const madeOf = (project: Project, { version }: Chosen): Chosen[] =>
  version.sources.flatMap(({ file_id, number }) => find(project, file_id, number) ?? []);

/** The files that were made from a version. */
export function madeFrom(project: Project, { file, version }: Chosen): Chosen[] {
  return project.files.flatMap((other) =>
    other.versions
      .filter(({ sources }) =>
        sources.some(({ file_id, number }) => file_id === file.id && number === version.number),
      )
      .map((one) => ({ file: other, version: one })),
  );
}
