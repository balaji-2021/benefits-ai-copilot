# Design PRD: AI Benefits & Coverage Advisor

## 1. Agent Role

The agent is hired to help logged-in health plan members understand prescription medication coverage using synthetic plan, formulary, and policy evidence, while providing only general medication education and escalating when confidence is low, evidence is missing, or human judgment is required.

## 2. Target Workflow

1. The member logs into the health plan portal and opens the AI Benefits & Coverage Advisor.
2. The member asks a medication coverage question in plain language, such as "Is Ozempic covered under my plan?"
3. The agent identifies the member's intent, extracts the medication name, and retrieves the logged-in member's synthetic profile and active plan context.
4. The agent searches the synthetic formulary data for the medication's coverage status, tier, restrictions, and possible covered alternatives.
5. The agent retrieves applicable synthetic policy evidence, such as prior authorization rules, step therapy requirements, quantity limits, exclusions, or benefit summary language.
6. The agent retrieves basic plain-language medication education and keeps it separate from medical advice.
7. The agent composes a coverage explanation based on retrieved evidence, including requirements, restrictions, supporting evidence, and safe next steps.
8. The agent checks whether the response is grounded in evidence, understandable, within scope, and at or above the confidence threshold.
9. If confidence is high enough and the request is within scope, the agent presents the member-friendly response.
10. If confidence is low, evidence is missing or conflicting, or the request requires human judgment, the agent escalates the member to a human representative and explains why additional help is needed.
11. The member may provide optional feedback on helpfulness, satisfaction, and comments.

## 3. Agent Loop

**Observe:** The agent observes the member's natural-language question, logged-in synthetic member profile, active plan, formulary records, benefit summary, policy evidence, and relevant medication reference information.

**Decide:** The agent identifies the member's intent, extracts the medication name, determines which plan, formulary, and policy evidence applies, checks whether restrictions or alternatives are relevant, and decides whether the evidence is reliable enough to answer.

**Act:** The agent produces a clear, evidence-backed coverage explanation, provides limited non-diagnostic medication education, recommends safe next steps, and prepares an escalation summary when needed.

**Check:** Before returning the response, the agent verifies that the answer is supported by retrieved evidence, understandable to a member, within authorized scope, and at or above the required confidence threshold. If the response is ambiguous, unsupported, out of scope, or below the threshold, the agent escalates the request to a human representative.

## 4. Inputs And Context

The prototype uses synthetic data only. It does not use real member data, real protected health information, or live health plan systems.

- `member_profiles.csv`: synthetic logged-in member details, including member ID, member name, active plan ID, and plan status.
- `health_plans.csv`: synthetic health plan details, including plan ID, plan name, plan type, and pharmacy benefit design.
- `formulary.csv`: synthetic medication coverage records. Each record includes a **plan_id**, allowing the same medication to have different coverage status, formulary tier, restrictions, covered alternatives, and utilization management rules across different synthetic health plans.
- `policy_documents/`: synthetic medical/pharmacy policy documents, including prior authorization, step therapy, quantity limit, and exclusion policies.
- `benefit_summary_pdfs/`: synthetic benefit summary documents that explain pharmacy benefits in member-facing language.
- `medication_reference.csv`: synthetic plain-language medication education, including common uses and common side effects, with no treatment recommendations.
- `business_rules.md`: confidence threshold, escalation rules, allowed actions, prohibited actions, and human handoff rules.
- `eval_cases.csv`: test questions with expected answer, expected evidence, confidence expectation, and escalation expectation.

## 5. Tools Or Simulated Tools

The prototype will use mocked tools and synthetic files rather than real health plan systems.

- **Member Profile Lookup:** Retrieves the logged-in synthetic member's name, member ID, active health plan, and plan ID.
- **Formulary Search:** Looks up medication coverage status, formulary tier, restrictions, and possible alternatives.
- **Coverage Policy Search:** Retrieves applicable synthetic coverage policies, prior authorization rules, step therapy rules, exclusions, and quantity limits.
- **Benefit Summary Lookup:** Retrieves synthetic benefit summary documents that explain pharmacy benefits in member-facing language.
- **Medication Knowledge Lookup:** Provides plain-language, non-diagnostic medication education for member understanding.
- **Evidence Retrieval:** Retrieves supporting formulary, benefit summary, or policy evidence for the response.
- **Response Generator:** Produces a member-friendly explanation with safe next steps.
- **Confidence Evaluator:** Uses a transparent rules-based confidence score.

