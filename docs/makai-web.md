# MAKAI raspberry marketplace and Mech AI

MAKAI is the consumer platform; Mech AI is its automotive assistant; MechIQ
remains the evidence and safety engine. This is a local research preview,
not a production marketplace or validated diagnostic tool.

## Launch the website

From the repository root with Python 3.12+:

    python -m mechiq.makai_web --photos

The optional --photos flag downloads the existing 18 source-credited public
photographs once. Later launches need only python -m mechiq.makai_web.
The catalog has illustrative parts and no commercial inventory or verified
fitment. The browser loads local assets. The server binds only 127.0.0.1;
do not expose Python's development server to a network.

## Optional real local language model

The default offline mode includes selected deterministic component definitions,
a source-backed tire-pressure explanation, obvious unrelated-topic redirects
and the complete existing structured interview. It is not a general LLM.

To enable open-ended model generation, install Ollama from
https://ollama.com/download, quit any already running Ollama instance, and
disable cloud features on the actual daemon before sending private text.
See https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features .

For a Windows local development session, in a separate PowerShell window:

    $env:OLLAMA_NO_CLOUD = "1"
    ollama serve

Verify the Ollama log says cloud disabled: true. In another window:

    $env:OLLAMA_NO_CLOUD = "1"
    ollama pull qwen2.5:7b
    python -m mechiq.makai_web --model qwen2.5:7b

The first model pull is an explicit user action, approximately 4.7 GB for
this model. A smaller qwen2.5:1.5b (about 986 MB) is an alternative for
constrained hardware, with weaker reasoning. No model weights are distributed
with MAKAI. Check the model license for your use. No paid API key is required.
See https://ollama.com/library/qwen2.5 .

The app connects only to 127.0.0.1:11434, rejects cloud-tagged models, checks
installed local GGUF metadata and never pulls a model automatically. A trusted
local daemon with cloud disabled is required; loopback alone cannot prove
that another process never forwards data. No provider is enabled by default.
The model integration is experimental and requires real-model evaluation.

## Conversation behavior and safety

- The composer accepts arbitrary text. A general question does not require
  a diagnostic interview. The optional model classifies intent using a JSON
  schema; obvious non-automotive requests receive a server-owned redirect.
- The local model may generate unverified general educational explanations.
  Domain classification and model output filtering are imperfect; they are
  not a guarantee against prompt injection or inaccurate technical details.
- Model-proposed facts include a verbatim quote from the newest user message.
  They are unconfirmed suggestions. The user must confirm each relevant
  answer or correction through the deterministic engine. Safety answers are
  never inferred or filled by the model. The engine still validates values.
- Explicit English urgent-indicator patterns are screened before model calls
  and in structured answer/correction requests. This conservative text screen
  is incomplete and can have false positives. Report hazards using the
  explicit urgent indicator control. A model-detected possible hazard prompts
  a fresh safety screen and never marks an absence. A confirmed urgent
  indicator is latched; the app cannot clear it or certify roadworthiness.
- A model has no tools, commands, file access, vehicle-control access or
  ability to mark diagnostic facts confirmed. Model responses are rendered as
  text. A concurrent urgent report invalidates a pending nonurgent result.
- Compact Mech AI is nonmodal. Outside clicks and Escape minimize it without
  destroying the active chat or unsent message. The /diagnostics route is
  a persistent workspace; urgent alerts remain visible outside the panel.
- The browser retains the visible conversation and drafts during internal
  navigation. The server retains at most eight recent chat messages per case
  for model context, plus existing structured evidence. Reloading loses access
  to the active case; restarting clears server memory. New conversation clears
  active chat context. No account, durable diagnostic records or cloud sync.

## Visual system and navigation

White, raspberry #D62557, blush #FCE9EF, charcoal #171717 and neutral
surfaces replace the previous blue marketplace direction. The lowercase
wordmark is an experimental styling of MAKAI. The homepage uses a large
photographic campaign, compact performance and garage promotions, and
scrollable product/category collections. Dedicated product cards separate
the favorite control from comparison and detail navigation. The chat has a
persistent multiline composer, optional quick responses and explicit safety
controls. System fonts keep the preview dependency-free; a licensed custom
font and expanded studio photography remain future design work.

The existing real URL routes, browser history, query strings, search,
component pages, favorites, comparison, garage, performance, diagnostics
and photo credits remain. The current photos are real credited examples,
not exact advertised commercial products. No new photos or manufacturer
specifications are fabricated. See catalog.json and /credits for provenance.

## References and engineering decisions

- Apple button guidance: https://developer.apple.com/design/human-interface-guidelines/buttons
  informs the distinct primary/secondary action hierarchy, hit targets and
  interaction states.
- MDN nonmodal dialog: https://developer.mozilla.org/en-US/docs/Web/API/HTMLDialogElement/show
  informs compact chat dismissal without a blocking backdrop.
- Ollama chat and structured outputs:
  https://docs.ollama.com/api/chat and https://docs.ollama.com/capabilities/structured-outputs
  inform the optional provider and validated JSON boundary.
- Ollama local configuration: https://docs.ollama.com/faq
  informs explicit cloud disablement and loopback configuration.
- OWASP prompt injection: https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html
  informs independent safety controls, server-owned history, least privilege
  and output validation. These mitigations do not eliminate injection risk.
- NHTSA tire guidance: https://www.nhtsa.gov/vehicle-safety/tires
  supports the narrow offline tire-pressure explanation.

The user-selected raspberry marketplace direction guides the original
composition. The earlier reference design page was unavailable for direct
inspection; no competitor artwork or layout is copied. Full visual audit,
additional authoritative knowledge sources, semantic evaluation, multiple
vehicle persistence, fitment data and production architecture remain pending.

## Verification

Run python -m unittest discover -s tests -v. Unit tests use explicitly mocked
model responses, including malformed responses, unconfirmed facts, unrelated
intent, urgent reports and concurrent safety changes. The Chromium workflow
runs the real website with the default offline assistant and takes screenshots
of desktop and mobile pages. Actual local-model quality and latency require
separate manual evaluation with installed weights. Passing CI does not
establish visual quality or automotive diagnostic validity.
