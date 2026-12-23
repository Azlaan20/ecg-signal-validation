# ECG filtering and beat detection

[![CI](https://github.com/Azlaan20/ecg-signal-validation/actions/workflows/ci.yml/badge.svg)](https://github.com/Azlaan20/ecg-signal-validation/actions/workflows/ci.yml)

A Python program that takes ECG samples block by block, removes baseline wander, muscle and mains noise, finds the heartbeats and calculates the heart rate. Three beat detectors are compared with the beats that cardiologists marked in public recordings.

> **For engineering evaluation and education, not for diagnosis.** It is not a medical device and was never connected to a person.

**[Open the replay in the browser](https://azlaan20.github.io/ecg-signal-validation/)** (recorded signals, not a live monitor) · [Results](docs/RESULTS.md) · [Method](docs/METHODOLOGY.md)

<p align="center"><img src="docs/replay.webp" width="760" alt="Raw and filtered ECG of a public recording with detected beats and the reference annotations"></p>

*Data: MIT-BIH Arrhythmia Database, Moody and Mark, ODC-By 1.0.*

## At a glance

| | |
|---|---|
| **Goal** | Clean noisy ECG signals and find the heartbeats in them |
| **My role** | Solo project, developed with AI-assisted programming tools |
| **Result** | 99.9 % of 53,617 heartbeats found in recordings of 24 patients held back for the test. In strong noise a simple detector is as good or better |
| **What I learned** | Filters that work live and only see past samples |
| **Technology stack** | Python, NumPy, SciPy, GitHub Actions |

## Results

Code, settings and limits were fixed before each test, and each was scored once: [first test](docs/PROTOCOL.md), 24 patients, **11 of 11 limits met.** [Second test](docs/PROTOCOL_V2.md) with strong noise, 78 recordings of another database, **9 of 10 met.**

| Clean recordings, 53,617 beats | Simple baseline | **Improved detector** |
|---|---|---|
| Sensitivity: share of beats found | 97.8 % | **99.9 %** |
| Positive predictive value: share of right detections | **99.9 %** | 99.8 % |
| F1 (95 % interval) | 0.988 (0.978 to 0.996) | **0.998** (0.997 to 0.999) |
| Mean error of the heart rate | 0.51 /min | **0.18 /min** |
| Time until a beat is decided, median | 0.29 s | 0.29 s |

| Recorded noise added, F1 | Baseline | Improved |
|---|---|---|
| muscle noise, 12 dB | 0.987 | **0.995** |
| muscle noise, 6 dB | **0.975** | 0.969 |
| muscle noise, 0 dB | **0.906** | 0.874 |
| electrode noise, 0 dB | **0.894** | 0.853 |
| mains hum | 0.988 | **0.997** |
| gaps in the recording | 0.987 | **0.997** |

**In strong noise the improved detector is worse than the simple one.** It looks harder for beats and then finds beats that do not exist. Version 1.1 adds a robust detector for this case:

<p align="center"><img src="docs/figures/noise_cases.png" width="760" alt="F1 of three detectors against the strength of muscle and electrode noise"></p>

| Second test, 78 recordings, F1 | Baseline | Improved (1.0) | **Robust (1.1)** |
|---|---|---|---|
| clean, 184,068 beats | 0.993 | **0.998** | 0.996 |
| muscle noise, 0 dB | **0.928** | 0.903 | 0.925 |
| electrode noise, 0 dB | 0.970 | 0.954 | **0.971** |
| windows at 0 dB rated good, muscle and electrode | | 60 %, 54 % | 31 %, 18 % |

**It repairs the weakness but does not beat the simple detector in noise.** The missed limit: at 6 dB of electrode noise it is 0.001 worse than version 1.0, because of one patient. The quality rating now throws most noisy windows away, and in the rest 99 % of the beats are right. All cases: [results](docs/RESULTS.md), errors: [evaluation](docs/EVALUATION.md).

## What it does

| Step | |
|---|---|
| Input | WFDB records or NumPy arrays, checks of sampling rate and time stamps, repeated and missing samples |
| Display filter | high pass 0.5 Hz, notch 60 Hz (50 Hz possible), low pass 40 Hz. Everything can be changed |
| Beats | band pass with linear phase, slope, energy, then a decision. Baseline, improved and robust version |
| Gaps | up to 0.03 s bridged, after longer ones the detector learns anew |
| Output | R peaks, heart rate, quality rating every 2 s, delay of every decision, as JSON |

The chain is **causal**: a result uses only samples that have already arrived, and the block size does not change it. A zero-phase filter is included for offline display and marked as such.

## Try it

```
git clone https://github.com/Azlaan20/ecg-signal-validation
cd ecg-signal-validation
pip install -r requirements-lock.txt && pip install --no-deps -e .
pytest -q                          # 56 tests
python scripts/replay.py           # one recorded minute, no download
```

The complete evaluation needs about 200 MB of public data: [reproducibility](docs/REPRODUCIBILITY.md).

## Limitations

- In strong noise (6 dB and below) no version is better than the simple detector. At 0 dB there are about 16 errors per 100 beats with muscle noise and 6 with electrode noise.
- The robust detector misses a fifth of the beats of one patient whose signal always counts as noisy. The improved one stays the default.
- The stricter quality rating also throws away 9 % of the clean windows.
- A single beat with less than about a third of the usual strength is missed.
- The filtered curve changes slow parts such as the ST segment.
- One lead at a time. It finds beats and does not name their type.
- The database is famous and its difficult records are described in the literature, so the held-out half is not unseen in the strict sense.
- No ECG hardware was used. The computing time leaves out acquisition, so it is no real-time claim.
- No independent person has reviewed it.

## Background

This is a new software project. It shares no code, data or hardware with the author's earlier ECG work: a [preprint on ECG classification](https://arxiv.org/abs/2310.13965) from 2023 and a Holter monitor built by a team of four in 2025. Those two were separate projects as well.

Developed with AI-assisted programming tools. Code: [MIT](LICENSE). Data: [sources and licences](docs/DATASET.md).
