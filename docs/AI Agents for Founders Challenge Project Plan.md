# AI Agents for Founders Challenge: Project Plan

> **Internal planning document (Nov 2026).** Not part of the submission package;
> some ideas changed during the build. The implemented behaviour is described in
> [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md). See
> [`README.md`](README.md) for the documentation index.

Nov 7, 2026 · @Raul

## 1. What the requirements tell you

You have about 6 weeks: 9 days before the Nov 16 kick-off and about 4.5 weeks of submission period until the Dec 18, 5:00 PM CET deadline. The summary lists no judging criteria, so check the Devpost page. Until then, assume the requirements double as the rubric: time saved, human judgment, transparency, equal access and responsible AI.

- **The deliverables are half the score.** There are 9 submission items (video, architecture diagram, AI disclosure, time-saved report and more). Treat them as work packages, not an afterthought.
- **Narrow beats broad.** The brief says "one concrete step". A sharp agent for one task will beat a "founder copilot" that does everything badly.
- **The human checkpoint should be a core feature.** Design it into the product, because it is the differentiator the brief explicitly rewards.
- **Free-only is a design constraint.** Rate limits and weaker models shape the architecture, and you must handle them gracefully.
- **Judges must be able to test it for free.** This is the most common way teams fail, since a shared API key runs out of quota.

## 2. Pick the idea (this week)

Choose by four criteria: the task is painful and frequent, the output is checkable, a measurable before/after exists, and it works with free models.

| Idea | Task | Human checkpoint | Why it fits |
| --- | --- | --- | --- |
| Competitor tracker | Monitors competitor sites, pricing and changelogs, then writes a weekly diff brief | Founder confirms which changes matter and what to act on | Easy to cite sources, clear time saved |
| Customer-discovery prep and synthesis | Generates interview guides, then clusters transcripts into themes and evidence-linked insights | Founder approves the questions and validates or rejects each theme | Strong critical-thinking angle: it can flag leading questions and surface contradicting evidence |
| Lead list builder | Turns an ICP description into a sourced, scored list of prospects plus draft outreach | Founder reviews the list and approves each message before sending | Very measurable (hours per 50 leads) |
| Investor-prep agent | Builds a target investor list from public data, matches it to your stage and drafts a tailored brief | Founder picks the investors and approves the pitch angle | Concrete, but a smaller user base |
| Assumption stress-tester | Takes a business idea, extracts the riskiest assumptions and searches for disconfirming evidence | Founder ranks the assumptions and decides what to test | Fits the "AI should free founders to think" theme best |

**Recommendation:** customer-discovery synthesis or the assumption stress-tester. They are the easiest to defend in the Human Judgment section, because the agent surfaces and challenges while the human decides. They also need little external data, so you avoid scraping and API headaches. Competitor tracking is the safest on measurable time saved.

Pick one by Nov 10 and write a one-sentence problem statement. For example: "Founders spend about 6 hours turning 5 interviews into insights. Our agent does it in 20 minutes plus a review step."

## 3. Architecture options

Option A, a staged pipeline with approval gates, is the recommended starting point.

### Option A: Staged pipeline with an approval gate (recommended)

1. Input
2. Extract or plan
3. **Human checkpoint 1**
4. Retrieve and analyze, with sources
5. Draft
6. **Human checkpoint 2**
7. Export

- Python plus LangGraph (its interrupt/resume feature is built for human-in-the-loop), or a plain state machine if you want fewer dependencies.
- UI in Streamlit or Gradio, with approve, edit and reject buttons.
- Hosted free on Hugging Face Spaces or Streamlit Community Cloud.

### Option B: No-code or low-code workflow (n8n self-hosted or similar)

- Fastest to build, and a workflow export satisfies the submission. The human gate is a form or approval node.
- Weaker for custom UI, evidence display and testing. Free self-hosting also makes judge access harder.

### Option C: Multi-agent (researcher, critic, writer)

- Looks impressive, but it multiplies calls and token use, which hurts on free tiers. Use it only if one critic pass demonstrably improves output.
- A cheap version: one generator, then one verifier that checks each claim against its source.

### Model layer (free only)

