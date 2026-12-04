# Demo script (about 7 minutes)

**Before:** `docker compose up -d`, open http://localhost:8000, press **Reset demo**. Keep a terminal with `docker compose logs -f`.

**Opening line:** "We help a coordinator choose where the one night crew goes, with evidence, and we say when we are not sure."

| # | Show | Say |
|---|---|---|
| 1 | Overview | 8 areas, 1 night acoustic crew, 6 bad rows rejected |
| 2 | Priority Queue → GUL-014 | Night flow +18%, apparent loss 72 vs about 35 kL/day, pressure event, work order open 13 days, clinic 147 m. Four role scores, one fused rank |
| 3 | Create and assign case → Acknowledge → Start work | A person owns it. Nothing is dispatched automatically |
| 4 | Reset → Scenario **B** → DHN-003 | 10 reports, 4 after de-duplication, metrics flat, confidence 35%, verify first |
| 5 | Reset → Scenario **C** → banner, GUL-014 | Caveat: delayed 208 min, reading frozen at 14:32Z. Old value and time kept. Confidence 50%, review required |
| 6 | Reset → create case for GUL-014 → Scenario **E** → Cases → Audit | Owner kept, closure code and notes recorded, GUL drops to rank 3 |
| 7 | Intelligence → fail `fusion`, then restore | Fallback ranker, manual review, no crew suggestion |
| 8 | Intelligence and System Health | Measured accuracy, load test, logs |

After D or E the replay clock moves a day or more ahead, so areas without a new reading show "metrics are late", confidence 50% or lower and "review required". Say: "We do not stay confident on old data." Press Reset before showing B or C.

If the judge picks only B or C: Reset, then rows 4 or 5. If asked for both: Reset, B, then C.

## Likely questions

**What did you train?** Only the complaint classifier: character TF-IDF with logistic regression. 82.5% on 40 held-out phrases, 66% in cross-validation, all synthetic.

**Why not machine learning for leaks?** Four observed days and no confirmed outcomes. A trained model would learn our own generator. Baselines and CUSUM can be explained line by line.

**How accurate is leak detection?** We cannot claim field accuracy. On 400 constructed cases it found 93 of 100 injected leaks with no false alarms, which checks the logic only.

**What is confidence?** A policy score for how far to trust the evidence, not a calibrated probability.

**How is a viral post handled?** Duplicates count once, social has low weight, reports are 25% of risk, and conflict with metrics forces verification.

**Why is a quiet area at 54% confidence?** No pressure sensor and a mostly generated baseline.

**How are false positives handled?** The analyst resolves the case with outcome "false positive"; it stays in the audit. It does not yet retrain or retune anything.

**Biggest weaknesses?** Synthetic data, no login, one process, classifier weak on unrelated complaints.

**What next?** Real history, confirmed outcomes to calibrate thresholds, authentication, separate worker processes.
