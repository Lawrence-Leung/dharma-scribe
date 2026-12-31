# Dharma Scribe 1.0.0rc1

Windows internal release candidate. Independent user acceptance is pending. Linux has not been tested. No model weights, recorded classes, fonts or third-party wheels are bundled.

## Offline installation and recovery

Use a new Python 3.12 virtual environment. From the unpacked release root, install the adjacent wheel with `python -m pip install --no-index --no-deps ./dharma_scribe-1.0.0rc1-py3-none-any.whl`. Run `dharma-scribe interfaces` to inspect supported format versions. Supply NumPy and FFmpeg separately for audio. From the dharma-scribe subdirectory run `python scripts/rehearse.py "../New rehearsal"` to exercise simulated data through review, EPUB, backup verification and recovery. Use a fresh path outside the package for an actual trial.

Export the active desk with `dharma-scribe review export COURSE --desk main`. Keep all four files together. Run `dharma-scribe review verify COURSE SNAPSHOT` using review.sqlite3, then `dharma-scribe review restore COURSE SNAPSHOT --desk recovered` in the same course. Native backups are distinct from legacy v2/v3 imports. Preserve the complete old workspace and environment during upgrades. See the [manual](docs/manual.md) and [third-party notes](docs/third-party.md).

## Working with a course

For repeat runs see the [regression guide](docs/regression.md). Start with `dharma-scribe workflow status COURSE`. Check `next.manual` before proceeding. Read `workflow guide NAME` for each stage or follow the [standalone Chinese manual](docs/workflow.md). Use `workflow settings COURSE` to inspect overrides. See [platform notes](docs/platforms.md).

Offline course workspace tools for Windows first, with portable Python 3.11+ code. From the software root, install with `python -m pip install .` in an isolated environment. The core has no third-party runtime dependency.

- `dharma-scribe init "../Sample Course" --demo` creates a fictional two-lesson example. Omit `--demo` for a blank course. Never target an existing collection.
- `dharma-scribe doctor "../Sample Course" --json` inspects a course without modifying it. Optional tools may be absent. Errors return a nonzero status.
- `dharma-scribe inventory COURSE` decodes and segments MP3/WAV. Install `.[audio]` and supply FFmpeg on PATH or via DHARMA_SCRIBE_FFMPEG.
- `dharma-scribe references build COURSE` indexes CSV, Markdown, text and EPUB. `dharma-scribe glossary build COURSE` creates model-specific prompts. Each run has an independent directory. Exit code 3 means review issues.json.
- `python scripts/check_assets.py` scans the source tree. Use `--index` for the actual Git index in a future standalone repository.

- `dharma-scribe models list` describes pinned models. Use `models verify` before inference. Only `models download` explicitly requests network access. Set DHARMA_SCRIBE_MODELS to a trusted external cache.
- Use `benchmark prepare` and `benchmark run` for sampled inference. Use `transcribe --profile triple` for all segments. Use `status RUN` to inspect progress and `resume RUN` to validate and restore results. See [ASR operations](docs/asr.md).

- Use `collate COURSE --run RUN` for time-aligned comparisons and a reproducible review queue. Supply `--reference` for character error rates and `--rules` for course-specific vocabulary. See [collation](docs/collation.md).

- Use `review serve COURSE --collation DIR --mode blind --desk independent --open` for local blind review. Use compare mode for side-by-side drafts. Preview legacy snapshots with `review import` before using `--apply`. See [review and backups](docs/review.md).

- Run `collate COURSE --input BUNDLE --precheck` to collect offline evidence, `edit prepare COURSE --collation DIR` for versioned lesson drafts and `validate manuscript COURSE BOOK` to check sources and open issues. See [editorial workflow](docs/editorial.md).

- Use `publish COURSE --manuscript BOOK --validation CHECKS --profile all` for print PDF and reflowable EPUB outputs. Install `.[publishing]` for PDF and supply approved local fonts. Use `--proof` for unresolved editorial issues. See [publishing](docs/publishing.md).

Keep media, course records, model weights and output outside the software tree. Internal use pending licensing review.
