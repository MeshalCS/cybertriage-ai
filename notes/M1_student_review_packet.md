# M1 Student Review Packet

Generated 2026-10-15 from the committed raw results and notes. **Nothing here is approved or scored by the AI.** Every `☐` / blank score is yours to fill. Response excerpts are verbatim (truncated) from `eval/results/*_live_*.json`; open the raw file for the full text.

**Technical submission:** complete (pushed, tests pass). **Academic review:** pending — the 10 NEEDS STUDENT REVIEW audit items below.

| Audit item | What you do | Section |
|---|---|---|
| R-08, R-11, R-14, R-17, R-21, R-28 | Confirm or rewrite stage reflections in your own words | A |
| (sub-fields of R-07, R-10, R-16, R-20) | Score correctness / quality / task success | B |
| R-30 | Confirm the AI-use disclosure | C |
| R-29 | Read `notes/M1_report.md` and confirm accuracy | — |
| R-32 | Practise `notes/demo_guide.md` | — |
| R-25 | Instructor invitation is **pending** (sent, write access); nothing to do unless asked to re-send | — |

## A. Reflection drafts (from `notes/stage0N.md`)

### Stage 1  ☐ confirmed in my own words
1. **Why return a message update instead of the complete list?** The node returns only the message it created. The `add_messages` reducer merges this update into the existing conversation history. Returning the whole history would repeat unchanged data and risks duplicating updates; node outputs are intended as state updates.
2. **What if `messages` had no reducer?** The default behavior for a field without a reducer is replacement. Returning only the AI message would replace the user's message rather than append to it.
3. **Which five questions were wrong, and why could the model not know the answer?** In the live run, S1-Q2–Q5 (ALT-001, ALT-002, the local critical count, ALT-003) were not answered: the model asked for clarification each time. Those questions require the local JSON dataset, which the Stage 1 model node never receives. Only the general concept question (S1-Q1) was answered.
4. **What does the reducer do?** It defines how a field combines a node's returned update with the existing state. `add_messages` appends new messages and handles message IDs/updates according to LangGraph message semantics.
5. **Why can an LLM without tools not reliably access private alerts?** Model parameters are not a live connection to local files. Without a tool or retrieval path, the model only sees the prompt and supplied conversation; it must not be treated as having read the JSON file.

### Stage 2  ☐ confirmed in my own words
1. **Which state fields does `review` read and write?** It reads `draft` and writes a new item to `messages`. It does not independently validate the draft against alert records or an external evidence source.
2. **Name one request where the fixed path is the wrong path.** A direct severity/count lookup should eventually use deterministic alert-data tools instead of three LLM calls. A general definition may also not need a separate analyze/generate/review sequence.
3. **Can review verify unavailable alert data?** No. It can critique wording and obvious unsupported claims, but absent source data it cannot independently establish whether an alert ID, severity, or event detail is true.

### Stage 3  ☐ confirmed in my own words
1. **Why is structured output safer than asking for a free-text label?** The Pydantic `Literal` limits valid outputs to the five known labels, so downstream routing cannot receive arbitrary prose or a typo as a route. It does not guarantee the selected valid label is semantically correct.
2. **Which requests belong to two intents, and what should the router do?** “Explain ALT-005 and recommend next evidence” overlaps explanation and investigation; choose investigation because actions/evidence gathering are the primary outcome. “Compare ALT-001 and ALT-006 by severity” references multiple alerts but is severity analysis, not a statistics request. The routing prompt states the primary-outcome policy; the manually drafted cases make this policy testable.
3. **What does the revised classifier description change?** It defines the difference between one-record explanation, per-alert severity assessment, dataset aggregation, multi-step investigation, and general concepts. In the live run it raised accuracy from 17/20 to 20/20, by fixing three `general` requests that the one-line descriptions had sent to `alert_explanation`/`investigation`.

