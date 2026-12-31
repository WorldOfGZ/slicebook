# Publish a version

For the maintainer. A tag does the rest: `.github/workflows/release.yml` builds the image for amd64 and arm64, tries both,
publishes them on `ghcr.io`, writes the GitHub release from `CHANGELOG.md`, opens a discussion about it in the
**Announcements** category, which must keep that name, and opens a pull request that files the changelog.

## Each time

1. CI, End to end and Security are green on `main`. They run on each push there, except End to end when only texts
   changed, such as the pull request that files the changelog. The tag always runs it. End to end also fills an instance of every
   published version, updates it, and compares what it says before and after (`scripts/check_update.py`). It also sends it the real
   files of `backend/tests/fixtures`: none may say less once it is read again. A change that is made on purpose is written there, with its reason.
2. `CHANGELOG.md` says what changed under `[Unreleased]`. What has to be done before the update is under
   `### Breaking changes`: people read it first. The release and the discussion show the first sentence of each feature, the rest
   opens with a click, and up to four pictures that came into `docs/` since the version before. To read them first:
   `python scripts/release_notes.py 0.1.0`.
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

## The films

`npm run video`, in `e2e/`, films Slicebook in English and in French, for the site: two films without sound, in `e2e/video/out/`, which is not
versioned. It takes about ten minutes, Docker, and the packages of `frontend/`. A graphics card makes it faster.

| Film | Lasts | What it tells | Its story |
| --- | --- | --- | --- |
| `project-en.mp4`, `project-fr.mp4` | 45 s | A whole project: what it takes, what is done, the object, and the day it is made again | `e2e/video/project.ts` |
| `reprint-en.mp4`, `reprint-fr.mp4` | 35 s | A part breaks, and is printed again | `e2e/video/reprint.ts` |

The application is the real one, with the [examples](../examples/README.md), and time only goes on when a picture is taken: the films are smooth on
any computer, and the same every time. When a screen changes, film it again. What they say is in `e2e/video/words.ts`, and the object that comes apart,
grows and breaks in `e2e/video/object.js`, which also draws the banner of the README. For a quick draft of one film in one language:

```bash
KEEP=1 FILM=project ONLY=en FPS=5 npm run video     # leaves the instance there
AGAIN=1 FILM=project ONLY=en FPS=5 npm run video    # goes on with it, in half a minute
docker rm --force --volumes slicebook-screenshots
```

The site lets browsers keep a film for a month: give the file another name when what it tells changes.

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
