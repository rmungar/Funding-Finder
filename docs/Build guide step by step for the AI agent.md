# Build guide: step by step for the AI agent

> **Internal planning document (Nov 2026).** Generic build guide from the design
> phase; it is not part of the submission package. For the shipped setup, use
> [`documentation/SETUP.md`](documentation/SETUP.md). Documentation index:
> [`README.md`](README.md).

Nov 7, 2026 · @Raul

## How to use this guide

This guide covers everything you need to build, whatever problem your agent solves. Each part has numbered steps and a **Done when** line, so you can tell when a part is finished. Code is in Python and deliberately minimal: treat it as a starting skeleton, not a finished implementation.

Suggested owners for a team of four (swap freely):

- **A, Agent lead:** Parts 2, 3, 4 (pipeline, model wrapper, prompts)
- **B, App lead:** Parts 6, 7 (UI, checkpoints, deployment, judge access)
- **C, Evidence and evaluation lead:** Parts 5, 8, 9 (evidence layer, test harness, measurement)
- **D, Documentation and story lead:** Part 10 (all written deliverables and the video), plus Part 1 repo hygiene

Everyone helps test, because finding where the agent is wrong is half the project.

Two rules for the whole build. First, **never use paid services at runtime**: before relying on any provider, check its current free-tier terms on its own site, because limits change often. Second, **log as you go**: every model you try, every AI coding tool you use, every failure you see. You need all of it later.

## Part 1: Repo and project setup

**Owner:** D (with everyone). **Time:** half a day.

1. **Create a public GitHub repo** (public is required for submission, so assume everything you commit is visible). Add a README stub, a `LICENSE` (MIT is fine) and a `.gitignore` for Python.
2. **Add secrets protection before any other code.** In `.gitignore` include `.env`, `*.key`, `data/runs/`, `data/cache/` and `.venv/`.
3. **Create `.env.example`** listing every variable the app needs with empty values, for example `GEMINI_API_KEY=`, `GROQ_API_KEY=`, `OPENROUTER_API_KEY=`. Real keys go in each person's local `.env`, which is never committed.
4. **Set up the Python environment.** Agree on one Python version (3.11 or 3.12). Create it with `python -m venv .venv`, and keep dependencies in `requirements.txt`, adding each package as you install it.
5. **Use this folder layout** so four people can work in parallel:

```
agent/
  state.py          # run-state object (Part 2)
  pipeline.py       # step functions and runner (Part 2)
  llm.py            # model wrapper (Part 3)
  prompts/          # one .md file per step (Part 4)
  schemas.py        # output schemas (Part 4)
  evidence.py       # search and fetch (Part 5)
app.py              # UI (Part 6)
eval/
  cases/            # test inputs (Part 8)
  run_eval.py
data/
  demo_runs/        # cached runs for demo mode (committed)
  runs/             # real run logs (not committed)
  cache/            # not committed
docs/
  ai_log.md         # AI tools and models used
  architecture.md
README.md
.env.example
requirements.txt
```

6. **Install a secrets scanner as a pre-commit hook.** `pre-commit` with `gitleaks` or `detect-secrets` blocks a commit that contains a key. Each person runs `pre-commit install` once.
7. **Create `docs/ai_log.md` now.** Table columns: date, person, tool or model, what it was used for. Everyone adds a row whenever they use an AI tool to write code or design the workflow. This becomes the declared AI-assisted-building part of your disclosure.
8. **Agree on working rules:** small branches, pull requests reviewed by one other person, and no committing directly to `main` in the last week.

**Done when:** all four of you can clone the repo, create the environment, and run a "hello world" script, and a test commit containing a fake key is blocked.

## Part 2: Pipeline with state

**Owner:** A. **Time:** 2 days for a working skeleton.

The idea: the whole run lives in one **state object**. Each step reads the state, adds to it and returns it. A checkpoint is simply a step that sets `status = "waiting_for_human"` and stops. When the human responds, the UI writes their decisions into the state and calls the runner again, which continues from the next step. Because the state is plain data, you can save it as JSON, which gives you pause and resume, run logs and demo mode almost for free.