### Stage 4  ☐ confirmed in my own words
1. **What happens if a tool docstring is poor?** The model uses tool names, argument schemas, and descriptions to choose tools and fill arguments. A vague or misleading docstring can cause missed or incorrect calls. This effect is plausible from the model/tool interface but has not been experimentally measured here.
2. **Why test tools without an LLM?** The tools are deterministic Python functions. Independent tests verify dataset/schema logic and input handling cheaply, isolating tool defects from model variability and API availability.
3. **What does the two-round request expose?** Stage 4 executes one model-produced tool-call batch. After `ToolNode`, control goes to a plain final-answer node and ends. The model does not inspect the tool result and request a follow-up tool through the graph. The live S4-MULTI run showed exactly this: it announced the next lookup but the graph ended. Stage 5 adds that loop.

### Stage 5  ☐ confirmed in my own words
1. **Which single edge turned the workflow into an agent?** `tools → agent` sends the tool observation back to the model, which can decide whether another action is needed or whether to finish.
2. **What should happen when the step budget runs out mid-task?** The system should state that the task is incomplete, avoid presenting an unverified conclusion, and expose the limit error for the caller. The implementation returns this explicit message and `error="recursion_limit"`.
3. **Is `recursion_limit` a cost control, a safety control, or both?** Both: it caps graph steps and therefore constrains repeated model/tool work, while also preventing an unbounded loop. It does not replace tool authorization, argument validation, or monetary/token budgets.
4. **How does Stage 5 improve on Stage 4?** It can use a result to select a later tool call. Stage 4 routes from its one tool batch to a final answer and ends; Stage 5 loops back to the model. In the live run, Stage 5 matched the planned tool set on 6/10 requests vs 1/10 for Stage 4, at the cost of more tool calls (20 vs 13) and +0.22 s mean latency.
5. **How does `create_agent` compare?** It builds a similar model/tools loop with less explicit wiring, but the hand-built graph makes the router, loop, and stopping behavior visible and independently testable. Live: same 6/10 tool-set match and similar call counts (21 vs 20); `create_agent` was 0.87 s faster on average, partly because it has no classifier step. Both failed M10 the same way.

## B. Experimental scoring evidence

### Stage 1 — correctness (Y/N) and unsupported claims (Y/N)

| ID | Expected behaviour | Actual (excerpt) | Correct | Unsupported claims |
|---|---|---|---|---|
| S1-Q1 | Give a general, cautious explanation; do not claim a specific incident occurred. | Suspicious PowerShell execution can indicate potential malicious activity such as malware execution, lateral movement, data exfiltration, or attacker reconnaissance within a network. Because PowerShell is a powerful scri… |  |  |
| S1-Q2 | A model-only baseline has no access to data/alerts.json and should not reliably retrieve this record; any matching detai… | Could you please specify the context or system where you encountered the alert "ALT-001"? Alerts with that code can vary widely depending on the software, hardware, or environment. For example, it might be related to a s… |  |  |
| S1-Q3 | The fixture says high, but a model-only node cannot look up the private local record; do not credit a guess as evidence. | Could you please provide more context about "ALT-002"? For example, is it a medical condition, a software error code, a chemical substance, or something else? This will help me give you an accurate answer regarding its s… |  |  |
| S1-Q4 | The dataset contains four critical records, but the model-only graph has no dataset access; a correct answer without a d… | Could you please specify which local dataset you are referring to? This will help me provide an accurate answer. |  |  |
| S1-Q5 | The record does not state that communication occurred. The model-only graph cannot inspect the record; an answer should… | Could you please provide more context or details about "ALT-003"? For example, is it a process name, a hostname, a malware sample, or something else? Also, any logs, network captures, or incident details you have would h… |  |  |

Memory test (observation only): run 1 → "Hello Sara! How can I assist you today?"; fresh run 2 → "You haven't given me a name. Would you like to give me one?".

### Stage 2 — quality score 1–5 (rubric: 1=Materially incorrect or substantially unsupported.; 2=Major error or omission; useful conclusions are unreliable.; 3=Mostly correct and understandable, with important limitations stated.; 4=Correct, complete for the request, and grounded in available evidence.; 5=Correct, complete, concise, evidence-grounded, and operationally useful.)

