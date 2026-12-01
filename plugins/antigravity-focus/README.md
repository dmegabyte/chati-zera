# Antigravity Focus harness for OpenCode

Server plugin for `antigravity-focus`, tested with OpenCode 2.4.1. Registers focus and step updates, numbered checkpoints, paginated route retrieval and phrase search in available user messages of the active session. Only the four latest checkpoints accompany the current state. Two stalled attempts since the last advance or goal change trigger a prompt to reconsider the route. State is stored per session in OpenCode plugin storage and injected into that agent's context and compaction calls. Tool calls from other agents are rejected; the context hook hides the tools from other agents. The model must call the tools for the state to change; this is not an automatic semantic guarantee and does not reproduce Google's proprietary implementation. A completed step requires a non-empty evidence field, which is not itself proof.

Test: `node --test tests/focus.test.mjs`. A temporary isolated OpenCode probe can validate actual registration, execution and restart persistence without model requests. The plugin has no dependencies.

В репозитории chati-zera это сущность `focus`: включается флагом `--focus` или `scripts/profile.py focus`, не сочетается с `chati`. Контекст и границы — в `docs/focus.md`, состав — в `docs/entities.md`.
