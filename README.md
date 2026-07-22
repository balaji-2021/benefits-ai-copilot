# AI Benefits & Coverage Advisor

An AI-powered prototype that helps health plan members understand medication coverage using Retrieval-Augmented Generation (RAG), transparent confidence scoring, and evidence-based responses.

> **Academic Project**  
> AI Product Management Capstone

---

## Overview

Health plan members often struggle to determine:

- Whether a medication is covered
- Why coverage restrictions exist
- Whether prior authorization or step therapy applies
- What covered alternatives are available
- What actions they should take next

The **AI Benefits & Coverage Advisor** demonstrates how an AI assistant can retrieve evidence from approved plan documents and generate explainable, plain-language responses while escalating when confidence is insufficient.

> **Note:** This prototype uses synthetic data only and does not connect to live healthcare systems.

---

## Key Features

- Medication coverage lookup
- Pharmacy benefit explanation
- Formulary retrieval
- Prior authorization guidance
- Step therapy explanation
- Quantity limit explanation
- Covered alternatives
- Medication education
- Explainable AI responses
- Transparent confidence scoring
- Human escalation workflow

---

## Repository Structure

```text
docs/
├── medication_coverage_design_prd_v1.1.md
├── business_rules.md
├── AGENTS.md

data/
├── member_profiles.csv
├── health_plans.csv
├── formulary.csv
├── medication_reference.csv
├── eval_cases.csv

benefit_summaries/
├── silver_hmo_benefit_summary.pdf
└── gold_ppo_benefit_summary.pdf

policy_documents/
├── formulary_coverage_guide.pdf
├── glp1_prior_authorization_policy.pdf
├── step_therapy_policy.pdf
├── quantity_limit_policy.pdf
└── weight_management_medication_policy.pdf

app/
tests/
```

---

## High-Level Architecture

```text
User
   │
   ▼
AI Benefits & Coverage Advisor
   │
   ├── Member Profile Lookup
   ├── Health Plan Lookup
   ├── Formulary Lookup
   ├── Benefit Summary Retrieval
   ├── Policy Retrieval
   └── Medication Knowledge Lookup
            │
            ▼
     Evidence Package
            │
            ▼
   Response Generator
            │
            ▼
 Confidence Evaluation
      │            │
      ▼            ▼
 Respond       Escalate
```

---

## Evidence Sources

### Structured Data

- member_profiles.csv
- health_plans.csv
- formulary.csv
- medication_reference.csv

### Documents

- Benefit Summary PDFs
- Formulary Coverage Guide
- Prior Authorization Policy
- Step Therapy Policy
- Quantity Limit Policy
- Weight Management Medication Policy

Only approved evidence sources are used to answer member questions.

---

## Confidence Model

| Evidence Component | Score |
|--------------------|------:|
| Exact formulary match | +40 |
| Supporting policy retrieved | +30 |
| No evidence conflicts | +20 |
| Member & plan resolved | +10 |

**Maximum Score:** 100

- **80–100:** Respond
- **Below 80:** Escalate

---

## Safety Principles

The assistant:

- Does not provide medical advice
- Does not diagnose conditions
- Does not recommend treatments or dosages
- Does not fabricate coverage information
- Does not claim access to production systems
- Prefers escalation over unsupported answers

---

## Example Questions

- Is Ozempic covered under my plan?
- Why isn't Wegovy covered?
- Does Ozempic require prior authorization?
- What alternatives are covered?
- Does my plan include pharmacy benefits?
- What is Ozempic used for?

---

## Evaluation

The repository includes `eval_cases.csv` containing representative scenarios for:

- Coverage lookup
- Benefit explanation
- Medication education
- Medical advice requests
- Appeals and grievances
- Evidence conflicts
- Unsupported medications
- Missing member context
- Prototype limitations

---

## Running the Prototype

```bash
git clone <repository-url>
cd ai-benefits-coverage-advisor
pip install -r requirements.txt
streamlit run app/app.py
```

---

## Documentation

| File | Purpose |
|------|---------|
| medication_coverage_design_prd_v1.1.md | Product vision and requirements |
| business_rules.md | AI behavior, confidence scoring, escalation logic |
| AGENTS.md | Implementation architecture and orchestration |
| eval_cases.csv | Evaluation scenarios |

---

## Future Enhancements

- Procedure coverage
- Cost estimation
- Provider search
- Appointment scheduling
- Prior authorization initiation
- Live eligibility verification
- Production API integration

---

## Disclaimer

This project is an academic prototype.

All member data, health plans, formulary information, and policy documents are synthetic and intended solely for demonstration. The system does not access production healthcare systems and does not provide official benefit determinations or medical advice.