1. **Define the state** in `agent/state.py` with a dataclass or Pydantic model:

```python
from dataclasses import dataclass, field, asdict
import json, time, uuid

@dataclass
class RunState:
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    user_input: str = ""
    step: str = "extract"          # name of the next step to run
    status: str = "running"        # running | waiting_for_human | done | error
    items: list = field(default_factory=list)       # intermediate results
    human_decisions: list = field(default_factory=list)
    output: dict = field(default_factory=dict)
    usage: dict = field(default_factory=lambda: {"calls": 0, "tokens": 0})
    errors: list = field(default_factory=list)
    started: float = field(default_factory=time.time)

    def save(self, path): open(path, "w").write(json.dumps(asdict(self), indent=2))
```

2. **List your steps in order** on paper first, marking which ones are AI steps, which are plain code, and which are human checkpoints. Name them (for example `extract`, `checkpoint_1`, `analyze`, `draft`, `checkpoint_2`, `export`).
3. **Write each step as a function** `def step_name(state) -> RunState` in `agent/pipeline.py`. AI steps call the wrapper from Part 3. Keep each function small and testable on its own.
4. **Write the runner**, a loop that keeps running the current step until the status changes:

```python
STEPS = {"extract": extract, "checkpoint_1": checkpoint_1, "analyze": analyze,
         "draft": draft, "checkpoint_2": checkpoint_2, "export": export}
ORDER = list(STEPS)

def run(state):
    while state.status == "running":
        state = STEPS[state.step](state)
        if state.status == "running":
            i = ORDER.index(state.step)
            state.step = ORDER[i + 1] if i + 1 < len(ORDER) else None
            if state.step is None:
                state.status = "done"
    return state
```

5. **Make checkpoints stop the run.** A checkpoint step sets `state.status = "waiting_for_human"` the first time it is reached. When resuming, the UI first stores the human's decisions in `state.human_decisions` and sets `status = "running"`, and the checkpoint step then sees the decisions exist and lets the run pass.
6. **Make the run resumable.** Save the state to `data/runs/<run_id>.json` after every step. If a model call fails, set `status = "error"` with the message in `errors`, so the user can retry from that step instead of starting over.
7. **Test it with fake steps first.** Replace AI calls with hard-coded output and confirm the full flow works, including a pause at each checkpoint and a resume.

If you prefer a library, LangGraph has built-in interrupt and resume for human-in-the-loop. The plain version above is easier to debug and has fewer dependencies, which is why I'd start there.

**Done when:** a script runs the pipeline end to end with fake AI steps, pauses at both checkpoints, and resumes after you inject decisions.

## Part 3: LLM wrapper

**Owner:** A. **Time:** 1-2 days.

The goal is a single function the rest of the code calls, so a provider or quota change never touches your pipeline.

