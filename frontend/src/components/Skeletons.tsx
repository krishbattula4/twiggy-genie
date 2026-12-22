export function CatalogSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="catalog-grid" aria-label="Loading restaurants and dishes" aria-busy="true">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="skeleton-card">
          <div className="skeleton skeleton-art" />
          <div className="skeleton-body">
            <div className="skeleton skeleton-pill" />
            <div className="skeleton skeleton-title" />
            <div className="skeleton skeleton-line" />
            <div className="skeleton skeleton-btn" />
          </div>
        </div>
      ))}
    </div>
  )
}

export function CartSkeleton() {
  return (
    <div className="skeleton-stack" aria-label="Loading cart" aria-busy="true">
      <div className="skeleton skeleton-box" />
      <div className="skeleton skeleton-line" />
      <div className="skeleton skeleton-btn" />
    </div>
  )
}

export function OrdersSkeleton() {
  return (
    <div className="skeleton-stack" aria-label="Loading orders" aria-busy="true">
      <div className="skeleton skeleton-box" />
      <div className="skeleton skeleton-box" />
    </div>
  )
}
