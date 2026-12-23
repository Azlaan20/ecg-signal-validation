# Second protocol: strong noise, other patients

Written and committed before any program of this project read a signal of the held-out database. The [first protocol](PROTOCOL.md) and its result (11 of 11 criteria met) stay as they are.

## Reason and change

In strong noise the improved detector was **worse than the simple baseline**: F1 0.83 against 0.84 with muscle noise at 0 dB, 0.86 against 0.89 with electrode noise at 0 dB. Switching off one part after the other on the development patients showed why: the *search back*, which looks for missed beats with a lower limit, finds noise.

- **`RobustDetector`:** measures how restless the signal is between the beats. In noise a beat must also exceed half of the largest recent one, and search back is off. In a calm signal it decides like the improved detector.
- **Quality rating:** one more rule, the steepness of the signal between beats compared with that of the beats. The old rating called half of the windows at 0 dB "good".

The thresholds were chosen on the 24 development patients of the first protocol.

## Data

| | Development | Held out |
|---|---|---|
| Recordings | 24 of the MIT-BIH Arrhythmia Database | **all 78 of the MIT-BIH Supraventricular Arrhythmia Database** |
| Sampling | resampled to 128 Hz | 128 Hz |
| Noise files | first lead, first half | second lead, second half |

The held-out database was published to add examples with extra beats from the atria to the first one. *Seen before the freeze:* file names and headers. Whether a patient of the first database appears again is not stated there. Both come from MIT, so this is not a test at another clinic. The quality of its annotations was not checked.

Only the first lead is used. Scoring as in the first protocol: 150 ms, first 5 s left out, pooled over beats, intervals over patients.

## Cases

Clean over 30 minutes, all others over the first 10 minutes. Muscle and electrode noise at 12, 6, 3, 0 and -3 dB. Wander at 0 dB. Mains at 50 and 60.3 Hz. Gaps. **Bursts:** 60 s of noise at 0 dB and 60 s without, in turns.

All noise is recorded noise that was **added by calculation**.

## Acceptance criteria

| | Criterion | Limit | Development |
|---|---|---|---|
| N1 | muscle and electrode noise, 6, 3 and 0 dB: F1 minus baseline, each case | ≥ -0.005 | 0.000 to 0.006 |
| N2 | same cases: F1 minus improved detector, each case; mean | ≥ 0; ≥ 0.01 | 0.003 to 0.034; 0.022 |
| N3 | clean: F1; not worse than the improved detector by more than 0.003 | ≥ 0.98 | 0.997; +0.0001 |
| N4 | gaps: F1; beats reported inside a gap | ≥ 0.97; 0 | 0.996; 0 |
| N5 | mains and wander: F1 | ≥ 0.97 each | 0.997 |
| N6 | windows rated "good": clean; muscle and electrode noise at 0 dB | ≥ 0.90; ≤ 0.40 each | 0.96; 0.28, 0.16 |
| N7 | F1 inside the windows rated "good", muscle and electrode noise at 0 dB | ≥ 0.95 each | 0.974, 0.966 |
| N8 | bursts: noisy windows flagged; quiet windows not flagged | ≥ 0.80; ≥ 0.90 | 0.87; 0.97 |
| N9 | F1 in the 10 s after each burst | ≥ 0.97 | 0.992 |
| N10 | clean: decision delay, 99th percentile, median over records | ≤ 350 ms | 313 ms |

**What is not claimed.** The new detector is only as good as the baseline in strong noise, not clearly better: the gain is 0.000 to 0.006. At 0 dB about one in seven beats is wrong or missing with any of the three. The way to a usable heart rate there is the rating, which throws such windows away.

The held-out set is scored **once**, and the result is kept whatever it is. `configs/freeze_v2.json` holds the fingerprint.

```bash
python scripts/download_data.py
python scripts/run_noise_benchmark.py --split heldout --out results/noise_heldout.json
python scripts/evaluate_noise.py results/noise_heldout.json --out results/noise_criteria.json
```
