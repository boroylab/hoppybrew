// Part of the service worker (scripts/add-notification-click.mjs puts it there):
// a tap on a brew-day alarm brings back the page that rang, or opens it (#431).
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = event.notification.data?.url ?? '/'
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((pages) => {
      const page = pages.find((one) => one.url === url)
      return page ? page.focus() : self.clients.openWindow(url)
    })
  )
})
