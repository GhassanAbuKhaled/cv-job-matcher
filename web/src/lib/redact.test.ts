import { describe, expect, it } from 'vitest'
import { redactCv } from './redact'
import { EXAMPLE } from '../example/example'

const t = (s: string) => redactCv(s).text

describe('redactCv: name', () => {
  it.each([
    ['Max Mustermann\nDevOps Engineer', '[NAME]\nDevOps Engineer'],
    ['# Anna-Lena Müller-Lüdenscheidt\n\nProfil', '# [NAME]\n\nProfil'],
    ['Lebenslauf\n\nGhassan Abu Khaled\nBerlin', 'Lebenslauf\n\n[NAME]\nBerlin'],
    ['Name: Ana de la Cruz\nSkills: Java', 'Name: [NAME]\nSkills: Java'],
    ['Max Mustermann\n\nBerlin, 01.02.2024, Max Mustermann', '[NAME]\n\nBerlin, 01.02.2024, [NAME]'],
    ['Max Mustermann\r\nJava', '[NAME]\nJava'],
  ])('name: %j', (a, b) => expect(t(a)).toBe(b))

  it.each(['Senior DevOps Engineer', 'Curriculum Vitae', 'Lebenslauf', 'Full Stack Developer', '# [NAME]'])(
    'not a name: %j',
    (l) => expect(t(`${l}\nJava, Python`)).toBe(`${l}\nJava, Python`),
  )
})

describe('redactCv: contact data', () => {
  it.each([
    ['E-Mail: max.m+cv@firma-x.de\nJava', 'Java'],
    ['Tel.: +49 (0)30 123 456 78\nJava', 'Java'],
    ['Mobil: 0151 / 234 567 89\nJava', 'Java'],
    ['(030) 1234567\nJava', 'Java'],
    ['Musterstraße 1, 80331 München\nJava', 'Java'],
    ['Hauptstr. 5a\n12345 Berlin\nJava', 'Java'],
    ['221B Baker Street, London', 'London'],
    ['TU Darmstadt, 64289 Darmstadt', 'TU Darmstadt'],
    ['linkedin.com/in/max-m · https://github.com/maxm · www.max.dev\nJava', 'Java'],
    ['Geburtsdatum: 01.02.1990\nJava', 'Java'],
    ['Date of birth: 1 Feb 1990\nJava', 'Java'],
    ['A\n\nmax@example.com\n\nB', 'A\n\nB'],
  ])('contact: %j', (a, b) => expect(t(a)).toBe(b))

  it.each([
    '01/2018 – 07/2021',
    '10.2015 - 09.2017',
    '2018 – 2021: Java 17, ISO 27001',
    'Telefonsupport für 200 Nutzer',
    'Senior DevOps Engineer · München',
    'Node.js, Vue.js, ASP.NET Core',
    'Deutsch: C2',
    'Plattform für 50000 Nutzer',
    '01/2018 - 07/2021',
    '01/2018-07/2021 DevOps Engineer',
    'Monitoring 24/7, Rufbereitschaft',
    'ISO 27001 Zertifizierung',
  ])('keeps %j', (l) => expect(t(`Java\n${l}`)).toBe(`Java\n${l}`))

  it('a two-line address counts once', () =>
    expect(redactCv('Hauptstr. 5a\n12345 Berlin\nJava').removed.address).toBe(1))

  it('keeps a markdown bullet when text remains', () =>
    expect(t('Java\n- Kontakt über max@example.com möglich')).toBe('Java\n- Kontakt über möglich'))

  it('counts', () =>
    expect(
      redactCv(
        'Max Mustermann\nmax@example.com\n+49 151 1234567\nMusterweg 2, 10115 Berlin\nlinkedin.com/in/max\ngeb. 01.01.1990\nJava',
      ).removed,
    ).toEqual({ name: 1, email: 1, phone: 1, address: 1, link: 1, birthdate: 1 }))
})

describe('redactCv: the example', () => {
  it('cleans the example to the step-6 CV', () =>
    expect(redactCv(EXAMPLE.cvRaw)).toEqual({
      text: EXAMPLE.cvClean,
      removed: { name: 1, email: 1, phone: 1, address: 1, link: 0, birthdate: 0 },
    }))

  it('leaves the clean example unchanged', () => expect(redactCv(EXAMPLE.cvClean).text).toBe(EXAMPLE.cvClean))
})
