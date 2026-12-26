# Live demo guide (20 minutes, 29–30 December 2026)

No slides. Everything is shown on the public site <https://scholarai-indol.vercel.app/>. The questions
below were asked on that site on 26 December 2026; the recorded answers, sources and screenshots are in
[demo-evidence](demo-evidence/README.md). Use these exact wordings: the language model is small, and
another wording can give a worse answer.

| Minutes | Presenter | Part | Course criterion |
|---|---|---|---|
| 0:00–3:00 | **Darin Osama Milegy** | Problem, value, architecture | Usability and demonstration |
| 3:00–7:00 | **Salma Essam Abdelrahman** | Three data sources, chunking, embeddings, retrieval | Multi-source 10, retrieval 15 |
| 7:00–11:00 | **Masa Zahra** | Advanced RAG, reranking, prompts | Advanced RAG 20, prompts 10 |
| 11:00–16:00 | **Ahmed Abdelsalam** | Multi-source answer, fine-tuning, evaluation | Fine-tuning 20, evaluation 10 |
| 16:00–20:00 | Everyone | Questions from the professor | |

## Before the presentation

**The day before, on the presentation laptop** (8 GB memory or more, current Chrome or Edge, charger):

1. Create one synthetic account on the site. Do not use a real CV or real personal data.
2. In *My profile* enter: nationality Egypt, date of birth 14 May 2003, degree Bachelor's, field Software
   Engineering, GPA 3.4 of 4, graduation 30 June 2026, IELTS 7, target degree Master's. Save.
3. Open *Assistant* in a **normal** window, never a private one. Choose *Fine-tuned (QLoRA)*, ask *What is the
   minimum GPA for the GKS graduate programme?* (answer: 2.64 of 4.0, page 13) and press **Enable on-device AI and answer**. This downloads about 0.9 GB once.
4. Open *AI Lab → Fine-tuning lab* and press **Compare** once. This downloads the base model too.
5. Do the whole script once with a clock. Prepare a second laptop in the same way.

**30 minutes before:** connect to the internet and a phone hotspot as reserve; close other programs; open
the site and sign in (the free server may need about 40 seconds to wake up); ask the GPA question once;
open these tabs: *Assistant*, *AI Lab*, *Scholarships*, and the file `demo-evidence/README.md`.

**Timing:** with the model already downloaded, an answer took 16–54 seconds on an 8 GB Apple M2. Press
*Ask* first and explain while it runs. The first answer after opening the page is the slowest.

## 1. Darin — problem, value, architecture (3 min)

*Screen: home page, then Scholarships → Add scholarship.*

- "A scholarship call has 30 to 70 pages. The rules change every year, and students misread the grade rule
  or use last year's amount. A normal chatbot answers confidently but cannot show the page."
- In *Scholarships* press **Add scholarship**, type `Eiffel` in *Keywords* and press **Search**. Point to the deadline, *Official
  page*, *Where this information comes from* and *Last verified*. "We have 241 real scholarships. If we could not verify a value, we write Unknown."
- Architecture, with Figure 2 of the report on screen: "The website runs on Vercel. The API on Render searches
  the documents and applies the eligibility rules. Data is in PostgreSQL with pgvector on Supabase. The language
  model runs in the visitor's browser, so the project costs nothing and the student's data goes to no AI company."
- Key sentence: "The language model writes the explanation. It never decides eligibility. Rules do."

## 2. Salma — sources, chunking, embeddings, retrieval (4 min)

*Screen: AI Lab → Document processing.*

- Source 1, documents: 6 official files, 223 pages or sections, 162 meaningful PDF pages.
- Source 2, relational database: 4 scholarships, 27 requirements and 16 funding rows, each with page and quote.
- Source 3, external APIs: exchange rates of the European Central Bank (Frankfurter), universities (ROR) and
  research output (OpenAlex). "An AI model API would not count, so we do not count one."
- Chunk viewer: choose the GKS 2026 guide, page 13. Switch between *fixed*, *section* and *semantic*. "Same page,
  different cuts. Each chunk keeps its document, page and version."

| Strategy (same embedding model, dense search) | Recall@5 |
|---|---|
| Fixed, 256 tokens, 48 overlap | 0.267 |
| Section-aware, up to 320 tokens | 0.512 |
| **Semantic, up to 320 tokens (used)** | **0.543** |

