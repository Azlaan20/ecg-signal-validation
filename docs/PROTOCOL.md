# Evaluation protocol

Written and committed before any detector was run on the held-out records. The held-out set is scored **once** and the result is kept whatever it is. `configs/freeze.json` holds the SHA-256 of code, settings and this file (`python scripts/freeze.py`).

## Data

MIT-BIH Arrhythmia Database (48 records of 30 minutes, 360 Hz, two leads, every beat annotated by cardiologists) and the noise recordings of the MIT-BIH Noise Stress Test Database. See [DATASET.md](DATASET.md). The first lead of each file is used, which is a chest lead in two records.

| | Records | |
|---|---|---|
| Development | 24 | 101, 105, 106, 108, 109, 112, 114, 115, 116, 118, 119, 122, 124, 201, 202, 203, 205, 207, 208, 209, 215, 220, 223, 230 |
| **Held out** | 24 | 100, 102, 103, 104, 107, 111, 113, 117, 121, 123, 200, 210, 212, 213, 214, 217, 219, 221, 222, 228, 231, 232, 233, 234 |

- **No patient is in both sets.** Records 201 and 202 come from the same person, so both are development data. The split follows the common one of de Chazal et al. (2004), changed for this reason.
- 102, 104, 107 and 217 come from people with a pacemaker. They are held out, and nothing was adjusted for them.
- Record 105 was planned as held out. It was opened by mistake during a first test, so it is development data.
- *Already known about the held-out records:* the database is old and famous, and its difficult records are described in the literature. **It is not unseen in the strict sense.** No detector of this project was run on them.

## Scoring

- A detection matches an annotated beat if it lies within **150 ms**, one to one, closest pairs first (ANSI/AAMI EC57 uses the same tolerance).
- The first 5 s are not scored. EC57 leaves out 5 minutes, so this is stricter.
- Episodes of ventricular flutter are left out, because no single beats are annotated there.
- Rates are pooled over all beats. The 95 % intervals draw whole patients again.
- Timing error: detected minus annotated time. The annotations themselves are not exact to the millisecond.
- Heart rate error: difference of the median rate in windows of 10 s.
- **Decision delay:** from the R peak to the newest sample that the decision needed. Computing time is not included.

## Cases

Each case uses the first 10 minutes of every record.

| Case | |
|---|---|
| clean | the recording as it is, all 30 minutes |
| muscle, electrode, wander at 12, 6 and 0 dB | recorded noise added. Development uses the first half of the noise files, the held-out run the second half |
| mains | 0.5 mV at 60.3 Hz, slightly off the notch |
| dropouts | gaps of 0.02, 0.1, 0.5, 2 and 10 s at random places. After a gap longer than 0.03 s the detector learns anew, so 2.5 s are not scored |

SNR as in the noise stress test: signal power = (median QRS height)² / 8.

## Detectors

Both use the same filter and the same candidates. **The comparison shows the decision logic only.**

- *Baseline:* half of the maximum of the last 3 s, refractory period of 200 ms.
- *Improved:* adaptive signal and noise level, T-wave check, search back for missed beats.

## Acceptance criteria, improved detector

The limits are in `configs/benchmark.json`. They were set from the development records, with room for harder ones.

| | Criterion | Threshold | Development |
|---|---|---|---|
| E1 | clean: sensitivity and positive predictive value | ≥ 0.99 each | 0.997, 0.997 |
| E2 | clean: lower end of the 95 % interval of F1 | ≥ 0.985 | 0.9948 |
| E3 | clean: mean absolute timing error | ≤ 10 ms | 2.5 ms |
| E4 | clean: mean absolute heart rate error | ≤ 1.0 /min | 0.39 /min |
| E5 | clean: decision delay, 99th percentile, median over records | ≤ 350 ms | 310 ms |
| E6 | clean: F1 not below the baseline | yes | 0.997 against 0.982 |
| E7 | noise: F1 for muscle 12 dB, 6 dB, electrode 12 dB, 6 dB, wander 0 dB | ≥ 0.97, 0.90, 0.98, 0.94, 0.98 | 0.991, 0.926, 0.996, 0.970, 0.996 |
| E8 | mains: F1 | ≥ 0.985 | 0.998 |
| E9 | dropouts: F1; beats reported inside a gap | ≥ 0.98; 0 | 0.996; 0 |
| E10 | computing speed of the slowest record, one thread | ≥ 10 × recording speed | 140 × |
| E11 | windows rated "good": clean; muscle and electrode noise at 0 dB | ≥ 0.95; ≤ 0.70 each | 0.987; 0.48 each |

Noise at 0 dB has no limit for F1. The results are reported.

**Expected weaknesses, from development data**

- **In strong noise the improved detector is worse than the baseline.** F1 at muscle noise of 6 dB is 0.93 against 0.95, at 0 dB 0.83 against 0.84, and at electrode noise of 0 dB 0.86 against 0.89. It looks harder for beats and so finds more beats that do not exist. The heart rate error then reaches 28 /min.
- The quality rating flags only about half of the windows at 0 dB. It was tightened once on the development data, because the first limit (0.35) flagged almost none.
- A single beat with less than about a third of the usual strength is missed.
- E1 may be missed because of the paced records.

## Commands

```bash
python scripts/download_data.py
python scripts/run_benchmark.py --split heldout --out results/heldout.json
python scripts/evaluate.py results/heldout.json
```
