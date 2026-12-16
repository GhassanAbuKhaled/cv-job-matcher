// The contact address is never written as one string (not in the HTML, not in the bundle),
// so simple spam bots that scan for "name@domain" do not find it. Built only on click.
const PARTS = ['delahkubananda.nassahg', 'gmail', 'com'] as const

export function buildEmail(): string {
  return `${[...PARTS[0]].reverse().join('')}@${PARTS[1]}.${PARTS[2]}`
}
