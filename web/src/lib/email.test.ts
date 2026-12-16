import { expect, it } from 'vitest'
import { buildEmail } from './email'

it('buildEmail gives a gmail address', () => expect(buildEmail()).toMatch(/^[a-z.]+@gmail\.com$/))
