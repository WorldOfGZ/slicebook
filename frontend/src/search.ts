import { useI18n } from 'vue-i18n';

import { api, type SearchHit, unwrap } from '@/api/client';

/** Looks everywhere at once: projects, files, notes and links. */
export const find = (q: string): Promise<SearchHit[]> =>
  unwrap(api.GET('/api/v1/search', { params: { query: { q } } }));

export const addressOf = ({ project_id, file_id }: SearchHit) => ({
  path: `/projects/${project_id}`,
  query: file_id ? { file: file_id } : {},
});

/** Says what a result is, and where it is. */
export function useDescription(): (hit: SearchHit) => string {
  const { t } = useI18n();
  return ({ kind, project }) =>
    kind === 'project' ? t('search.project') : t('search.in', { kind: t(`search.${kind}`), project });
}
