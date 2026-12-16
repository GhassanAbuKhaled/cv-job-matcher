import { act, render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ThemeProvider, useTheme } from './ThemeProvider'

it('theme toggle sets .dark and localStorage.theme', () => {
  document.documentElement.classList.remove('dark')
  function Probe() {
    const { theme, toggle } = useTheme()
    return <button onClick={toggle}>{theme}</button>
  }
  render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  )
  expect(screen.getByRole('button')).toHaveTextContent('light')
  act(() => screen.getByRole('button').click())
  expect(document.documentElement.classList.contains('dark')).toBe(true)
  expect(localStorage.getItem('theme')).toBe('dark')
  expect(screen.getByRole('button')).toHaveTextContent('dark')
})
