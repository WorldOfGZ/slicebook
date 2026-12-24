# Publish a version

For the maintainer. A tag does the rest: `.github/workflows/release.yml` builds the image for amd64 and arm64, tries both,
publishes them on `ghcr.io`, writes the GitHub release from `CHANGELOG.md`, opens a discussion about it in the
**Announcements** category, which must keep that name, and opens a pull request that files the changelog.

## Each time

1. CI, End to end and Security are green on `main`. They run on each push there.
2. `CHANGELOG.md` says what changed under `[Unreleased]`. What has to be done before the update is under
   `### Breaking changes`: people read it first.
3. After a visible change, the pictures of the documentation are taken again: `npm run screenshots` in `e2e/`.
4. Write the new number in `VERSION`, commit, push, then, with that number:

   ```bash
   git tag v0.1.0 && git push origin v0.1.0
   ```

5. Merge the pull request that files the changelog.

The tag runs End to end and Security again, and nothing is published if one of them fails: a flaw may have been found in
a dependency since the last push. Correct it on `main`, then put the tag on the new commit:

```bash
git push --delete origin v0.1.0 && git tag -d v0.1.0
git tag v0.1.0 && git push origin v0.1.0
```

**Which number.** Slicebook stays in 0.x until it is stable and tried enough. Until then, `0.1.1` only fixes, and `0.2.0`
brings something new or asks for something to be done. The image gets the tags `latest`, `0.1` and `0.1.1`. A tag for the
first number alone comes with 1.0.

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
