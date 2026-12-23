// Approved original representative photo assets. Catalog strings never form
// arbitrary URLs: a normalized name must match this local allowlist.
const photoNames = new Set([
  'aloo-paratha', 'bhel-puri', 'butter-chicken', 'chettinad-chicken',
  'chicken-kathi-roll', 'chilli-paneer', 'chocolate-brownie', 'chole-bhature',
  'crab-masala', 'dabeli', 'dal-makhani', 'egg-biryani', 'egg-fried-rice',
  'fish-fry', 'fruit-custard', 'grilled-chicken-bowl', 'gulab-jamun',
  'hyderabadi-chicken-biryani', 'idli-sambar', 'jeera-rice', 'kadai-paneer',
  'kung-pao-chicken', 'lemon-rice', 'masala-dosa', 'medu-vada', 'millet-khichdi',
  'mutton-biryani', 'mysore-masala-dosa', 'paneer-biryani', 'paneer-butter-masala',
  'paneer-tikka-salad', 'pani-puri', 'pav-bhaji', 'peanut-chikki', 'prawn-curry',
  'quinoa-salad', 'rasmalai', 'rava-upma', 'rogan-josh', 'schezwan-fried-rice',
  'sprouts-chaat', 'vada-pav', 'veg-dum-biryani', 'veg-hakka-noodles',
  'veg-manchurian', 'veg-thali-coastal',
])

export function foodPhoto(dishName: string): string | undefined {
  const name = dishName.normalize('NFKC').toLowerCase().trim()
    .replace(/\s*\(\s*(regular|large|special|combo)\s*\)\s*$/u, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  return photoNames.has(name) ? `/food/${name}.webp` : undefined
}