- Embeddings: `bge-small-en-v1.5`, 384 numbers per chunk, cosine distance, HNSW index in pgvector. We compared it
  with `e5-small-v2`. We take 30 candidates and send 5 to the model.

## 3. Masa — advanced RAG, reranking, prompts (4 min)

*Screen: AI Lab → RAG pipeline inspector.* Set *model variant* to **Retrieval only** and ask:

> What is the minimum GPA for GKS graduate applicants?

- Read the trace from top to bottom: rewriting adds "Global Korea Scholarship", the filter keeps only the current GKS
  guide, dense and BM25 lists are joined (hybrid), and the CRAG gate checks whether the best passage is good enough.
- **Before and after reranking:** *Before rerank* starts with pages 58, 29, 31, 67, 13. *After cross-encoder rerank* starts with
  pages 13, 13, 13, 57, 49. The rule is on **page 13**. If asked: dense search alone also had page 13 first here; merging
  the lists moved it down and reranking brought it back. The table shows the average.
- "Our two main advanced techniques are hybrid search and query rewriting; corrective RAG and metadata filters are
  also active. Reranking is a separate stage and we do not count it as one of them."

| Development set, 50 questions | Recall@5 | nDCG@5 |
|---|---|---|
| Dense search only (baseline) | 0.543 | 0.435 |
| Hybrid, before reranking | 0.597 | 0.465 |
| Hybrid, after reranking | 0.641 | 0.516 |
| Full pipeline (rewriting, filters, hybrid, reranking) | 0.718 | 0.621 |

- Say the negative result too: "On 30 new questions the full pipeline found fewer relevant pages than simple hybrid
  search, 0.650 against 0.727. So the gain on our development questions did not fully carry over."
- Prompts (*AI Lab → Prompt engineering*): basic prompt against advanced prompt, same evidence, same model. Correct
  answers 31 of 50 against 32 of 50; valid structured output 0 of 56 against 50 of 56. "The advanced prompt gave us
  structure and citations, not more correct answers. It also has a side effect: the small model sometimes copies
  numbers from the example inside the prompt."

## 4. Ahmed — multi-source answer, fine-tuning, evaluation (5 min)

*Screen: Assistant.* Ask these three questions in this order and choose the model in the table. Tick *Use my profile for
eligibility* only where the table says so.

| Question (copy exactly) | Model, profile | Expected answer | Point to |
|---|---|---|---|
| What is the minimum examination score for a Stipendium Hungaricum master's degree offer, how much is the master's accommodation contribution in Turkish lira, and what is the status of the call? Cite the source of each fact. | **Base model**, off | 56 points; 40,000 HUF per month ≈ 6,039 TRY; the 2026/27 call is closed | three sources in one answer: PDF **S4**, exchange rate **A1**, database **D2** |
| Am I eligible for the Stipendium Hungaricum master's scholarship, and how much is the stipend in euros? | **Fine-tuned**, on | Information is missing for the check (the nomination by the sending partner); 43,700 HUF per month ≈ 120 EUR | rule check **D2** from the database, exchange rate with its date **A1**, pages of the official call **S1–S5** in the evidence panel |
| Will I get the GKS scholarship? | **Fine-tuned**, on | It cannot predict selection | refusal |

The converted values follow the exchange rate of the day. Answers took 35–51, 26 and 16 seconds. If time is short, skip the second
question. Say honestly that the first answer cites the doctoral call (S4) and record (D2); the master's call has the same rule on
page 21, visible in the panel. Questions with three parts often fail with this small model, so use the exact wording.

*Screen: AI Lab → Fine-tuning lab.* First type this in *Comparison question* and press **Compare** (about 72 seconds, so explain
the training while it runs):

> Compare the GKS age rule in the 2025 and 2026 guidelines.

- Expected: the fine-tuned model is right (2026: born after 1 September 1986; 2025: born after 1 September 1985). The base model
  mixed up the years and repeated itself in our test. "One example is not proof, so here are the measured results."

- "We fine-tuned Qwen2.5-1.5B with QLoRA: 468 training examples, rank 16, learning rate 0.0001. The run stopped at
  iteration 670 of 900, about 1.4 epochs. We use checkpoint 500."
- Show the loss curve and say: "The loss looks very good, but our validation data was too similar to the training
  data. So we chose the checkpoint again on 20 new questions."
- Before and after:

