// The Impressum (§ 5 DDG) and the controller's address in the full privacy notice.
//
// TO FILL IN before switching own CVs on (doc/16_own_cv_launch.md). While a field is empty:
// - the footer shows no Impressum link,
// - the full privacy notice shows "[to fill in]" for the address,
// - `npm run build` with VITE_OWN_CV=on stops with an error (vite.config.ts).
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

/** Own CVs need the full notice, and with it the controller's address. */
export function ownCvBuildError(ownCv: boolean, i: Impressum): string | null {
  const missing = impressumMissing(i)
  if (!ownCv || missing.length === 0) return null
  return `VITE_OWN_CV=on, but web/src/content/impressum.ts is not filled in: ${missing.join(', ')}. See doc/16_own_cv_launch.md.`
}
