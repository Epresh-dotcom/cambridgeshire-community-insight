# Data protection and ethics

This project only uses **published, aggregate open data** plus a **synthetic** line-of-business extract. No real
personal data was processed. The synthetic extract was designed to show how the same workflow would handle real
adult social care records in line with UK GDPR and the Data Protection Act 2018.

## How the synthetic extract mirrors good practice

| Principle (UK GDPR Article 5) | How it is applied |
|---|---|
| Lawfulness, fairness, transparency | With real data, the lawful basis would be Article 6(1)(e), a public task. Health and social care data would also need an Article 9(2)(h) condition (health or social care), as set out in the organisation's privacy notice. |
| Purpose limitation | Data is used only for service planning and data quality monitoring, not for decisions about individuals. |
| Data minimisation | The extract holds only the fields needed: no names, addresses or free-text notes. Location is held at LSOA level, not postcode. |
| Accuracy | The data quality rules (NHS number Modulus 11 check, valid dates, approved outcome codes) and the issues log exist to correct records at source. |
| Storage limitation | Raw extracts are excluded from version control (`.gitignore`) and are regenerated on demand. |
| Integrity and confidentiality | Person IDs are pseudonymised with a salted SHA-256 hash. NHS numbers in the issues log are masked to the last three digits. Synthetic NHS numbers come from the 999 range, which is reserved for testing. |

## Publishing outputs

- **Small numbers:** any service count below 5 at LSOA level should be suppressed or rounded before publishing, to
  prevent individuals being identified. All published counts in this project come from Census, IoD and Fingertips
  data that has already been disclosure-controlled.
- **Differencing risk:** avoid publishing overlapping geographies (for example LSOA and ward) for the same small
  counts.
- **Census perturbation:** ONS cell-key perturbation means small Census cells may not add up exactly. This is noted in
  the data quality report rather than "corrected".

## DPIA screening

A Data Protection Impact Assessment would be needed before using real case-level data for this analysis, because it
involves special category data at scale. Key mitigations:

- role-based access
- processing inside the data controller's secure environment
- pseudonymisation before analysis
- aggregate-only outputs
- a defined retention period

## Equality and inclusion

- **Ethnicity recording** is monitored as a data quality rule. In the synthetic extract it is the weakest field
  (91.5% complete), and concentrated in one team. With real data, poor recording would undermine a public body's ability to meet
  its Public Sector Equality Duty (Equality Act 2010, s.149).
- The vulnerability index includes **disability** and **rural access** measures, so that the needs of disabled and
  rural older residents are not hidden behind urban deprivation measures.
