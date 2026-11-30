---
name: print-image
description: Rules and prompt template for Print.Drip images — "3D print mode" reference images for Tripo/Hi3D image-to-3D, and catalog / Instagram product cards. Use for any image generation, background removal, catalog layout, or reference image destined for a 3D model.
---

# /print-image

## A. 3D print mode (image → Tripo/Hi3D)
Every image must have:
- **real alpha transparency.** Never a checkerboard. Check that the PNG has an alpha channel: `python -c "from PIL import Image;im=Image.open(p);print(im.mode)"` should print RGBA, with corner pixels at alpha 0.
- the subject isolated, with **no shadows** and no dramatic lighting
- **flat, clearly separated colours**, at most **4 filament colours**
- recognisable faces and features (Pixar, Funko or chibi style; no photoreal gradients)
- print-friendly geometry:
  - integrated base
  - about 45° transitions
  - nothing floating or thin
  - no tiny text (it fails in image-to-3D)

Prompt template:
```
<subject>, stylized <chibi/Funko/Pixar> figurine, standing on an integrated round base,
flat solid colours limited to: <c1>, <c2>, <c3>, <c4>; clean separated colour regions,
no shadows, no gradients, no background, transparent background, front 3/4 view,
thick sturdy limbs, no thin or floating parts
```

## B. Catalog / Instagram cards
- **Always use the owner's real product photos.** Never generate look-alikes. Only remove the background.
- Layout:
  - Print.Drip logo at the top
  - product in the centre
  - name and ₹price bottom-left
  - Instagram QR (@print.drip.in) bottom-right
- Also offer a no-price variant.
- Keep the branding consistent across the set, and the same size per channel (1080×1350 for IG feed, 1080×1920 for status).
- **Canva:** if the Canva MCP is connected, use its brand kit. Say what is proposed and what was actually created.
