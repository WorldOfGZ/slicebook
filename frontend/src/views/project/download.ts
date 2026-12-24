import { api, type Project, unwrap } from '@/api/client';
import { drop, follow } from '@/browser';

import { type Chosen, contentOf } from './files';

/**
 * The server is asked before the browser goes there: a browser shows an error as it comes, in the
 * place of the page. One byte is enough to know, and the whole may weigh hundreds of megabytes.
 */
const QUESTION = { parseAs: 'stream', headers: { Range: 'bytes=0-0' } } as const;

/** Download a version, or say why not. */
export async function downloadVersion(project: Project, chosen: Chosen): Promise<void> {
  const path = { project_id: project.id, file_id: chosen.file.id, number: chosen.version.number };
  const answer = await unwrap(
    api.GET('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/content', { params: { path }, ...QUESTION }),
  );
  drop(answer);
  follow(contentOf(project, chosen));
}

/** Download a whole project, or say why not. The browser saves the archive while the server writes it. */
export async function downloadProject(id: string): Promise<void> {
  const answer = await unwrap(
    api.GET('/api/v1/projects/{project_id}/export', { params: { path: { project_id: id } }, ...QUESTION }),
  );
  drop(answer);
  follow(`/api/v1/projects/${id}/export`);
}
