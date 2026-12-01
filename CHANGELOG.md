# Changelog

## Unreleased

- Keep quantity, ingredient, serving-size and amount cues within the appropriate label context. Show the earliest qualifying net quantity.
- Review negated or conflicting US adverse-event contact instructions and reject malformed Canadian contact tokens.
- Surface applicability and exemption links before cue gaps, and give all manual checks a linked index.
- Add a generated US PDF preview and a transcript-to-review example to the README.

- Upgrade pip before editable installs and exercise Python 3.9 in the Ubuntu CI matrix.
- Use label context to reduce quantity, identity and contact false positives in the Canadian and US checks. Send ambiguous cues to manual review and recognize wrapped Canadian medicinal ingredient declarations.
- Describe the Canadian transition dates separately from the proposed extension and cite the published Order, guidance and bulletin.
- Show the first matched line ranges, add a linked follow-up index to both report formats and refresh all four example pairs.
- Preserve existing demo reports by default and allow explicit replacement with `--overwrite`.

## 0.1.0

- Add a local label-text checker for Canadian natural health products and US dietary supplements.
- Generate per-rule Markdown and PDF findings with source links, access dates and line references.
- Include four fictional examples, an offline demonstration, automated tests and a freelance proposal kit.
