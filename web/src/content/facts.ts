// Every number shown on the page. Sources: docs 01–14 and data/eval/eval_report.md.
export const FACTS = {
  rawAds: 1000, // doc 01
  itAds: 839, // doc 03
  cvs: 1200, // doc 05
  messyCvs: 200, // doc 06
  pairs: 6000, // doc 07
  trainPairs: 5400, // doc 09
  testPairs: 600, // doc 09
  extractModel: 'Claude Haiku 5.5', // doc 03, 06
  teacherModel: 'Claude Opus 5.5', // doc 08
  teacherCostUsd: 97, // doc 08: $96.95
  baseModel: 'Qwen3.5-4B', // doc 10
  loraRank: 16, // doc 10
  epochs: 2, // doc 10
  trainMinutes: 66, // doc 10: 1 h 6 min
  trainGpu: 'A100', // doc 10
  trainCostUsd: 2.6, // doc 10
  meanError: 3.0, // doc 11
  meanErrorBase: 12.8, // doc 11
  fitSame: 92.3, // doc 11
  fitSameBase: 42.7, // doc 11
  skillsF1: 0.9, // doc 11: matching skills F1 90
  newStyleMeanError: 3.5, // doc 12
  newStyleFitSame: 88, // doc 12
  fairnessGap: 1.8, // doc 11: same skill-match band
  fairnessGapTeacher: 2.0, // doc 11
  fairnessTestCvs: 120, // doc 11
  apiGpu: 'L4', // doc 13
  secondsWarm: 7, // doc 13
  secondsCold: 110, // doc 16: 110 s, first request after sleeping, Modal EU (doc 13, US: 82 s)
  limitPerVisitor: 5, // doc 14
  limitPerDay: 50, // doc 14
} as const
