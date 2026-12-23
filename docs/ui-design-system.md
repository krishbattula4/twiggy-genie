# Twiggy interface

P2 provides a responsive empty shell, home and missing-page routes, system/light/dark select and an API status with retry. There is no live cart, chat, trace or order. The shell has no motion. Design for current evergreen browsers with light-dark() support.

| Role | Light | Dark |
|---|---|---|
| Canvas | #fff8ef cream | #18191b charcoal |
| Card | #fffdfa | #242528 graphite |
| Text / secondary | #30251e / #675a50 | #fff8ef / #c8c4bf |
| Accent on surface | #af3904 | #ff955b |
| Planned success | #096449 | #58dfad |

Use system sans, a 16px reading size, restrained bold headings and 4px spacing increments. Place dark ink on bright orange fills. Pair status colours with labels and icons. Check normal text at 4.5:1 and controls at 3:1 in both modes before release.

Below 48rem lead with Genie and stack panels. From 48rem show history beside chat with cart below. From 68rem keep history left, conversation central and live cart above redacted traces at right. For the later ordering UI keep cart totals reachable on mobile, use focus-trapped sheets with Escape and return focus, and keep message order logical at 200% zoom.

Future shadcn/ui components should reuse CSS tokens. Give food cards an ID, variant, rupee price, explicit veg/egg/nonveg and Jain flags, disclosed allergens and uncertainty. Use locally hosted original or licensed dish photography with a visible representative-image disclosure and a plain fallback for unknown or missing images. No invented reviews, offers, nutrition, fees or ETA. Use an original rounded spark mascot as decoration with an empty text alternative.

Preserve the skip link, headings, visible focus and native controls. Save only theme locally and follow system changes while in system mode. Use polite status regions for progress and announce failures with a recovery action. Batch streamed announcements by sentence. Disable decorative transitions under prefers-reduced-motion. Test keyboard-only use, screen readers, narrow widths and offline errors.
