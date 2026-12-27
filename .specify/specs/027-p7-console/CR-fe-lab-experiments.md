# CR-fe-lab-experiments: what v14 §17.1 shows and the API does not serve

Task T2106. The screen never invents these (FR-X-018).

1. **Diff vs parent.** `Experiment` has no diff or file path. The detail says
   the diff is not served.
2. **Anti-gaming gate results** (FR-LAB-004). `Experiment` has no gate
   results. The three rules are listed; no pass or fail is claimed.
3. **"live" mark.** Nothing marks the experiment behind the live version, so no
   row is marked (FR-LAB-010 not met for this mark).
4. **Publish condition.** The live version's hidden score is not served, so the
   publish button shows for every `scored` experiment and the server decides
   (FR-LAB-008).
5. **Hypothesis link.** It points at `/brain?doc=<ref>`, but the Brain screen
   reads only `tab`, so it does not open the document yet.
6. **Bench name** in the header is fixed text from the spec; no read serves it.
7. **1280 px.** The prototype's eleven fixed columns do not fit beside the
   430 px detail; the registry scrolls sideways inside its own column.
