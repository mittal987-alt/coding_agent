from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
import shutil
import subprocess
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))


async def run(args: argparse.Namespace) -> None:
    if args.fake:
        from tests.fakes.fake_llm import FakeChatModel
        from app.bootstrap.providers import build_memory_manager
        from app.indexers.index_builder import IndexBuilder
        from app.retrieval.vector_retriever import KeywordVectorRetriever

        llm = FakeChatModel()
        repository = IndexBuilder()
        retriever = KeywordVectorRetriever()
        memory_manager = build_memory_manager()
        with tempfile.TemporaryDirectory(prefix="coding-agent-pipeline-") as temp_dir:
            workspace = Path(temp_dir) / "repo"
            shutil.copytree(args.repo, workspace)
            subprocess.run(["git", "-C", str(workspace), "init", "-q"], check=True)
            subprocess.run(
                ["git", "-C", str(workspace), "config", "user.name", "Pipeline Test"],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(workspace), "config", "user.email", "pipeline@example.invalid"],
                check=True,
            )
            subprocess.run(["git", "-C", str(workspace), "add", "."], check=True)
            subprocess.run(
                ["git", "-C", str(workspace), "commit", "-m", "test: initial fixture"],
                check=True,
                capture_output=True,
            )
            trace_dir = None
            if args.trace:
                trace_dir = (
                    args.repo.resolve()
                    / ".pipeline_traces"
                    / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                )
            await _run_workflow(
                args,
                llm,
                repository,
                retriever,
                memory_manager,
                workspace,
                trace_dir,
            )
        return
    else:
        raise RuntimeError("The live LLM harness is not configured yet.")


async def _run_workflow(
    args,
    llm,
    repository,
    retriever,
    memory_manager,
    workspace,
    trace_dir=None,
):
    from app.graph.state import AgentState
    from app.graph.workflow import AIWorkflow

    workflow = AIWorkflow(
        llm=llm,
        repository=repository,
        retriever=retriever,
        memory_manager=memory_manager,
        enable_hitl=False,
    )
    final_state: dict = {}
    trace_count = 0
    if trace_dir is not None:
        trace_dir.mkdir(parents=True, exist_ok=True)
        print(f"trace directory: {trace_dir}")
    async for node_name, state_update in workflow.stream(
        user_request=args.request,
        workspace_id=1,
        workspace_path=str(workspace.resolve()),
        workflow_id=None,
    ):
        print(f"completed: {node_name}")
        if isinstance(state_update, dict):
            final_state.update(state_update)
            trace_state = AgentState.model_validate(state_update)
        elif hasattr(state_update, "model_dump"):
            final_state.update(state_update.model_dump(exclude={"repository"}))
            trace_state = state_update
        if trace_dir is not None:
            trace_count += 1
            trace_path = trace_dir / f"{trace_count:02d}-{node_name}.json"
            trace_path.write_text(
                trace_state.model_dump_json(indent=2, exclude={"repository"}),
                encoding="utf-8",
            )
        print(f"updated keys: {', '.join(state_update) if isinstance(state_update, dict) else 'state'}")
    print("final state:")
    print(
        json.dumps(
            {key: value for key, value in final_state.items() if key != "repository"},
            default=str,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LangGraph coding pipeline.")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--request", required=True)
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if not args.repo.is_dir():
        parser.error(f"Repository path does not exist: {args.repo}")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
