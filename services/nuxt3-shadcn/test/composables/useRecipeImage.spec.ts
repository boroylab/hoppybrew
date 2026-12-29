/**
 * `isRenderableImageUrl` keeps a doomed URL out of an `<img src>` (#382, T10).
 *
 * The shapes below are the real ones: the `users/...` paths have the shape a
 * Brewfather import leaves in `recipes.image_url` (bare-relative paths, with
 * made-up ids here), and the `data:image/...` one is what the
 * recipe image dialog writes when a file is picked.
 */

import { describe, expect, it } from 'vitest'

import { isRenderableImageUrl, recipeThumbSrc } from '@/composables/useRecipeImage'

describe('isRenderableImageUrl', () => {
  it('refuses the Brewfather storage paths that 404', () => {
    // The shape an import leaves; the ids are made up.
    for (const url of [
      'users/Ab3dEf6hIj9kLm2nOp5qRs8tUv1w/images/recipes/aB1cD2eF3gH4/x.jpeg',
      'users/Zy8xWv5uTs2rQp9oNm6lKj3iHg0f/images/recipes/iJ5kL6mN7oP8/y.jpeg',
      'users/Mn4bVc7xZa1sDf8gHj2kLq5wEr9t/images/recipes/qR9sT0uV1wX2/z.jpeg',
    ]) {
      expect(isRenderableImageUrl(url), url).toBe(false)
    }
  })

  it('refuses a bare relative path generally, not just the users/ prefix', () => {
    for (const url of ['images/x.png', './x.png', '../x.png', 'x.jpeg']) {
      expect(isRenderableImageUrl(url), url).toBe(false)
    }
  })

  it('accepts a data: image URL, which needs no request at all', () => {
    expect(
      isRenderableImageUrl(
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB'
      )
    ).toBe(true)
    expect(isRenderableImageUrl('data:image/jpeg;base64,/9j/4AAQ')).toBe(true)
  })

  it('refuses a non-image data URL', () => {
    // Renders nothing in an `<img>`, and the file picker is `accept="image/*"`.
    expect(isRenderableImageUrl('data:text/html,<p>hi</p>')).toBe(false)
  })

  it('accepts a local upload served by this app', () => {
    expect(isRenderableImageUrl('/uploads/recipes/42/photo.jpg')).toBe(true)
    expect(isRenderableImageUrl('/api/recipes/42/attachments/7')).toBe(true)
  })

  it('accepts an absolute URL the brewer pasted into the dialog', () => {
    expect(isRenderableImageUrl('https://example.com/image.jpg')).toBe(true)
    expect(isRenderableImageUrl('http://example.com/image.jpg')).toBe(true)
    expect(isRenderableImageUrl('//example.com/image.jpg')).toBe(true)
  })

  it('refuses a root-relative path this app does not serve', () => {
    // Would hit the SPA fallback and come back as HTML, not an image.
    expect(isRenderableImageUrl('/users/abc/images/x.jpeg')).toBe(false)
    expect(isRenderableImageUrl('/x.png')).toBe(false)
  })

  it('refuses nothing-at-all', () => {
    for (const url of [null, undefined, '', '   ']) {
      expect(isRenderableImageUrl(url as any), String(url)).toBe(false)
    }
  })

  it('is case-insensitive about the scheme', () => {
    expect(isRenderableImageUrl('HTTPS://example.com/x.jpg')).toBe(true)
    expect(isRenderableImageUrl('DATA:IMAGE/PNG;base64,AAAA')).toBe(true)
  })
})

describe('recipeThumbSrc', () => {
  it('asks for the thumbnail of our own photo and leaves other addresses alone (#214)', () => {
    expect(recipeThumbSrc('/api/recipes/photos/ab.jpg')).toBe('/api/recipes/photos/ab.jpg?size=thumb')
    expect(recipeThumbSrc('https://example.com/a.jpg')).toBe('https://example.com/a.jpg')
    expect(recipeThumbSrc(null)).toBeUndefined()
  })
})
