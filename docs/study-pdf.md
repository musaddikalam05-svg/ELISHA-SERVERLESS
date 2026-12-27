# Study PDF commands

Python references are app/handlers/questions_pdf.py, app/handlers/premium_study_pdf.py, app/services/question_paper_pdf.py and app/services/premium_study_pdf.py on main. Python defines three command handlers, with no aliases in these modules. Existing Owner slash-menu entries already include these commands. Existing /prepvault opens the Mini App, while /vault is the separate Owner Cloud Vault.

| Command or feature | Serverless behavior |
|---|---|
| /questions count topic | Owner-only, 5–2000 questions, maximum 140-character topic. Reuses matching stored MCQs, then generates missing questions in batches of 10. |
| /shortnotes topic | Owner-only, six generated sections covering concepts, exceptions, formulas, comparisons, examples, traps and practice. |
| /formulasheet topic | Owner-only, four generated sections covering formulas, symbols, derivations, constants, cases and shortcuts. |
| Question PDF | Questions and four options, answer key, detailed solutions, model-provided exam traps and a weak-spot review guide. |
| Topic delivery | Uses sendDocument with InputFile and preserves the original forum thread. |
| Status and resend | studypdf callbacks check ownership. A failed document send keeps the PDF available for resend. Failed generation has a retry button. |
| Mini App download | GET /api/owner/study_pdf through the existing signed JSON bridge, with query.id set to the job ID. Returns status, done, total and, when ready, filename, content_type and download_url. Job ID is on the status button. |
| Persistence | Per-user job access, chunked PDF/data values within the SDK 64 KiB value limit, 24-hour expiry, queued task continuation. |
| Failure reporting | Missing provider responses, invalid JSON/MCQs, duplicate-only batches and failed document delivery produce explicit status and group/DM messages. |

## Provider configuration

Exporting enough matching saved questions requires no AI key. Fresh questions, short notes and formula sheets use the existing AI provider chain. Configure at least one provider through the bot configuration.

- GROQ_API_KEYS or GROQ_API_KEY.
- GEMINI_API_KEYS or GEMINI_API_KEY.
- CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN, optionally ELISHA_CLOUDFLARE_MODEL.
- ELISHA_STUDY_PDF_API_BASE and ELISHA_STUDY_PDF_API_KEY, optionally ELISHA_STUDY_PDF_MODEL.

ELISHA_AI_PROVIDER_ORDER defaults to groq,cloudflare,gemini,study_pdf. ELISHA_QUESTIONS_MAX can lower the default 2000-question limit, with a hard ceiling of 2000. The AI context is isolated from chat memory.

## Verification and limits

Run node tests/study-pdf.mjs. Tests mock SDK calls and AI responses. They cover authorization, validation, queued multi-batch generation, file delivery, download isolation, resend, missing keys, invalid JSON/MCQs, saved-bank exports and PDF cross-reference offsets.

Rendering uses a pure-JS paginated text PDF. Common mathematical and chemical symbols are normalized into readable ASCII. Full Unicode fonts, diagrams, Python's framed cards and visual OMR design are not reproduced. Question rounds are requested from the AI, but saved questions retain a Library label. Exact Python R2/R3/R4 quotas and semantic deduplication are not guaranteed. AI correctness needs academic review.

Notes use six broad passes and formulas use four. These differ from Python's dynamically planned section count and detailed editorial layouts. PDF generation performs no OCR and does not read source PDFs or images, so no Vision key is needed for these commands. Existing OCR/rebranding features are separate.

The Mini App download route is callable through the verified JSON bridge. This patch does not add a new Mini App navigation screen. No live Telegram/provider calls or Cloud deployment were performed. Background tasks must be included in a future authorized deployment before commands are usable in Cloud.
