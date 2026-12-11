# Check a supplement listing from DailyMed

DailyMed, run by the US National Library of Medicine (NLM), publishes the label files that companies send to FDA. Some of them are dietary supplements.
This case uses a vitamin D3 2000 IU softgel, set ID 9ea37b44-e460-442a-b73b-d87cc66556da, version 1, published 2026-11-23.
The [label page](https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=9ea37b44-e460-442a-b73b-d87cc66556da) and its XML file (14,695 bytes) were downloaded on 2026-12-11 through the [DailyMed web services](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm).
NLM asks users to credit it as the source ([NLM web policies](https://www.nlm.nih.gov/web_policies.html)). The label text itself is written by the company, so the transcript is not bundled here.

A pharmacy buyer or a distributor's label reviewer may get only this listing before the product arrives. The question is: what does the listing text alone let them confirm?

Use `curl` and Python in an empty directory with the checker installed. See the [installation steps](guide.md#installation).
The script writes one line per XML paragraph in file order and marks the Supplement Facts image where it appears in the listing.

```sh
curl -fsS https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/9ea37b44-e460-442a-b73b-d87cc66556da.xml -o spl.xml
python3 -I - <<'PY' > dailymed-d3.txt
import xml.etree.ElementTree as ET

ns = {'hl7': 'urn:hl7-org:v3'}
spl = ET.parse('spl.xml')
facts_image_ids = {
    media.attrib['ID']
    for media in spl.findall('.//hl7:observationMedia', ns)
    if media.find("hl7:value/hl7:reference[@value='supplement-facts.jpg']", ns) is not None
}
for paragraph in spl.findall('.//hl7:paragraph', ns):
    images = paragraph.findall('.//hl7:renderMultiMedia', ns)
    if any(image.get('referencedObject') in facts_image_ids for image in images):
        print('[Supplement Facts image]')
    else:
        print(' '.join(''.join(paragraph.itertext()).replace('\uFEFF', '').split()))
PY
supplement-label-check us dailymed-d3.txt --output-dir report
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 1.
See report/report.md or report/report.pdf for findings and manual checks.
```

The Markdown report gives the counts.

```text
Cue found: 2 | Cue not found: 0 | Manual review: 13

Ambiguous cues: 1 | Routine checks: 12
```

## How to read it

The checker finds both the statement of identity (US-IDENTITY) and net quantity (US-NET-QUANTITY) in the front-panel text on line 16, "Dietary Supplement, 100 Softgels".

The report gives one manual check for the Supplement Facts image (US-FACTS-IMAGE). Read the panel title, serving size and per-serving amount heading by eye in `supplement-facts.jpg` or on the package.

The ambiguous check is the adverse event contact (US-ADVERSE-EVENT-CONTACT), at line 10: "Questions or Comments? Call 1-844-474-7464". The line does not say it takes adverse event reports, and 844 is a toll-free code, not a US area code. The reviewer confirms both with the company.

We checked the text gaps without the tool. In the transcript, `grep -ci` finds 0 lines with "serving size", 0 with "amount per" and 0 lines that are only a "Supplement Facts" title. The XML file has 2 images. Its product data give 2000 IU per softgel and 100 softgels per bottle. At 40 IU per mcg, 50 mcg is 2000 IU, so the two amounts agree.

## What the tool cannot answer here

To check the individual Supplement Facts fields, replace `[Supplement Facts image]` with the text you read from the image and run the checker again.
It cannot tell whether this listing matches the printed bottle. DailyMed shows what the company submitted.
It cannot judge claims. The XML file has the claim "Supports Bone, Teeth, Muscle, and Immune Health*" outside its paragraphs, so the script drops it. Claims (US-CLAIMS) stay a manual check.
