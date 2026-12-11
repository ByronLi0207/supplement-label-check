# Check a supplement listing from DailyMed

DailyMed, run by the US National Library of Medicine (NLM), publishes the label files that companies send to FDA. Some of them are dietary supplements.
This case uses a vitamin D3 2000 IU softgel, set ID 9ea37b44-e460-442a-b73b-d87cc66556da, version 1, published 2026-11-23.
The [label page](https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=9ea37b44-e460-442a-b73b-d87cc66556da) and its XML file (14,695 bytes) were downloaded on 2026-12-11 through the [DailyMed web services](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm).
NLM asks users to credit it as the source ([NLM web policies](https://www.nlm.nih.gov/web_policies.html)). The label text itself is written by the company, so the transcript is not bundled here.

A pharmacy buyer or a distributor's label reviewer may get only this listing before the product arrives. The question is: what does the listing text alone let them confirm?

Use `curl` and Python in an empty directory with the checker installed. See the [installation steps](guide.md#installation).
The script writes each paragraph of the XML file as one line, in file order.

```sh
curl -fsS https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/9ea37b44-e460-442a-b73b-d87cc66556da.xml -o spl.xml
python3 -I -c "
import xml.etree.ElementTree as ET
for p in ET.parse('spl.xml').iter('{urn:hl7-org:v3}paragraph'):
    print(' '.join(''.join(p.itertext()).replace('﻿', '').split()))
" > dailymed-d3.txt
supplement-label-check us dailymed-d3.txt --output-dir report
```

```text
Checks with no matching text: 5. Checks with ambiguous matches: 1.
See report/report.md or report/report.pdf for findings and manual checks.
```

The Markdown report gives the counts.

```text
Cue found: 0 | Cue not found: 5 | Manual review: 12

Ambiguous cues: 1 | Routine checks: 11
```

## How to read it

The five checks with no matching text are identity (US-IDENTITY), net quantity (US-NET-QUANTITY), the Supplement Facts title (US-FACTS-TITLE), serving size (US-SERVING-SIZE) and the amount heading (US-AMOUNT-HEADING).
They fall into two groups.

The last four lines of the transcript come from the front panel: "Dietary Supplement, 100 Softgels". The checker reads the identity and the count only at the start of the text or under a `Front panel` marker, and only in its own line formats. Here they share one line after the body text, so both show as not found. A reviewer confirms them by eye.

The Supplement Facts panel is not text in this listing. The XML file points to an image named `supplement-facts.jpg`. Its only text line is "Supplement Facts-Cholecalciferol (Vitamin-D3) Softgels 2000 IU (50 mcg)". The title, serving size and amount heading have to be read from the image or the package.

The ambiguous check is the adverse event contact (US-ADVERSE-EVENT-CONTACT), at line 10: "Questions or Comments? Call 1-844-474-7464". The line does not say it takes adverse event reports, and 844 is a toll-free code, not a US area code. The reviewer confirms both with the company.

We checked the text gaps without the tool. In the transcript, `grep -ci` finds 0 lines with "serving size", 0 with "amount per" and 0 lines that are only a "Supplement Facts" title. The XML file has 2 images. Its product data give 2000 IU per softgel and 100 softgels per bottle. At 40 IU per mcg, 50 mcg is 2000 IU, so the two amounts agree.

## What the tool cannot answer here

It cannot read the Supplement Facts image. Transcribe the panel by hand and run the check again.
It cannot tell whether this listing matches the printed bottle. DailyMed shows what the company submitted.
It cannot judge claims. The XML file has the claim "Supports Bone, Teeth, Muscle, and Immune Health*" outside its paragraphs, so the script drops it. Claims (US-CLAIMS) stay a manual check.
