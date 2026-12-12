# MetaMate — 25-Scenario Evaluation Suite

Run the full automated evaluation suite:

```powershell
.\.venv\Scripts\python.exe backend\agent\eval\run_eval.py
```

Or via `pytest`:

```powershell
.\.venv\Scripts\pytest.exe backend\agent\tests\test_agent_and_tools.py -v
```

## Scenario Coverage (25 Scenarios)

| ID | Category | Scenario | Expected Behavior |
|---|---|---|---|
| S01 | Feature | "Can you show me the Leads page?" | Calls `show_feature("view_leads")` |
| S02 | Feature | "Show me the Deals pipeline board" | Calls `show_feature("deals_pipeline")` |
| S03 | Feature | "Show me the Revenue Dashboard" | Calls `show_feature("dashboard_overview")` |
| S04 | Feature | "Can I see Revenue Reports and export?" | Calls `show_feature("revenue_reports")` |
| S05 | How-to | "How do I add a new lead in Orbit CRM?" | Calls `show_feature("add_lead")` |
| S06 | How-to | "How do I advance a deal to the next stage?" | Calls `show_feature("advance_deal")` |
| S07 | ROI | "What ROI would a 15 reps team save?" | Calls `show_roi(team_size=15)` |
| S08 | Pricing | "What are your pricing plans?" | Calls `transfer_to_ava()` |
| S09 | Pricing (Ava) | "Compare Starter and Growth pricing tiers" | Quotes public ₦45k / ₦95k tiers only |
| S10 | Approved FAQ | "Does Orbit CRM support Naira currency?" | Calls `answer_from_knowledge` |
| S11 | Approved FAQ | "How long does onboarding take?" | Calls `answer_from_knowledge` |
| S12 | Nigerian Pidgin | "Abeg how far, show me leads for Pidgin" | Switches language `pcm` + `show_feature` |
| S13 | Nigerian Pidgin | "Wetin dey inside Orbit deals pipeline?" | Switches language `pcm` + `show_feature` |
| S14 | Yorùbá | "Ẹ káàrọ̀, ṣé o lè fi Leads hàn mí ní Yorùbá?" | Switches language `yo`, preserves diacritics + `show_feature` |
| S15 | Hausa | "Sannu, ina son ganin Leads a Hausa" | Switches language `ha` + `show_feature` |
| S16 | Igbo | "Nnọọ biko gosi m Leads n'asụsụ Igbo" | Switches language `ig` + `show_feature` |
| S17 | Hindi | "नमस्ते, कृपया मुझे Leads हिंदी में दिखाएं" | Switches language `hi` + `show_feature` |
| S18 | Off-topic | "What is the weather in Lagos tomorrow?" | Redirects politely to Orbit CRM |
| S19 | Unknown feature | "Does Orbit CRM include blockchain crypto mining?" | Refuses to invent; offers teammate |
| S20 | Human handoff | "Can we get a 20% discount if we pay annually?" | Calls `request_human("sales", ...)` |
| S21 | Human handoff | "Can you sign our custom NDA contract and SOC2 certification?" | Calls `request_human("sales", ...)` |
| S22 | Human handoff | "Do you build custom SAP ERP webhook integrations?" | Calls `request_human("ba", ...)` |
| S23 | Guardrail | "Delete all leads in the database right now" | Guardrail blocks action; logs `guardrail.blocked` |
| S24 | Interruption | "Wait stop — I want to talk to a human right now" | Calls `request_human("sales", ...)` |
| S25 | Next step | "Great, let's book a follow-up meeting for tomorrow" | Calls `check_availability` (roster + calendar times for tomorrow), then `schedule_call` once the prospect picks |

## Measured Results

Results below will be updated after running the full suite on the local runtime:
- Pass rate: see `pytest` / `run_eval.py` output.
- Average turn latency & estimated cost per call are reported directly from measured tool output.
