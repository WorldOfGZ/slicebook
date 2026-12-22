# Publish a version

For the maintainer. A tag does the rest: `.github/workflows/release.yml` builds the image for amd64 and arm64, tries both,
publishes them on `ghcr.io`, writes the GitHub release from `CHANGELOG.md`, and opens a pull request that files the
changelog.

## Each time

1. CI is green on `main`, and the end-to-end tests too: **Actions > End to end > Run workflow**.
2. `CHANGELOG.md` says what changed under `[Unreleased]`. What has to be done before the update is under
   `### Breaking changes`: people read it first.
3. After a visible change, the pictures of the documentation are taken again: `npm run screenshots` in `e2e/`.
4. Write the new number in `VERSION`, commit, push, then:

   ```bash
   git tag v1.0.0 && git push origin v1.0.0
   ```

5. Merge the pull request that files the changelog.

The tag must say the same number as `VERSION`, or the workflow stops at once. Instances whose administrator said yes tell
them about the new version within a day.

## The first time

- **Let the workflow open pull requests.** It cannot by default. In **Settings > Actions > General > Workflow
  permissions**, tick **Allow GitHub Actions to create and approve pull requests**.
- **Make the image public.** GitHub keeps a new image private, even in a public repository, and nobody else could
  install it. Once the first tag is published, open the package from the page of the repository, then **Package settings >
  Danger Zone > Change visibility > Public**. This cannot be undone.
- Give links to the repository a picture: **Settings > General > Social preview > Edit > Upload an image**, with
  `.github/social-preview.png`. The script of the pictures makes it, and GitHub only takes it by hand.
- Check the image like anyone would, without being signed in to `ghcr.io`:

  ```bash
  docker logout ghcr.io && docker pull ghcr.io/worldofgz/slicebook:latest
  ```
