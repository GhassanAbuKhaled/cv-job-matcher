// Reads the text of a PDF in the browser with pdf.js (loaded only when a PDF arrives).
export const PDF_MAX_BYTES = 10 * 1024 * 1024

type Item = { str: string; x: number; y: number; w: number }

export async function extractPdfText(file: File): Promise<string> {
  const [pdfjs, worker] = await Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')])
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default
  const task = pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) })
  const doc = await task.promise
  const pages: string[] = []
  for (let p = 1; p <= doc.numPages; p++) {
    const content = await (await doc.getPage(p)).getTextContent()
    const items: Item[] = []
    for (const it of content.items) {
      if (!('str' in it) || it.str === '') continue
      items.push({ str: it.str, x: it.transform[4], y: it.transform[5], w: it.width })
    }
    // Group items into lines by their y position (top to bottom), then left to right.
    items.sort((a, b) => b.y - a.y || a.x - b.x)
    const lines: Item[][] = []
    for (const it of items) {
      const line = lines[lines.length - 1]
      if (line && Math.abs(line[0].y - it.y) <= 2) line.push(it)
      else lines.push([it])
    }
    const text = lines.map((line) => {
      line.sort((a, b) => a.x - b.x)
      let s = ''
      let end = -Infinity
      for (const it of line) {
        if (s && it.x - end > 1 && !s.endsWith(' ') && !it.str.startsWith(' ')) s += ' '
        s += it.str
        end = it.x + it.w
      }
      return s.trimEnd()
    })
    pages.push(text.join('\n'))
  }
  await task.destroy()
  return pages.join('\n\n').replace(/\n{3,}/g, '\n\n').trim()
}
