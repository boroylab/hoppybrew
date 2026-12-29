// Adds scripts/notification-click.js to the generated service worker. The build
// of the worker has no option for a script of our own (`importScripts` is gone),
// so `yarn generate` runs this after Nuxt. No worker is an error, not a shrug:
// without this line a tap on a brew-day alarm does nothing.
import { appendFileSync, readFileSync } from 'node:fs'

const worker = new URL('../.output/public/sw.js', import.meta.url)
const extra = readFileSync(new URL('./notification-click.js', import.meta.url), 'utf8')
if (!readFileSync(worker, 'utf8').includes('notificationclick')) appendFileSync(worker, `\n;${extra}`)
