import { joinURL } from 'ufo'

/** A file in public/, with the site's base URL in front. */
export function asset(path: string): string {
  return joinURL(useRuntimeConfig().app.baseURL, path)
}
