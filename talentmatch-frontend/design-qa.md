# Design QA — TalentMatch desktop homepage cinematic redesign

## Evidence

- Design target: `D:\2\talentmatch-frontend\design-qa-assets\home-redesign-refs\talentmatch-home-combined-target.png`
- Latest implementation capture: `D:\2\talentmatch-frontend\design-qa-assets\home-cinematic\hero-final.png`
- Full target/implementation comparison: `D:\2\talentmatch-frontend\design-qa-assets\home-cinematic\comparison-final-latest.png`
- Focused title comparison: `D:\2\talentmatch-frontend\design-qa-assets\home-cinematic\focus-title-final.png`
- Focused product-mosaic comparison: `D:\2\talentmatch-frontend\design-qa-assets\home-cinematic\focus-mosaic-final.png`
- Job-section verification: `D:\2\talentmatch-frontend\design-qa-assets\home-cinematic\jobs-final-section.png`
- Local preview: `http://127.0.0.1:3000/`
- Browser viewport: 1440 × 1024 CSS px, DPR 1.5
- Target pixels: 1487 × 1058
- Implementation screenshot pixels: 2160 × 1536
- Comparison normalization: both visuals rendered at 1440 × 1024 inside one 2880 × 1072 canvas
- State: desktop guest homepage, splash dismissed, realistic homepage data loaded

## Design fidelity

- The redesign keeps the project header, Noto Sans SC / JetBrains Mono typography, navy text, TalentMatch blue, pale data surfaces and existing product navigation.
- The hero follows the selected combined direction: oversized kinetic headline on the left, a vertical chapter rail in the middle and a flat product-UI mosaic on the right.
- All people imagery was removed. The visual field now combines existing TalentMatch product screens with the approved blue geometric collage.
- The former decorative network effect is gone. Motion is expressed through title translation, clipped panel entrances, UI-image scale and chapter-based scroll transitions.
- The first viewport flows directly into the verified-data chapter, making the page read as one editorial system rather than disconnected sections.
- The large `546` figure represents total verified data, while `10` represents the currently loaded live opportunities. The figures no longer duplicate or imply false live inventory.
- The product-story chapter uses the same grid, line, color and spacing logic as the hero, with a sticky collage and staggered content transition.
- The job section reuses the production `.priority-job-card` structure from 岗位管理 → 在线岗位 → 全部招聘岗位.
- The job fan appears only after “从职能出发，找到真正合适的机会” is reached. It docks exactly to the lower-left viewport edge, supports full-sector selection, filters the cards, and retains the same circular hub when collapsed.
- Empty job categories are not rendered. Remaining sectors recalculate to fill the complete quarter circle.
- Labels, icons and counts align along each sector’s radial direction; the selected sector uses the complete TalentMatch-blue fill without inherited dark focus or active styling.

## Interaction verification

- Splash “开始探索”: enters the homepage and completes the title-to-header transition.
- Hero “了解真实数据”: scrolls to `#home-real-data`.
- Hero “进入工作台”: opens the guest authentication dialog.
- Job fan product sector: selects 产品设计 and filters to one matching card.
- Fan center control: collapses the fan to the same circular lower-left hub.
- Collapsed hub: restores the complete fan.
- Reverse scrolling above the job chapter: hides and resets the fan.
- Header, job cards and category controls remain interactive.
- No horizontal document overflow at the desktop viewport.
- Browser console: no warnings or errors.
- `npm run lint`: passed.
- `npm run build`: passed; only the existing Vite large-chunk advisory remains.

## Comparison history

- Pass 1 P1: the hero was too tall, the helper overlapped the mosaic, both key figures read as `546`, and the headline was visibly smaller than the target.
- Fix: reduced hero and mosaic height, removed the overlapping helper, made the live count truthful and increased the headline scale.
- Pass 2 P2: the concept target’s abstract chart cards did not communicate the existing product’s real interface.
- Fix: kept the selected composition but replaced decorative charts with authentic TalentMatch UI captures, preserving product truth.
- Pass 3 P2: the reference concept showed the fan inside the first viewport, conflicting with the earlier requirement that it appear only at the job chapter.
- Fix: preserved the requested section-scoped fan trigger and used the verified-data chapter as the first-viewport continuation.
- Final pass: headline scale, mosaic crop, chapter rail, job-section trigger, category selection, collapse/restore behavior and console state verified at 1440 × 1024.

## Remaining observations

- P3: the implementation keeps the existing secondary hero CTA for product utility, while the concept visual uses a single primary CTA.
- P3: authentic product screens are naturally denser than the simplified concept cards; the composition and motion hierarchy still match the selected direction.

No actionable P0, P1 or P2 findings remain.

final result: passed
