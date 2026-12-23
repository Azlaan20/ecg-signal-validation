# Method

One lead goes through two separate branches. The first is for display, the second for the beats.

```
samples → check of time and gaps ─┬─ high pass, notch, low pass ──────────────→ display
                                  ├─ linear-phase band pass → slope → energy → candidates → decision → R peaks → heart rate
                                  └─ quality rating per 2 s window
```

Everything except the zero-phase filter is **causal**: an output uses only samples that have already arrived. The result does not depend on the block size, and a test checks this.

## Sampling

The first protocol uses 360 Hz, the second 128 Hz. 100 to 2000 Hz are accepted, and all times are converted to samples. Other frequencies were tested with synthetic signals only. A file with uneven time stamps, repeated or missing samples is reported and put on an even grid.

## Display filter

| Stage | Type | Limit |
|---|---|---|
| Baseline wander | Butterworth high pass, order 2 | 0.5 Hz |
| Muscle noise | Butterworth low pass, order 2 | 40 Hz |
| Mains | notch, Q = 30 | 60 Hz, can be 50 Hz or off |

Calculated response at 360 Hz:

| Frequency | 0.05 Hz | 0.1 Hz | 0.5 Hz | 1 Hz | 5 to 10 Hz | 20 Hz | 40 Hz | 50 Hz | 60 Hz | 100 Hz |
|---|---|---|---|---|---|---|---|---|---|---|
| Gain | −40 dB | −28 dB | −3 dB | −0.3 dB | 0 dB | −0.2 dB | −3 dB | −5.7 dB | below −100 dB | −21 dB |

| Frequency | 0.5 Hz | 1 Hz | 2 Hz | 5 Hz | 10 to 30 Hz |
|---|---|---|---|---|---|
| Delay | 456 ms | 138 ms | 35 ms | 10 ms | 7 ms |

**The delay at low frequencies is a real distortion.** Slow parts of the signal, such as the ST segment, change their shape. This is one reason why the filtered curve must not be used for diagnosis.

**Zero-phase variant.** The same filter run forwards and backwards has no delay. It needs the future of the signal, so it is for offline display only. No result in this project uses it.

## QRS branch

1. **Band pass**, 8 to 20 Hz. FIR filter with 73 taps and a Hamming window. Its phase is linear, so every frequency is delayed by the same 36 samples (100 ms). −36 dB at 1 Hz, −5 dB at 8 and 20 Hz, below −50 dB from 30 Hz.
2. **Slope and energy.** Difference, square, mean over 0.1 s, root. A QRS complex gives one hump.
3. **Candidates.** A hump counts when nothing larger follows within 0.14 s, and when it is larger than 1 mV/s. The second rule keeps a flat line empty.
4. **Decision**, see below.
5. **R peak.** The largest absolute value of the band-passed signal within ±80 ms of the hump. All constant delays are subtracted.

| Detector | Decision |
|---|---|
| Baseline | larger than half of the maximum of the last 3 s, and 200 ms after the last beat |
| Improved | larger than 30 % of the way from the noise level to the signal level. Both levels follow the candidates with a weight of 1/8. 200 ms refractory period. Between 200 and 360 ms after a beat a candidate needs half the strength of the last beat, otherwise it counts as a T wave. After 1.66 mean RR intervals without a beat, the refused candidates are examined again |
| Robust (1.1) | in a calm signal like the improved one. In a noisy one a candidate must also reach half of the maximum of the last 3 s. The search back waits until the noise has passed, and the T wave check is left out |

**Calm or noisy?** Between two beats of a clean signal the energy is almost zero, so its median is small against its maximum. In noise it is not. The signal counts as noisy when the median of the last 3 s exceeds 13 % of the maximum. Only samples that have already arrived are used.

**Why the change.** In noise the limit of the improved detector sinks into the noise, and the search back turns noise into beats. Parts were switched off one after the other on the development patients, and the search back was the main cause.

The rules follow ideas of Pan and Tompkins [1]. The program was written for this project and is not a port of theirs.

**Small beats.** The noise level starts at half of the median candidate of the first 2 s. In a very clean signal the only candidates are beats, so it starts high and falls slowly. A single beat with less than about a third of the usual strength is then missed, even by the search back (tested with a synthetic signal).

## Delay of a decision

`decided − r` is the time between the R peak and the newest sample that the decision needed: 100 ms for the filter, about 50 ms for the energy window, and 140 ms for the wait. A beat from the search back arrives later, up to several seconds. Computing time comes on top and is reported separately.

## Missing samples

A gap of up to 0.03 s is bridged with a straight line. After a longer gap the detector starts anew and learns for 2 s. The beats of these 2 s are reported afterwards, together. No beat is ever reported inside a gap.

## Quality rating

Every 2 s: *unusable* for more than 10 % missing samples, a flat line or a clipped signal. *Noisy* if the typical size of the QRS band between the beats exceeds 12 % of its peak, or if the median of the slope, averaged over 0.1 s, exceeds 12 % of its maximum. The second rule is new in version 1.1 (`max_slope_ratio`), because the first one alone called about half of the windows at 0 dB good. The rating does not change the detection. It is a simple rule for engineering purposes, without a reference made by people.

## Matching

Pairs of detected and annotated beats within 150 ms, one to one, closest first. Sensitivity = TP/(TP+FN), positive predictive value = TP/(TP+FP), F1 = 2TP/(2TP+FN+FP).

## References

1. J. Pan, W. J. Tompkins, "A real-time QRS detection algorithm", IEEE Transactions on Biomedical Engineering 32(3), 1985, 230–236.
2. G. B. Moody, R. G. Mark, "The impact of the MIT-BIH Arrhythmia Database", IEEE Engineering in Medicine and Biology 20(3), 2001, 45–50, [doi:10.1109/51.932724](https://doi.org/10.1109/51.932724).
3. P. de Chazal, M. O'Dwyer, R. B. Reilly, "Automatic classification of heartbeats using ECG morphology and heartbeat interval features", IEEE Transactions on Biomedical Engineering 51(7), 2004, 1196–1206.
