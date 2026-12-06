# Sentinel Architecture & Implementation Decisions

A running log of every non-trivial architecture, library, or approach decision made in the Sentinel project.

## Phase 1-5 Foundation

### 1. Sandbox Environment (Docker)
- **What**: Use Docker instead of E2B for the sandbox. Each rerun uses an ephemeral container with a read-only (`:ro`) bind mount of the repository, networking disabled (`--network none`), and `working_dir` explicitly set to `/repo`.
- **Why**: This structurally guarantees that no code changes can occur between reruns, ensuring pristine environments for flakiness probing. Explicit `working_dir` prevents relative test path resolution bugs (see Bug Log #1).
- **When**: Phase 2

### 2. Git Access via Subprocess
- **What**: Interact with git by making direct subprocess calls to the `git` CLI.
- **Why**: Avoids introducing an extra heavyweight dependency like GitPython, keeping the architecture simpler and more direct.
- **When**: Phase 2

### 3. Source Files Derivation
- **What**: Derive `source_files` directly from `current_diff` (a unified diff string), classifying any non-test file as a source file.
- **Why**: Ensures the list of source files is reliably driven by the provided diff input without needing additional internal logic.
- **When**: Phase 2

### 4. Shared Test File Identification
- **What**: Centralize test file identification in a shared utility `is_test_file(path)` in `app/utils.py` (matches `test_*.py`, `*_test.py`, `/tests/`, `/test/`).
- **Why**: Ensures consistent application of rules. It will be reused by the Fix Proposer to structurally enforce the "never touch test files" constraint.
- **When**: Phase 2

### 5. Node Error Handling Convention
- **What**: LangGraph nodes return `{"error": "..."}` without a `status` key upon failure, with the exception of `flakiness_prober_node` which reverts status to `"pending"`.
- **Why**: Prevents LangGraph from advancing state on failures. The exception was left as-is to avoid retrofitting early logic.
- **When**: Phase 2-3

### 6. Classifier Node State Convention
- **What**: The classifier node does not set a `status` key upon successful completion.
- **Why**: The classification result itself is the routing signal. The upcoming Router node (Phase 8) will determine the next status based on this classification rather than the node guessing what comes next.
- **When**: Phase 3

### 7. LLM Provider (OpenRouter)
- **What**: Use OpenRouter via the `openai` Python SDK (with `base_url="https://openrouter.ai/api/v1"`).
- **Why**: Allows easy swapping of models via configuration without requiring code changes for different provider SDKs.
- **When**: Phase 3

### 8. Classifier Model Pinning
- **What**: Pin the classifier model to `meta-llama/llama-3.3-70b-instruct:free` rather than using `openrouter/auto`.
- **Why**: The auto-router silently swaps underlying models (e.g., between GPT and Gemini), which confounds evaluation metrics. Pinning ensures apples-to-apples accuracy comparisons when iterating on the system prompt (see Bug Log #9).
- **When**: Phase 5

### 9. Explicit Token Limits
- **What**: `max_tokens` explicitly set on every OpenRouter call (never omitted). Value may differ per agent — confirm current values for classifier_node and fix_proposer_node separately before changing either.
- **Why**: Omitting this defaults to the model's maximum output (e.g., 64K tokens), which triggers OpenRouter 402 "insufficient credit" errors because credit is reserved against the requested max rather than actual usage (see Bug Log #8).
- **When**: Phase 5

### 10. Structured Output Protocol
- **What**: Use OpenAI-compatible forced tool/function calling instead of freeform JSON parsing. Arguments arrive as a JSON string and must be parsed via `json.loads()`.
- **Why**: Maximizes compatibility with OpenRouter's varied model pool while ensuring strict adherence to the required JSON schema.
- **When**: Phase 3

### 11. Evaluation Scenario Strategy
- **What**: Use 17 hand-built synthetic scenarios representing real Git repos with 2 commits each. `current_diff` is dynamically computed via `git diff HEAD~1 HEAD`.
- **Why**: Provides a deterministic ground truth dataset for evaluating the classifier's accuracy and confusion matrix across FLAKY, REGRESSION, STALE_TEST, ENVIRONMENT, and UNCERTAIN cases.
- **When**: Phase 4

### 12. Stack Trace Sourcing for Eval
- **What**: The `stack_trace` passed to the classifier during evaluation is extracted from the `stdout_tail` of the first flakiness prober rerun.
- **Why**: pytest's own failure output natively contains the real traceback, avoiding the need for a separate custom capture mechanism.
- **When**: Phase 4

### 13. SentinelState Schema Extension
- **What**: Added `final_report: Optional[str]` to the `SentinelState` TypedDict.
- **Why**: Provides a designated location for terminal reporter nodes (e.g., Flaky Reporter, Environment Reporter) to output human-readable summaries without breaking the existing schema constraints.
- **When**: Phase 6

## Phase 7: Test Update Proposer

### 14. Proposer Tool Schema & Node Output
- **What**: The Test Update Proposer (`test_update_proposer_node`) uses the same structured output pattern as the classifier (via `submit_test_update_proposal` tool call) and returns a `ProposedFix` dict. It immediately transitions the state to `awaiting_human_approval`.
- **Why**: Enforces the master brief's hard constraint that the system NEVER applies a test change automatically. By setting the status directly to `awaiting_human_approval` and omitting an automated application step, we construct a structural safety guarantee.
- **When**: Phase 7

### 15. Raw Test File Context for LLM
- **What**: The Test Update Proposer explicitly loads and passes the full contents of the failing test file to the LLM alongside the git diff.
- **Why**: The diff alone shows *what* changed in the source code but lacks the context of the test assertion itself. Providing the test file gives the LLM the necessary context to generate a precise diff proposing how to update the stale assertion.
- **When**: Phase 7

## Phase 8: LangGraph State Machine

### 16. Subgraph and Stubs for Phase 10/11
- **What**: Assembled the core `StateGraph` routing in Phase 8 while explicitly stubbing out nodes belonging to Phase 10 (`fix_proposer_node`, `sandbox_verifier_node`) and the UI boundaries (`human_approval_node`, `human_review_node`, `human_escalation_node`).
- **Why**: Allows the fundamental classification-to-action routing topology to be completed and validated immediately without blocking on building the fix/verify retry loop or the full web API interface.
- **When**: Phase 8

### 17. Structural Graph Constraints
- **What**: Enforced the "Human Approval" policy structurally at the Graph Edge level (`workflow.add_edge("test_update_proposer_node", "human_approval_node")`).
- **Why**: Moves the safety boundary from application logic (e.g. an "if" statement) to an orchestration constraint. The graph fundamentally cannot transition from "propose test update" to "apply test update" because no edge exists to do so.
- **When**: Phase 8

## Phase 9: FastAPI & Persistence

### 18. Asynchronous Graph Execution via BackgroundTasks
- **What**: The `POST /analyze` endpoint instantiates the `Run` model, commits it, and hands off execution of the `StateGraph` to a FastAPI `BackgroundTask`, returning the `run_id` immediately.
- **Why**: The Sentinel graph can take minutes to run (Docker reruns + LLM calls). Blocking the HTTP request would lead to timeouts and poor UX.
- **When**: Phase 9

### 19. Git Diff Fallback in Execution Wrapper (Removed)
- **What**: The fallback of automatically executing `git diff HEAD~1 HEAD` in the API wrapper has been removed. `current_diff` and `stack_trace` are now strictly required.
- **Why**: The HEAD~1 trick only reliably works for our 2-commit eval scenarios. In real usage, failures can span uncommitted changes or multiple commits, making the automated fallback dangerous/incorrect.
- **When**: Phase 9 (Revised)

### 20. LangGraph Checkpointer for Human Approval
- **What**: Integrated `langgraph-checkpoint-postgres` and compiled the graph with `interrupt_before=["human_approval_node"]`.
- **Why**: Fulfills the critical Phase 1 requirement that the STALE_TEST approval gate must genuinely halt execution, not just log a status at the end. The `POST /approve/{id}` endpoint injects the human decision and resumes the graph using the exact same Postgres-backed checkpoint.
- **When**: Phase 9 (Revised)

## Phase 11
- **Frontend Scaffold**: Next.js project using App Router, TailwindCSS, TypeScript without `src/` directory.
- **No HTML Forms**: Following the brief's constraint, no `<form>` tags are used; instead, `onClick` handlers manage state.
- **CORS**: Added FastAPI `CORSMiddleware` explicitly allowing `http://localhost:3000`.
- **Shared Types**: Created `frontend/lib/types.ts` for the `RunDetail` interface to be shared across pages.
- **API Client**: Created `frontend/lib/api.ts` for typed fetch wrappers that properly throw errors on non-2xx responses.

## Phase 12: Database Schema Gap Fix
- **Context**: In Phase 12, we discovered that final_report and error were absent from the Run model in models.py, despite being present in the state schema since Phase 1 and Phase 6 respectively.
- **Decision**: Added these columns to models.py and executed an explicit ALTER TABLE migration.
- **Reasoning**: SQLAlchemy allows assigning unmapped attributes, which silently NO-OPs on db.commit() without raising an exception. This caused past run data to be silently lost, meaning manual checks in Phase 9/10/11 were passing by viewing terminal logs rather than reading a true DB round-trip. Using explicit ALTER TABLE statements allowed us to preserve the database of past runs for ongoing testing.

## Phase 13
- **No Forms Rule Enforced**: The /approve/[id] page leverages standard React state and onClick handlers over native <form> elements to enforce consistency with the project guidelines established in earlier frontend phases.

## Phase 14: Final Improvements (Item 2)

### 21. HEAD~1 Sandbox Execution (Base Commit Prober Node)
- **What**: Added `base_commit_prober_node` to determine if a test passed at the base commit (`HEAD~1`). Uses `git worktree add` into a unique external directory (via `tempfile.mkdtemp()`) to avoid collision and repo pollution. Wrapped in a `try/finally` to guarantee cleanup.
- **Why**: `git worktree` to an external `tempfile` isolates the execution cleanly without mutating the user's active repository layout. It avoids `stash` side effects and concurrency collisions. It is a separate node to maintain the separation of static git metadata vs sandbox execution. 
- **Limitations**: A known limitation is that `git worktree` only includes tracked files. Untracked files (like a local `.venv` or `.env`) will not exist in the base worktree, which may cause `COULD_NOT_RUN` on real-world repos.
- **When**: Phase 14 (Item 2)

### 22. Schema Addition: base_commit_test_result
- **What**: Added `base_commit_test_result: Optional[Literal["PASSED", "FAILED", "COULD_NOT_RUN"]]` to `SentinelState`.
- **Why**: This explicitly surfaces whether the test historically passed before the `current_diff` was applied, stored structurally parallel to `rerun_results` at the state root.
- **Rule**: If `rerun_results` shows mixed passes and fails at HEAD (already established as FLAKY), this check is skipped to save time and avoid single-sample noise. 
- **Definition**: `COULD_NOT_RUN` is precisely defined as firing on: worktree creation failure, test not existing at `HEAD~1` (test collection error naming that specific test), or sandbox execution timeout.
- **When**: Phase 14 (Item 2)
