# Chapter 17: operating-model pack

These are editable planning documents, not runtime policy or production evidence. The supplied packs remain HOLD. No validator result grants authority.

## Files and commands

Run from `companion/`, using Python 3.11 or later. No dependency installation, SDK or credentials are required.

```bash
python examples/chapter17/validate.py examples/chapter17/templates
python examples/chapter17/validate.py examples/chapter17/worked
python examples/chapter17/test_validate.py
python -O examples/chapter17/test_validate.py
python examples/chapter17/test_corrections.py
```

- [Reusable ownership map](templates/ownership-map.json) and [worked ownership map](worked/ownership-map.json)
- [Reusable governance charter](templates/governance-charter.json) and [worked governance charter](worked/governance-charter.json)
- [Reusable portfolio scorecard](templates/portfolio-scorecard.json) and [worked portfolio scorecard](worked/portfolio-scorecard.json)
- [Reusable adoption backlog](templates/adoption-backlog.json) and [worked adoption backlog](worked/adoption-backlog.json)
- [Executable schema and cross-file validator](validate.py)
- [Positive and mutation tests](test_validate.py)

Copy the four template files into a new directory. Keep the filenames. Set the same `loop_id` and `evidence_class: operator-draft` in all four. Replace task titles, decisions and role assignments for your use case. Keep private names and evidence in approved private storage. To validate the copy, pass its directory to `validate.py`.

## Schema version 2

The exact-key and type contract in `validate.py` is the normative executable schema, not a general JSON Schema engine. Unknown fields are rejected so misspelled policy fields cannot pass silently. Extend the schema and tests together if your organization needs additional fields.

Every document requires integer `schema_version: 2`, string `loop_id`, the matching filename's `document` discriminator, and an evidence class: `template`, `synthetic-worked-example`, or `operator-draft`. Cross-file identity must agree. Duplicate JSON keys and nonfinite constants fail parsing.

### Ownership map

`roles` contains unique `id` and nonempty `assignment` records. `assignments_confirmed` is an exact Boolean, initially false. Each of the six domains has exactly one `accountable`, `responsible`, `backup` and `decision`. Role references must resolve; the backup differs from the accountable role. Roles identify intended responsibilities, not verified people. Before confirming assignments, obtain actual acceptance, contact details and access checks through your organization's process.

### Governance charter

Version 2 adds required decision-right backups and a proposed absence handover. Version 1 packs are rejected rather than silently supplied with inferred authority. Copy the current templates and review every assignment when migrating an operator draft. The historical `reviews/chapter-17/build_artifacts.py` generator produces version 1 and is retained as immutable producer evidence; do not run it over the corrected packs. The correction lane's one-time `update_packs.py` migrates teaching fixtures only, not private operator drafts.

`state` is HOLD, REHEARSAL or PROPOSED-PILOT. Record `execution_route`, `allowed_scope`, `forbidden_effects`, proposal/promotion/stop/restart owners, review `forums`, `stop_triggers`, one `exception` record and `production_prerequisites`. The proposal and promotion roles must differ.
This separation includes their backup sets. A forum has name, cadence, owner and output. Each prerequisite has id, owner, status (open or demonstrated), and nullable evidence locator.

`reconciliation_owner` names the role responsible for investigating uncertain effects. `decision_backups` is an exact-key object with `proposal_owner`, `promotion_owner`, `stop_owner`, `restart_owner`, `reconciliation_owner` and `exception_owner`. Every value is a string role ID in the ownership map and differs from its primary (the exception primary is `exception.owner`). A domain backup does not inherit these rights. The worked stop and reconciliation backup is the explicitly declared `incident_backup`; all assignments still await real acceptance.

`absence_handover` has exactly `absent_owner`, `stop_delegate`, `reconciliation_delegate`, `restart_decider`, `status` and `evidence`. The absent role must own a decision right. The three selected roles must resolve to the primary when present or its explicit backup when absent; none may be the absent role. The restart decision maker must differ from the selected stop and reconciliation roles. This is a single-absence proposal, not a rota or transitive delegation algorithm. If more people are unavailable, HOLD and obtain a separately reviewed plan. `status` must remain `proposed` and `evidence` null, even in operator drafts. After a real colleague drill, retain its outcome in D07's evidence record using the normal completion/dependency rules, not by claiming this proposal authenticates human acceptance. These document fields are not consumed by any PatchPilot runtime and grant no standing or temporary permissions.

