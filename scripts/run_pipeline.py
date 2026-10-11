from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))


async def run(args: argparse.Namespace) -> None:
    if args.fake:
        from tests.fakes.fake_llm import FakeChatModel

        llm = FakeChatModel()
        repository = retriever = memory_manager = None
    else:
        raise RuntimeError("The live LLM harness is not configured yet.")

    from app.graph.workflow import AIWorkflow

    workflow = AIWorkflow(
        llm=llm,
        repository=repository,
        retriever=retriever,
        memory_manager=memory_manager,
    )
    async for node_name, state_update in workflow.stream(
        user_request=args.request,
        workspace_id=1,
        workflow_id=None,
    ):
        print(f"completed: {node_name}")
        print(json.dumps(state_update, default=str, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LangGraph coding pipeline.")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--request", required=True)
    parser.add_argument("--fake", action="store_true")
    args = parser.parse_args()
    if not args.repo.is_dir():
        parser.error(f"Repository path does not exist: {args.repo}")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
