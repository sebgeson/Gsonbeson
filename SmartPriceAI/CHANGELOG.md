# Changelog

## 0.4.0a1 – checkout block without totals
- Record a checkout block for the active shopping list without needing prices or shipping. Older offers stay in history but are excluded until a valid later review.

## 0.4.0a1 – PR review follow-up
- A blocked checkout is recorded as unavailable and suppresses earlier prices for that merchant without deleting history.
- The standalone public catalog estimate requires an explicit snapshot; help points to the synthetic example.

## 0.4.0a1 – checkout correction follow-up
- Confirmed corrections replace conflicting or unreadable local records in comparisons; the original files remain available for audit.
- A manual quote requires explicit confirmation that the requested goods can be bought and checkout can proceed. Old rows without confirmation must be reviewed again.
- Regression checks exercise declined and approved corrections, persistence after restart, recovery from damaged files and refusal to save a blocked checkout.

## 0.4.0a1 – private guided candidate
- Added a Windows start file for the real, guided shopping workflow. Named lists and manually reviewed carts now survive restarts in a separate per-user folder.
- The guided package does not call TinySearch, merchant checkout APIs, or Sheets. Search links require a user click; no orders are placed.
- Kept the fictional demo in disposable storage. Historical captures are not shipped in the ZIP.
- Package checks now cover exact ZIP hashes, empty-profile startup, two reviewed checkout totals, restart without writes, and isolation when creating a second list.

## 0.2.0-dev
- Imported Skill v0.1.2 from Notion.
- Initial total-cost engine and regression test source.
- Live integrations and full quality scoring pending.
