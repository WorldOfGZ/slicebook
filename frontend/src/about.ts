/** Where Slicebook lives, apart from this instance. Nothing goes there until someone clicks. */
const REPOSITORY = 'https://github.com/WorldOfGZ/slicebook';

export const LINKS = {
  source: REPOSITORY,
  license: `${REPOSITORY}/blob/main/LICENSE`,
  privacy: `${REPOSITORY}/blob/main/docs/PRIVACY.md`,
  issues: `${REPOSITORY}/issues/new/choose`,
  // The same ones as in .github/FUNDING.yml.
  sponsors: 'https://github.com/sponsors/WorldOfGZ',
  kofi: 'https://ko-fi.com/gloup',
} as const;

/** The form for a bug. The version is what people forget. */
export const bugIn = (version = ''): string =>
  `${REPOSITORY}/issues/new?template=bug.yml&version=${encodeURIComponent(version)}`;
