# Verification record: 027 P7 console, BE track

## T215: FR-CON-006 is NOT complete at runtime

T215 built and tested the grant-to-environment builder (`src/sdlc/sandbox/environment.py`) and
removed the worker's environment from the shells that run repository code. **No coding task uses
the builder yet**: a task carries no project id, and a harness still gets the worker's
`ANTHROPIC_*` variables. T726 is the row that enforces it (after T215 and T711). Do not read the
T215 tick as FR-CON-006 met.
