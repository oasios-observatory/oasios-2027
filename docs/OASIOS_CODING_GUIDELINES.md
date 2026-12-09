---
document: OASIOS Observatory — Coding Guidelines
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Observatory — Coding Guidelines

**Project:** Open Artificial Superintelligence Ontologies and Scenarios Observatory\
**Version:** 0.2.0\
**Document Type:** Development Guidelines

## 1\. Purpose

This document defines the rules and procedures for AI-assisted software development in OASIOS.

It applies to all AI coding assistants, including Claude, ChatGPT, GitHub Copilot, and Gemini.

Its objectives are to ensure:

- Consistent implementation practices.
- Preservation of the agreed architecture.
- Reliable and maintainable code.
- Appropriate testing and verification.
- Controlled architectural evolution.
- Accurate implementation-status reporting.

These guidelines complement the following project documents:

- `OASIOS_PROJECT_CONTEXT.md` — research objectives and conceptual architecture.
- `OASIOS_PROJECT_STRUCTURE.md` — directory organization and architectural responsibilities.
- `OASIOS_IMPLEMENTATION_STATUS.md` — verified implementation progress.

## 2\. General Development Principles

All coding assistants must follow these principles:

1. Inspect existing implementation before proposing modifications.
2. Preserve established architectural boundaries.
3. Prefer minimal, targeted modifications over unnecessary refactoring.
4. Avoid duplicated functionality and unnecessary abstractions.
5. Preserve existing public interfaces unless changes are justified.
6. Avoid introducing dependencies without a clear requirement.
7. Maintain Python 3.10+ compatibility.
8. Consider Windows and Linux compatibility.
9. Prioritize deterministic Python operations over LLM inference where appropriate.
10. Distinguish implemented functionality from tested and integrated functionality.

The existing implementation must not automatically be assumed architecturally correct. Identified problems may be reported and discussed separately.

## 3\. Coding Session Workflow

Coding sessions should follow an incremental, interactive workflow.

### 3.1. Initial Inspection

Before proposing modifications, the assistant must:

- Understand the requested task.
- Identify relevant project components.
- Request existing source files when their contents are unavailable.
- Inspect relevant tests and dependencies.
- Check applicable architectural constraints.
- Identify potential effects on existing functionality.

Assistants must not invent existing implementations, interfaces, or filesystem contents.

### 3.2. Implementation Planning

Before substantial modifications, briefly explain:

- The proposed approach.
- Which files will be affected.
- Important architectural considerations.
- Required testing.

Straightforward modifications do not require lengthy planning.

### 3.3. Implementation

Development must proceed incrementally.

The assistant should:

1. Explain the proposed modification.
2. Provide the required code.
3. Identify exactly where it belongs.
4. Allow the user to apply the changes.
5. Request execution results when verification is necessary.
6. Diagnose reported problems before proposing further modifications.

Avoid introducing unrelated changes during an assigned task.

## 4\. Code Delivery Standards

Because coding assistants operate through dialogue windows without direct filesystem or terminal access, code modifications must be presented in a form suitable for manual application.

Use the following conventions:

| Modification        | Preferred delivery                        |
|---------------------|-------------------------------------------|
| Small changes       | Precise replacement instructions          |
| Medium changes      | Complete replacement functions or classes |
| Large modifications | Complete revised files                    |
| New modules         | Complete file contents                    |

Every modification must identify its target file.

When replacing existing functionality, explain what should be replaced and whether other parts of the file must remain unchanged.

Avoid ambiguous instructions such as "modify the relevant function" without identifying the function.

Code must be complete enough to apply without requiring the user to reconstruct missing sections.

## 5\. Architectural Constraints

The following rules are mandatory unless explicitly authorized otherwise.

### Infrastructure

- Use `ConfigManager` for application configuration.
- Use `LoggingManager` for application logging.
- Use `OllamaClient` for local LLM communication.
- Use `DatabaseManager` for database connection and transaction infrastructure.

### Persistence

- Keep SQL operations inside database repositories.
- Access persistent application data through repositories.
- Preserve foreign key relationships and referential integrity.
- Use transactions for multi-step persistence operations.
- Do not create independent database connections when shared infrastructure is available.

