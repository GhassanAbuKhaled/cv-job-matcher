import { useCallback, useEffect, useMemo, useState } from 'react'
import { EXAMPLE, isExampleUnchanged } from '../example/example'
import { ensureWarmup } from '../lib/api'
import { overLimits } from '../lib/limits'
import { redactCv, type RedactResult } from '../lib/redact'
import type { MatchInput } from '../lib/types'
import { useMatch } from './useMatch'

/**
 * The checker's state. The payload is what is sent: the (edited) preview, the title and
 * the ad. Changing an input clears the preview and the consent, so nothing is sent that
 * the visitor has not seen; any edit also clears an old result or error. While a check
 * runs, the texts are locked. An answer uses up the consent: each check needs a new tick
 * (after an error it stays, so "Try again" can send the same text). In launch mode only the
 * unchanged example can be sent.
 */
export function useChecker({ ownCv }: { ownCv: boolean }) {
  const [cvInput, setCv] = useState('')
  const [jobTitle, setTitle] = useState('')
  const [jobDescription, setDescription] = useState('')
  const [preview, setPreview] = useState<RedactResult | null>(null)
  const [previewText, setPreviewTextState] = useState('')
  const [consent, setConsent] = useState(false)
  const match = useMatch()

  useEffect(() => {
    if (ownCv) void ensureWarmup()
  }, [ownCv])

  const { state, reset } = match
  const loading = state.kind === 'loading'
  const done = state.kind === 'result' || state.kind === 'error'
  /** An answer uses up the consent. */
  const spendConsent = useCallback(() => setConsent(false), [])

  /** An old result or error no longer belongs to edited text. */
  const clearOutput = useCallback(() => {
    if (done) reset()
  }, [done, reset])

  const invalidate = useCallback(() => {
    setPreview(null)
    setPreviewTextState('')
    setConsent(false)
    clearOutput()
  }, [clearOutput])

  const setCvInput = useCallback((s: string) => (setCv(s), invalidate()), [invalidate])
  const setJobTitle = useCallback((s: string) => (setTitle(s), invalidate()), [invalidate])
  const setJobDescription = useCallback((s: string) => (setDescription(s), invalidate()), [invalidate])
  const setPreviewText = useCallback((s: string) => (setPreviewTextState(s), clearOutput()), [clearOutput])

  const makePreview = useCallback(() => {
    if (loading) return // the preview is what was sent
    const r = redactCv(cvInput)
    setPreview(r)
    setPreviewTextState(r.text)
    setConsent(false)
  }, [cvInput, loading])

  const loadExample = useCallback(() => {
    if (loading) return // never swap the texts under a running check
    setCv(EXAMPLE.cvRaw)
    setTitle(EXAMPLE.jobTitle)
    setDescription(EXAMPLE.jobDescription)
    const r = redactCv(EXAMPLE.cvRaw)
    setPreview(r)
    setPreviewTextState(r.text)
    setConsent(false)
    reset()
    if (!ownCv) void ensureWarmup()
  }, [ownCv, loading, reset])

  const payload: MatchInput | null = useMemo(
    () => (preview ? { cv_text: previewText, job_title: jobTitle, job_description: jobDescription } : null),
    [preview, previewText, jobTitle, jobDescription],
  )
  const inputs = { cv_text: cvInput, job_title: jobTitle, job_description: jobDescription }
  const over = overLimits(payload ?? inputs)
  const isExample = payload !== null && isExampleUnchanged(payload)
  const filled = (i: MatchInput) => i.cv_text.trim() !== '' && i.job_title.trim() !== '' && i.job_description.trim() !== ''

  const canReview = ownCv && !loading && filled(inputs) && overLimits(inputs).length === 0
  const canCheck = payload !== null && filled(payload) && over.length === 0 && !loading && (isExample || (ownCv && consent))
  const canRunLive = isExample && consent && !loading

  const check = useCallback(() => {
    if (!canCheck || !payload) return
    if (isExample) match.showSaved(EXAMPLE.savedAnswer)
    else match.runLive(payload, spendConsent)
  }, [canCheck, payload, isExample, match, spendConsent])

  const runLive = useCallback(() => {
    if (canRunLive && payload) match.runLive(payload, spendConsent)
  }, [canRunLive, payload, match, spendConsent])

  /** After an error: send the same text again (the example live, or the own CV). */
  const retry = useCallback(() => {
    if (isExample) runLive()
    else check()
  }, [isExample, runLive, check])

  /** The saved example result, from any state but loading (e.g. after a limit error). */
  const { showSaved } = match
  const showExampleResult = useCallback(() => {
    if (loading) return
    loadExample()
    showSaved(EXAMPLE.savedAnswer)
  }, [loading, loadExample, showSaved])

  return {
    ownCv,
    loading,
    cvInput,
    jobTitle,
    jobDescription,
    setCvInput,
    setJobTitle,
    setJobDescription,
    preview,
    previewText,
    setPreviewText,
    makePreview,
    consent,
    setConsent,
    loadExample,
    payload,
    isExample,
    over,
    canReview,
    canCheck,
    canRunLive,
    check,
    runLive,
    retry,
    showExampleResult,
    match,
  }
}

export type Checker = ReturnType<typeof useChecker>