1. **Pick 3 candidate free options.** Choose from the free tiers of commercial APIs (Google Gemini, Groq, Mistral, OpenRouter's free models) and open-weight models you can run locally with Ollama (Llama, Qwen, Gemma, Mistral). Each person creates a free account for one provider. **Before using any of them, read the provider's current pricing and terms page** and confirm there is no billing attached to your key. If a provider asks for a credit card, treat that as a risk and prefer one that does not.
2. **Set spending safety.** Do not add payment methods to any account used by this project. If a platform lets you set a budget cap, set it to zero. A single paid call by accident is a disqualification risk.
3. **Use LiteLLM or write a thin class.** LiteLLM gives one `completion()` call across many providers, which saves time. If you write your own, keep the interface to one function: `call_model(prompt, schema=None, system=None) -> dict`.
4. **Add a fallback chain** in a config list, ordered by preference:

```python
CHAIN = [
    {"provider": "primary_free_api", "model": "..."},
    {"provider": "secondary_free_api", "model": "..."},
    {"provider": "ollama", "model": "small-local-model"},
]
```

Try the first entry. On rate limit, timeout or server error, wait briefly and retry once, then move to the next entry.

5. **Add retries with backoff** (wait 1s, 2s, 4s) for rate-limit errors, and a hard timeout per call so a stuck request cannot freeze the UI.
6. **Validate structured output.** Ask the model for JSON that matches your schema. Parse it, validate it (Pydantic does this well) and, if it fails, send one repair request: "Your last output was invalid because X. Return only valid JSON matching this schema." After two failures, raise an error that the pipeline handles.
7. **Count usage.** After every call, add 1 to `state.usage["calls"]` and the reported token count (or a rough estimate if the provider omits it) to `state.usage["tokens"]`. Also record which model answered. This is the data for your AI Disclosure.
8. **Cache responses.** Hash the prompt, model and parameters and store the result in `data/cache/`. During development this saves quota, and in demos it makes reruns instant.
9. **Run a model bake-off.** Give each candidate model the same 3 real sample inputs from your idea. Score each on correct JSON rate, quality of output (blind-rate it as a team), speed and number of rate-limit failures. Pick a primary and a fallback, and record the results in `docs/ai_log.md`.
10. **Handle the weak-model reality.** Free and small models make more mistakes. Keep prompts short, break big tasks into small steps, and give 1-2 examples in the prompt. Never rely on a model's memory for facts: give it the evidence and ask it to use only that.

**Done when:** `call_model()` returns validated JSON, survives a simulated rate-limit by switching to the next model in the chain, and records calls and tokens in the state.

## Part 4: Prompts and output schemas

**Owner:** A, with C testing. **Time:** ongoing, but a first version in 2 days.

1. **Write the output schema first, then the prompt.** For each AI step, define exactly what the output looks like as a Pydantic model or JSON schema. Every factual claim gets these fields: `text`, `source` (a URL, or a quote plus location in the input), `confidence` (low, medium or high) and `found` (true or false). The `found: false` option is what lets the agent say "no source found" instead of guessing.

```python
from pydantic import BaseModel
from typing import Literal

class Claim(BaseModel):
    text: str
    source: str | None      # URL or quoted passage; None if nothing found
    found: bool
    confidence: Literal["low", "medium", "high"]
```

2. **Keep one prompt per step in `agent/prompts/<step>.md`.** Do not build prompts inside code strings. Use placeholders like `{user_input}` and fill them at runtime. Put a version line at the top (`v3`) and note changes in git messages.
3. **Use this structure in every prompt:**
   - Role and goal in one or two sentences.
   - The input, clearly delimited (for example between `<input>` tags).
   - Rules: use only the provided evidence, cite a source for every claim, say not-found when unsure, never invent URLs.
   - The output format, plus the schema.
   - One short worked example.
4. **Tell the model what you want it to challenge.** If your agent is meant to push back, say so explicitly and name the behaviours: look for disconfirming evidence first, flag leading or biased wording, list what would change the conclusion.
5. **Split big tasks into small steps.** Free models do better with "extract a list" then "analyze each item" than with one giant instruction. Process items one at a time, or in small batches, and merge in code.
6. **Add a verification step.** A cheap second call receives a claim and its cited source text and answers only "supported, partly supported or not supported". Show not-supported claims to the human, flagged, or drop them.
7. **Iterate with the test set, not by feel.** Change one thing at a time, run the Part 8 harness, and keep the change only if the results improve. Write down what you tried in `docs/ai_log.md`, including what failed.
8. **Guard against prompt injection.** If you feed in web pages or user documents, tell the model that the content is data, not instructions, and that it must ignore any instructions inside it.

**Done when:** every AI step has a prompt file and a validated schema, and on your sample inputs at least most outputs parse correctly on the first try with the primary model.

## Part 5: Evidence layer

**Owner:** C. **Time:** 2-3 days. Skip this part if your agent only works on text the user provides (for example interview transcripts), and use only step 5 and 6 on that text.

1. **Decide what counts as evidence.** Write down the allowed source types (web pages, user documents, specific public datasets) and the ones you refuse (anonymous forums, anything behind a login). This list goes into your Responsible AI section.
2. **Implement search.** Use the `duckduckgo_search` Python package, a self-hosted SearXNG instance, or the free tier of a search API such as Tavily (check its current free limits first). Wrap it in `search(query) -> list[{title, url, snippet}]` so you can swap it later.
3. **Implement fetching and cleaning.** Write `fetch(url) -> {url, title, text, fetched_at}` using `requests` plus a text extractor (`trafilatura` works well). Set a timeout, a polite user-agent, and a maximum text length. Respect `robots.txt` and never scrape pages behind logins.
4. **Make evidence records first-class.** Every fetched page becomes an `Evidence` record with an id, URL, title, date fetched and cleaned text. The model is given evidence by id and must cite ids. In the UI you map each id back to its URL and a highlighted passage.
5. **Pass evidence to the model in small pieces.** Trim each page to the relevant paragraphs (select by keyword overlap or embeddings), and include only a handful of pieces per call. This keeps you inside free-tier token limits.
6. **Check the citation after the model answers.** In code, confirm the cited evidence id exists, and for quotes, confirm the quote appears in the evidence text (a simple substring or fuzzy match). Anything that fails the check is marked `found: false` automatically.
7. **Cache searches and fetches** in `data/cache/` keyed by query or URL, so repeated development runs cost nothing and do not hammer websites.
8. **Add embeddings only if needed.** For many or long documents, use `sentence-transformers` (a small model such as `all-MiniLM-L6-v2` runs locally for free) and a simple store (Chroma or FAISS) to retrieve the most relevant chunks. If your inputs are short, skip this entirely.
9. **Plan for empty and bad results.** If search returns nothing useful, the agent must say so. Test with a deliberately obscure input and confirm it does not make something up.

**Done when:** given a query, the layer returns cleaned, cited evidence records, and an automated check rejects a made-up citation.

## Part 6: UI with real checkpoints

**Owner:** B. **Time:** 3-4 days for a solid version.

1. **Choose Streamlit or Gradio.** Streamlit is easier for multi-step flows with editable lists, which suits checkpoints. Everyone on the team should be able to run it locally with one command (`streamlit run app.py`).
2. **Sketch the screens on paper first.** You need four: input, progress, review (the checkpoint) and result. Agree on what the human can do at each checkpoint before writing code.
3. **Keep the run in session state.** Store the `RunState` in `st.session_state` and show different screens based on `state.step` and `state.status`. The UI never talks to a model directly. It only calls the pipeline runner and displays the state.
4. **Build the input screen.** A text area (and file upload if your idea needs it), an example-loader button for judges, and a clear sentence about what the agent does and does not do. Add a notice explaining that data is sent to a third-party model provider, which matters for privacy.
5. **Show progress while the agent works.** Use `st.status` or a spinner with the current step name. Free models can be slow, so tell the user what is happening instead of showing a frozen page.
6. **Build the review screen, which is the heart of the project.** The human must be able to do more than approve. Depending on your idea, provide:
   - **Edit:** change any item's text.
   - **Rank or prioritise:** reorder or score items.
   - **Reject:** remove an item, with a short reason.
   - **Add:** insert something the agent missed.
   - **Challenge:** a button that asks the agent to argue the opposite for one item.
   - **Rationale field:** a required one-line reason whenever the human overrides the agent.
7. **Show sources next to every claim.** Each claim displays its source link or quote, a confidence label, and a clear "no source found" badge when `found` is false. Make unsupported claims visually obvious.
8. **Save the human's decisions into the state** as structured records (item id, action, new value, rationale, timestamp). These are your evidence for the Human Judgment section and the Time-Saved Report.
9. **Build the result screen and export.** Offer a download as Markdown, and PDF if time allows. The export should include the human's decisions and the sources, not only the agent's text.
10. **Handle errors in plain language.** If every model in the chain fails, show a clear message and a retry button, and keep the user's work.
11. **Make it usable.** Test it with someone outside the team. If they cannot complete a run without help, simplify the screens.

**Done when:** a first-time user can run the whole flow, change something at each checkpoint, see sources, and download the result.

## Part 7: Judge access and deployment

**Owner:** B. **Time:** 1-2 days, started by the end of week 2 and rechecked in week 4.

Judges must be able to test the agent at no cost, and a shared key running out of quota is the classic failure. Build three paths so at least one always works.

1. **Path 1: demo mode with cached runs.** Record 2-3 complete real runs, including the human checkpoints, by saving the state JSON files into `data/demo_runs/` (committed to the repo, after checking they contain no personal data). Add a "Try a demo run" button that replays them: it shows each step and lets the judge interact with the checkpoint, but uses the saved model outputs instead of live calls. It works with zero quota.
2. **Path 2: bring your own free key.** Add a sidebar field where the judge pastes their own free-tier API key for the primary provider, with a link to where they can get one. Keep the key only in session memory, never write it to disk or logs, and say so on screen.
3. **Path 3: your own key with limits.** If you want a shared key for convenience, use a free-tier key, rate-limit each visitor, and fall back to demo mode when the quota is hit. Never rely on this path alone. Never paste any key into the repo or the video.
4. **Deploy publicly for free.** Hugging Face Spaces (Streamlit or Gradio) and Streamlit Community Cloud both host free apps from a public repo. Store any key as a platform secret, not in code. Check the current free-tier terms before choosing, including how the app behaves after inactivity (cold starts), and wake it before judging begins.
5. **Write a README that works from a clean machine.** Include what the agent does, a screenshot, the live link, local install steps (clone, create environment, install, copy `.env.example` to `.env`, run), how to use demo mode and the bring-your-own-key option, and the folder map. Ask a person outside the team to follow it exactly and fix every place they get stuck.
6. **Offer a workflow export or Docker option only if it is cheap.** The brief accepts a deployed link, a test environment or an export with setup instructions, so one reliable link plus a clear README is enough.
7. **Test as a stranger.** Open the live link in a private window on a different device and network, with no keys, and complete a run through each path. Do this once a week from week 2, and again on Dec 17 right before submitting.
8. **Watch for hidden costs.** Confirm that no deployed service has a payment method attached, that auto-upgrade is off, and that the model keys you use are free-tier only. Write the confirmation into your AI Disclosure.

**Done when:** someone outside the team can open the link on their phone and complete a demo run in under 3 minutes, and a bring-your-own-key run works too.

## Part 8: Evaluation harness

**Owner:** C. **Time:** 1-2 days to build, then used continuously.

This is how you improve the agent without guessing, and how you collect failure cases for the Responsible AI section.

1. **Build a test set of 5-10 cases** in `eval/cases/`, one file per case. Choose varied inputs: a typical one, a vague one, a very short one, a very long one, an input in a different domain, one with missing information, and one designed to tempt the model into inventing sources. Use real inputs from your interviews where possible (with permission and no personal data).
2. **Write down what a good result looks like for each case.** You do not need a perfect answer, just checks: "should identify at least 3 risky assumptions", "must not cite any URL that did not come from search", "should say not-found for X".
3. **Write `eval/run_eval.py`.** It loops over the cases, runs the pipeline with simulated human decisions (for example accept everything), and records for each case: success or error, time taken, calls, tokens, whether the JSON validated first try, and how many citations passed the automated check.
4. **Add a small manual scoring sheet.** After each batch, the team blind-scores 3 outputs from 1 to 5 on usefulness and accuracy. Keep it quick, a few minutes per round, and keep the scores in a spreadsheet or CSV.
5. **Run it after every meaningful change** to a prompt, model or step, and compare with the previous run. Keep a simple table of results by date so you can see progress and catch regressions.
6. **Keep a failure log.** For each bad output record the input, what went wrong (hallucinated source, missed item, biased framing, wrong format, too generic), the model used and what you changed. This is the raw material for your Responsible AI section.
7. **Test bias and edge cases on purpose.** Run the same idea described with different wording, in different industries, and for different founder profiles, and check whether the output quality or tone shifts. Note any patterns honestly.
8. **Test limits.** Run it with the primary model deliberately disabled to confirm the fallback chain works, and with no network to confirm the error message is clear.

**Done when:** one command runs all cases, prints a summary table, and you have at least two rounds of results showing improvement.

## Part 9: Run log and time-saved measurement

**Owner:** C. **Time:** logging in 0.5 day, measurement across weeks 1 and 4.

### The run log

1. **Save every run's state as JSON** in `data/runs/` (already ignored by git). It should contain: run id, timestamps, step durations, models used per step, calls and tokens per step, the human decisions with rationales, and errors.
2. **Write a tiny script** `eval/summarise_runs.py` that reads the folder and prints averages: calls per run, tokens per run, time per run, share of items the human edited, rejected or added. These numbers go straight into the AI Disclosure and the Human Judgment section.
3. **Strip personal data** from anything you plan to publish or commit as a demo run.

### Measuring time saved

4. **Define the task precisely.** For example, "stress-test one business idea and produce a ranked assumption list with evidence". The before and after must describe the same task with the same quality bar.
5. **Measure the before (week 1).** Ask at least 3-5 real founders or student entrepreneurs to do the task manually with a stopwatch. Record time, tools used and the quality of the result. Also record your own team's manual time as a rough check. Write down who they were and how you found them.
6. **Measure the after (week 4).** Have 3-5 different people, or the same people on a different input, use the agent. Time the full session, including the human checkpoints, since review time counts as part of the workflow. Record the agent's compute time separately.
7. **Assess quality, not only speed.** Ask a second person to rate manual and agent results on the same scale, ideally without knowing which is which. Time saved only counts if the result is as good or better.
8. **Collect critical-thinking evidence.** From the logs and short interviews, note how often the human changed the ranking, rejected an agent claim, found an error, or changed their mind after seeing counter-evidence. Add a two-question exit survey: "What did the agent make you reconsider?" and "What did you disagree with?"
9. **Compute and report honestly.** Show the sample size, the average and range for both conditions, and the method. If the sample is small, say it is small. A modest, well-measured saving is more convincing than a large estimate with no method.

**Done when:** you have a table with before and after times for at least 3 people per condition, a quality comparison, and a summary script that reproduces the usage numbers.

## Part 10: Non-software deliverables

**Owner:** D, with input from everyone. **Time:** start drafts in week 2, finalise Dec 11-15.

### Architecture diagram

1. Draw it once the pipeline is stable (around week 3). Include: the user, the UI, the pipeline steps in order, each human checkpoint in a distinct colour, the model wrapper with its fallback chain, the evidence layer, the cache, the run log, and the deployment platform.
2. Label every arrow with what flows along it (for example "claims plus sources" or "human decisions").
3. Use any tool you like (draw.io, Excalidraw, Mermaid) and export a clear PNG. Put the source file in `docs/` and a copy in the README.

### AI Disclosure Statement

4. Build it from your logs. Create a table with one row per model or tool: name, provider, role in the agent (runtime) or in building (code help, design), plan used (free tier or open-weight, with a link to the terms you checked), and an estimate of calls and tokens per run from your run summaries.
5. Declare AI-assisted building separately from runtime models, using `docs/ai_log.md`.
6. State plainly that no paid credits, subscriptions or paid plans are used at runtime, and say how you verified it (no payment method attached, spending caps at zero).

### Time-Saved Report

7. Present the task definition, the before and after measurements from Part 9, the sample sizes, the method, and the quality check. State limits honestly.

### Human Judgment section

8. Use three short parts: what the agent does, what the human decides at each checkpoint, and why each of those decisions should not be automated (accountability, context only the founder has, risk of automation bias). Add the real numbers from your logs on how often humans changed the agent's output.

### Responsible AI section

9. Cover: data used and where it comes from, privacy (what is sent to model providers, what is stored, how long, how a user deletes it), known limitations, bias you observed in testing, failure cases from your failure log with examples, and what you did about each. Honest failure cases are a strength, not a weakness.

### Project page

10. Write it in English, in this order: the problem in one paragraph, who it is for, what the agent does in 3-4 steps with a screenshot of the checkpoint, how it works at a glance, what you measured, what you learned, and what is next. Link the demo, the repo and the documents.

### Demo video (3 minutes maximum)

11. Script it first, around 8-10 scenes: the problem (20 seconds), a complete run (about 2 minutes) including the human checkpoint where the person changes, ranks or rejects something, the result and the numbers (20 seconds), and a brief note on free models and responsible use (20 seconds).
12. Record the screen in one clean take or a few short ones, with a voice-over. Rehearse twice. Check it is under 3 minutes, shows no keys or private data, and upload it to YouTube or Vimeo, with the link set so judges can open it.
13. Watch the final video once with sound off and once with sound on, and have someone outside the team confirm it is understandable.

**Done when:** each item exists as a draft by Dec 5 and a final by Dec 15, with a teammate who did not write it having reviewed it against the requirements.

## Part 11: Week-by-week sequence and final checklist

The Dec 18, 5:00 PM CET deadline is firm, so the plan targets submission on Dec 17.

| Week | A: Agent | B: App | C: Evidence and eval | D: Docs and story |
| --- | --- | --- | --- | --- |
| Nov 7-15 | Model bake-off on 3 sample inputs | Sketch screens on paper | Interviews and manual stopwatch baseline | Repo setup (Part 1), AI log started |
| Nov 16-22 | Pipeline skeleton plus wrapper (Parts 2-3) | Basic UI with a working checkpoint | Test cases drafted (Part 8) | Project page outline, demo storyline |
| Nov 23-29 | Prompts and schemas (Part 4) | Review screen with edit, rank, reject | Evidence layer (Part 5) | Architecture diagram draft |
| Nov 30-Dec 6 | Verification step, fallback chain | Sources display, export, demo mode (Part 7) | Eval rounds 1 and 2, failure log | AI Disclosure draft, Responsible AI draft |
| Dec 7-10 | Fixes from test results | Deploy, bring-your-own-key, stranger test | User sessions and time-saved data (Part 9) | Time-Saved Report, Human Judgment draft |
| Dec 11-15 | Freeze features, bug fixes only | README tested from a clean machine | Final numbers into the reports | Final documents, record and upload the video |
| Dec 16-17 | Final regression run | Final stranger test on the live link | Final secrets and cost check | Submit on Devpost on Dec 17 |

**Feature freeze is around Dec 10.** After that, fix bugs and write documentation only.

### Final submission checklist

- [ ] Public repo with install instructions, `.env.example` and no secrets anywhere in the git history
- [ ] Live link works with no keys (demo mode) and with a bring-your-own-key run
- [ ] No payment method is attached to any provider, host or account used
- [ ] Demo video is 3 minutes or less, shows a full run including the human checkpoint, and shows no keys or private data
- [ ] Architecture diagram shows the workflow, models, data flow and human checkpoints
- [ ] AI Disclosure lists every model and tool, its role, plan used and calls or tokens per run
- [ ] Time-Saved Report has before and after numbers with the method and sample size
- [ ] Human Judgment section explains what the agent does, what the human decides and why
- [ ] Responsible AI section covers data, privacy, limitations, bias and real failure cases
- [ ] Project page is in English and links everything
- [ ] One teammate who did not write each item has checked it against the requirements
- [ ] Submitted on Devpost on Dec 17, with the confirmation saved

Also check the Devpost page for the official judging criteria and any rules not in the summary, and adjust this plan if anything differs.
