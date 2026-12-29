/**
 * The CSV reader and writer (#548): quoted fields with commas, quotes and line
 * breaks, CRLF, a byte-order mark, and null / 0 on the way out.
 */
import { afterEach, describe, expect, it } from 'vitest'

import { beerStylesCsv, parseBeerStylesCsv } from '@/composables/beerStyleList'
import { csvField, csvNumber, parseCsv, toCsv } from '@/lib/csv'
import { setLanguage } from '@/lib/translate'

describe('parseCsv', () => {
  it('splits plain fields and records', () => {
    expect(parseCsv('a,b,c\n1,2,3')).toEqual([
      ['a', 'b', 'c'],
      ['1', '2', '3'],
    ])
  })

  it('keeps commas, doubled quotes and line breaks inside quotes', () => {
    expect(parseCsv('name,description\n"Say ""hi"", IPA","one,\ntwo\r\nthree"\n')).toEqual([
      ['name', 'description'],
      ['Say "hi", IPA', 'one,\ntwo\r\nthree'],
    ])
  })

  it('reads CRLF and lone CR line ends, and skips blank lines', () => {
    expect(parseCsv('a,b\r\n1,2\r\n\r\n3,4\r5,6\r\n')).toEqual([
      ['a', 'b'],
      ['1', '2'],
      ['3', '4'],
      ['5', '6'],
    ])
  })

  it('drops a UTF-8 byte-order mark', () => {
    expect(parseCsv('﻿Name,Code\nLager,1A')).toEqual([
      ['Name', 'Code'],
      ['Lager', '1A'],
    ])
  })

  it('keeps empty fields, a quoted empty field and a trailing empty field', () => {
    expect(parseCsv('a,,c,\n"",x\n')).toEqual([
      ['a', '', 'c', ''],
      ['', 'x'],
    ])
    expect(parseCsv('""')).toEqual([['']])
    expect(parseCsv('')).toEqual([])
  })
})

describe('csvField and toCsv', () => {
  it('writes no formula, and reads its own file back', () => {
    const texts = ['=HYPERLINK("http://x","y")', '+1 hop', '-SMASH-', '@home', "it's", "'quoted'"]
    expect(csvField('=1+1')).toBe("'=1+1")
    expect(csvField('@home')).toBe("'@home")
    expect(csvField(-1.5)).toBe('-1.5')
    expect(csvField('-1.5')).toBe('-1.5')
    expect(parseCsv(toCsv([texts]))).toEqual([texts])
  })

  it('writes nothing for null and undefined, and 0 as 0', () => {
    expect(csvField(null)).toBe('')
    expect(csvField(undefined)).toBe('')
    expect(csvField(0)).toBe('0')
    expect(csvField(1.05)).toBe('1.05')
  })

  it('quotes a field with a comma, a quote or a line break, and only then', () => {
    expect(csvField('plain text')).toBe('plain text')
    expect(csvField('a,b')).toBe('"a,b"')
    expect(csvField('say "hi"')).toBe('"say ""hi"""')
    expect(csvField('one\ntwo')).toBe('"one\ntwo"')
    expect(csvField('one\rtwo')).toBe('"one\rtwo"')
  })

  it('round-trips through parseCsv', () => {
    const rows = [
      ['id', 'text', 'n'],
      ['1', 'a, "b"\nc', '0'],
      ['2', '', ''],
    ]
    expect(parseCsv(toCsv(rows))).toEqual(rows)
  })
})

describe('a spreadsheet with decimal commas', () => {
  afterEach(() => setLanguage('en'))

  it.each(['sk', 'cs'] as const)('gets its own separator and decimals (%s)', (language) => {
    // Opened in such a spreadsheet, "4.5" became the fourth of May.
    setLanguage(language)
    expect(toCsv([['Name', 'ABV'], ['Dark; strong, sweet', 4.5], ['12.5', null]])).toBe(
      'Name;ABV\n"Dark; strong, sweet";4,5\n12.5;'
    )
  })

  it('has its file read in any language, and the figures are the same', () => {
    const style = { id: 1, name: 'Invented; Lager', guideline_source_id: 1, og_min: 1.044, abv_min: 4.5, ibu_max: 1200.5 }
    setLanguage('sk')
    const csv = beerStylesCsv([style as never], () => 'Mine')
    setLanguage('en')
    expect(parseBeerStylesCsv('\uFEFF' + csv)).toMatchObject([
      { name: 'Invented; Lager', og_min: 1.044, abv_min: 4.5, ibu_max: 1200.5 },
    ])
  })

  it('goes by the first line', () => {
    expect(parseCsv('"a,b,c";d\n1,5;2')).toEqual([['a,b,c', 'd'], ['1,5', '2']])
    expect(parseCsv('a\tb\n1,5\t2')).toEqual([['a', 'b'], ['1,5', '2']])
    expect(['4,5', '4.5', '1050', 'x'].map(csvNumber)).toEqual([4.5, 4.5, 1050, NaN])
  })
})