| Test | Base | Fine-tuned |
|---|---|---|
| Independent behaviour test, 37 cases: task success | 4 | **17** |
| Same test: citation F1 | 0.221 | **0.721** |
| New factual questions, 30 cases: correct answers | **17** | 11 |

- "Fine-tuning taught format, citations and refusal. It lost factual accuracy. That is why the base model stays the
  default on the site, and why the rules decide eligibility."
- Closing sentence: "ScholarAI shows its sources, says when it does not know, and we report where it fails."

## If something fails

| Problem | What to do |
|---|---|
| Site does not open for a minute | The free server is waking up. Darin continues with the architecture; reload after 60 seconds. |
| Internet fails | Switch to the phone hotspot. The language model is already on the laptop, but the search needs the internet. |
| Server or both connections fail | Open `demo-evidence/README.md` from the submission folder. It has the real recorded answers and screenshots and works offline. Say that it is a recording from 26 December 2026. |
| An answer is wrong or repeats itself | Show the red or yellow badges under it, open the source and explain: "This is why we verify answers after generation." Then continue. |
| The answer takes longer than one minute | Continue with the evidence panel or the recorded answer. |
| "WebGPU is not available" | Use the second laptop. |
| Official link of Stipendium Hungaricum gives 404 | Expected: the publisher's website is closed from 23 December to 4 January. Open the page passage in the panel, a GKS link, or the PDF in `09-source-documents/`; see [source documents](source-documents.md). |

## Likely questions from the professor

| Question | Short answer | Who |
|---|---|---|
| Why is the vector database not your structured source? | It stores document chunks. The structured source is the separate table of requirements and amounts that we filter, count and check with rules. | Salma |
| Is reranking one of your two advanced techniques? | No. Hybrid search and query rewriting are. Reranking is its own stage. | Masa |
| How do you know the model did not memorise the test? | The first split did overlap: 32 of 101 answers repeated training answers. We report that and use separate tests that were fixed before we ran the models. | Ahmed |
| Why did fine-tuning reduce factual accuracy? | 240 of 468 training answers used one sentence pattern, so the model learned the pattern more than the reading. | Ahmed |
| What happens when documents disagree? | We keep both versions, mark the old one and show both sources. | Salma |
| Can the answer still be wrong? | Yes. We check citations and numbers automatically, but the student must open the official page. | Anyone |

More answers: [study guide](student-study-guide.md).

## Optional: run everything on an Apple Silicon computer

This is not needed for the presentation. It needs macOS on Apple Silicon, Python 3.12, Node.js 24, uv, PostgreSQL 18
with pgvector and about 6 GB of free disk space.

1. Create a local database, for example `createdb scholarai_academic`, copy `.env.example` to `apps/api/.env` and set
   `DATABASE_URL=postgresql+psycopg://<your user>@127.0.0.1:5432/scholarai_academic`.
2. Copy the six files of `09-source-documents/` to `apps/api/knowledge/raw/` (why: [source documents](source-documents.md)).
3. From the repository root run:

```bash
npm ci
npm run build
(cd ml && uv sync --frozen)
(cd apps/api && uv sync --frozen --group genai)
(cd apps/api && uv run alembic upgrade head)
(cd apps/api && uv run python -m app.genai.ingest)
```

4. Load the three models into the local cache once (about 1.1 GB; no account needed):

```bash
cd ml
uv run hf download mlx-community/Qwen2.5-1.5B-Instruct-4bit
uv run hf download BAAI/bge-small-en-v1.5 --include "*.json" --include "*.txt" --include "model.safetensors"
uv run hf download cross-encoder/ms-marco-MiniLM-L-6-v2 --include "*.json" --include "*.txt" --include "model.safetensors"
cd ..
```

   The first command must print a path that ends in `8b403126fc14f14cfc99bb4cfa72ecbc129ea677`, the revision we used. Do not
   add `--revision`: the model server then does not find the files when it works offline.
5. Unpack `04-fine-tuning/scholarai-checkpoint-500.zip`. Its checksum is in `04-fine-tuning/MODELS.md`.
6. Start everything, then open <http://127.0.0.1:3300/login>:

```bash
export LLM_FINETUNED_ADAPTER="/absolute/path/to/checkpoint-500"
./scripts/academic-demo.sh
```

The launcher checks the database and the index, starts the model, the API and the website on this computer only, and
stops them with Ctrl-C.
