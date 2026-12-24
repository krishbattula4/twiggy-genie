import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

/** One row of cards that scrolls sideways, or every card at once. */
export function ChoiceStrip({ children, earlier = false, onExpand }: { children: ReactNode; earlier?: boolean; onExpand?: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const [room, setRoom] = useState({ before: false, after: false })
  const strip = useRef<HTMLDivElement>(null)
  const id = useId()
  const title = earlier ? 'Earlier options' : 'Recommended options'

  useEffect(() => {
    const box = strip.current
    if (!box) return
    const measure = () => {
      const before = box.scrollLeft > 4
      const after = box.scrollLeft + box.clientWidth < box.scrollWidth - 4
      setRoom(old => old.before === before && old.after === after ? old : { before, after })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(box)
    box.addEventListener('scroll', measure, { passive: true })
    return () => { observer.disconnect(); box.removeEventListener('scroll', measure) }
  }, [children, expanded])

  const move = (direction: number) => strip.current?.scrollBy({ left: direction * strip.current.clientWidth * .8, behavior: 'smooth' })
  const scrolls = room.before || room.after

  return (
    <div className="choices-block">
      <div className="choices-head">
        <h2 className="sub-heading">{title}</h2>
        <div className="choices-controls">
          {!expanded && scrolls && <>
            <button type="button" className="icon-btn icon-btn-sm" aria-label="Previous options" disabled={!room.before} onClick={() => move(-1)}><ChevronLeft aria-hidden size={16} /></button>
            <button type="button" className="icon-btn icon-btn-sm" aria-label="More options" disabled={!room.after} onClick={() => move(1)}><ChevronRight aria-hidden size={16} /></button>
          </>}
          {(expanded || scrolls) && <button type="button" className="btn-ghost btn-compact" aria-expanded={expanded} aria-controls={id}
            onClick={() => { onExpand?.(); setExpanded(on => !on) }}>{expanded ? 'Show less' : 'Show all'}</button>}
        </div>
      </div>
      <div ref={strip} id={id} className={`choices ${expanded ? 'is-expanded' : ''}`} role="group" aria-label={title} tabIndex={!expanded && scrolls ? 0 : undefined}>
        {children}
      </div>
      <p className="choices-note">{earlier ? 'From an earlier search. Ask again to choose one of these.' : 'Photos are representative. Estimates are from the time of the search. Your cart checks them again.'}</p>
    </div>
  )
}