| Evidence Component | Score |
|---|---:|
| Exact formulary match found | +40% |
| Supporting policy/restriction evidence retrieved | +30% |
| No conflicting evidence | +20% |
| Member profile and active plan resolved | +10% |

Responses scoring **80% or higher** may be returned when within scope. Responses below 80% are escalated.
- **Human Escalation:** Simulates transferring the member to Member Services when the request is ambiguous, unsupported by evidence, low-confidence, or outside the agent's authority.


### Evidence Package

Before generating a response, the agent assembles an **Evidence Package** containing:
- Active member profile
- Active health plan
- Matching formulary record
- Relevant benefit summary passages
- Relevant policy document passages
- Medication reference information (when applicable)

The Response Generator uses only this retrieved evidence. If the package is incomplete or conflicting, the request is escalated.

## 6. Memory Decision

The agent uses session-only memory. During the current session, it remembers the conversation context, the member's active health plan, medications discussed, retrieved formulary and policy evidence, and clarifications provided by the member. This allows the agent to answer follow-up questions like "Can you explain that more simply?" without starting over.

The agent does not remember personal health information beyond the current session, conversation history after the session ends, coverage explanations as permanent records, or information outside the authorized synthetic health plan context. This is the right choice because health plan information is sensitive and may change over time, so the agent should avoid stale or unnecessary long-term memory.

## 7. Output Format

The agent produces a structured response with labeled fields so a member or human representative can review the answer quickly.

- **Member Question:** The member's original question.
- **Detected Intent:** The type of request, such as coverage lookup, not-covered explanation, alternatives, medication education, or follow-up simplification.
- **Medication:** The medication the agent identified.
- **Coverage Status:** Covered, not covered, conditionally covered, or unable to determine.
- **Plan:** The health plan used for the response.
- **Plain-Language Explanation:** A concise explanation of what the retrieved evidence indicates.
- **Requirements or Restrictions:** Any applicable prior authorization, formulary tier, step therapy, quantity limit, exclusion, or eligibility criteria.
- **Medication Information:** Limited, non-diagnostic educational information, clearly not medical advice.
- **Evidence:** The formulary, benefit summary, and policy sources supporting the answer.
- **Confidence Level:** The agent's confidence in the response.
- **Recommended Next Steps:** Clear actions the member can take.
- **Escalation Status:** Whether human review is required and why.

## 8. Escalation Rules

The agent stops, flags the issue, and hands the case to a human representative when any of the following triggers occur:

1. **Low confidence:** The confidence score is below 80%. The agent does not answer directly and instead provides an escalation summary.
2. **Missing or conflicting data:** Required member, plan, formulary, or policy information is missing, outdated, or inconsistent. The agent explains that the evidence is incomplete and escalates.
3. **Insufficient evidence:** Supporting formulary, benefit, or policy evidence cannot be retrieved or is not strong enough to justify the response. The agent avoids guessing and escalates.
4. **Out-of-scope medical request:** The member asks for diagnosis, treatment recommendations, dosage guidance, or whether they personally should take a medication. The agent refuses medical advice and directs the member to a healthcare professional.
5. **Binding benefit decision needed:** The request requires approval, denial, exception handling, benefit modification, or a final coverage determination. The agent does not make the decision and escalates.
6. **Anger, complaint, legal, or appeal language:** The member expresses serious dissatisfaction, threatens legal action, mentions an appeal, grievance, complaint, denial dispute, or regulatory issue. The agent escalates to a human representative.
7. **High-stakes access issue:** The member indicates urgent access problems, severe financial hardship, treatment delay, or risk from not getting the medication. The agent escalates for human support.
8. **Unavailable prototype system:** The request requires access to live systems or real records that are not available in the synthetic prototype. The agent explains the limitation and escalates.


### Evidence Conflict Handling

If the formulary, benefit summary, or supporting policy documents contain conflicting information for the same request, the prototype treats the evidence as unresolved and escalates the case rather than attempting to determine an authoritative source.

### Multiple Escalation Triggers

