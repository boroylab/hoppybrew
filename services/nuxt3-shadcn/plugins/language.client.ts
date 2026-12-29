import { currentLanguage, shownFigure, tx } from '~/lib/translate'

/** What the build puts in the templates (i18n/templates.ts). */
export default defineNuxtPlugin((nuxtApp) => {
  nuxtApp.vueApp.config.globalProperties.$tx = tx
  nuxtApp.vueApp.config.globalProperties.$figure = (value: unknown) => shownFigure(unref(value))
  // A screen reader reads the page aloud in this language.
  useHead({ htmlAttrs: { lang: currentLanguage() } })
})
