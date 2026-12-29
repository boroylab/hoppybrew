/**
 * The frontend packages that end up in the served web app, read from
 * node_modules. Shared by the license gate (check_frontend.mjs) and by the
 * notices file that is put into the image (notices_frontend.mjs).
 */
import fs from 'node:fs'
import path from 'node:path'

export function resolvePackage(name, from, app) {
  let dir = path.resolve(from)
  for (;;) {
    const candidate = path.join(dir, 'node_modules', name, 'package.json')
    if (fs.existsSync(candidate)) return candidate
    const up = path.dirname(dir)
    if (up === dir || !up.startsWith(app)) return null
    dir = up
  }
}

export function licenseOf(pkg) {
  if (typeof pkg.license === 'string') return pkg.license
  if (pkg.license && typeof pkg.license.type === 'string') return pkg.license.type
  if (Array.isArray(pkg.licenses)) {
    return pkg.licenses.map((l) => (typeof l === 'string' ? l : l.type)).join(' OR ')
  }
  return 'UNKNOWN'
}

/**
 * Every package reachable from `roots` through `dependencies`, sorted by name
 * and version. `missing` holds the names that are not installed: an optional
 * dependency for another platform is legitimately absent.
 */
export function walk(app, roots) {
  const queue = roots.map((name) => [name, app])
  const found = new Map()
  const missing = []
  while (queue.length) {
    const [name, from] = queue.shift()
    const file = resolvePackage(name, from, app)
    if (!file) {
      missing.push(name)
      continue
    }
    if (found.has(file)) continue
    const pkg = JSON.parse(fs.readFileSync(file, 'utf8'))
    found.set(file, { name: pkg.name, version: pkg.version, license: licenseOf(pkg), dir: path.dirname(file) })
    for (const dep of Object.keys(pkg.dependencies || {})) queue.push([dep, path.dirname(file)])
  }
  const packages = [...found.values()].sort(
    (a, b) => a.name.localeCompare(b.name) || a.version.localeCompare(b.version)
  )
  return { packages, missing }
}
