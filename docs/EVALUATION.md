# Evaluation

Limits and definitions: [PROTOCOL.md](PROTOCOL.md), committed before the run. All numbers: [RESULTS.md](RESULTS.md), made from `results/heldout.json`. The held-out records were scored once, on 22 December 2026.

## 1. Criteria, improved detector

| | Criterion | Limit | Development | **Held out** | Met |
|---|---|---|---|---|---|
| E1 | clean: sensitivity, positive predictive value | ≥ 0.99 each | 0.997, 0.997 | **0.999, 0.998** | yes |
| E2 | clean: lower end of the interval of F1 | ≥ 0.985 | 0.995 | **0.997** | yes |
| E3 | clean: mean timing error | ≤ 10 ms | 2.5 | **1.5** | yes |
| E4 | clean: mean heart rate error | ≤ 1.0 /min | 0.39 | **0.18** | yes |
| E5 | clean: decision delay, 99th percentile | ≤ 350 ms | 310 | **311** | yes |
| E6 | clean: F1 not below the baseline | yes | 0.997, 0.982 | **0.998, 0.988** | yes |
| E7 | F1 with muscle noise 12, 6 dB; electrode 12, 6 dB; wander 0 dB | ≥ 0.97, 0.90; 0.98, 0.94; 0.98 | 0.991, 0.926; 0.996, 0.970; 0.996 | **0.995, 0.969; 0.995, 0.965; 0.997** | yes |
| E8 | mains hum: F1 | ≥ 0.985 | 0.998 | **0.997** | yes |
| E9 | gaps: F1; beats reported in a gap | ≥ 0.98; 0 | 0.996; 0 | **0.997; 0** | yes |
| E10 | speed of the slowest record, one thread | ≥ 10 × | 140 × | **237 ×** | yes |
| E11 | windows rated good: clean; muscle, electrode noise 0 dB | ≥ 0.95; ≤ 0.70 each | 0.99; 0.48, 0.48 | **0.99; 0.60, 0.45** | yes |

Meeting every limit does not make the detector good everywhere: there was no limit for noise at 0 dB, and there it does badly.

## 2. Against the baseline

- **Clean signal:** 66 instead of 1,195 of 53,617 beats are missed. Most of the difference comes from few records: 104 (442 beats, pacemaker), 228 (176), 210 (144), 221 (120) and 213 (108). There the beats differ in size, and half of the largest recent peak is too high a threshold.
- **The price** is more false detections: 97 instead of 34.
- **Strong noise reverses the result.** At 6 dB and 0 dB, with muscle and electrode noise, the baseline has the higher F1. The adaptive threshold and the search back take noise for beats: 5,738 false detections at 0 dB of electrode noise against 3,241. The heart rate is then off by about 20 /min with the improved and 7 to 11 /min with the simple detector. Both are unusable.
- Baseline wander and mains hum make almost no difference. The filters remove both.

## 3. Errors on clean records

| Record | Missed | False | |
|---|---|---|---|
| 210 | 44 | 3 | atrial fibrillation with ventricular beats of very different size |
| 228 | 0 | 34 | sections with noise |
| 104 | 1 | 25 | pacemaker, muscle noise |
| 232 | 0 | 22 | long pauses. After 1.66 beat intervals the search back accepts small waves |

The descriptions of the recordings come from the [record notes of the database](https://www.physionet.org/physiobank/database/html/mitdbdir/records.htm), not from a check of each error.

- 51 of the 66 missed beats are ventricular (V), the others are spread over normal and rare types.
- In the records 117 and 217 the found peak lies on average 9 ms before the annotation. The detector takes the largest value of the band-passed signal, and the annotation can mark another part of the complex.
- The longest wait for a decision was 4.5 s, for a beat that only the search back found.

## 4. What this shows and what it does not

| Statement | Support |
|---|---|
| The detector finds beats in recordings of other patients | 24 held-out records, 53,617 annotated beats |
| It is better than half of the last maximum | on clean signals and up to 12 dB of noise |
| The quality rating warns when the result is unreliable | **only partly.** 45 to 60 % of the windows at 0 dB are rated good |
| It works with a modern device, another electrode position or during sport | **not shown** |
| It can be used for a diagnosis or an alarm | **no.** Never tested, not intended |
