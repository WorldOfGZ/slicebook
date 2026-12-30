import type { Place, WaitingFile } from '@/api/client';

/** What a list can say of a file that waits: nothing yet, a project of its own, or a place. */
export const NOWHERE = '';
export const NEW = 'new';
export const keyOf = ({ project_id, file_id }: Pick<Place, 'project_id'> & Partial<Place>) =>
  [project_id, file_id].filter(Boolean).join('/');

/**
 * What its name leads to, unless it leads to several places: people choose then.
 * So they do for the project of someone else: that person chose its names, and would read the file.
 */
export function likely({ places }: WaitingFile): string {
  const [first, second] = places;
  if (!first) return NEW;
  return second || !first.mine ? NOWHERE : keyOf(first);
}

/** What the server is told of a choice. */
export function toSend(choice: string): { project_id?: string; file_id?: string } {
  if (choice === NEW) return {};
  const [project_id, file_id] = choice.split('/');
  return { project_id, file_id };
}
