import { useCallback, useEffect, useState } from 'react'
import { UtensilsCrossed } from 'lucide-react'
import { foodPhoto } from '../foodPhotos'

/** A photo keeps its space from the first paint, shows a soft placeholder and then fades in. */
export function FoodPhoto({
  dishName,
  compact = false,
  iconFallback = false,
  eager = false,
}: {
  dishName: string
  compact?: boolean
  iconFallback?: boolean
  /** For cards visible at once. Others load as they come near the screen. */
  eager?: boolean
}) {
  const src = foodPhoto(dishName)
  const [loadedSrc, setLoadedSrc] = useState<string>()
  const [failure, setFailure] = useState<{ src: string; times: number }>()
  const times = failure && failure.src === src ? failure.times : 0
  const retrying = times === 1
  const available = src && times < 3
  // One lost request on a weak connection is asked for again before the photo is given up.
  useEffect(() => {
    if (!src || !retrying) return
    const timer = window.setTimeout(() => setFailure({ src, times: 2 }), 1200)
    return () => window.clearTimeout(timer)
  }, [src, retrying])
  // A cached photo can be complete before React listens for it.
  const seen = useCallback((image: HTMLImageElement | null) => {
    if (image?.complete && image.naturalWidth) setLoadedSrc(src)
  }, [src])

  return (
    <figure className={`food-photo ${compact ? 'food-photo-compact' : ''} ${available && loadedSrc !== src ? 'is-loading' : ''}`}>
      {available ? (
        <>
          {retrying ? <div className="food-photo-fallback" aria-hidden="true" /> : (
            <img ref={seen} src={src} alt="" loading={eager ? 'eager' : 'lazy'} fetchPriority={eager ? 'high' : 'auto'}
              decoding="async" width={300} height={300} onLoad={() => setLoadedSrc(src)}
              onError={() => setFailure({ src, times: times + 1 })} />
          )}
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
