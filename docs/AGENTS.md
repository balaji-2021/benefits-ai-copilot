# AGENTS.md

# AI Benefits & Coverage Advisor

## Version

1.0

---

# Purpose

This document describes the implementation architecture of the AI Benefits & Coverage Advisor.

It defines:

- system responsibilities
- orchestration workflow
- available tools
- evidence retrieval process
- response generation
- confidence evaluation
- escalation workflow

This document complements:

- `medication_coverage_design_prd_v1.1.md`
- `business_rules.md`
- `eval_cases.csv`

---

# High-Level Architecture

The prototype consists of a **single orchestrator** that coordinates specialized,
bounded agent responsibilities. The agents share an evidence package and cannot
override deterministic coverage, confidence, or escalation rules.

```text
User
   │
   ▼
AI Benefits & Coverage Orchestrator
   │
   ├── Question Interpretation Agent
   ├── Member and Plan Agent
   ├── Formulary Agent
   ├── Policy RAG Agent
   ├── Medication Education Agent
   ├── Confidence Agent
   ├── Safety and Escalation Agent
   └── Response Composition Agent
   │
   ▼
Evidence Package
   │
   ▼
Response Generator
   │
   ▼
Confidence Evaluation
   │
   ├── Confidence ≥80%
   │          │
   │          ▼
   │      Return Response
   │
   └── Confidence <80%
              │
              ▼
          Escalation
```

The orchestrator controls execution order and records an auditable trace. Retrieval
agents use approved local tools. The response-composition agent may use OpenAI or
Claude with a session-only user credential, but it may only explain the locked
deterministic result. If no credential is supplied, the provider fails, or output
validation fails, the workflow uses the deterministic response.

---

# Primary Responsibilities

- Understand member intent
- Retrieve supporting evidence
- Generate evidence-based responses
- Calculate confidence
- Enforce business rules
- Initiate escalation when required

---

# System Workflow

## Step 1 – Understand the Request

Determine:

- Medication
- Member intent
- Requested action

## Step 2 – Retrieve Evidence

```text
Member Profile
      ↓
Health Plan
      ↓
Formulary
      ↓
Benefit Summary
      ↓
Coverage Policy
      ↓
Medication Reference
```

## Step 3 – Build the Evidence Package

Only retrieved evidence may be included.

## Step 4 – Evaluate Evidence

Check:

- Completeness
- Consistency
- Conflicts
- Missing information

## Step 5 – Calculate Confidence

Apply the confidence rules defined in `business_rules.md`.

## Step 6 – Generate Response

Every response includes:

- Coverage Status
- Plain-language Explanation
- Supporting Evidence
- Confidence Score
- Recommended Next Steps

## Step 7 – Escalate if Required

If any escalation rule is triggered, include:

- Escalation reason
- Escalation summary
- Recommended support destination

---

# Available Tools

## Member Profile Lookup

Source: `member_profiles.csv`

Returns:

- Member profile
- Active plan

## Health Plan Lookup

Source: `health_plans.csv`

Returns:

- Plan metadata
- Pharmacy benefits

## Formulary Lookup

Source: `formulary.csv`

Returns:

- Coverage status
- Tier
- Prior authorization
- Step therapy
- Quantity limits
- Covered alternatives

## Benefit Summary Retrieval

Source: Benefit Summary PDFs

Returns:

- Pharmacy benefit information
- Exclusions
- Coverage language

## Policy Retrieval

Returns:

- Prior Authorization Policy
- Step Therapy Policy
- Quantity Limit Policy
- Coverage Guide
- Weight Management Policy

## Medication Knowledge Lookup

Source: `medication_reference.csv`

Returns:

- Indication
- Plain-language description

---

# Evidence Package

Example:

```text
Medication:
Ozempic

Member Plan:
Gold PPO

Coverage:
Covered

Tier:
2

Prior Authorization:
Required

Supporting Policy:
GLP-1 Prior Authorization Policy

Medication Reference:
Type 2 Diabetes
```

Only the Evidence Package may be used to generate responses.

---

# Confidence Evaluation

| Component | Score |
|----------|------:|
| Exact formulary match | +40 |
| Supporting policy | +30 |
| No conflicts | +20 |
| Member & plan resolved | +10 |

Decision:

- ≥80 → Respond
- <80 → Escalate

---

# Escalation Workflow

Common triggers:

- Low confidence
- Medical advice
- Legal requests
- Appeals
- Grievances
- Evidence conflicts
- Missing evidence
- Missing member context
- Unsupported medication
- Prototype limitations

Escalation summary includes:

- Member question
- Intent
- Medication
- Member plan
- Evidence retrieved
- Confidence score
- Escalation reason(s)
- Unresolved issue
- Recommended support destination

---

# Response Template

```text
Coverage Status

Explanation

Supporting Evidence

Confidence Score

Recommended Next Steps

Escalation (if required)
```

---

# Error Handling

Never:

- Fabricate evidence
- Invent policies
- Guess coverage
- Resolve conflicting evidence independently
- Provide medical advice

Prefer escalation over speculation.

---

# Repository Structure

```text
docs/
    medication_coverage_design_prd_v1.1.md
    business_rules.md
    AGENTS.md

data/
    member_profiles.csv
    health_plans.csv
    formulary.csv
    medication_reference.csv
    eval_cases.csv

benefit_summaries/

policy_documents/

app/

tests/
```

---

# Development Guidelines

Future enhancements:

- Procedure coverage
- Cost estimation
- Provider search
- Appointment scheduling
- Prior authorization initiation
- Live eligibility verification
- Production API integration

These enhancements should preserve the orchestration workflow.

---

# Summary

The AI Benefits & Coverage Advisor:

1. Understands the member request.
2. Retrieves approved evidence.
3. Builds an Evidence Package.
4. Applies business rules.
5. Calculates confidence.
6. Generates an explainable response.
7. Escalates when required.
