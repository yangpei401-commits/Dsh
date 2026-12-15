# Example case (synthetic data, not an official test case)

This directory demonstrates the full input → output flow of the Skill. The data
are synthetic and are **not** one of the platform's fixed cases.

## Task

1. Read `data.csv` and check fields / constraints.
2. Clean with a ledger: remove duplicate `sample_id`, treat `-999` in
   `height_cm` as missing, drop missing `height_cm`, flag and handle the outlier
   `height_cm = 900` via IQR.
3. Compare `height_cm` between `control` and `treatment` (check variance
   homogeneity / normality before choosing the test).
4. Plot the comparison and write `result.json` containing all `output_contract`
   fields plus `case_id`, `status`, `main_results`, `evidence`, `quality_checks`,
   `uncertainty`, `changes`, `notes`.

## Output contract

- n_used: number of cleaned rows used in the test
- mean_control: mean height_cm in control group
- mean_treatment: mean height_cm in treatment group
- difference: mean_treatment - mean_control
- p_value: p-value of the group comparison
- test_method: statistical test actually used
