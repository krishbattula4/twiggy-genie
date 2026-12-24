import { useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Square, Volume2, VolumeX } from 'lucide-react'
import { ConfirmDialog } from './ConfirmDialog'

type SpeechAlternative = { transcript: string }
type SpeechResult = { isFinal: boolean; [index: number]: SpeechAlternative; length: number }
type SpeechResultEvent = { resultIndex: number; results: { length: number; [index: number]: SpeechResult } }
type SpeechErrorEvent = { error: string }

interface BrowserRecognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: ((event: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}

type RecognitionCtor = new () => BrowserRecognition

function getRecognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: RecognitionCtor
    webkitSpeechRecognition?: RecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

function getSpeechSynthesis(): SpeechSynthesis | null {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return null
  return window.speechSynthesis
}

export function VoiceControls({
  draft,
  onTranscript,
  lastReply,
  disabled = false,
  onStatus,
}: {
  draft: string
  onTranscript: (text: string) => void
  lastReply?: string
  disabled?: boolean
  onStatus?: (message: string) => void
}) {
  const [lang, setLang] = useState<'en-IN' | 'hi-IN'>('en-IN')
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [status, setStatus] = useState('')
  const [consent, setConsent] = useState<'listen' | 'speak'>()
  const recognitionRef = useRef<BrowserRecognition | null>(null)
  const baseDraftRef = useRef('')
  const playbackRef = useRef(0)
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null)

  const canListen = getRecognitionCtor() !== null
  const canSpeak = getSpeechSynthesis() !== null

  useEffect(() => {
    onStatus?.(status)
  }, [status, onStatus])

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        recognitionRef.current.onresult = null
        recognitionRef.current.onend = null
        recognitionRef.current.onerror = null
      }
      recognitionRef.current?.abort()
      recognitionRef.current = null
      playbackRef.current++
      utteranceRef.current = null
      getSpeechSynthesis()?.cancel()
    }
  }, [])

  useEffect(() => {
    if (!disabled) return
    const recognition = recognitionRef.current
    if (recognition) {
      recognition.onresult = null
      recognition.onend = null
      recognition.onerror = null
      recognition.abort()
      recognitionRef.current = null
    }
    playbackRef.current++
    utteranceRef.current = null
    getSpeechSynthesis()?.cancel()
    setListening(false)
    setSpeaking(false)
    setStatus('')
    setConsent(undefined)
  }, [disabled])

  function stopListening() {
    const recognition = recognitionRef.current
    recognitionRef.current = null
    if (recognition) {
      recognition.onresult = null
      recognition.onend = null
      recognition.onerror = null
      recognition.stop()
    }
    setListening(false)
    setStatus(current => (current === 'Listening…' ? 'Transcript ready to edit. Send when ready.' : current))
  }

  function startListening() {
    const Ctor = getRecognitionCtor()
    if (!Ctor) {
      setStatus('Speech recognition is unavailable in this browser. Type your message instead.')
      return
    }
    try {
      const recognition = new Ctor()
      recognition.lang = lang
      recognition.continuous = false
      recognition.interimResults = true
      baseDraftRef.current = draft.trim()
      recognition.onresult = (event: SpeechResultEvent) => {
        let spoken = ''
        for (let i = 0; i < event.results.length; i++) {
          spoken += event.results[i][0]?.transcript ?? ''
        }
        const combined = [baseDraftRef.current, spoken.trim()].filter(Boolean).join(' ').slice(0, 350)
        if (recognitionRef.current === recognition) onTranscript(combined)
      }
      recognition.onerror = (event: SpeechErrorEvent) => {
        if (recognitionRef.current !== recognition) return
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          setStatus('Microphone permission denied. Allow mic access or type instead.')
        } else if (event.error === 'no-speech') {
          setStatus('No speech detected. Try again or type your message.')
        } else if (event.error === 'aborted') {
          setStatus('Listening stopped.')
        } else {
          setStatus('Voice input interrupted. You can edit the draft or retry.')
        }
        setListening(false)
        recognitionRef.current = null
      }
      recognition.onend = () => {
        if (recognitionRef.current !== recognition) return
        setListening(false)
        recognitionRef.current = null
        setStatus('Transcript ready to edit. Send when ready.')
      }
      recognitionRef.current = recognition
      setListening(true)
      setStatus('Listening…')
      recognition.start()
    } catch {
      recognitionRef.current = null
      setListening(false)
      setStatus('Could not start the microphone. Check browser permissions.')
    }
  }

  function toggleSpeak() {
    const synth = getSpeechSynthesis()
    if (!synth) {
      setStatus('Voice playback is unavailable in this browser.')
      return
    }
    if (speaking) {
      playbackRef.current++
      utteranceRef.current = null
      synth.cancel()
      setSpeaking(false)
      setStatus('Playback stopped.')
      return
    }
    if (!lastReply?.trim()) {
      setStatus('No Genie reply to read aloud yet.')
      return
    }
    const generation = ++playbackRef.current
    synth.cancel()
    // Short utterances avoid browser engines silently truncating long replies.
    const chunks = lastReply.match(/[\s\S]{1,160}(?:\s|$)|[\s\S]{1,160}/gu) ?? [lastReply]
    const play = (index: number) => {
      if (generation !== playbackRef.current) return
      if (index >= chunks.length) {
        utteranceRef.current = null
        setSpeaking(false)
        setStatus('')
        return
      }
      const utterance = new SpeechSynthesisUtterance(chunks[index])
      utteranceRef.current = utterance
      utterance.lang = lang
      utterance.onend = () => { if (utteranceRef.current === utterance) play(index + 1) }
      utterance.onerror = () => {
        if (generation !== playbackRef.current || utteranceRef.current !== utterance) return
        utteranceRef.current = null
        setSpeaking(false)
        setStatus('Playback failed in this browser.')
      }
      synth.speak(utterance)
    }
    setSpeaking(true)
    setStatus('Reading last reply…')
    play(0)
  }

  function stopAll() {
    if (listening) {
      if (recognitionRef.current) recognitionRef.current.onresult = null
      recognitionRef.current?.abort()
      recognitionRef.current = null
      setListening(false)
    }
    if (speaking) {
      playbackRef.current++
      utteranceRef.current = null
      getSpeechSynthesis()?.cancel()
      setSpeaking(false)
    }
    setStatus('Stopped.')
  }

  return (
    <div className={`voice-inline ${listening ? 'is-listening' : ''}`} aria-label="Voice controls">
      <div className="voice-controls-row">
        <label className="voice-lang">
          <span className="sr-only">Voice language</span>
          <select
            value={lang}
            onChange={e => setLang(e.target.value === 'hi-IN' ? 'hi-IN' : 'en-IN')}
            disabled={disabled || listening}
            aria-label="Voice language"
          >
            <option value="en-IN">EN (IN)</option>
            <option value="hi-IN">हिन्दी</option>
          </select>
        </label>

        <button
          type="button"
          className={`voice-icon-btn ${listening ? 'is-listening' : ''}`}
          disabled={disabled || !canListen}
          onClick={() => (listening ? stopListening() : setConsent('listen'))}
          aria-pressed={listening}
          aria-label={listening ? 'Stop microphone' : 'Dictate message'}
          title={
            !canListen
              ? 'Speech recognition is unavailable in this browser'
              : listening
                ? 'Stop microphone'
                : 'Dictate into draft (never auto-sends)'
          }
        >
          {listening ? <MicOff aria-hidden size={16} /> : <Mic aria-hidden size={16} />}
        </button>

        <button
          type="button"
          className={`voice-icon-btn ${speaking ? 'is-speaking' : ''}`}
          disabled={disabled || !canSpeak || !lastReply?.trim()}
          onClick={() => speaking ? toggleSpeak() : setConsent('speak')}
          aria-pressed={speaking}
          aria-label={speaking ? 'Mute reply' : 'Play last reply'}
          title={
            !canSpeak
              ? 'Voice playback is unavailable in this browser'
              : speaking
                ? 'Mute reply'
                : 'Play last Genie reply'
          }
        >
          {speaking ? <VolumeX aria-hidden size={16} /> : <Volume2 aria-hidden size={16} />}
        </button>

        {(listening || speaking) && (
          <>
            <span className="voice-wave" aria-hidden="true">
              <i /><i /><i /><i />
            </span>
            <button type="button" className="voice-stop-pill" onClick={stopAll} aria-label="Stop voice">
              <Square aria-hidden size={10} />
              <span>Stop</span>
            </button>
          </>
        )}
      </div>

      {!onStatus && status && (
        <p className="voice-status" aria-live="polite">
          {status}
        </p>
      )}
      {consent && !disabled && <ConfirmDialog
        title={consent === 'listen' ? 'Allow microphone' : 'Allow reply playback'}
        message={consent === 'listen' ? 'Your browser speech provider may process microphone audio remotely. Voice only fills an editable draft; it never sends automatically.' : 'Your browser speech provider may process the last reply text remotely for playback.'}
        confirmLabel={consent === 'listen' ? 'Start dictation' : 'Start playback'}
        onCancel={() => setConsent(undefined)}
        onConfirm={() => { setConsent(undefined); if (consent === 'listen') startListening(); else toggleSpeak() }}
      />}
    </div>
  )
}