- Free tiers of commercial APIs (Gemini, Mistral, Groq, OpenRouter's free models), or open-weight models (Llama, Qwen, Mistral, Gemma) run locally via Ollama or hosted on a free inference tier.
- Use a **provider-agnostic wrapper** (LiteLLM or your own thin class) so you can switch models when a quota or model changes. Free-tier limits change often, so verify the current ones before you commit.
- Add a **fallback chain**: primary model, then a secondary provider, then a small local model.
- Let judges **paste their own free API key**, or give them a cached demo mode with pre-recorded runs. Never ship your key.

### Reliability patterns

- Structured outputs (JSON schemas) with validation and retry.
- Every claim carries a `source` field (a URL, or a transcript quote with a timestamp), which the UI displays next to it.
- Caching, plus batching or chunking to stay within rate limits.
- A run log recording calls and tokens per run, which you need for the AI Disclosure anyway.

### Retrieval

DuckDuckGo or SearXNG for search, a free Tavily tier if you need it, and local embeddings (sentence-transformers) with a simple vector store (Chroma or FAISS) for documents.

## 4. Development process and timeline

Submit by Dec 17, one day before the Dec 18, 5:00 PM CET deadline.

| Dates | Phase | Output |
| --- | --- | --- |
| Nov 7-15 | Discover | Idea chosen. 3-5 short interviews with real founders about the pain. A baseline stopwatch measurement of the manual task (your "before"). Tech spike: test 2-3 free models on a sample input. |
| Nov 16-22 | Walking skeleton | End-to-end flow with a basic UI, including a working human checkpoint, even if quality is rough. Repo set up, with `.env` kept out of git. |
| Nov 23-Dec 4 | Quality and core features | Prompt iteration against a small test set, source display, fallback chain, error handling, caching. Build 5-10 test cases with expected outputs. |
| Dec 5-10 | Evaluate and measure | Have 3-5 founders or students run it. Record time saved, and write down failure cases and bias observations (they feed the Responsible AI section). Deploy the public test link and test it as a stranger would. |
| Dec 11-15 | Package | Architecture diagram, README with install steps, AI Disclosure, Time-Saved Report, Human Judgment and Responsible AI sections, then the demo video. |
| Dec 16-17 | Buffer and submit | Submit by Dec 17. Final check for secrets in the repo and video. |

Declare any AI-assisted coding from day one by keeping a simple log of which tools you used and for what. Also record every model you tried, since the disclosure needs the plan used and tokens or calls per run.

## 5. Deliverables checklist (start these early)

- [ ] **Project page (English):** problem, solution, how it works
- [ ] **Demo video (3 min max):** one complete run including the human checkpoint. Script it as problem, agent run, the human changes or rejects something, result
- [ ] **Testing access:** deployed link, with a no-cost path for judges
- [ ] **Public repo:** installation instructions and no secrets
- [ ] **Architecture diagram:** workflow, models, data flow, and where the human steps in
- [ ] **AI Disclosure:** every model and tool, its role, free or open-weight plan, and calls or tokens per run
- [ ] **Time-Saved Report:** before and after, measured with real people if you can
- [ ] **Human Judgment section:** what the agent does, what the human decides, and why it should not be automated
- [ ] **Responsible AI section:** data used, privacy, limitations, bias, failure cases

## 6. Pitfalls to avoid and next steps

- **Quota exhaustion during judging.** Add a demo mode and bring-your-own-key support.
- **Fake time savings.** Measure real runs, and if you estimate, show the method.
- **A token human checkpoint.** If the human can only click "OK", it counts for little. Make them edit, rank or challenge something.
- **Unverifiable output.** Show sources next to every claim, and say "no source found" instead of letting the model guess.
- **Scope creep.** Cut features, not documentation.
- **Hidden paid usage.** One accidental paid call during testing can mean disqualification. Check each provider's billing settings, and use keys with spending caps at zero.

### Next steps

- [ ] Choose one idea and write the one-sentence problem statement (by Nov 10)
- [ ] Detailed architecture and diagram for the chosen idea
- [ ] Prompt and evaluation plan
- [ ] Repo structure and first sprint task list
- [ ] Drafts of the submission sections