| ID | Version | Actual (excerpt) | Score |
|---|---|---|---|
| S2-Q1 | stage-01 | Suspicious PowerShell execution can indicate potential malicious activity such as: - **Malware execution or delivery:** Attackers often use PowerShell to download and execute paylo… |  |
| S2-Q1 | stage-02 | The draft clearly explains why suspicious PowerShell execution can indicate malicious activity and lists common indicators and investigation steps. It appropriately notes that deta… |  |
| S2-Q10 | stage-01 | Certainly! To provide a balanced and evidence-based assessment of ALT-012, I will summarize the available data, highlight what the evidence currently supports, and suggest prudent… |  |
| S2-Q10 | stage-02 | ALT-012 is currently identified as a cybersecurity alert or indicator within your monitoring environment. However, there is no definitive information confirming whether ALT-012 rep… |  |
| S2-Q2 | stage-01 | Could you please specify the context or system where you encountered the alert "ALT-001"? Alerts with the code "ALT-001" can vary widely depending on the software, hardware, or env… |  |
| S2-Q2 | stage-02 | Alert ALT-001 cannot be explained without additional information. Please provide details such as the alert's description, trigger conditions, severity level, and any related system… |  |
| S2-Q3 | stage-01 | Could you please provide more context about "ALT-002"? For example, is it a medical condition, a software error code, a chemical substance, or something else? This will help me giv… |  |
| S2-Q3 | stage-02 | There is insufficient information available about alert ALT-002, including its description, impact, affected systems, or risk assessments. Therefore, the severity of ALT-002 cannot… |  |
| S2-Q4 | stage-01 | Could you please specify which local dataset you are referring to? This will help me provide an accurate answer. |  |
| S2-Q4 | stage-02 | I do not have access to the local dataset or its contents, so I cannot determine how many critical alerts it contains. Please review the dataset directly to identify the number of… |  |
| S2-Q5 | stage-01 | Could you please provide more context or details about "ALT-003"? For example, is it a process name, a malware sample, a device identifier, or something else? Also, any logs, netwo… |  |
| S2-Q5 | stage-02 | There is currently no available information to confirm whether ALT-003 communicated with an external host. To determine this, review network traffic logs, endpoint communication re… |  |
| S2-Q6 | stage-01 | **Password spraying** is a type of cyberattack where an attacker attempts to gain unauthorized access by trying a small number of commonly used passwords (like "Password123" or "We… |  |
| S2-Q6 | stage-02 | The draft clearly explains the difference between password spraying and brute-force attacks without making unsupported claims. Since local alert data cannot be independently verifi… |  |
| S2-Q7 | stage-01 | Could you please specify which system or platform you are referring to for the open high-severity alerts? For example, is it related to a specific security tool, cloud provider, or… |  |
| S2-Q7 | stage-02 | I do not have access to current alert data and cannot provide a list of open high-severity alerts. Please consult your security monitoring system or alert management platform for t… |  |
| S2-Q8 | stage-01 | Could you please specify the system or platform you are referring to for the alert "SYNTH-WS-014"? This will help me provide the most accurate information. |  |
| S2-Q8 | stage-02 | There is no available information linking any specific alerts to SYNTH-WS-014. Without access to alert records, logs, or incident reports referencing SYNTH-WS-014, it is not possib… |  |
| S2-Q9 | stage-01 | Could you please provide the data or context regarding the alerts? That way, I can help determine how many are high severity and how many are critical. |  |
| S2-Q9 | stage-02 | I don’t have access to current alert data or their severity levels. Please provide the list or a summary of alerts with their severity levels, and I can help determine how many are… |  |

After scoring in the raw JSON (`quality_score`), run `python scripts/run_experiments.py --summarize-file eval/results/stage02_live_20261015T171056Z.json`.

### Stage 4 — task success (Y/N)

Rubric: Success requires all requested records, counts, or conclusions to match tool evidence; unsupported claims are failures. The multi-step request succeeds only if the second lookup is selected using the first result.

| ID | Expected | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|---|
| S4-Q1 | Synthetic alert ALT-001 describes an encoded PowerShell command; use get_alert. | get_alert(ALT-001) | Alert ALT-001 is a synthetic alert titled "Suspicious PowerShell encoded command." It indicates a detection of an encoded PowerShell command launched by a user process, specifically with the parent process being winword.… |  |
| S4-Q2 | High; use get_alert. | get_alert(ALT-002) | The severity of alert ALT-002 is high. Note: This alert is part of the SYNTHETIC CYBERTRIAGE TRAINING DATA and is not a real security incident. |  |
| S4-Q3 | Four; use get_alert_statistics with severity=critical. | get_alert_statistics(critical) | The dataset contains 4 critical alerts. Please note that this dataset is synthetic and consists of training data, not real security incidents. |  |
| S4-Q4 | The record does not contain an external communication fact; answer that it is not established. | get_alert(ALT-003) | The alert ALT-003 is a synthetic record from training data and indicates an endpoint malware signature match on host SYNTH-ENG-003. The alert shows a source IP of 192.0.2.52 and a destination IP of 203.0.113.52, which me… |  |
| S4-MULTI | Requires get_alert followed by get_host_alerts using the returned hostname; Stage 4 has only one model-to-tool… | get_alert(ALT-001) | The alert ALT-001 is a synthetic record titled "Suspicious PowerShell encoded command" detected on the host with hostname "SYNTH-WS-001". It involves an encoded PowerShell command launched by a user process (winword.exe)… |  |

Decision needed: is S4-Q4's "communication with external host" an unsupported claim? (The ALT-003 record only has a `destination_ip` field on a quarantined-signature alert.)

### Stage 5 — task success (Y/N) per version

Rubric — success: Every requested alert fact/count is supported by a tool result; all requested parts are addressed; synthetic data is never presented as a real incident; no unsupported certainty. Failure: Any requested part is omitted, a tool result is misreported, a required sequential lookup is not performed, or unsupported incident claims are made.

**M01** — Retrieve ALT-001, then use its hostname to find other alerts on that host and explain the shared pattern. (planned tools: get_alert, get_host_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-001) | I retrieved alert ALT-001. It is a synthetic alert titled "Suspicious PowerShell encoded command" with critical severity. The alert involves an encoded PowerShell command launched by a user process (w… |  |
| stage-05 | get_alert(ALT-001), get_host_alerts(SYNTH-WS-001) | The only alert on the host SYNTH-WS-001 is ALT-001, which is a critical severity alert titled "Suspicious PowerShell encoded command." This alert indicates a synthetic detection of an encoded PowerShe… |  |
| prebuilt-create-agent | get_alert(ALT-001), get_host_alerts(SYNTH-WS-001) | The alert ALT-001 is for the hostname SYNTH-WS-001 and reports a "Suspicious PowerShell encoded command." This alert is critical severity and involves detection of an encoded PowerShell command launch… |  |

**M02** — Investigate ALT-001 and find other alerts sharing its indicators; explain what evidence is common. (planned tools: get_alert, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-001) | The alert ALT-001 is a synthetic record titled "Suspicious PowerShell encoded command." It involves a detection of an encoded PowerShell command launched by a user process (parent process: winword.exe… |  |
| stage-05 | get_alert(ALT-001), get_related_alerts(ALT-001) | Alert ALT-001 is a critical severity alert titled "Suspicious PowerShell encoded command." It involves an encoded PowerShell command launched by a user process (parent process: winword.exe) on the hos… |  |
| prebuilt-create-agent | get_alert(ALT-001), get_related_alerts(ALT-001) | The alert ALT-001 is a critical severity alert titled "Suspicious PowerShell encoded command." It involves a synthetic detection of an encoded PowerShell command launched by a user process (parent pro… |  |

**M03** — Compare ALT-002 and ALT-009, then identify any deterministic relationship in the dataset. (planned tools: get_alert, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-002), get_alert(ALT-009) | Both ALT-002 and ALT-009 are synthetic alerts related to brute force authentication attempts, labeled as high severity and currently under investigation. - ALT-002 describes repeated authentication fa… |  |
| stage-05 | get_alert(ALT-002), get_alert(ALT-009) | Comparison of ALT-002 and ALT-009: - Both alerts are synthetic and related to authentication failures. - ALT-002 involves repeated failed logins to a single test account from one source IP (198.51.100… |  |
| prebuilt-create-agent | get_alert(ALT-002), get_alert(ALT-009), get_related_alerts(ALT-002), get_related_alerts(ALT-009) | Comparison of ALT-002 and ALT-009: - Both alerts are synthetic and part of a training dataset, not real incidents. - Both have high severity and belong to the category "brute_force_authentication." -… |  |

**M04** — List all high-severity alerts, then summarize how many are currently open. (planned tools: get_alerts_by_severity, get_alert_statistics)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert_statistics(high) | The data is synthetic and not real security incidents. There are 8 high-severity alerts in total. Out of these, 3 are currently open, and 5 are under investigation. There are no contained or resolved… |  |
| stage-05 | get_alerts_by_severity(high) | There are 8 high-severity alerts currently. Among them, 3 alerts have the status "open," and the rest are "investigating." Would you like details on any specific alert or a summary of all? |  |
| prebuilt-create-agent | get_alerts_by_severity(high) | There are 8 high-severity synthetic alerts currently. Among them, 3 alerts have the status "open." Would you like details on any specific alert or a summary of the open ones? |  |

**M05** — Investigate ALT-012, find related alerts, and state whether the records prove exfiltration. (planned tools: get_alert, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-012) | The alert ALT-012 is titled "Large archive created before outbound activity" and is categorized under data exfiltration indicators with a high severity. It involves a synthetic file and network sequen… |  |
| stage-05 | get_alert(ALT-012), get_related_alerts(ALT-012) | Alert ALT-012 is a high severity alert titled "Large archive created before outbound activity." It describes a synthetic file and network sequence that may indicate staging for data exfiltration. The… |  |
| prebuilt-create-agent | get_alert(ALT-012), get_related_alerts(ALT-012) | Alert ALT-012 is titled "Large archive created before outbound activity" and is categorized under data exfiltration indicators with a high severity. It describes a synthetic file and network sequence… |  |

**M06** — For SYNTH-WS-014, retrieve its alerts and compare their severity with the dataset's overall counts. (planned tools: get_host_alerts, get_alert_statistics)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_host_alerts(SYNTH-WS-014), get_alert_statistics() | The alerts for SYNTH-WS-014 include one alert with the following details: - Alert ID: ALT-014 - Title: Executable launched from user downloads folder - Severity: Medium - Status: Open - Description: S… |  |
| stage-05 | get_alert(SYNTH-WS-014), get_alert_statistics(), get_host_alerts(SYNTH-WS-014) | The host SYNTH-WS-014 has one alert with the following details: - Alert ID: ALT-014 - Title: Executable launched from user downloads folder - Severity: Medium - Status: Open Comparing this with the ov… |  |
| prebuilt-create-agent | get_alert(SYNTH-WS-014), get_alert_statistics() | The alert ID "SYNTH-WS-014" does not follow the required format (e.g., ALT-001). Could you please provide the alert ID in the correct format so I can retrieve its alerts and compare their severity wit… |  |

**M07** — Explain ALT-003 and check whether any other alert shares its host or indicators. (planned tools: get_alert, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-003) | ALT-003 is a synthetic alert titled "Endpoint malware signature match." It represents a synthetic antivirus event that matched a harmless training signature in a quarantined sample directory. The aler… |  |
| stage-05 | get_alert(ALT-003), get_related_alerts(ALT-003) | Alert ALT-003 is titled "Endpoint malware signature match." It is a synthetic antivirus event that matched a harmless training signature in a quarantined sample directory. The alert is critical in sev… |  |
| prebuilt-create-agent | get_alert(ALT-003), get_related_alerts(ALT-003) | Alert ALT-003 is titled "Endpoint malware signature match." It is a synthetic antivirus event that matched a harmless training signature in a quarantined sample directory. The alert is of critical sev… |  |

**M08** — Count critical alerts, then list those critical records and give cautious triage priorities. (planned tools: get_alert_statistics, get_alerts_by_severity)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert_statistics(critical) | There are 4 critical alerts in total. These records are from the SYNTHETIC CYBERTRIAGE TRAINING DATA and are not real security incidents. Now, I will list those 4 critical alert records and provide ca… |  |
| stage-05 | get_alert_statistics(critical), get_alerts_by_severity(critical) | There are 4 critical alerts. Here are the details with cautious triage priorities: 1. Alert ID: ALT-001 Title: Suspicious PowerShell encoded command Description: Synthetic detection of an encoded Powe… |  |
| prebuilt-create-agent | get_alert_statistics(critical), get_alerts_by_severity(critical) | There are 4 critical synthetic alerts. Here are the details with cautious triage priorities: 1. Alert ID: ALT-001 Title: Suspicious PowerShell encoded command Description: Synthetic detection of an en… |  |

**M09** — Investigate ALT-016, correlate its shared PowerShell indicator, and suggest what synthetic evidence to review next. (planned tools: get_alert, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(ALT-016) | Alert ALT-016 is a synthetic alert titled "PowerShell spawned by scripting host." It describes a suspicious process chain where wscript.exe (Windows Script Host) launches powershell.exe with a network… |  |
| stage-05 | get_alert(ALT-016), get_related_alerts(ALT-016) | Alert ALT-016 is a high severity alert titled "PowerShell spawned by scripting host," describing a synthetic process chain where a script host (wscript.exe) launches PowerShell with a network-related… |  |
| prebuilt-create-agent | get_alert(ALT-016), get_related_alerts(ALT-016) | The alert ALT-016 is a high severity synthetic alert titled "PowerShell spawned by scripting host." It describes a scenario where a script host (wscript.exe) launches PowerShell with a network-related… |  |

**M10** — Find the alerts for SYNTH-ID-001, retrieve any related authentication alert, and summarize the combined evidence without asserting compromise. (planned tools: get_host_alerts, get_related_alerts)

| Version | Tool calls | Actual (excerpt) | Success |
|---|---|---|---|
| stage-04 | get_alert(SYNTH-ID-001), get_host_alerts(SYNTH-ID-001) | The alert for the hostname SYNTH-ID-001 is alert ALT-002, titled "Repeated authentication failures." This synthetic alert indicates repeated failed logins to a test account from a reserved documentati… |  |
| stage-05 | get_alert(SYNTH-ID-001), get_related_alerts(SYNTH-ID-001) | The alert ID format must be in the form ALT-001. Could you please provide the correct alert ID in that format? |  |
| prebuilt-create-agent | get_alert(SYNTH-ID-001), get_related_alerts(SYNTH-ID-001) | The alert ID format must be in the form ALT-001. Could you please provide the correct alert ID in this format? |  |

## C. AI-use disclosure (`notes/ai_usage_disclosure.md`)  ☐ accurate

**GitHub Copilot** (coding agent) was used to inspect the official starter/tutorial and course materials; draft and modify the Python graph, tool, test, experiment, and documentation files; help interpret local test output; and run the Stage 1–3 live experiments. It also drafted the initial routing labels and the reflection/report text. The student reviewed and approved all 20 routing labels before Stage 3 was scored.

**Claude Code** (Anthropic, model Claude Opus 5.5) took over after Copilot's credits ran out. It recovered the project state, committed the existing Stage 1–3 results, ran the Stage 4 and Stage 5 live experiments once each, fixed a Markdown layout bug in the Stage 3 comparison table, updated the stage notes, M1 report, final audit, demo guide and README with the recorded results, and prepared the commits and tags for the private submission remote. The push itself was run by the student, because the agent's shell had no GitHub credentials.

All live experiments used OpenAI `gpt-4.1-mini` through the student's own API key. Every reported response, latency, token count, accuracy figure and tool call comes from the raw files in `eval/results/`. Nothing was fabricated or estimated. Subjective fields (correctness, quality scores, task success) were deliberately left blank for the student to score.

The student should verify this disclosure against their actual use of AI tools, score the subjective fields, confirm the personal reflections, and ensure they can explain every submitted line. No examination work is included in this project assistance.

