type DishTheme =
  | 'bowl'
  | 'biryani'
  | 'dosa'
  | 'noodles'
  | 'pizza'
  | 'burger'
  | 'dessert'
  | 'drink'
  | 'garden'

function detectTheme(dishName: string, cuisine: string): DishTheme {
  const text = `${dishName} ${cuisine}`.toLowerCase()
  if (/biryani|pulao|khichdi|rice|fried rice|jeera/.test(text)) return 'biryani'
  if (/dosa|idli|uttapam|vada|south indian|sambar|appam/.test(text)) return 'dosa'
  if (/noodle|ramen|hakka|pasta|spaghetti|momo|chinese|asian|chow/.test(text)) return 'noodles'
  if (/pizza|flatbread|calzone|margherita|italian|garlic bread/.test(text)) return 'pizza'
  if (/burger|sandwich|wrap|roll|kathi|sub|shawarma|taco|pav/.test(text)) return 'burger'
  if (/dessert|sweet|cake|halwa|gulab|jamun|kheer|brownie|ice cream|pastry|waffle|mithai/.test(text)) return 'dessert'
  if (/chai|tea|coffee|lassi|shake|juice|smoothie|drink|beverage|mojito|soda/.test(text)) return 'drink'
  if (/salad|garden|green|bowl|poke|sprout|healthy|soup/.test(text)) return 'garden'
  return 'bowl'
}

const PALETTES: Record<DishTheme, { bg1: string; bg2: string; accent: string; secondary: string; plate: string }> = {
  bowl: { bg1: 'var(--ill-amber-a)', bg2: 'var(--ill-amber-b)', accent: '#d97706', secondary: '#b45309', plate: '#fffaf2' },
  biryani: { bg1: 'var(--ill-saffron-a)', bg2: 'var(--ill-saffron-b)', accent: '#c2410c', secondary: '#eab308', plate: '#fff7ed' },
  dosa: { bg1: 'var(--ill-gold-a)', bg2: 'var(--ill-gold-b)', accent: '#ca8a04', secondary: '#15803d', plate: '#fefce8' },
  noodles: { bg1: 'var(--ill-coral-a)', bg2: 'var(--ill-coral-b)', accent: '#dc2626', secondary: '#ea580c', plate: '#fff5f5' },
  pizza: { bg1: 'var(--ill-tomato-a)', bg2: 'var(--ill-tomato-b)', accent: '#e11d48', secondary: '#d97706', plate: '#fff7ed' },
  burger: { bg1: 'var(--ill-toast-a)', bg2: 'var(--ill-toast-b)', accent: '#b45309', secondary: '#16a34a', plate: '#fffbeb' },
  dessert: { bg1: 'var(--ill-berry-a)', bg2: 'var(--ill-berry-b)', accent: '#be185d', secondary: '#f59e0b', plate: '#fdf2f8' },
  drink: { bg1: 'var(--ill-tea-a)', bg2: 'var(--ill-tea-b)', accent: '#0f766e', secondary: '#d97706', plate: '#f0fdfa' },
  garden: { bg1: 'var(--ill-herb-a)', bg2: 'var(--ill-herb-b)', accent: '#059669', secondary: '#65a30d', plate: '#f0fdf4' },
}