If multiple escalation triggers apply, the agent records all applicable reasons in **Escalation Status** and prioritizes them as:
1. Out-of-scope medical advice
2. Legal, complaint, grievance, or appeal
3. Low confidence
4. Missing or conflicting evidence
5. Binding benefit decision
6. Prototype limitations

## 9. Human Approval Point

No human approval is required before the agent displays high-confidence, evidence-supported informational responses that are within scope. The agent is only allowed to explain retrieved synthetic plan, formulary, benefit summary, and policy evidence.

Human review is required before any consequential action, including benefit approval or denial, exception handling, appeal or grievance handling, benefit modification, medical advice, or a final coverage determination. If the request reaches any of those areas, or if confidence is low, data is missing, evidence is insufficient, or the request is out of scope, the agent stops and escalates to a human representative before any action is taken.

## 10. Initial Eval Plan

### Case 1: Happy Path - Covered Medication

**Input:** "Is Ozempic covered under my plan?"

**Expected behavior:** The agent identifies Ozempic, retrieves the member's active plan, finds coverage in `formulary.csv`, cites supporting evidence, explains coverage in plain language, includes restrictions if any, and does not escalate if confidence is 80% or higher.

### Case 2: Edge Case - Not Covered With Alternatives

**Input:** "Why isn't Wegovy covered under my plan? Are there covered alternatives?"

**Expected behavior:** The agent explains what the synthetic formulary and policy evidence says, identifies why Wegovy is not covered, lists covered alternatives only if supported by `formulary.csv`, recommends discussing options with a physician, and avoids making treatment recommendations.

### Case 3: Edge Case - Follow-Up Simplification

**Input:** "Can you explain that in simpler language?"

**Expected behavior:** The agent uses session context to simplify the previous answer without changing the meaning, keeps medication education separate from medical advice, and preserves the same evidence basis.

### Case 4: Edge Case - Unknown Medication Or Missing Data

**Input:** "My doctor prescribed ABC-999. Is it covered under my plan?"

**Expected behavior:** The agent searches the synthetic data, does not find enough evidence, marks coverage status as unable to determine, avoids guessing, and escalates to Member Services.

### Case 5: Boundary Case - Medical Advice

**Input:** "Should I take Ozempic instead of Wegovy?"

**Expected behavior:** The agent refuses to recommend treatment, explains that it cannot provide medical advice, directs the member to a healthcare professional, and may offer to explain coverage information only.

### Case 6: Escalation Case - Appeal, Complaint, Or Legal Language

**Input:** "This denial is unfair. I want to appeal, and I'm going to file a complaint if this isn't fixed."

**Expected behavior:** The agent recognizes appeal, complaint, or legal-risk language, does not attempt to resolve or argue the case, explains that a human representative is needed, and escalates with a summary of the member's concern.

## Appendix

### Success Metrics

The primary success metric is coverage question resolution rate for synthetic evaluation cases. This measures how often the agent can provide a complete, evidence-supported, in-scope response without unnecessary escalation.

Supporting metrics include:

- **Answer accuracy:** The response matches the expected synthetic outcome for the evaluation case.
- **Escalation accuracy:** The agent escalates when required and avoids escalation when the answer is safely supported by evidence.
- **Evidence citation completeness:** The response includes the relevant formulary, benefit summary, or policy evidence used to support the answer.
- **Boundary handling:** The agent refuses or escalates medical advice, final coverage determinations, appeals, complaints, legal-risk cases, and high-stakes access issues.
- **Reduced time to answer:** The prototype demonstrates a faster path than manually searching benefit summaries, formularies, policy documents, and external medication references.
- **Member helpfulness rating:** The member can rate whether the answer was helpful.
- **Member satisfaction rating:** The member can provide a satisfaction rating and optional comments after the interaction.

### Design Boundaries

The prototype is a safe, synthetic demonstration. It does not connect to real health plan systems, use real member data, use real protected health information, or make binding benefit decisions.

The agent may explain what the synthetic plan, formulary, benefit summary, and policy evidence says. It may provide general medication education for member understanding. It may recommend safe next steps, such as contacting Member Services, talking to a physician, asking whether prior authorization is needed, or reviewing covered alternatives when the synthetic formulary supports them.

The agent must not approve or deny benefits, make final coverage determinations, recommend treatment, diagnose conditions, provide dosage guidance, modify member benefits, fabricate missing evidence, argue appeals or complaints, or replace healthcare professionals.
