# Audit and upgrade report (31 Dec 2026)

## Pipeline

`trend_research.py` → `agent.py` → `render_videos.py` (stock footage, TTS, Remotion, audio mix) → `create_thumbnails.py` → `package_run.py` (new) → GitHub artifacts.

`gemini_tts.py` is not imported anywhere. It was left in place.

## Problems found and fixed

| Problem | Effect | Fix |
|---|---|---|
| TTS model `gemini-2.5-flash-tts`; 2.5 preview TTS is deprecated | Narration likely fails | 3.8 Flash TTS, with Flash-Lite fallback and the new request format |
| `amix` divided every input by the input count | Voice about 21 dB quieter with 10 effects (reproduced) | `normalize=0`, music ducking, limiter |
| Final audio at 96 kHz | Unnecessary | 48 kHz |
| Substring matching ("hail", "Mumbai" matched "ai") | Wrong categories | Whole-word matching |
| Research dated in UTC, everything else in IST | Report not found between 00:00 and 05:30 IST | One `RUN_DATE` |
| 30 Dec rabbit title nearly identical to an observed competitor title | Unoriginal content | Title, topic and script similarity checks |
| ShareAlike media accepted | Could force the video under CC BY-SA | CC0, public domain and CC BY only |
| Credits written after the commit step and never uploaded | No licence record or attribution | `credits.json`, attribution in descriptions |
| "silence" searched as a sound effect | Random effects | Skipped |
| Long Commons queries (every word must match) | Probably no music or fallback images | Shorter queries; synthesised original audio as last resort |
| Short clips inside long scenes | Frozen last frame | Clips loop |
| Both scenes faded during a transition | Dip to dark | Incoming scene fades over the outgoing one |
| Thumbnail used the full title with emoji and hashtags; Hindi font not guaranteed | Boxes and clutter | Short `thumbnail_text`, font chosen per word, error if missing |
| Long and first short shared `number=1` | Mixed-up files and credits | `short_1`, `short_2`, `long_1` keys |

## Added

- Median-based topic scoring. Growth is compared with the previous run. Evergreen, feasibility and advertiser values are labelled editorial estimates.
- `package_run.py`: `research.json`, `scripts.json`, `seo.json`, `credits.json`, `quality_report.json`, `metadata.json` with status `PENDING_APPROVAL`.
- Unit tests in `tests/`, a `regenerate` workflow input, run records uploaded even on failure.

## Tested

- 9 unit tests and the existing regression script pass.
- Full dry run with stand-ins for Gemini, Pixabay, Wikimedia and Remotion produced 3 videos, 3 thumbnails and passing reports.
- `src/index.jsx` parses with esbuild.

## Not tested

- Real Gemini, Pixabay, YouTube and Wikimedia calls.
- A real Remotion render. Run the "Remotion Real Asset Integration Test" workflow.
- GitHub Actions on a runner.

## Not done

- Real 2D, 3D or anime character animation. The renderer still animates footage and stills with camera moves and overlays.
- Automatic fact checking. `claims_to_verify` must be checked by a person.
- OAuth upload and scheduling, YouTube Analytics, learning from performance.
- Content calendar and seasonal trend analysis.

## Limits

- YouTube `search.list` defaults to 100 calls a day. One research run uses up to 17.
- Gemini TTS has daily quotas that depend on the account. Check the rate limits page in AI Studio.
- No copyright-claim or monetisation outcome is guaranteed.
