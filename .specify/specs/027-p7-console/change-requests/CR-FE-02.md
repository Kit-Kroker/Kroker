# CR draft — the create-chat request cannot carry the Home composer's choices (T1502)

Additive, for the next minor of the control-plane contract. Number it
CR-FE-02 and file it in `specs/027-p7-console/change-requests/`, same flow
as CR-FE-01.

**What the screen does today.** v14 §2.1 gives the Home composer three
choices next to the run pill: a graph (Auto graph, or one of the shipped
graphs), a mode (Build, or Plan first which stops at `gate.plan`) and a
budget (no budget, $10, $20; the prototype titles it `run_budget_usd`). The
console renders all three and cycles them, but `POST /chat/threads`
(`CreateThreadRequest`) takes only `project_id`, `title` and `text`. The
choices are therefore display-only: a person can pick "Plan first" and the
run that follows the confirmed card is not told.

**Asks**
1. Optional fields on `CreateThreadRequest`: `graph` (a shipped graph name,
   absent for Auto), `execution_mode` (`build` | `plan_first`, absent means
   `build`) and `run_budget_usd` (number, absent means no budget).
2. The proposed "Queue work" card echoes them in its rows, so the person
   confirms what will run (v14 §2.1: "nothing starts until the user
   confirms").
3. The hint under the box says "you are asked at N HARD gates" in the
   prototype. The console has no readable count of HARD gates for the chosen
   graph, so the hint omits the number. Ask: the count on the graph summary,
   or confirm the omission is final.

**Until then.** The console sends project and text only, and the composer
emits the three choices in its payload so no screen change is needed when
the fields arrive. Tests pin that the request body carries no other field.
