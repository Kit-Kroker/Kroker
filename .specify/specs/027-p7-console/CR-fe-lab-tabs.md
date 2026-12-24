# CR-fe-lab-tabs: what v14 §17.2-§17.5 shows and the API does not serve

Task T2107. The screen never invents these (FR-X-018).

1. **Island cards** carry only id, change and "not a parent". Status,
   validation and parent are joined from the experiments read; a card with no
   registry row shows none of them.
2. **Validation quota.** No field serves the daily run quota, so the card says
   there is one without a number (FR-LAB-012). Free-text `metadata` other than
   `cases` is not shown.
3. **Health units and notes.** The series carry bare numbers. The screen reads
   `flagged_share` and `island_diversity` as fractions, `cost_per_point` as
   dollars. The note compares the first point with the last; the prototype's
   "top island 41% of finalists" is not served. "Rising" is last above first,
   since thresholds are not set yet (FR-LAB-014).
4. **Rules draft.** With no draft standing the read is 404 and the screen can
   only say it could not load it; nothing opens a first draft.
5. **"Demo"** is left out of the health footnote: the tiles show registry data
   or nothing.
