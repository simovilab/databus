// Project identity. The second repository changes this file, not the components.
export default defineAppConfig({
  // mark: a small image in public/ shown before the name.
  header: { title: 'Databús', mark: 'mark.svg' },
  seo: { titleTemplate: '%s - Databús', title: 'Databús' },
  github: {
    url: 'https://github.com/simovilab/databus',
    branch: 'main',
    rootDir: 'docs'
  },
  ui: {
    colors: { primary: 'brand', neutral: 'zinc' }
  }
})
