import { useEffect, useId, useState } from 'react'
import { AlertTriangle, Plus, X } from 'lucide-react'
import { account, type Profile } from '../api'

/** The server owns these rules. The form only explains them, and saving checks every term again. */
type Clarify = { message: string; choices: { text: string; labels: string[] }[] }
type Vocabulary = { labels: string[]; synonyms: Record<string, string>; clarify: Record<string, Clarify>; unrecorded: string }

const LABELS = ['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
const MAX_TERMS = 32
const title = (label: string) => (label[0].toUpperCase() + label.slice(1)).replaceAll('_', ' ')
const quoted = (terms: string[]) => terms.map(term => `“${term}”`).join(', ')
const own = <T,>(table: Record<string, T>, key: string) => Object.hasOwn(table, key) ? table[key] : undefined

function normalize(term: string) {
  const text = term.normalize('NFKC').toLowerCase().replace(/[-_/.]+/g, ' ').trim().split(/\s+/).join(' ')
  return text.replace(/ (?:allergy|allergies|intolerance)$/, '') || text
}

export function AllergenPicker({ profile }: { profile?: Profile }) {
  const [terms, setTerms] = useState(profile?.allergens ?? [])
  const [draft, setDraft] = useState('')
  const [words, setWords] = useState<Vocabulary>()
  const id = useId()

  useEffect(() => {
    const controller = new AbortController()
    account<Vocabulary>('/allergens', 'GET', undefined, undefined, controller.signal)
      .then(value => { if (value?.synonyms && value.clarify) setWords(value) }).catch(() => undefined)
    return () => controller.abort()
  }, [])

  const labelOf = (term: string) => LABELS.includes(term) ? term : words && own(words.synonyms, normalize(term))
  const split = (text: string) => text.split(/[,;\n]/).map(term => term.trim()).filter(Boolean)
  const merge = (list: string[], added: string[]) => added.reduce((all, term) =>
    all.some(known => normalize(known) === normalize(term)) ? all : [...all, term], list).slice(0, MAX_TERMS)

  function toggle(label: string) {
    setTerms(list => list.some(term => labelOf(term) === label)
      ? list.filter(term => labelOf(term) !== label) : merge(list, [label]))
  }

  function add() {
    if (!split(draft).length) return
    setTerms(list => merge(list, split(draft)))
    setDraft('')
  }

  const custom = terms.filter(term => !LABELS.includes(term))
  // Text left in the box is saved too, so an allergy is never dropped by accident.
  const submitted = merge(terms, split(draft))

  return (
    <div className="allergen-picker" role="group" aria-labelledby={`${id}-title`} aria-describedby={`${id}-help`}>
      <strong id={`${id}-title`} className="allergen-title">Allergies</strong>
      <p id={`${id}-help`} className="muted-copy">Tap what our menus record, or add your own.</p>
      <input type="hidden" name="allergens" value={submitted.join('\n')} />
      <div className="group-chips">
        {LABELS.map(label => {
          const active = terms.some(term => labelOf(term) === label)
          return (
            <button key={label} type="button" className={`group-chip ${active ? 'is-active' : ''}`} aria-pressed={active} onClick={() => toggle(label)}>
              {title(label)}
            </button>
          )
        })}
      </div>
      <div className="allergen-add">
        <input type="text" aria-label="Another allergy" value={draft} maxLength={64} placeholder="Another allergy, such as sesame"
          onChange={event => setDraft(event.target.value)}
          onKeyDown={event => { if (event.key === 'Enter' && draft.trim()) { event.preventDefault(); add() } }} />
        <button type="button" className="btn-soft" disabled={!draft.trim() || terms.length >= MAX_TERMS} onClick={add}><Plus aria-hidden size={14} /><span>Add</span></button>
      </div>
      <ul className="allergen-terms" aria-live="polite">
        {custom.map(term => {
          const label = labelOf(term)
          const entry = words && own(words.clarify, normalize(term))
          const remove = (
            <button type="button" className="icon-btn icon-btn-sm" aria-label={`Remove ${term}`} onClick={() => setTerms(list => list.filter(item => item !== term))}><X aria-hidden size={14} /></button>
          )
          if (label) return <li key={term} className="allergen-term"><span>{term} <span className="muted-copy">· avoids {title(label).toLowerCase()}</span></span>{remove}</li>
          return (
            <li key={term} className="allergen-term is-unclear">
              <div className="allergen-term-head"><strong><AlertTriangle aria-hidden size={14} /> {quoted([term])} needs clarification</strong>{remove}</div>
              <p>{entry?.message ?? words?.unrecorded ?? 'We check this when you save.'}</p>
              {Boolean(entry?.choices.length) && <div className="group-chips">
                {entry!.choices.map(choice => (
                  <button key={choice.text} type="button" className="group-chip" onClick={() => setTerms(list => merge(list.filter(item => item !== term), choice.labels))}>{choice.text}</button>
                ))}
              </div>}
              <p className="muted-copy">If you keep it, you can look at menus but not order. Remove it only if you do not need to avoid it.</p>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** Explains why ordering is paused, in the same words on every page. */
export function AllergyNotice({ profile, children, onFix }: { profile: Profile; children: string; onFix: () => void }) {
  if (!profile.unknown_allergens.length) return null
  return (
    <div className="allergy-notice" role="status">
      <AlertTriangle aria-hidden size={16} />
      <p><strong>Ordering is paused.</strong> Our menus can’t confirm {quoted(profile.unknown_allergens)}. {children}</p>
      <button type="button" className="btn-soft btn-compact" onClick={onFix}>Clarify allergy</button>
    </div>
  )
}
