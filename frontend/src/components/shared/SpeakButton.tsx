import { Volume2 } from 'lucide-react'
import { cn } from '@/lib/utils'

const synth = typeof window !== 'undefined' ? window.speechSynthesis : undefined

/** Whether this browser can read words aloud. */
export const canSpeak = Boolean(synth && typeof SpeechSynthesisUtterance !== 'undefined')

// Apple's old novelty and robotic voices. They are installed on every Mac, and
// one of them is often the first US English voice a browser lists.
const ROBOTIC =
  /\b(albert|bad news|bahh|bells|boing|bubbles|cellos|good news|jester|organ|superstar|trinoids|whisper|wobble|zarvox|fred|junior|ralph|kathy|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley)\b/i

/** Higher is more natural. Google's own voice (in Chrome) first, then the
 *  downloadable high-quality voices on Apple and Windows. */
function score(voice: SpeechSynthesisVoice) {
  const name = voice.name
  const lang = voice.lang.replace('_', '-')
  let points = lang === 'en-US' ? 10 : lang.startsWith('en-') ? 0 : -1000
  if (/^Google US English$/i.test(name)) points += 100
  else if (/^Google .*English/i.test(name)) points += 70
  else if (/premium/i.test(name)) points += 90
  else if (/natural|neural/i.test(name)) points += 85
  else if (/enhanced/i.test(name)) points += 80
  else if (/\b(ava|zoe|evan|nathan|allison|susan|tom|noelle|samantha|aria|jenny|guy)\b/i.test(name))
    points += 40
  if (ROBOTIC.test(name)) points -= 500
  return points
}

/** The most natural English voice, or none if only robotic ones are left. */
function bestVoice(localOnly = false) {
  const voices = (synth?.getVoices() ?? []).filter((v) => !localOnly || v.localService)
  let best: SpeechSynthesisVoice | undefined
  for (const voice of voices) if (!best || score(voice) > score(best)) best = voice
  return best && score(best) > -100 ? best : undefined
}

// Chrome lists its voices a moment after the page loads; asking now means
// they're ready by the first click.
synth?.getVoices()

/** Read a word aloud with the browser's own speech. Must run from a click or key press. */
export function speak(text: string) {
  if (!canSpeak || !synth) return
  synth.cancel()
  say(text, bestVoice())
}

function say(text: string, voice: SpeechSynthesisVoice | undefined) {
  if (!synth) return
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = voice?.lang.replace('_', '-') ?? 'en-US'
  utterance.rate = 0.95
  if (voice) utterance.voice = voice
  // Google's voice in Chrome needs the internet. Offline, fall back to one on the device.
  if (voice && !voice.localService) {
    utterance.onerror = (event) => {
      if (event.error !== 'interrupted' && event.error !== 'canceled') say(text, bestVoice(true))
    }
  }
  synth.speak(utterance)
}

/** A speaker icon that says the word. Renders nothing where speech isn't available. */
export function SpeakButton({ word, className }: { word: string; className?: string }) {
  if (!canSpeak) return null
  return (
    <button
      type="button"
      aria-label={`Pronounce ${word}`}
      title="Pronounce (P)"
      onClick={() => speak(word)}
      className={cn(
        'grid size-11 shrink-0 place-items-center rounded-full text-gray-500 hover:bg-gray-100 hover:text-blue-700 sm:size-10',
        className,
      )}
    >
      <Volume2 className="size-6" />
    </button>
  )
}
