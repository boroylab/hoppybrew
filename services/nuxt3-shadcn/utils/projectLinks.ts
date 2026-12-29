/**
 * Links to the HoppyBrew project itself (#357): website, source, licence and the
 * donation page. Plain URLs only -- the app loads nothing from these sites;
 * they open only when the brewer clicks them.
 */
export const PROJECT_LINKS = {
  website: 'https://hoppybrew.eu',
  source: 'https://github.com/boroylab/hoppybrew',
  /** Donations: once (manual renewal) or weekly, monthly or yearly. */
  liberapay: 'https://liberapay.com/asbjorn',
  /** The README's "Try it with demo data" section. */
  demoData: 'https://github.com/boroylab/hoppybrew#try-it-with-demo-data',
} as const

/**
 * Where the source of the running version is: the commit the image was built
 * from when the build knows it, otherwise the tag of the version. Whoever runs
 * the app can then read exactly the code they are running. With `file`, the
 * address of that file in the same version.
 */
export function sourceOf(version: string, commit = '', file = ''): string {
  const exact = /^[0-9a-f]{7,40}$/i.test(commit) ? commit : `v${version}`
  return `${PROJECT_LINKS.source}/${file ? 'blob' : 'tree'}/${exact}${file ? `/${file}` : ''}`
}
