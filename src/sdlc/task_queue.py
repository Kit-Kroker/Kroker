"""The Temporal task queue name, in a framework-free leaf module.

worker.py re-exports TASK_QUEUE for its existing importers (cli.py, benchmarks/cli.py,
schedules/apply.py, the dashboard), but importing the constant must not cost the 3 s worker
import or construct the agent registry at import time (022 research R5) — operator/runtime.py
and the MCP bridge import this module alone. Since 027 T220 it is the orchestrator class,
``kroker-orchestrator``, where every new run starts (workflows only; activities go to their
class queues). The old core queue, ``ai-sdlc``, is ``pools.OLD_CORE_QUEUE``: a literal here
and there, because pools is a leaf and neither module may import the other; a test holds the
two apart, and the drain keeps the old one served until its last run closes.
"""

TASK_QUEUE = "kroker-orchestrator"
