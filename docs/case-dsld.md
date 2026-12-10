# Check a label record from NIH

The NIH Office of Dietary Supplements recorded this historical magnesium glycinate label in its [Dietary Supplement Label Database](https://dsld.od.nih.gov/label/256020).
The JSON record was downloaded on 2026-12-10 and is 5,899 bytes. NIH publishes the data under [CC0 1.0](https://dsld.od.nih.gov/api-guide#licensing).
A label reviewer can use the record to locate the package count, serving size and contact, then decide what to verify on the package.

Use `curl` and `jq` in an empty directory with the checker installed. See the [checkout installation steps](guide.md#installation).
The commands below lay out the fields used for this check as plain text and keep the database's capsule unit.

```sh
curl -fsSL https://api.ods.od.nih.gov/dsld/v9/label/256020 -o label-256020.json
jq -r '
  "\(.brandName) \(.fullName)", .netContents[0].display,
  (.statements[] | select(.type == "FDA Statement of Identity") | .notes),
  "\nSupplement Facts",
  (.servingSizes[0] | "Serving Size: \(.minQuantity) \(.unit)"),
  "Servings per Container: \(.servingsPerContainer)\nAmount Per Serving",
  (.ingredientRows[] | "\(.name) \(.quantity[0].quantity) \(.quantity[0].unit)"),
  (.statements[] | select(.type == "Suggested/Recommended/Usage/Directions") | .notes | rtrimstr("\n")),
  (.contacts[] | .text, (.contactDetails | .name, "\(.city), \(.state) \(.zipCode)", .phoneNumber))
' label-256020.json > dsld-256020.txt
supplement-label-check us dsld-256020.txt --output-dir report
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 1.
See report/report.md or report/report.pdf for findings and manual checks.
Found but ambiguous:
  US-ADVERSE-EVENT-CONTACT: Domestic serious adverse event contact
```

The Markdown report gives the counts and points to the contact line.

```text
Cue found: 5 | Cue not found: 0 | Manual review: 12

Ambiguous cues: 1 | Routine checks: 11
```

The database lists a distributor phone. The record leaves its use for serious adverse event reports unclear, so confirm that purpose with the responsible company.
The check cannot assess the printed panel layout, check measured ingredient amounts or establish compliance. The Markdown and PDF reports list the manual checks.
