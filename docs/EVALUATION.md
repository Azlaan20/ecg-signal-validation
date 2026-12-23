# Evaluation

Two tests with limits fixed beforehand: sections 1 to 3 the first one (version 1.0, 11 of 11 met), section 4 the second one with strong noise (version 1.1, **9 of 10 met**).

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

## 4. Second test: strong noise, 78 recordings of another database

Limits: [PROTOCOL_V2.md](PROTOCOL_V2.md), committed before the first look at these signals. Scored once, on 23 December 2026. All numbers: [RESULTS.md](RESULTS.md), second part.

| | Criterion | Limit | Development | **Held out** | Met |
|---|---|---|---|---|---|
| N1 | muscle and electrode noise at 6, 3, 0 dB: F1 minus baseline | ≥ -0.005 each | 0.000 to 0.006 | **-0.0035 to +0.0024** | yes |
| N2 | the same: F1 minus version 1.0, each; mean | ≥ 0; ≥ 0.01 | 0.003 to 0.034; 0.022 | **-0.0011 to +0.0227; 0.0102** | **no** |
| N3 | clean: F1; loss against version 1.0 | ≥ 0.98; ≤ 0.003 | 0.997; none | **0.9957; 0.0021** | yes |
| N4 | gaps: F1; beats reported in a gap | ≥ 0.97; 0 | 0.996; 0 | **0.995; 0** | yes |
| N5 | mains 50 and 60 Hz, wander: F1 | ≥ 0.97 each | 0.997 | **0.996** | yes |
| N6 | windows rated good: clean; muscle, electrode noise 0 dB | ≥ 0.90; ≤ 0.40 each | 0.96; 0.28, 0.16 | **0.907; 0.31, 0.18** | yes |
| N7 | F1 in the windows rated good, muscle, electrode noise 0 dB | ≥ 0.95 each | 0.974, 0.966 | **0.989, 0.996** | yes |
| N8 | bursts: noisy windows flagged; quiet ones not flagged | ≥ 0.80; ≥ 0.90 | 0.87; 0.97 | **0.83; 0.91** | yes |
| N9 | F1 in the 10 s after a burst | ≥ 0.97 | 0.992 | **0.996** | yes |
| N10 | clean: decision delay, 99th percentile | ≤ 350 ms | 313 | **313** | yes |

![F1 against noise for three detectors](figures/noise_cases.png)

**What the change brought.** At 0 dB the false detections fell from 12,156 to 7,378 with muscle noise and from 5,517 to 2,530 with electrode noise. The heart rate error halved (12.7 to 5.3 and 5.5 to 2.2 /min).

**What it did not bring.** The new detector is **not better than the simple baseline in strong noise**. With muscle noise it is even 0.002 to 0.004 worse, and at 3 and 0 dB the interval of the difference does not include zero.

**Why N2 was missed.** One patient. Record 848 counts as noisy almost all the time (894 of 897 windows), so the stricter rule is always on, and it misses 831 of 4,246 beats on the clean signal. Version 1.0 misses 71. Without this record both versions have the same F1 on clean signals (0.998). The record stays in, and the result stays a miss. Nothing was tuned afterwards.

**Can it be repaired?** Checked on 23 December 2026 on the 24 development recordings only: [`noise_rule_study.json`](../results/noise_rule_study.json), script `scripts/noise_rule_study.py`. Six variants of the rule ask in addition that the quiet gaps between the beats are loud, so that wide beats alone do not count as noise.

| F1, 10 minutes of each recording | Present rule | Six variants | Version 1.0 |
|---|---|---|---|
| Muscle noise, 6 / 3 / 0 dB | 0.9559 / 0.9145 / 0.8606 | 0.9529 to 0.9558 / 0.9107 to 0.9144 / 0.8605 to 0.8612 | 0.9346 / 0.8811 / 0.8346 |
| Electrode noise, 6 / 3 / 0 dB | 0.9769 / 0.9504 / 0.9024 | 0.9765 to 0.9771 / 0.9473 to 0.9504 / 0.8995 to 0.9024 | 0.9736 / 0.9299 / 0.8728 |
| Clean | 0.9975 | 0.9975 | 0.9975 |

None is better by more than 0.0006, and most lose more than that in other cases. On the clean development signals every variant gives the same result as the present rule, so none of these recordings shows the fault of record 848, and there is nothing to learn the repair from. Choosing a variant because it helps record 848 would be tuning on the test. **The detector stays as it is, and N2 stays missed:** by 0.0011 in one of six cases, with an interval over the recordings of -0.0041 to +0.0011.

**The useful part is the rating.** In windows rated good at least 98 % of the beats are right even at -3 dB. But few windows are left: at 0 dB 31 % and 18 %. On clean signals 9 % of the windows are now thrown away, before 2 %.

**Which one to use:** `improved` for calm signals, `robust` when noise is likely. `improved` stays the default.

Limits of this test: both databases come from MIT and from the same time. The noise is recorded, but added by calculation. The time error is 18 ms with every detector, because the annotations of this database sit at another place of the beat.

## 5. What this shows and what it does not

| Statement | Support |
|---|---|
| The detector finds beats in recordings of other patients | 24 held-out records, 53,617 annotated beats |
| The detector finds beats in another database | 78 records, 184,068 annotated beats, F1 0.996 to 0.998 |
| It is better than half of the last maximum | on clean signals and up to 12 dB of noise. **Not in strong noise,** with either version |
| The quality rating warns when the result is unreliable | version 1.0 only partly (45 to 60 % of the windows at 0 dB rated good), version 1.1 yes (18 to 31 %, and the beats in them are right) |
| It works with a modern device, another electrode position or during sport | **not shown** |
| It can be used for a diagnosis or an alarm | **no.** Never tested, not intended |
