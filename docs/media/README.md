# Diagrams, infographics, slides and videos

The sources are the YAML files here. The outputs go to `../content/assets/media/`.
The builder is `simovi-media-kit`; its README lists every key.
Run these from the repository root, with the kit folder next to this repository.

```sh
kit=../simovi-media-kit/bin/media.mjs
node $kit check   docs/media            # validate
node $kit build   docs/media            # rebuild what changed
node $kit preview docs/media system     # look at one piece
node $kit sheet   docs/media databus-intro   # all slides or scenes at once
```

## Change something

- A word: edit the YAML that holds it (`diagrams/`, `infographics/`, `decks/`, `videos/`), then build.
- A number: edit `vars:` in `media.yaml`. Each one names the source file to check first.
  Text uses it as `{{name}}`.
- A scene: edit, add or move an entry under `scenes:` in the video's YAML. `say` is the
  narration and caption. `seconds` sets the length.
- A video: add `videos/<id>.yaml`, build, then add it to `../content/watch.md`.
  Keep it under 5 MB.

After a build, update the durations in `../content/watch.md`, then check the site from `docs/`:

```sh
zensical build --clean --strict
```

Look at what you changed before you commit it. `.cache/` is ignored by git.
