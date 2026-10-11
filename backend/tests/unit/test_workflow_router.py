from langgraph.graph import END

from app.coding.models import EditType, FileEdit
from app.graph.router import WorkflowRouter
from app.graph.state import AgentState
from app.indexers.index_builder import IndexBuilder


def state_with_repository():
    state = AgentState(user_request="fix", workspace_id=1, plan="")
    state.workspace_path = "tests/fixtures/sample_repo"
    state.repository = IndexBuilder().build(
        state.workspace_path,
        workspace_id=1,
    )
    state.retrieval_prompt = ""
    state.code_edits = [
        FileEdit(
            path="calculator.py",
            edit_type=EditType.MODIFY,
            content="def add(left, right): return left + right\n",
            explanation="fix",
        )
    ]
    state.review = ""
    state.review_passed = True
    state.terminal_done = True
    state.terminal_output = ""
    state.tests_done = True
    state.test_output = ""
    state.tests_passed = True
    state.commit_hash = "abc123"
    state.memory_saved = True
    state.response = "done"
    return state


def test_router_happy_path_ends():
    assert WorkflowRouter().route(state_with_repository()) == END


def test_router_routes_test_failure_to_evaluator_then_retry_exhaustion_to_responder():
    state = state_with_repository()
    state.tests_passed = False
    state.retry_count = 0
    assert WorkflowRouter().route(state) == "evaluator"

    state.retry_count = 3
    assert WorkflowRouter().route(state) == "responder"


def test_router_uses_flags_not_empty_output_truthiness():
    state = state_with_repository()
    state.commit_hash = None

    assert WorkflowRouter().route(state) == "git"


def test_router_caps_review_failure_retries():
    state = state_with_repository()
    state.review_passed = False
    state.review_retry_count = 0
    assert WorkflowRouter().route(state) == "coder"

    state.review_retry_count = 2
    assert WorkflowRouter().route(state) == "coder"

    state.review_retry_count = 3
    assert WorkflowRouter().route(state) == "responder"


def test_router_does_not_mutate_state_while_routing():
    state = state_with_repository()
    state.tests_passed = False
    before = state.model_dump(exclude={"repository"})

    assert WorkflowRouter().route(state) == "evaluator"
    assert state.model_dump(exclude={"repository"}) == before
