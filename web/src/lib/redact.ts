// Removes the name and contact data from a CV, in the browser, before anything is sent.
// Rules, not a language model: they can miss things, so the page shows the result for
// the visitor to check and edit. Lines that lose nothing stay byte for byte the same.

export interface RemovedCounts {
  name: number
  email: number
  phone: number
  address: number
  link: number
  birthdate: number
}

export interface RedactResult {
  text: string
  removed: RemovedCounts
}

/** The placeholder every training CV starts with (`# [NAME]`). */
export const NAME_TOKEN = '[NAME]'

const BIRTH_LINE = /^\s*(?:[-*•]\s*)?(?:Geburtsdatum|Geboren am|geb\.|Date of birth|Born|DOB)(?=[\s:]|$)/iu
const EMAIL = /[\p{L}\p{N}._%+-]+@[\p{L}\p{N}.-]+\.\p{L}{2,}/gu
const LINK = /https?:\/\/\S+|\bwww\.\S+|\b(?:linkedin|xing|github|gitlab)\.com\/\S*/giu
// Starts with +, (0 or 0; digits with spaces, / - ( ). No . or , so dates and versions stay.
const PHONE = /(?<![\p{L}\p{N}+])(?:\+\s?\d|\(0|0)[\d\s/()-]*\d/gu
const MONTH_YEAR = /(?<!\d)(?:0?[1-9]|1[0-2])\/(?:19|20)\d{2}(?!\d)/
// A street number ends the street: followed by a separator, the end, or a postal code.
const AFTER_NUMBER = String.raw`(?=\s*(?:[,·|•;]|$|\d{5}\b))`
const STREETS = [
  new RegExp(
    String.raw`(?<![\p{L}])\p{L}[\p{L}.-]*(?:straße|strasse|str\.|weg|allee|platz|gasse|ring|damm|ufer|chaussee)\s*\d{1,4}\s*[a-zA-Z]?` +
      AFTER_NUMBER,
    'giu',
  ),
  new RegExp(
    String.raw`(?<![\p{L}])(?:Am|An der|An den|Im|In der|Auf der|Zum|Zur)\s+\p{Lu}[\p{L}-]+\s+\d{1,4}\s*[a-zA-Z]?` +
      AFTER_NUMBER,
    'gu',
  ),
  /(?<![\p{L}\p{N}])\d{1,5}[A-Za-z]?\s+(?:\p{Lu}[\p{L}-]*\s+)+(?:Street|St\.|Road|Rd\.|Avenue|Ave\.|Lane|Way|Drive|Dr\.)(?![\p{L}])/gu,
]
const POSTAL_CITY = /(?<![\p{N}])\d{5}\s+\p{Lu}\p{L}+(?:-\p{L}+)?/gu
const LABELS =
  /\b(?:Tel|Telefon(?:nummer)?|Mobil(?:nummer)?|Handy|Phone|Mobile|E-?Mail|Mail|Fax|Adresse|Address|Anschrift|Kontakt|Contact|LinkedIn|XING|GitHub|Website|Web|Homepage)\b\.?/giu
const BULLET = /^\s*(?:#{1,6}\s+|[-*•]\s+)/

const PARTICLES = new Set(['de', 'la', 'del', 'della', 'van', 'von', 'der', 'den', 'da', 'di', 'du', 'al', 'el', 'bin', 'ibn', 'le', 'ten', 'zu', 'y'])
const JOB_WORDS = new Set([
  'engineer', 'developer', 'entwickler', 'entwicklerin', 'manager', 'consultant', 'berater', 'beraterin',
  'architect', 'architekt', 'analyst', 'designer', 'administrator', 'scientist', 'senior', 'junior', 'lead',
  'full', 'stack', 'frontend', 'backend', 'devops', 'cloud', 'data', 'software', 'werkstudent', 'werkstudentin',
  'praktikant', 'praktikantin', 'engineering', 'informatiker', 'informatikerin', 'specialist', 'spezialist',
  // organisations and schools: "TU Darmstadt" is not a name
  'tu', 'th', 'fh', 'hs', 'uni', 'universität', 'university', 'hochschule', 'gmbh', 'ag', 'se', 'kg', 'inc', 'ltd',
  'llc', 'college', 'institute', 'institut', 'akademie', 'academy', 'schule', 'school', 'bank', 'consulting',
])
const TITLE_WORDS = new Set([
  'lebenslauf', 'cv', 'resume', 'résumé', 'curriculum', 'vitae', 'bewerbung', 'bewerbungsunterlagen', 'persönliche',
  'daten', 'personal', 'details', 'information', 'profil', 'profile', 'kontakt', 'contact', 'über', 'mich', 'about',
  'me', 'summary', 'zusammenfassung',
])

const words = (s: string) => s.trim().split(/\s+/).filter(Boolean)

function isTitleLine(s: string): boolean {
  const w = words(s.replace(/^#{1,6}\s*/, ''))
  return w.length > 0 && w.every((x) => TITLE_WORDS.has(x.toLowerCase().replace(/[:.]$/, '')))
}

function isNameLike(s: string): boolean {
  const w = words(s)
  if (w.length < 2 || w.length > 5) return false
  let core = 0
  for (const x of w) {
    if (!/^\p{L}[\p{L}'’-]*$/u.test(x)) return false
    const lx = x.toLowerCase()
    if (JOB_WORDS.has(lx) || TITLE_WORDS.has(lx)) return false
    if (PARTICLES.has(x)) continue
    const c = x[0]
    const cased = c.toUpperCase() !== c.toLowerCase()
    if (cased && c !== c.toUpperCase()) return false
    core++
  }
  return core >= 2 && core <= 4
}

const nameOf = (line: string) => line.replace(/^#{1,6}\s*/, '').replace(/^Name\s*:\s*/iu, '').trim()

function findName(lines: string[]): string | null {
  for (const l of lines) {
    const m = /^\s*(?:[-*•]\s*)?Name\s*:\s*(.+?)\s*$/iu.exec(l)
    if (m && isNameLike(m[1])) return m[1]
  }
  const nonEmpty = lines.filter((l) => l.trim() !== '')
  let first = nonEmpty[0]
  if (first !== undefined && isTitleLine(first)) first = nonEmpty[1]
  if (first === undefined) return null
  const candidate = nameOf(first)
  return isNameLike(candidate) ? candidate : null
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** Tidy a line something was removed from; '' means "drop the line". */
function tidy(original: string, line: string): string {
  const prefix = BULLET.exec(original)?.[0] ?? ''
  let body = line.slice(line.startsWith(prefix) ? prefix.length : 0)
  body = body
    .replace(/(\s*[·|•,/–;]\s*){2,}/g, (m) => (m.trim()[0] === ',' ? ', ' : ` ${m.trim()[0]} `))
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/^[\s·|•,/–;:-]+|[\s·|•,/–;-]+$/g, '')
  const rest = body.replace(LABELS, '').replace(/[\s·|•,/:;–\-#*()]+/g, '')
  if (rest === '') return ''
  return prefix + body
}

export function redactCv(raw: string): RedactResult {
  const removed: RemovedCounts = { name: 0, email: 0, phone: 0, address: 0, link: 0, birthdate: 0 }
  const src = raw.replace(/\r\n?/g, '\n').split('\n')
  const out: (string | null)[] = [] // null = dropped
  let lastAddressLine = -2

  src.forEach((original, i) => {
    if (BIRTH_LINE.test(original)) {
      removed.birthdate++
      out.push(null)
      return
    }
    let line = original
    let touched = false
    const cut = (re: RegExp, key: keyof RemovedCounts, keep?: (m: string) => boolean) =>
      (line = line.replace(re, (m) => {
        if (keep?.(m)) return m
        removed[key]++
        touched = true
        return ''
      }))

    cut(EMAIL, 'email')
    cut(LINK, 'link')
    cut(PHONE, 'phone', (m) => m.replace(/\D/g, '').length < 7 || MONTH_YEAR.test(m))

    let address = false
    for (const re of STREETS) {
      line = line.replace(re, () => ((address = true), ''))
    }
    line = line.replace(POSTAL_CITY, (m, offset: number, whole: string) => {
      const before = whole.slice(0, offset).trimEnd()
      if (address || before === '' || /[,·|•;]$/.test(before)) {
        address = true
        return ''
      }
      return m
    })
    if (address) {
      touched = true
      if (lastAddressLine !== i - 1) removed.address++
      lastAddressLine = i
    }

    if (!touched) {
      out.push(original)
      return
    }
    const tidied = tidy(original, line)
    out.push(tidied === '' ? null : tidied)
  })

  // Rebuild: a dropped line must not leave a doubled blank line behind.
  const kept: string[] = []
  let afterDrop = false
  let droppedAtEnd = false
  for (const l of out) {
    if (l === null) {
      afterDrop = true
      droppedAtEnd = true
      continue
    }
    if (l.trim() === '' && afterDrop && (kept.length === 0 || kept[kept.length - 1].trim() === '')) continue
    if (l.trim() !== '') afterDrop = false
    droppedAtEnd = false
    kept.push(l)
  }
  if (droppedAtEnd) while (kept.length && kept[kept.length - 1].trim() === '') kept.pop()

  // The name: from a `Name:` line or the first line, then everywhere in the text.
  const name = findName(kept)
  if (name) {
    removed.name = 1
    const re = new RegExp(`(?<![\\p{L}\\p{N}])${escapeRe(name)}(?![\\p{L}\\p{N}])`, 'gu')
    for (let i = 0; i < kept.length; i++) kept[i] = kept[i].replace(re, NAME_TOKEN)
  }

  return { text: kept.join('\n'), removed }
}
