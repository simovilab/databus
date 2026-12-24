# Documentation site

[Docus](https://docus.dev) (Nuxt) and nuxt-charts, generated as static files. The site
has its own domain, so it is served at `/` (`NUXT_APP_BASE_URL` changes it,
`NUXT_SITE_URL` names the public address). Run here:

```bash
pnpm install
pnpm dev                        # edit with live reload
pnpm generate && pnpm check     # build, then check links, old URLs, charts and facts
pnpm preview                    # serve the build
pnpm typecheck
```

Production serves `.output/public` with nginx (`compose.prod.yml`). For another base
path, give it to every command: `NUXT_APP_BASE_URL=/databus-docs/ pnpm generate`.

## To change something

| To change | Edit | Then run |
|---|---|---|
| Text | `content/<section>/<page>.md` | `pnpm generate && pnpm check` |
| A number or shared fact | `vars` in `media/media.yaml` | the same, and rebuild media |
| A chart | `charts/<id>.json` (new: add `::metric-bars{id="<id>"}` to a page) | the same |
| A diagram | `media/diagrams/<id>.yaml` | rebuild media, then the build |
| A slide | `media/decks/<id>.yaml` | the same |
| A video scene | `media/videos/<id>.yaml` | the same |
| The menu | file and folder number prefixes, `.navigation.yml`, page `title` | the build |
| Name, mark, repository | `app/app.config.ts` | the build |
| A moved page's old address | `redirects.json` and `old-urls.json` | the build |

Rebuild media with `node $KIT/bin/media.mjs build docs/media` from the repository root
([media/README.md](media/README.md)); it writes `public/media/`.

**Shared facts** live only in `vars`: write `{{ feed_seconds }}` in a page and
`"var:feed_seconds"` in a chart file (`{{ name }}` inside its sentences). Code samples are
left alone. An unknown name fails the build; `pnpm check` fails on a value typed by hand.

The setup is shared with the StopTimes docs: keep `app/`, `modules/`, `scripts/` and the
configs the same in both, so a fix can be copied across. `patches/` makes nuxt-charts
print units on bar values; re-check it when upgrading.
