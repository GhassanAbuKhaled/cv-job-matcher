import { About } from './components/About'
import { CheckerSection } from './components/checker/CheckerSection'
import { Footer } from './components/Footer'
import { Header } from './components/Header'
import { Hero } from './components/Hero'
import { HowItWasBuilt } from './components/HowItWasBuilt'
import { config } from './config'
import { useChecker } from './hooks/useChecker'

const scrollToTry = () => document.getElementById('try')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

export default function App({ ownCv = config.ownCv }: { ownCv?: boolean }) {
  const checker = useChecker({ ownCv })
  return (
    <>
      <Header />
      <main id="main">
        <Hero
          onTryExample={() => {
            checker.loadExample()
            scrollToTry()
          }}
          onCheckMine={scrollToTry}
        />
        <CheckerSection checker={checker} />
        <HowItWasBuilt />
        <About />
      </main>
      <Footer ownCv={ownCv} />
    </>
  )
}