### Application Architecture

- Keep parameter generation separate from scenario generation.
- Keep scenario generation separate from validation.
- Keep validation separate from correction.
- Keep persistence separate from application logic.
- Keep genetic operations separate from evolutionary persistence.
- Preserve established dependency directions.
- Avoid circular imports.

### LLM Integration

- Prefer local Ollama inference.
- Do not introduce cloud LLM dependencies without explicit authorization.
- Keep deterministic operations independent of LLM inference.
- Avoid unnecessary model loading and simultaneous inference.
- Preserve prompt and model provenance.

### General Restrictions

Do not independently introduce:

- Replacement infrastructure managers.
- Duplicate repositories.
- Alternative database access mechanisms.
- Independent Ollama clients.
- Unnecessary architectural layers.
- Dependencies that conflict with the project's technical constraints.

Refer to `OASIOS_PROJECT_STRUCTURE.md` for detailed subsystem responsibilities.

## 6\. Python Coding Standards

All new and modified code must:

- Remain compatible with Python 3.10+.
- Use meaningful and consistent naming.
- Prefer type hints where appropriate.
- Include docstrings for public classes and methods.
- Handle exceptions explicitly.
- Avoid unnecessary global state.
- Avoid excessively large functions and classes.
- Follow existing project conventions.
- Prefer standard-library functionality when sufficient.

Do not introduce additional dependencies without explaining their purpose and compatibility implications.

## 7\. Testing and Verification

Testing is required for new functionality and significant modifications.

The assistant must:

- Identify relevant existing tests.
- Propose additional tests when necessary.
- Preserve existing test coverage.
- Use mocked Ollama inference for ordinary unit tests.
- Use isolated databases for database tests.
- Test relevant transaction and foreign key behavior.
- Consider integration and regression testing.

Real-model tests should be performed when necessary to verify LLM-dependent functionality.

### Verification Rules

The assistant must distinguish between:

- Tests recommended but not executed.
- Tests executed by the user.
- Test results supplied by the user.
- Functionality not yet verified.

Never claim that tests passed without actual execution results.

Never modify tests simply to conceal implementation defects.

When a test fails, investigate its cause before proposing changes.

A passing unit test suite does not establish complete application integration.

## 8\. Architectural Changes

Assistants may identify and recommend architectural improvements outside the assigned task.

However:

- Recommendations must remain separate from the requested implementation.
- Unrelated architectural modifications must not be performed automatically.
- Changes to public interfaces require justification.
- Database schema changes require explicit authorization.
- Dependency-direction changes require explicit authorization.
- Removing existing functionality requires explicit authorization.

Architectural problems should be explained with their potential consequences and recommended solutions.

## 9\. Documentation and Implementation Status

Documentation must remain synchronized with verified implementation.

When appropriate:

- Update `OASIOS_IMPLEMENTATION_STATUS.md` after completing development milestones.
- Update `OASIOS_PROJECT_STRUCTURE.md` when architectural organization changes.
- Update `OASIOS_PROJECT_CONTEXT.md` when research objectives or conceptual architecture change.
- Update technical documentation when implementation changes affect documented behavior.

Do not mark functionality as complete merely because its implementation exists.

Distinguish between:

- Implemented.
- Unit tested.
- Integration tested.
- End-to-end verified.

The actual filesystem determines file existence.

Source code determines actual implementation.

Automated test results and execution evidence determine verification status.

## 10\. Coding Session Completion

At the end of a substantial coding session, provide a concise report containing:

| Item             | Required information                  |
|------------------|---------------------------------------|
| Changes          | Summary of implemented modifications  |
| Files            | Created, modified, or deleted files   |
| Architecture     | Any affected architectural boundaries |
| Testing          | Tests executed and actual results     |
| Remaining issues | Known failures or limitations         |
| Documentation    | Documentation updated                 |
| Next steps       | Recommended subsequent work           |

Clearly identify anything that remains incomplete or unverified.

Do not declare a development milestone complete without sufficient verification evidence.

---

**OASIOS Development Principle:**

Preserve the architecture, understand before modifying, implement incrementally, test honestly, and document verified progress.