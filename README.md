# ECG filtering and beat detection

[![CI](https://github.com/Azlaan20/ecg-signal-validation/actions/workflows/ci.yml/badge.svg)](https://github.com/Azlaan20/ecg-signal-validation/actions/workflows/ci.yml)

A Python program that takes ECG samples block by block, removes baseline wander, muscle and mains noise, finds the heartbeats and calculates the heart rate. Two beat detectors are compared with the beats that cardiologists marked in public recordings.

> **For engineering evaluation and education, not for diagnosis.** It is not a medical device and was never connected to a person.

**[Open the replay in the browser](https://azlaan20.github.io/ecg-signal-validation/)** (recorded signals, not a live monitor) · [Results](docs/RESULTS.md) · [Method](docs/METHODOLOGY.md)

<p align="center"><img src="docs/replay.webp" width="760" alt="Raw and filtered ECG of a public recording with detected beats and the reference annotations"></p>

*Data: MIT-BIH Arrhythmia Database, Moody and Mark, ODC-By 1.0.*

## Results

Code, settings and eleven limits were [fixed before the test](docs/PROTOCOL.md). The held-out records of 24 patients were scored once: **11 of 11 limits met.**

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

**In strong noise the improved detector is worse than the simple one.** It looks harder for beats and then finds beats that do not exist. All cases and every record: [results](docs/RESULTS.md), errors: [evaluation](docs/EVALUATION.md).

## What it does

| Step | |
|---|---|
| Input | WFDB records or NumPy arrays, checks of sampling rate and time stamps, repeated and missing samples |
| Display filter | high pass 0.5 Hz, notch 60 Hz (50 Hz possible), low pass 40 Hz. Everything can be changed |
| Beats | band pass with linear phase, slope, energy, then a decision. Baseline and improved version |
| Gaps | up to 0.03 s bridged, after longer ones the detector learns anew |
| Output | R peaks, heart rate, quality rating every 2 s, delay of every decision, as JSON |

The chain is **causal**: a result uses only samples that have already arrived, and the block size does not change it. A zero-phase filter is included for offline display and marked as such.

## Try it

```
git clone https://github.com/Azlaan20/ecg-signal-validation
cd ecg-signal-validation
pip install -r requirements-lock.txt && pip install --no-deps -e .
pytest -q                          # 48 tests
python scripts/replay.py           # one recorded minute, no download
```

The complete evaluation needs about 150 MB of public data: [reproducibility](docs/REPRODUCIBILITY.md).

## Limitations

- In strong noise (6 dB and below) the simple detector is better, and the quality rating still calls about half of the windows at 0 dB good.
- A single beat with less than about a third of the usual strength is missed.
- The filtered curve changes slow parts such as the ST segment.
- One lead at a time. It finds beats and does not name their type.
- The database is famous and its difficult records are described in the literature, so the held-out half is not unseen in the strict sense.
- No ECG hardware was used. The computing time leaves out acquisition, so it is no real-time claim.
- No independent person has reviewed it.

## Background

This is a new software project. It shares no code, data or hardware with the author's earlier ECG work: a [preprint on ECG classification](https://arxiv.org/abs/2310.13965) from 2023 and a Holter monitor built by a team of four in 2025. Those two were separate projects as well.

Developed with AI-assisted programming tools. Code: [MIT](LICENSE). Data: [sources and licences](docs/DATASET.md).
