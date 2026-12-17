# Silico synthetic candidate pool

This fixture adds 120 fictional candidates across the 12 existing Silico demands. Each person has one primary one-page PDF. Twenty-four also have an editable DOCX of the same CV to exercise imports without creating duplicate candidate identities. All contacts use reserved example domains.

There are 72 English, 24 Vietnamese and 24 bilingual CVs. The eight PDF layouts each appear 15 times. Each person has individually authored recent work, prior work and a project. Technical stacks include both direct and adjacent job fits.

Run the generator from the repository root.

```sh
uv run python fixtures/synthetic_pool/generate.py
```

Use `--output /tmp/silico-fixture-check` to generate a second copy without overwriting the checked-in files. Use `--previews /tmp/silico-cv-review` to render 30 representative pages at 156 dpi, with an image index. The generator embeds the existing OFL-licensed Noto Sans fixture fonts and makes no network calls.

The manifest refers to documents relative to its containing directory. Candidate IDs and email addresses identify the same person across the PDF and optional DOCX. A candidate's `job_id` is its default seeded demand. The `role_family` describes the job cohort and does not encode a screening outcome.