An exception with scope NONE grants nothing. Any other scope requires non-UNSET expiry and evidence. The checker does not parse the expiry as a date, authenticate a decision or enforce it. Use a reviewed timestamp with timezone and an external approval record for actual decisions. A demonstrated prerequisite needs an evidence locator, but the checker neither fetches nor authenticates it.

### Portfolio scorecard

`decision` is HOLD, RETIRE, REHEARSE or PROPOSE-PILOT. `population` and `period` define the cohort. The four metric names are correctness, intervention, recovery and canary_conformance. Each has a definition, denominator population, nullable numerator/denominator and evidence. Both counts must be null or exact nonnegative integers with numerator no larger than denominator. Positive denominators require evidence. Null or zero denominators display an undefined ratio, represented by JSON null.

`unresolved_risks` records id, description, owner, disposition (hold, mitigate or accepted) and evidence. Accepted risks require evidence. `costs` separates currency, provider cost, infrastructure cost and human minutes; measured values require evidence.
Quantities are null or exact integer/float values in `0 <= value <= sys.float_info.max`, with no Booleans, NaN or infinities. The upper bound is Python's finite-float representation ceiling, not a monetary budget or an accounting precision guarantee. Integer comparison happens before finiteness conversion, so `10**400` is rejected with exit 2 and JSON rather than an overflow traceback. No costs are added or converted by this validator. `candidates` records id, reversibility, verifier, data scope, owner and hold/rehearse/retire decision. These are reviewed descriptions, not machine-verified eligibility judgments.

PROPOSE-PILOT in the scorecard or PROPOSED-PILOT in the charter requires confirmed assignments, demonstrated prerequisites and no held risk. It still grants no authority. The organization must authenticate and approve the actual bounded action elsewhere.

### Adoption backlog

Each task has a unique id, start/end days within 1..30, owner, separate approver, dependency IDs, title, acceptance evidence description, rollback/hold action, status and nullable evidence. Status is planned, active, blocked or done. Done requires evidence and completed dependencies. Dependency IDs must exist, be unique and form an acyclic graph; a prerequisite cannot have a later completion deadline than its dependent. Windows may overlap, but dependent completion must wait for prerequisite completion. The checker does not infer resourcing feasibility or whether a prerequisite must finish before work starts.

## Using the worked pack

The worked pack chooses the service/controller rehearsal route and keeps standalone graph integration as design work. D01 assigns owners; D02 approves rehearsal scope; D03 classifies context; D04 defines baseline cohorts; D05 rehearses stop/reconciliation; D06 exercises the two runtime paths separately; D07 tests backup ownership; D08 designs graph integration; D09 collects actual evidence; D10 records the day-30 decision. Every task remains planned and every metric unmeasured.

The reusable pack intentionally retains prompts and a suggested task sequence so it can be adapted rather than filled from a blank page. Its assignments are UNASSIGNED. The worked pack uses generic teaching roles, not real personnel. Both are structurally valid but cannot claim observed task completion or measured operational metrics.

## Failure and rollback exercise

Copy `worked/` to a temporary directory. Change promotion_owner to proposal_owner, or give D01 a D10 dependency, and require exit code 2. Restore the original copy to roll back the document experiment. The test script does this in disposable directories and also checks invalid counts, missing owners, self-approval, invalid days, missing evidence and malformed JSON. No PatchPilot runtime process starts.

The correction regression suite explicitly launches the CLI in both normal and `-O` modes. Running the original suite under `-O` alone does not pass that flag to its CLI children. The new suite covers numeric limits, typed backups and the proposed absent-owner record; neither suite runs a human drill.

Exit 0 means the declared document contract passed. Exit 2 means invalid input. `authority_granted` is always false. A valid pack cannot prove that people accepted roles, that evidence locators are truthful, that an exception is lawful, or that production gates ran. Conduct the colleague handover drill and retain its actual result before using the pack operationally.
