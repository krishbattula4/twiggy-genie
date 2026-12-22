import { useId } from 'react'

export type MascotMood = 'idle' | 'thinking' | 'happy'

export function GenieMascot({
  size = 40,
  active = false,
  mood,
  framed = false,
}: {
  size?: number
  active?: boolean
  mood?: MascotMood
  framed?: boolean
}) {
  const uid = useId().replace(/:/g, '')
  const bodyId = `genie-body-${uid}`
  const auraId = `genie-aura-${uid}`
  const resolvedMood: MascotMood = mood ?? (active ? 'thinking' : 'idle')

  const svg = (
    <svg
      width={size}
      height={size}
      viewBox="0 0 72 72"
      fill="none"
      role="presentation"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <radialGradient id={auraId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="var(--mascot-glow)" stopOpacity="0.5" />
          <stop offset="100%" stopColor="var(--mascot-glow)" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={bodyId} x1="18" y1="10" x2="54" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="var(--mascot-light)" />
          <stop offset="52%" stopColor="var(--mascot-mid)" />
          <stop offset="100%" stopColor="var(--mascot-deep)" />
        </linearGradient>
      </defs>

      {/* Soft ambient aura */}
      <circle cx="36" cy="38" r="32" fill={`url(#${auraId})`} />

      {/* Plume curl / genie crest */}
      <path
        d="M36 14C34.5 9.5 39 5.5 43.5 7.2C41 9.5 40.2 12 40.5 14.8"
        stroke="var(--mascot-mid)"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Rounded lantern-spark silhouette */}
      <path
        d="M36 12.5C40.5 22.8 49.4 28.4 59.5 33.8C50.4 39.2 44.2 47.4 40.6 58.6C38.6 62 33.4 62 31.4 58.6C27.8 47.4 21.6 39.2 12.5 33.8C22.6 28.4 31.5 22.8 36 12.5Z"
        fill={`url(#${bodyId})`}
      />

      {/* Subtle warm inner highlight */}
      <path
        d="M27.5 27.5C30.2 23.8 33.4 20.6 35.8 18C34.8 22.8 33.4 26.2 31.2 29.2"
        stroke="var(--mascot-highlight)"
        strokeWidth="2.4"
        strokeLinecap="round"
        opacity="0.72"
      />

      {/* Expressive face */}
      {resolvedMood === 'thinking' ? (
        <>
          <circle cx="30" cy="35" r="2.3" fill="var(--mascot-eye)" />
          <circle cx="42" cy="35" r="2.3" fill="var(--mascot-eye)" />
          <path
            d="M33.2 42.2H38.8"
            stroke="var(--mascot-eye)"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        </>
      ) : resolvedMood === 'happy' ? (
        <>
          <path
            d="M27.2 35.6C28.4 33.6 31.6 33.6 32.8 35.6"
            stroke="var(--mascot-eye)"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
          <path
            d="M39.2 35.6C40.4 33.6 43.6 33.6 44.8 35.6"
            stroke="var(--mascot-eye)"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
          <path
            d="M30.5 41.2C32.8 44.6 39.2 44.6 41.5 41.2"
            stroke="var(--mascot-eye)"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        </>
      ) : (
        <>
          <circle cx="29.8" cy="35" r="2.7" fill="var(--mascot-eye)" />
          <circle cx="42.2" cy="35" r="2.7" fill="var(--mascot-eye)" />
          <circle cx="28.9" cy="34.1" r="0.9" fill="#ffffff" opacity="0.9" />
          <circle cx="41.3" cy="34.1" r="0.9" fill="#ffffff" opacity="0.9" />
          <path
            d="M31.6 41.6C33.4 44 38.6 44 40.4 41.6"
            stroke="var(--mascot-eye)"
            strokeWidth="2.3"
            strokeLinecap="round"
          />
        </>
      )}

      {/* Cardamom spark satellite */}
      <path
        className="mascot-spark"
        d="M57 12L58.4 16.1L62.5 17.5L58.4 18.9L57 23L55.6 18.9L51.5 17.5L55.6 16.1L57 12Z"
        fill="var(--success)"
      />
      <circle className="mascot-dot" cx="15" cy="51" r="2.6" fill="var(--warn)" opacity="0.88" />
    </svg>
  )

  return (
    <span
      className={[
        'mascot',
        resolvedMood === 'thinking' ? 'mascot-active' : '',
        framed ? 'mascot-framed' : '',
      ].filter(Boolean).join(' ')}
      aria-hidden="true"
    >
      {svg}
    </span>
  )
}
