# Provenance

Every threshold used by this skill must appear here with a traceable source.
A number in a profile with no entry here is a bug, not a default.

## Format

| Key | Value | Units | Source | Retrieved | Notes |
|---|---|---|---|---|---|

## Physical constants (no attribution needed)

| Key | Value | Notes |
|---|---|---|
| `C_MM_GHZ` | 299.792458 | c expressed in mm·GHz |
| `BESSEL_TE11` | 1.8411838 | first root of J₁′, circular waveguide TE11 |
| `BESSEL_TM01` | 2.4048256 | first root of J₀, circular waveguide TM01 |

Mathematical constants and the cutoff relation f_c = p·c/(2πa) are facts, not
expression. Free to use from any source.

## Thresholds — TO BE FILLED

Currently every threshold in `scripts/config.py` is `None` and marked UNSOURCED.
The rules skip rather than guess, which is the intended behaviour: a skipped check
is honest, a fabricated limit is not.

To populate, for each value record where it came from and when. Preferred sources,
in order:

1. Your own fabrication and process specifications — authoritative for your shop,
   and no licensing question.
2. JACoW proceedings (IPAC, LINAC, SRF, PAC) — Creative Commons, usually CC BY.
3. CERN Yellow Reports, including CERN Accelerator School proceedings — CC BY 4.0.
4. Vendor process capability sheets — cite, do not reproduce.

## Sourcing rules

Dimensional facts and formulas are not copyrightable and may be used freely
regardless of where learned. Prose, figures, tables-as-laid-out, and worked
examples are protected expression.

So: extract the number, write the explanation yourself, cite the source, and do
not paste the text or embed the figure. USPAS course material specifically carries
a do-not-reproduce-without-permission notice, so it can inform this skill but its
text and figures must not be copied into it.
