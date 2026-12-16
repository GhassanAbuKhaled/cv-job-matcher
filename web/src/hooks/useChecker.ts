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
 * the visitor has not seen. In launch mode only the unchanged example can be sent.
 */
export function useChecker({ ownCv }: { ownCv: boolean }) {
  const [cvInput, setCv] = useState('')
  const [jobTitle, setTitle] = useState('')
  const [jobDescription, setDescription] = useState('')
  const [preview, setPreview] = useState<RedactResult | null>(null)
  const [previewText, setPreviewText] = useState('')
  const [consent, setConsent] = useState(false)
  const match = useMatch()

  useEffect(() => {
    if (ownCv) void ensureWarmup()
  }, [ownCv])

  const invalidate = useCallback(() => {
    setPreview(null)
    setPreviewText('')
    setConsent(false)
  }, [])

  const setCvInput = useCallback((s: string) => (setCv(s), invalidate()), [invalidate])
  const setJobTitle = useCallback((s: string) => (setTitle(s), invalidate()), [invalidate])
  const setJobDescription = useCallback((s: string) => (setDescription(s), invalidate()), [invalidate])

  const makePreview = useCallback(() => {
    const r = redactCv(cvInput)
    setPreview(r)
    setPreviewText(r.text)
    setConsent(false)
  }, [cvInput])

  const { state, reset } = match
  const loading = state.kind === 'loading'

  const loadExample = useCallback(() => {
    setCv(EXAMPLE.cvRaw)
    setTitle(EXAMPLE.jobTitle)
    setDescription(EXAMPLE.jobDescription)
    const r = redactCv(EXAMPLE.cvRaw)
    setPreview(r)
    setPreviewText(r.text)
    setConsent(false)
    if (!loading) reset()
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

  const canReview = ownCv && filled(inputs) && overLimits(inputs).length === 0
  const canCheck = payload !== null && filled(payload) && over.length === 0 && !loading && (isExample || (ownCv && consent))
  const canRunLive = isExample && consent && !loading

  const check = useCallback(() => {
    if (!canCheck || !payload) return
    if (isExample) match.showSaved(EXAMPLE.savedAnswer)
    else match.runLive(payload)
  }, [canCheck, payload, isExample, match])

  const runLive = useCallback(() => {
    if (canRunLive && payload) match.runLive(payload)
  }, [canRunLive, payload, match])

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
