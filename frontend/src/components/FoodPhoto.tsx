import { useState } from 'react'
import { UtensilsCrossed } from 'lucide-react'
import { foodPhoto } from '../foodPhotos'

export function FoodPhoto({
  dishName,
  compact = false,
  iconFallback = false,
}: {
  dishName: string
  compact?: boolean
  iconFallback?: boolean
}) {
  const src = foodPhoto(dishName)
  const [failedSrc, setFailedSrc] = useState<string>()
  const available = src && failedSrc !== src

  return (
    <figure className={`food-photo ${compact ? 'food-photo-compact' : ''}`}>
      {available ? (
        <>
          <img src={src} alt="" loading="lazy" decoding="async" width={300} height={300}
            onError={() => setFailedSrc(src)} />
          <figcaption className="food-photo-caption">Representative photo</figcaption>
        </>
      ) : iconFallback ? (
        <div className="food-photo-fallback food-photo-icon-fallback" aria-hidden="true">
          <UtensilsCrossed size={18} />
        </div>
      ) : (
        <div className="food-photo-fallback">Photo unavailable</div>
      )}
    </figure>
  )
}
