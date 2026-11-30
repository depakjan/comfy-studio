---
name: price
description: Price a Print.Drip product with the full cost formula (filament incl. purge, machine time, electricity, failures, packaging, labour, finishing, commission, shipping, margin), per sales channel. Never price on filament weight alone. Use for any cost, price, quote, margin or "how much should I charge" question.
---

# /price — full-cost pricing

## Working figures (as used in SALES_PLAN / CHRISTMAS_HERO_DESIGNS)
- **Confirm before using:** ask "₹800/kg PLA still current?" once per session, and confirm any figure marked CONFIRM.
- **If the owner gives a figure, use the owner's.**

| Item | Default | Source |
|---|---|---|
| PLA | ₹800/kg (range ₹800–900) | BUSINESS_CONTEXT §4 |
| Purge (multicolour, batched) | from the slicer; about 1–3 g/piece batched on the A1 | slicer |
| Machine time | ₹11/hr (₹10 wear + ₹1 electricity, about 0.1 kWh × ₹8) | CHRISTMAS_HERO_DESIGNS |
| Failure allowance | 10% of material + machine | SALES_PLAN |
| Packaging | ₹1/BOPP bag (+ box/insert if used, CONFIRM) | §4 |
| Labour | ₹25 per piece at about 10 min (₹50 for QR setup) — about ₹150/hr | SALES_PLAN |
| Painting / finishing | minutes × ₹150/hr (CONFIRM) | — |
| Hardware | puck light, bell, magnets, LEDs at actual cost (CONFIRM) | — |
| Online commission + shipping | +₹60–90 per shipped order (recheck Meesho/Shiprocket rates) | SALES_PLAN |

## Formula
```
material = (g_part + g_purge) / 1000 × ₹/kg
machine  = hours × ₹11
base     = (material + machine) × 1.10 + packaging + labour + finishing + hardware
channel  = base + commission + shipping        # online only
price    = round_up_to_x99(max(channel / (1 − target_margin), market_anchor))
```
- **Target margin:** at least 50% for personalised items, at least 35% for catalogue items. Check against competitor prices.
- **Grams and time:** use **slicer** numbers, never mesh solid volume. In a cloud session without a slicer, give a range and mark it "pending PC check".
- **Batching:** per-piece time = plate time ÷ pieces (Octopus: 16/plate, 50 min).

## Output (keep it short)
| Line | ₹ |, then the price per channel (WhatsApp/offline, Instagram DM, Meesho), the margin ₹ and %, and the break-even quantity if there is tooling.
Mark the price a **hypothesis** until orders confirm it.
The Business Calculator tool (V3.9) is the owner's app for quotes and invoices; keep the numbers consistent with it.
