import { useState } from 'react'
import { foodPhoto } from '../foodPhotos'

export function FoodPhoto({ dishName, compact = false }: { dishName: string; compact?: boolean }) {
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
      ) : (
        <div className="food-photo-fallback">Photo unavailable</div>
      )}
    </figure>
  )
}
