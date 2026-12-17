// The Impressum (§ 5 DDG), optional: own CVs went on without it (decision 2026-12-17,
// doc/16_own_cv_launch.md). While a field is empty the footer shows no Impressum link.
//
// Everything here becomes public on the page (and in git): an Impressum must show a postal
// address at which you can be reached, and an email address.
export type Impressum = {
  /** Full name, as in your ID. */
  name: string
  /** Street and house number. */
  street: string
  /** Postal code and city. */
  city: string
  /** Shown as text in the Impressum (it may be the same address as the page's email link). */
  email: string
}

export const IMPRESSUM: Impressum = {
  name: '', // TO FILL IN
  street: '', // TO FILL IN
  city: '', // TO FILL IN
  email: '', // TO FILL IN
}

export function impressumMissing(i: Impressum): (keyof Impressum)[] {
  return (Object.keys(i) as (keyof Impressum)[]).filter((k) => i[k].trim() === '')
}
