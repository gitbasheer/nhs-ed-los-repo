# STROBE checklist (cross-sectional / ecological panel) — DRAFT for group review

Mapped against the shared report doc "Research_Method_final_report" and `Introduction.docx`
as read on 2026-12-01. Guideline p. 3 asks for the STROBE checklist with observational designs.
Status: ✓ reported · ◐ partly · ✗ missing. Section names are the report's headings.

| # | Item | Where in the report | Status | What is missing |
|---|---|---|---|---|
| 1a | Design named in title or abstract | Abstract, Design: "Retrospective observational study" | ✓ | Report title itself does not name the design |
| 1b | Informative, balanced abstract | Abstract (Nadine) | ✓ | |
| 2 | Background and rationale | Introduction ¶1-4 | ✓ | |
| 3 | Objectives / hypotheses | Introduction ¶5; Abstract, Objective | ✓ | No prespecified direction stated; state that the occupancy analysis was added later (Methods says "exploratory follow-up") |
| 4 | Study design early in Methods | Methods, Study design and data sources ¶1 | ✓ | |
| 5 | Setting, locations, dates | Methods ¶1: England, Apr 2025-Mar 2026 | ✓ | Dates the files were downloaded (not recorded anywhere in the package) |
| 6 | Eligibility, sources, selection | Methods, Sample and measures; Results, Study sample | ✓ | A flow diagram (2,085 → 2,040; 1,451 → 1,440 → 1,416) would satisfy 13c too |
| 7 | Outcomes, exposures, confounders defined | Methods, Sample and measures | ✓ | |
| 8 | Data sources and measurement | Methods ¶1-2 (CQI, bed sitreps, MSitAE) | ✓ | CQI measure codes (e.g. AEQI011) |
| 9 | Efforts to address bias | Methods, Data quality and sensitivity analyses; fixed effects | ◐ | One sentence naming the main biases addressed (reporting differences, time-varying case mix) |
| 10 | Study size | Results, Study sample | ◐ | State that size was set by all eligible providers (no sample-size calculation) |
| 11 | Quantitative variables | Methods, Statistical analysis (log volume, 10% / 5-pp scaling) | ✓ | |
| 12a | Statistical methods incl. confounding | Methods, Statistical analysis | ✓ | |
| 12b | Subgroups and interactions | Admitted / non-admitted component models | ✓ | |
| 12c | Missing data | Methods: "Missing or suppressed values were not imputed" | ✓ | Table 1 footnote a gives 1,830 of 2,040 for admitted median |
| 12d | Sampling strategy / clustering | Provider-clustered SEs, t with G − 1 df | ✓ | |
| 12e | Sensitivity analyses | Methods, Data quality and sensitivity analyses | ✓ | |
| 13a | Numbers at each stage | Results, Study sample | ✓ | |
| 13b | Reasons for non-participation | Results: complete-year rule; RWD/RQW reason | ◐ | Why 7 providers (45 provider-months) lacked 12 months |
| 13c | Flow diagram | — | ✗ | Add, or say it is in the supplement (counts above) |
| 14a | Descriptive characteristics | Table 1 | ✓ | |
| 14b | Missing data per variable | Table 1 footnote a | ◐ | Missingness for occupancy and MSitAE volume |
| 15 | Outcome data | Table 1; Results | ✓ | |
| 16a | Unadjusted and adjusted estimates with CIs | Results: pooled r and FE estimates with 95% CIs | ✓ | |
| 16b | Category boundaries | 80-120% band, ≥100 admitted | ✓ | |
| 16c | Relative to absolute risk | Not applicable (continuous outcome) | — | |
| 17 | Other analyses | Results, sensitivity paragraphs; leave-one-out | ✓ | |
| 18 | Key results | Discussion ¶1 | ✓ | |
| 19 | Limitations | Limitations | ✓ | |
| 20 | Cautious interpretation | Discussion ¶3-5; Implications | ✓ | |
| 21 | Generalisability | Limitations: "single year in England" | ✓ | |
| 22 | Funding | — | ✗ | Add "No funding" statement |

## Other gaps found while mapping

- **Citations missing from the reference list.** Discussion ¶3 cites Janke et al, Roussel et al and
  Joseph et al; the only reference list (end of `Introduction.docx`) has refs 1-4 (Morley, Asaro,
  Asplin, Laam). The Guideline asks for AMA-style citations; "Professional report" rubric row
  includes citations (W01 slide 27).
- **Data and code availability statement:** not in the report yet (draft in `docs/data_code_availability.md`).
