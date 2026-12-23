"""The Temporal task queue name, in a framework-free leaf module.

worker.py re-exports TASK_QUEUE for its existing importers (cli.py, benchmarks/cli.py,
schedules/apply.py, the dashboard), but importing the constant must not cost the 3 s worker
import or construct the agent registry at import time (022 research R5) — operator/runtime.py
and the MCP bridge import this module alone. Since 027 T203 it is also the old core queue the
drain keeps served (``pools.OLD_CORE_QUEUE``, equal by a test) until T220 moves new runs.
"""

TASK_QUEUE = "ai-sdlc"
