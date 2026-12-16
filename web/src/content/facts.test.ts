import { expect, it } from 'vitest'
import { FACTS } from './facts'

// Pins the numbers of docs 1–14 (spec: "How it was built", "About this project").
it('facts match docs 1–14', () =>
  expect(FACTS).toEqual({
    rawAds: 1000, itAds: 839, cvs: 1200, messyCvs: 200, pairs: 6000, trainPairs: 5400, testPairs: 600,
    extractModel: 'Claude Haiku 5.5', teacherModel: 'Claude Opus 5.5', teacherCostUsd: 97,
    baseModel: 'Qwen3.5-4B', loraRank: 16, epochs: 2, trainMinutes: 66, trainGpu: 'A100', trainCostUsd: 2.6,
    meanError: 3.0, meanErrorBase: 12.8, fitSame: 92.3, fitSameBase: 42.7, skillsF1: 0.9,
    newStyleMeanError: 3.5, newStyleFitSame: 88,
    fairnessGap: 1.8, fairnessGapTeacher: 2.0, fairnessTestCvs: 120,
    apiGpu: 'L4', secondsWarm: 7, secondsCold: 110, limitPerVisitor: 5, limitPerDay: 50,
  }))
