# Check a Canadian licence record from Health Canada

Health Canada lists every licensed natural health product in its [Licensed Natural Health Products Database](https://health-products.canada.ca/api/documentation/lnhpd-documentation-en.html) (LNHPD).
This case uses the licence for a vitamin D3 1000 IU softgel, NPN 80015280.
The six JSON files were downloaded from the LNHPD API on 2026-12-11 and total 4,991 bytes.
Health Canada publishes the database under the [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada).

A regulatory associate drafting Canadian artwork often starts from the licence. The question is: if the label only carries what the licence says, what is still missing?

Use `curl` and `jq` in an empty directory with the checker installed. See the [installation steps](guide.md#installation).
The licence endpoint takes the licence number. The other endpoints take the database ID, 5948865, shown in the licence record.

```sh
API=https://health-products.canada.ca/api/natural-licences
curl -fsS "$API/productlicence/?lang=en&type=json&id=80015280" -o licence.json
for e in medicinalingredient nonmedicinalingredient productpurpose productdose productrisk; do
  curl -fsS "$API/$e/?lang=en&type=json&id=5948865" -o $e.json
done
```

Lay out the licence fields as a transcript. The first block of the recommended use is kept.

```sh
jq -r '.[] | select(.flag_primary_name == 1) | .product_name, .dosage_form, "NPN \(.licence_number)", "\nProduct licence holder: \(.company_name)"' licence.json > lnhpd-80015280.txt
jq -r '"\nMedicinal ingredients:", (.data[] | "\(.ingredient_name) (\(.source_material)) \(.quantity|floor) \(.quantity_unit_of_measure) (\(.potency_amount|floor) \(.potency_unit_of_measure)) per softgel")' medicinalingredient.json >> lnhpd-80015280.txt
jq -r '"\nUses: " + (.data[0].purpose | split("\n")[0])' productpurpose.json >> lnhpd-80015280.txt
jq -r '.[] | "\nDirections: \(.population_type_desc) \(.age_minimum|floor) \(.uom_type_desc_age) and older: take \(.quantity_dose|floor) \(.uom_type_desc_quantity_dose) \(.uom_type_desc_frequency)."' productdose.json >> lnhpd-80015280.txt
jq -r '"\nNon-medicinal ingredients: " + ([.[].ingredient_name] | join(", ")) + "."' nonmedicinalingredient.json >> lnhpd-80015280.txt
supplement-label-check ca lnhpd-80015280.txt --output-dir report
```

The prepared transcript is in [examples/lnhpd-80015280.txt](../examples/lnhpd-80015280.txt).

```text
Checks with no matching text: 4. Checks with ambiguous matches: 1.
See report/report.md or report/report.pdf for findings and manual checks.
```

The Markdown report gives the counts.

```text
Cue found: 4 | Cue not found: 4 | Manual review: 14

Ambiguous cues: 1 | Routine checks: 13
```

## How to read it

The four checks with no matching text are net amount (CA-03), lot number (CA-04), expiry date (CA-05) and contact details (CA-09).
A licence does not hold any of these. The pack size, lot, expiry and contact line have to come from production records and the company.
The ambiguous check is directions (CA-07). The directions line has two numbers, the age 19 and the dose 1, so the tool asks for a manual look.
The product risk file is empty for this licence. The tool does not flag that. Risk information (CA-18) stays in the manual list, and the reviewer confirms against the licence that no warnings are needed.

The record gives 25 mcg and 1000 IU. At 40 IU per mcg of vitamin D, 25 mcg is 1000 IU, so the two amounts agree.

## What the tool cannot answer here

It cannot tell whether the printed label matches the licence. It reads only the transcript.
It does not choose among the claim wordings the licence allows. The record lists several, separated by slashes.
It does not check the French text. This transcript is English only, so CA-10 stays a manual check.
