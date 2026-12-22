import type { ReactNode } from 'react'
import { AlertTriangle, Clock, Egg, Flame, Leaf, Star, UtensilsCrossed } from 'lucide-react'
import { formatEta, type Dish, type Estimate, type Restaurant } from '../api'
import { FoodIllustration } from './FoodIllustration'

function DietBadge({ vegType, jain }: { vegType: string; jain: boolean }) {
  const kind = vegType === 'veg' ? 'veg' : vegType === 'egg' ? 'egg' : 'nonveg'
  const label = kind === 'veg' ? 'Veg' : kind === 'egg' ? 'Egg' : 'Non-veg'
  return (
    <span className="diet-group">
      <span className={`badge badge-${kind}`}>
        {kind === 'veg' ? (
          <Leaf aria-hidden size={12} />
        ) : kind === 'egg' ? (
          <Egg aria-hidden size={12} />
        ) : (
          <UtensilsCrossed aria-hidden size={12} />
        )}
        <span>{label}</span>
      </span>
      {jain && (
        <span className="badge badge-jain">
          <span>Jain-friendly</span>
        </span>
      )}
    </span>
  )
}

function SpiceMeter({ level }: { level: number }) {
  const clamped = Math.max(0, Math.min(5, Math.round(level)))
  return (
    <span className="spice-pill" aria-label={`Catalog spice ${clamped} of 5${clamped === 0 ? "; meaning unverified" : ""}`}>
      <Flame aria-hidden size={12} />
      <span className="spice-dots" aria-hidden="true">
        {[1, 2, 3, 4, 5].map(dot => (
          <i key={dot} className={dot <= clamped ? 'is-lit' : ''} />
        ))}
      </span>
      <span className="spice-text">Spice {clamped}/5{clamped === 0 ? " · unverified" : ""}</span>
    </span>
  )
}

export function FoodCard({
  restaurant,
  dish,
  eta,
  isMenuView = false,
  index,
  compact = false,
  actions,
}: {
  restaurant: Restaurant
  dish: Dish
  eta?: Estimate | null
  isMenuView?: boolean
  index?: number
  compact?: boolean
  actions?: ReactNode
}) {
  const allergens = dish.allergens
  const unknownAllergens = allergens === null
  const ratingValue = isMenuView ? dish.rating : restaurant.rating
  const ratingLabel = `${isMenuView ? "Dish" : "Restaurant"} rating ${ratingValue ?? "unavailable"}`
  const heading = isMenuView ? dish.name : restaurant.name
  const subtitle = isMenuView ? dish.id : `${restaurant.cuisine} · ${restaurant.id}`

  if (compact) {
    return (
      <article className="food-card food-card-compact">
        <div className="food-compact-row">
          <div className="food-compact-visual">
            <FoodIllustration dishName={dish.name} cuisine={restaurant.cuisine} compact />
            {index != null && (
              <span className="choice-badge tabular" aria-hidden="true">#{index}</span>
            )}
          </div>
          <div className="food-compact-main">
            <div className="food-card-header">
              <div className="food-card-title-wrap">
                <h3 className="food-card-title">
                  {index != null && <span className="sr-only">Option {index}: </span>}
                  {heading}
                </h3>
                <div className="food-compact-badges">
                  <DietBadge vegType={dish.veg_type} jain={dish.jain_friendly} />
                  <span className="rating-inline tabular" aria-label={ratingLabel}>
                    <Star aria-hidden size={11} fill="currentColor" />
                    <span>{ratingValue ?? "—"}</span>
                  </span>
                </div>
              </div>
              <div className="food-card-price tabular">₹{dish.price.toLocaleString('en-IN')}</div>
            </div>

            <div className="food-card-meta">
              <span className="muted-code">{subtitle}</span>
              <SpiceMeter level={dish.spice_level} />
              {eta && (
                <span className="eta-inline tabular">
                  <Clock aria-hidden size={11} />
                  <span>{formatEta(eta)}</span>
                </span>
              )}
              {restaurant.is_open === false && <span className="badge badge-danger">Closed</span>}
            </div>

            <p className={`allergen-line ${unknownAllergens ? 'allergen-unknown' : ''}`}>
              {unknownAllergens && <AlertTriangle aria-hidden size={12} />}
              <span>
                Allergens: {unknownAllergens ? 'incomplete (verify)' : allergens.length ? allergens.join(', ') : 'none listed'}
              </span>
            </p>
          </div>
        </div>
        {actions && <div className="food-card-actions">{actions}</div>}
      </article>
    )
  }

  return (
    <article className="food-card">
      <div className="food-card-visual">
        <FoodIllustration dishName={dish.name} cuisine={restaurant.cuisine} />
        <div className="food-visual-top">
          <DietBadge vegType={dish.veg_type} jain={dish.jain_friendly} />
          <span className="rating-pill" aria-label={ratingLabel}>
            <Star aria-hidden size={11} fill="currentColor" />
            <span className="tabular">{ratingValue ?? "—"}</span>
          </span>
        </div>
        {index != null && (
          <span className="choice-badge tabular" aria-hidden="true">
            #{index}
          </span>
        )}
      </div>

      <div className="food-card-body">
        <div className="food-card-header">
          <div className="food-card-title-wrap">
            <h3 className="food-card-title">
              {index != null && <span className="sr-only">Option {index}: </span>}
              {heading}
            </h3>
            <p className="food-card-sub">{subtitle}</p>
          </div>
          <div className="food-card-price tabular">₹{dish.price.toLocaleString('en-IN')}</div>
        </div>

        <div className="food-card-meta">
          {!isMenuView && (
            <span className="dish-preview">
              {dish.name} <span className="muted-code">({dish.id})</span>
            </span>
          )}
          <SpiceMeter level={dish.spice_level} />
          {eta && (
            <span className="eta-inline tabular">
              <Clock aria-hidden size={12} />
              <span>{formatEta(eta)}</span>
            </span>
          )}
          {restaurant.is_open === false && (
            <span className="badge badge-danger">Closed</span>
          )}
        </div>

        <p className={`allergen-line ${unknownAllergens ? 'allergen-unknown' : ''}`}>
          {unknownAllergens && <AlertTriangle aria-hidden size={12} />}
          <span>
            Listed allergens — {unknownAllergens ? 'incomplete metadata (verify)' : allergens.length ? allergens.join(', ') : 'none listed'}
          </span>
        </p>

        {actions && <div className="food-card-actions">{actions}</div>}
      </div>
    </article>
  )
}
