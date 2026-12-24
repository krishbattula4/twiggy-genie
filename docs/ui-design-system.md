# Twiggy Genie interface

The product name is written "Twiggy Genie", with no plus sign. The current order screens are described under [Order progress](#order-progress). The next sections record the original P2 foundation.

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

## Order progress

Every stage is driven by server events. Animations never decide or announce a stage.

| Stage | Picture | Movement |
|---|---|---|
| Placed, accepted | Kitchen ticket | Gentle bob |
| Preparing | Pot on a flame | Steam, rattling lid, flicker |
| On the way | Delivery bike on a street with the destination house | Bike travels with the simulated time. Wheels, road and skyline move |
| Delivered | House, parcel and success mark | One success ring |

- The bike appears only on the way. A separate marker shows progress along all stages.
- "Simulated time left" counts down to the server's own deadline, using the server's clock, so a wrong device clock does not matter.
- "Real-world estimate" stays separate and shows cooking plus distance-based travel time. When the simulation is faster, the card says how long it takes.
- Orders that are not selected are read once when their next stage is due, so their delivery is announced too.
- Confetti plays once, only when the page sees the order change. Opening an old order or refreshing never replays it.
- Reduced motion removes confetti and all movement. The pictures, still steam, text and live updates remain.
- From 68rem Orders uses up to 100rem of width, with the timeline beside the receipt.
- Dietary labels over photographs have an opaque background and at least 4.5:1 text contrast in both themes.
- `favicon.svg`, `favicon.ico` and `apple-touch-icon.png` use the original spark mascot.

## Group order page

Group order has its own navigation entry. Creating a group shows the invitation link and eligible restaurants at once. Add and quantity controls sit on each dish. The shared basket stays beside the menu on desktop. On mobile a sticky button jumps to it. Members refresh every three seconds while the page is visible. Hosts review and approve in the main column, with a separate dialog for the second approval.

## Chat spacing

The conversation fills the space above the message box. The welcome is centred. Short chats rest on the message box with an introduction and ideas above and below. A last odd recommendation spans the free columns.

## Signed-in window and Genie scrolling

- The signed-in page never scrolls. The conversation, cart, trace, history and each view scroll inside their own area. Every scroll area is a positioned element, so hidden labels inside it cannot stretch the page.
- Genie follows new content only after the customer sends a message or while they are at the latest message. Otherwise nothing moves and "Jump to latest" appears, marked "New" when something arrived.
- Automatic positioning is never animated. It shows what the reply produced: options, the approval or the order.
- Short windows and high zoom hide the footer and secondary notes, never controls.
- Options sit under the reply that found them, in one row of compact cards that scrolls sideways. "Show all" opens a grid. Older searches stay as "Earlier options" without buttons or numbers, because "option 1" always means the newest search.

## Allergies and passwords

- Allergies use one button per recorded label plus free text. An unclear term is explained, with only the choices that are safe to offer. Text left in the box is saved.
- One notice explains paused ordering in Genie, Catalog and Group order, with a button to clarify it.
- Passwords are hidden by default. An eye button inside the field shows or hides them. Sending the form or changing between sign-in and registration hides them again.