export function FoodIllustration({
  dishName,
  cuisine,
  compact = false,
}: {
  dishName: string
  cuisine: string
  compact?: boolean
}) {
  const theme = detectTheme(dishName, cuisine)
  const palette = PALETTES[theme]

  return (
    <div
      className={`food-art ${compact ? 'food-art-compact' : ''}`}
      style={{
        background: `linear-gradient(135deg, ${palette.bg1} 0%, ${palette.bg2} 100%)`,
      }}
      aria-hidden="true"
    >
      {/* Subtle geometric background rings */}
      <span className="food-art-ring" />
      <svg
        viewBox="0 0 180 100"
        fill="none"
        className="food-art-svg"
        role="presentation"
        aria-hidden="true"
        focusable="false"
      >
        {theme === 'biryani' && (
          <g>
            <ellipse cx="90" cy="80" rx="44" ry="8" fill="#000" opacity="0.08" />
            <path d="M52 50C52 38 68 32 90 32C112 32 128 38 128 50L122 69C118 76 105 80 90 80C75 80 62 76 58 69L52 50Z" fill={palette.accent} />
            <ellipse cx="90" cy="48" rx="36" ry="12" fill={palette.plate} />
            <path d="M62 47C70 36 82 33 90 35C99 33 111 36 118 47" fill={palette.secondary} opacity="0.9" />
            <circle cx="80" cy="43" r="3" fill="#fff" opacity="0.7" />
            <circle cx="96" cy="41" r="2.5" fill="#dc2626" opacity="0.7" />
            <circle cx="104" cy="47" r="2.2" fill="#16a34a" opacity="0.75" />
            <path d="M78 26C78 21 82 19 80 14" stroke={palette.accent} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
            <path d="M92 24C92 19 96 17 94 12" stroke={palette.accent} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
            <path d="M106 27C106 22 109 20 108 16" stroke={palette.accent} strokeWidth="2.4" strokeLinecap="round" opacity="0.45" />
          </g>
        )}

        {theme === 'dosa' && (
          <g>
            <ellipse cx="90" cy="76" rx="58" ry="10" fill="#000" opacity="0.08" />
            <ellipse cx="90" cy="64" rx="56" ry="19" fill={palette.plate} stroke={palette.accent} strokeWidth="2" />
            <path d="M48 64L88 28C91 25 97 26 100 30L128 60C114 70 68 72 48 64Z" fill="#eab308" />
            <path d="M56 62L92 31L119 59" stroke="#a16207" strokeWidth="1.5" strokeDasharray="3 4" opacity="0.5" />
            <circle cx="123" cy="42" r="10" fill={palette.secondary} />
            <circle cx="123" cy="42" r="6.5" fill="#f0fdf4" />
            <circle cx="128" cy="64" r="9" fill="#ea580c" />
            <circle cx="128" cy="64" r="5.5" fill="#fff7ed" />
          </g>
        )}

        {theme === 'noodles' && (
          <g>
            <ellipse cx="90" cy="80" rx="42" ry="8" fill="#000" opacity="0.08" />
            <path d="M50 48H130L120 71C114 77 103 80 90 80C77 80 66 77 60 71L50 48Z" fill={palette.accent} />
            <ellipse cx="90" cy="48" rx="40" ry="10" fill={palette.plate} />
            <path d="M62 46C70 36 82 36 90 44C98 36 110 36 118 46" stroke={palette.secondary} strokeWidth="3.5" strokeLinecap="round" />
            <path d="M66 50C75 40 87 42 94 49C102 41 112 43 116 50" stroke="#f59e0b" strokeWidth="3" strokeLinecap="round" />
            <line x1="100" y1="16" x2="128" y2="50" stroke="#78350f" strokeWidth="3" strokeLinecap="round" />
            <line x1="112" y1="14" x2="132" y2="48" stroke="#92400e" strokeWidth="3" strokeLinecap="round" />
            <circle cx="78" cy="41" r="4" fill="#16a34a" />
          </g>
        )}

        {theme === 'pizza' && (
          <g>
            <ellipse cx="90" cy="79" rx="44" ry="8" fill="#000" opacity="0.08" />
            <path d="M56 33C76 20 104 20 124 33L90 80L56 33Z" fill="#f59e0b" />
            <path d="M53 34C75 18 105 18 127 34" stroke="#b45309" strokeWidth="8" strokeLinecap="round" />
            <path d="M63 39C79 30 101 30 117 39L90 73L63 39Z" fill="#fef08a" />
            <circle cx="80" cy="43" r="5" fill={palette.accent} opacity="0.88" />
            <circle cx="100" cy="44" r="4.5" fill={palette.accent} opacity="0.88" />
            <circle cx="90" cy="57" r="4.5" fill={palette.accent} opacity="0.88" />
            <circle cx="88" cy="39" r="3" fill="#15803d" />
            <circle cx="96" cy="53" r="2.5" fill="#15803d" />
          </g>
        )}

        {theme === 'burger' && (
          <g>
            <ellipse cx="90" cy="79" rx="42" ry="8" fill="#000" opacity="0.08" />
            <path d="M56 46C56 28 124 28 124 46H56Z" fill="#d97706" />
            <circle cx="76" cy="35" r="1.8" fill="#fef3c7" />
            <circle cx="90" cy="32" r="1.8" fill="#fef3c7" />
            <circle cx="104" cy="36" r="1.8" fill="#fef3c7" />
            <path d="M52 51C62 46 72 56 82 51C92 46 102 56 112 51C120 47 126 51 128 51" stroke={palette.secondary} strokeWidth="5.5" strokeLinecap="round" />
            <rect x="54" y="54" width="72" height="8" rx="4" fill="#78350f" />
            <path d="M58 62H122L116 68L108 62Z" fill="#facc15" />
            <rect x="56" y="64" width="68" height="11" rx="5.5" fill="#b45309" />
          </g>
        )}

        {theme === 'dessert' && (
          <g>
            <ellipse cx="90" cy="80" rx="46" ry="8" fill="#000" opacity="0.08" />
            <ellipse cx="90" cy="71" rx="46" ry="11" fill={palette.plate} />
            <path d="M62 48L118 48L112 69H68L62 48Z" fill="#fbcfe8" />
            <path d="M60 49C68 38 78 44 90 36C102 44 112 38 120 49" fill={palette.accent} />
            <circle cx="90" cy="29" r="7" fill="#dc2626" />
            <path d="M90 22C93 17 98 16 101 18" stroke="#15803d" strokeWidth="2.4" strokeLinecap="round" />
            <circle cx="76" cy="58" r="2.5" fill={palette.secondary} />
            <circle cx="90" cy="60" r="2.5" fill="#ec4899" />
            <circle cx="104" cy="57" r="2.5" fill={palette.secondary} />
          </g>
        )}

        {theme === 'drink' && (
          <g>
            <ellipse cx="90" cy="81" rx="34" ry="7" fill="#000" opacity="0.08" />
            <path d="M68 36H112L106 76C105 78 103 80 100 80H80C77 80 75 78 74 76L68 36Z" fill={palette.plate} stroke={palette.accent} strokeWidth="2.5" />
            <path d="M71 48H109L105 74C104 76 102 77 100 77H80C78 77 76 76 75 74L71 48Z" fill={palette.secondary} opacity="0.88" />
            <line x1="94" y1="16" x2="87" y2="54" stroke={palette.accent} strokeWidth="3.5" strokeLinecap="round" />
            <path d="M64 34C64 26 116 26 116 34H64Z" fill="#fff" opacity="0.92" />
            <circle cx="84" cy="62" r="3" fill="#fff" opacity="0.45" />
            <circle cx="96" cy="66" r="2.2" fill="#fff" opacity="0.45" />
          </g>
        )}

        {theme === 'garden' && (
          <g>
            <ellipse cx="90" cy="79" rx="44" ry="8" fill="#000" opacity="0.08" />
            <path d="M48 48H132L122 70C115 76 103 79 90 79C77 79 65 76 58 70L48 48Z" fill={palette.plate} stroke={palette.accent} strokeWidth="2" />
            <path d="M58 48C62 32 76 28 84 42" fill={palette.accent} />
            <path d="M122 48C118 32 104 28 96 42" fill={palette.secondary} />
            <circle cx="90" cy="40" r="11" fill="#84cc16" opacity="0.9" />
            <circle cx="76" cy="45" r="5" fill="#ef4444" />
            <circle cx="104" cy="46" r="4.5" fill="#f97316" />
            <circle cx="90" cy="41" r="3" fill="#fef08a" />
          </g>
        )}

        {theme === 'bowl' && (
          <g>
            <ellipse cx="90" cy="79" rx="44" ry="8" fill="#000" opacity="0.08" />
            <path d="M50 48H130L121 71C114 77 103 80 90 80C77 80 66 77 59 71L50 48Z" fill={palette.accent} />
            <ellipse cx="90" cy="48" rx="40" ry="12" fill={palette.plate} />
            <ellipse cx="90" cy="48" rx="33" ry="8.5" fill={palette.secondary} opacity="0.88" />
            <path d="M72 47C78 42 84 43 88 47" stroke="#fef3c7" strokeWidth="2.5" strokeLinecap="round" opacity="0.85" />
            <circle cx="102" cy="48" r="3" fill="#16a34a" />
            <circle cx="94" cy="45" r="2.2" fill="#fff" opacity="0.7" />
            <path d="M78 30C78 24 82 22 80 16" stroke={palette.accent} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
            <path d="M94 27C94 21 98 19 96 13" stroke={palette.accent} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
          </g>
        )}
      </svg>
      <span className="food-art-tag">Illustration</span>
    </div>
  )
}
