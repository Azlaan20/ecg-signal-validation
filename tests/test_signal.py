import numpy as np
import pytest
from scipy import signal

from ecgval import Config, QRSDetector, Replay, StreamProcessor
from ecgval.checks import check_sampling, to_grid
from ecgval.evaluate import bootstrap, heart_rate_error, match, rates, scored
from ecgval.filters import CausalFIR, CausalSOS, display_sos, qrs_fir, zero_phase
from ecgval.quality import NOISY, UNUSABLE
from ecgval.stream import BoundedBuffer, process
from ecgval.synthetic import synthetic_ecg

CFG = Config()
FS = 360


@pytest.fixture(scope="module")
def ecg():
    return synthetic_ecg(FS, 60)


def found(x, cfg=CFG, block=36, detector="improved"):
    return np.array([b.r for b in process(cfg, x, block, detector).beats], dtype=int)


def f1(r, d, after=2.5, tolerance=0.05):
    m = match(r[r > after * FS], d[d > after * FS], round(tolerance * FS))
    return rates(len(m.pairs), len(m.missed), len(m.false))["f1"]


# --- sampling and time stamps


def test_correct_sampling_is_accepted():
    t = np.arange(1000) / FS + np.random.default_rng(0).uniform(-3e-4, 3e-4, 1000)
    report = check_sampling(t, FS)
    assert report.ok and report.measured_fs == pytest.approx(FS, rel=0.01) and not report.gaps


def test_wrong_sampling_frequency_is_refused():
    t = np.arange(1000) / 250
    report = check_sampling(t, FS)
    assert not report.ok and "250.0 Hz instead of 360 Hz" in report.problems[0]
    with pytest.raises(ValueError, match="instead of 360 Hz"):
        to_grid(t, np.zeros(1000), FS)


def test_gaps_and_missing_samples_are_counted_and_marked():
    keep = np.r_[0:300, 372:700, 703:1000]
    t, x = np.arange(1000)[keep] / FS, np.arange(1000.0)[keep]
    report = check_sampling(t, FS)
    assert len(report.gaps) == 2 and report.missing_samples == 72 + 3
    grid = to_grid(t, x, FS)
    assert len(grid) == 1000 and np.isnan(grid).sum() == 75 and grid[999] == 999


def test_duplicate_and_reversed_time_stamps():
    t = np.arange(100) / FS
    doubled = np.sort(np.r_[t, t[40]])
    assert check_sampling(doubled, FS).duplicates == 1
    assert len(to_grid(doubled, np.zeros(101), FS)) == 100
    swapped = t.copy()
    swapped[[50, 51]] = swapped[[51, 50]]
    assert check_sampling(swapped, FS).backwards == 1
    with pytest.raises(ValueError, match="backwards"):
        to_grid(swapped, np.zeros(100), FS)


def test_unusable_time_stamps():
    assert not check_sampling(np.array([0.0]), FS).ok
    assert not check_sampling(np.array([0.0, np.nan, 1.0]), FS).ok
    with pytest.raises(ValueError, match="limit"):
        to_grid(np.r_[np.arange(10) / FS, 1e6], np.zeros(11), FS)
    with pytest.raises(ValueError, match="same length"):
        to_grid(np.zeros(3), np.zeros(4), FS)
    assert len(to_grid(np.zeros(0), np.zeros(0), FS)) == 0


@pytest.mark.parametrize(
    "bad", [{"fs": 50}, {"highpass_hz": 50}, {"band_hz": (20, 5)}, {"mains_hz": 200}, {"buffer_s": 1}]
)
def test_impossible_parameters_are_refused(bad):
    with pytest.raises(ValueError):
        Config(**bad)


def test_unknown_parameter_in_a_file(tmp_path):
    (tmp_path / "c.json").write_text('{"treshold": 0.3}')
    with pytest.raises(ValueError, match="treshold"):
        Config.load(tmp_path / "c.json")


# --- filters


def gain_db(hz):
    return 20 * np.log10(np.abs(signal.sosfreqz(display_sos(CFG), [hz], fs=FS)[1][0]) + 1e-12)


def test_frequency_response_of_the_display_filter():
    assert gain_db(0.05) < -35  # breathing and electrode drift
    assert gain_db(60) < -40  # mains
    assert gain_db(100) < -15  # muscle noise
    for hz in (2, 5, 10, 20):
        assert abs(gain_db(hz)) < 1.0


def test_baseline_drift_and_mains_are_removed(ecg):
    x, _ = ecg
    t = np.arange(len(x)) / FS
    clean = CausalSOS(display_sos(CFG))(x)
    y = CausalSOS(display_sos(CFG))(x + 2 * np.sin(2 * np.pi * 0.05 * t) + 0.5 * np.sin(2 * np.pi * 60 * t))
    assert np.std((y - clean)[10 * FS :]) < 0.04


def test_qrs_band_pass_has_the_same_delay_at_every_frequency():
    f = CausalFIR(qrs_fir(CFG))
    _, delay = signal.group_delay((f.taps, 1.0), w=[6, 10, 15, 19], fs=FS)
    assert np.allclose(delay, f.delay, atol=1e-6)
    impulse = np.zeros(400)
    impulse[100] = 1
    assert np.argmax(np.abs(f(np.r_[np.zeros(1), impulse]))) == 101 + f.delay


def test_zero_phase_filter_is_not_causal_and_the_streaming_filter_is():
    step = np.zeros(2000)
    step[1000:] = 1
    assert np.abs(zero_phase(CFG, step)[900:1000]).max() > 0.01
    assert np.abs(CausalSOS(display_sos(CFG))(step)[:1000]).max() == 0


def test_filters_give_the_same_result_for_any_block_size(ecg):
    x = ecg[0][:3000]
    for make in (lambda: CausalSOS(display_sos(CFG)), lambda: CausalFIR(qrs_fir(CFG))):
        whole, part = make(), make()
        assert np.allclose(whole(x), np.concatenate([part(x[a : a + 7]) for a in range(0, 3000, 7)]), atol=1e-12)


# --- detection


def test_peaks_are_found_at_the_right_place(ecg):
    x, r = ecg
    d = found(x)
    m = match(r[2:], d, 18)
    assert not m.missed and len(d) == len(r)
    assert np.abs([d[j] - r[2:][i] for i, j in m.pairs]).max() <= 2  # 6 ms


@pytest.mark.parametrize("fs", [200, 250, 500, 1000])
def test_other_sampling_frequencies(fs):
    x, r = synthetic_ecg(fs, 30, 80)
    d = found(x, Config(fs=fs))
    m = match(r, d, round(0.02 * fs))
    assert not m.missed and not m.false


@pytest.mark.parametrize("bpm", [35, 180])
def test_slow_and_fast_rhythms(bpm):
    x, r = synthetic_ecg(FS, 60, bpm)
    assert f1(r, found(x)) == 1.0


def test_high_t_waves_are_not_counted_as_beats(ecg):
    x, r = ecg
    t = np.arange(len(x)) / FS
    high = x + sum(1.2 * np.exp(-0.5 * ((t - p / FS - 0.26) / 0.04) ** 2) for p in r)
    assert f1(r, found(high)) > 0.99


def test_refractory_period(ecg):
    x, _ = ecg
    d = found(x + 0.4 * np.random.default_rng(1).standard_normal(len(x)))
    assert np.diff(d).min() > (CFG.refractory_s - 0.09) * FS


def test_high_frequency_noise(ecg):
    x, r = ecg
    noise = signal.sosfilt(
        signal.butter(4, 30, "highpass", fs=FS, output="sos"), np.random.default_rng(2).standard_normal(len(x))
    )
    assert f1(r, found(x + 0.4 * noise)) > 0.97


def test_a_smaller_beat_is_found_by_the_search_back():
    x, r = synthetic_ecg(FS, 40, 75, jitter=0)
    k = r[25]
    x[k - 80 : k + 60] *= 0.4  # below about 0.3 it is missed, see docs/METHODOLOGY.md
    beats = process(CFG, x).beats
    late = [b for b in beats if abs(b.r - k) < 18]
    assert len(late) == 1 and late[0].how == "search back"
    assert late[0].decided - late[0].r > 0.3 * FS  # it costs time, and that is reported


def test_one_large_artefact_does_not_blind_the_detector(ecg):
    x, r = ecg
    y = x.copy()
    y[9000:9010] += 40
    after = r[r > 9000 + 3 * FS]
    assert f1(after, found(y)[found(y) > 9000 + 3 * FS], after=0) > 0.98


@pytest.mark.parametrize("detector", ["improved", "baseline", "robust"])
def test_decisions_do_not_depend_on_the_block_size(ecg, detector):
    x = ecg[0][: 20 * FS].copy()
    x += 0.15 * np.random.default_rng(3).standard_normal(len(x))
    x[4000:4600] = np.nan
    x[6000:6005] = np.nan
    results = [process(CFG, x, block, detector).beats for block in (1, 36, 1000, len(x))]
    keys = [[(b.r, b.decided, b.how) for b in beats] for beats in results]
    assert keys[0] and all(k == keys[0] for k in keys)


def test_no_decision_uses_samples_from_the_future(ecg):
    """Cut the recording right after a decision: the beat must already be there."""
    x, _ = ecg
    for b in process(CFG, x).beats[3:12]:
        assert b.r in found(x[: b.decided + 1], block=50)


# --- missing data, flat lines, noise


def test_flat_line_and_empty_input():
    res = process(CFG, np.full(3600, 0.7))
    assert not res.beats and {q.label for q in res.quality} == {UNUSABLE}
    assert res.heart_rate[-1][1] is None
    empty = process(CFG, np.zeros(0))
    assert not empty.beats and not empty.quality


def test_noise_only_is_not_called_good():
    res = process(CFG, 0.3 * np.random.default_rng(4).standard_normal(30 * FS))
    labels = [q.label for q in res.quality]
    assert labels.count(NOISY) + labels.count(UNUSABLE) > 0.8 * len(labels)


def test_clipped_signal_is_marked(ecg):
    x = np.clip(ecg[0][: 10 * FS] * 20, -5, 5)
    assert "clipped" in process(CFG, x).quality[1].reasons


def test_short_gap_is_bridged_and_long_gap_interrupts(ecg):
    x, r = ecg
    y = x.copy()
    y[5000:5008] = np.nan
    short = process(CFG, y)
    assert short.bridged == 8 and short.interruptions == 0 and f1(r, np.array([b.r for b in short.beats])) == 1.0
    y[9000 : 9000 + 5 * FS] = np.nan
    long = process(CFG, y)
    d = np.array([b.r for b in long.beats])
    assert long.interruptions == 1
    assert not ((d >= 9000) & (d < 9000 + 5 * FS)).any()
    rest = r > 9000 + 5 * FS + CFG.learning_s * FS
    assert not match(r[rest], d, 18).missed
    assert any(q.label == UNUSABLE and "missing samples" in q.reasons for q in long.quality)


def test_heart_rate_is_unknown_after_a_gap(ecg):
    p = StreamProcessor(CFG)
    assert p.push(ecg[0][: 20 * FS]).heart_rate == pytest.approx(70, abs=3)
    assert p.push(np.full(5 * FS, np.nan)).heart_rate is None
    assert p.push(ecg[0][20 * FS : 40 * FS]).heart_rate == pytest.approx(70, abs=3)


def test_infinite_values_count_as_missing_and_nothing_breaks(ecg):
    x = ecg[0][: 20 * FS].copy()
    x[3000] = np.inf
    x[3001] = -np.inf
    res = process(CFG, x)
    assert res.bridged == 2 and np.isfinite(res.filtered[~np.isnan(res.filtered)]).all()
    with pytest.raises(ValueError, match="finite"):
        QRSDetector(CFG).push(np.array([np.nan]))
    with pytest.raises(ValueError, match="one lead"):
        StreamProcessor(CFG).push(np.zeros((5, 2)))


def test_long_recording_stays_stable_and_memory_bounded(ecg):
    p = StreamProcessor(CFG)
    x = np.tile(ecg[0], 10) + 100.0  # large constant offset
    last = None
    for part in Replay(x, 360):
        last = p.push(part)
    assert last is not None and np.abs(last.filtered).max() < 3
    assert len(p.detector.feature) <= CFG.samples(CFG.buffer_s) and len(p._raw) < CFG.samples(CFG.quality_window_s)


# --- buffer


def test_buffer_overflow_keeps_the_time_axis():
    b = BoundedBuffer(100)
    b.put(np.arange(80.0))
    b.put(np.arange(80.0, 160.0))
    assert b.lost == 60 and len(b) == 100
    out = np.concatenate([b.get(50), b.get(200)])
    assert len(out) == 160 and np.isnan(out[:60]).all() and out[60] == 60 and out[-1] == 159
    with pytest.raises(ValueError):
        BoundedBuffer(0)
    with pytest.raises(ValueError):
        Replay(np.zeros(3), 0)


def test_overflow_is_seen_as_a_gap_by_the_detector(ecg):
    x, r = ecg
    b, p, beats = BoundedBuffer(2 * FS), StreamProcessor(CFG), []
    for k, part in enumerate(Replay(x, 180)):
        b.put(part)
        if not 40 <= k < 50:  # the consumer sleeps for 5 s
            beats += p.push(b.get(len(b) + b.lost)).beats
    assert b.lost > 0 and p.interruptions == 1
    late = r[r > 32 * FS]
    assert not match(late, np.array([x.r for x in beats]), 18).missed


# --- evaluation


def test_matching_is_one_to_one_and_prefers_the_closest():
    m = match(np.array([100, 200, 300]), np.array([95, 102, 210, 400]), 15)
    assert m.pairs == [(0, 1), (1, 2)] and m.missed == [2] and m.false == [0, 3]
    assert match(np.zeros(0), np.array([5]), 3).false == [0]


def test_rates_and_excluded_parts():
    r = rates(90, 10, 30)
    assert r["sensitivity"] == 0.9 and r["ppv"] == 0.75 and r["f1"] == pytest.approx(180 / 220)
    assert np.isnan(rates(0, 0, 0)["f1"])
    assert scored(np.array([10, 400, 600, 900]), 100, 800, 1.0, [(550, 650)]).tolist() == [False, True, False, False]


def test_heart_rate_error_in_beats_per_minute():
    ref = np.arange(0, 36000, 360)
    assert np.allclose(heart_rate_error(ref, ref, 360, 36000), 0)
    assert np.allclose(heart_rate_error(ref, ref[::2], 360, 36000), -30)
    assert np.isnan(heart_rate_error(ref, np.zeros(0, int), 360, 36000)).all()


def test_bootstrap_contains_the_pooled_value():
    lo, hi = bootstrap([(100, 1, 0), (90, 10, 5), (95, 3, 1)], "sensitivity")
    assert lo < 285 / 299 < hi


# --- strong noise


def noisy_ecg(ecg, level: float, seed: int = 5) -> np.ndarray:
    """Noise in the band of the QRS complex, which no filter can remove."""
    x = ecg[0].copy()
    white = np.random.default_rng(seed).standard_normal(len(x) + 400)
    band = np.convolve(white, qrs_fir(CFG), "same")[200 : 200 + len(x)]
    return x + level * band / band.std()


def test_robust_detector_equals_the_improved_one_on_a_clean_signal(ecg):
    a, b = (process(CFG, ecg[0], detector=d).beats for d in ("improved", "robust"))
    assert [x.r for x in a] == [x.r for x in b]
    assert not any(x.noisy for x in b)


def test_robust_detector_invents_fewer_beats_in_strong_noise(ecg):
    x, truth = noisy_ecg(ecg, 0.25), ecg[1]
    beats = {d: process(CFG, x, detector=d).beats for d in ("improved", "robust")}
    false = {d: len(match(truth, np.array([b.r for b in v]), 54).false) for d, v in beats.items()}
    assert false["robust"] < false["improved"]
    assert any(b.noisy for b in beats["robust"])


def test_robust_detector_recovers_after_noise(ecg):
    x, truth = ecg[0].copy(), ecg[1]
    n = 10 * FS
    x[n : 2 * n] = noisy_ecg(ecg, 0.6)[n : 2 * n]
    beats = np.array([b.r for b in process(CFG, x, detector="robust").beats])
    late = truth[truth > 2 * n + 2 * FS]
    m = match(late, beats[beats > 2 * n + 2 * FS], 54)
    assert not m.missed and not m.false


def test_slope_ratio_flags_noise_that_the_first_measure_misses(ecg):
    new = Config(fs=FS, max_slope_ratio=0.12)
    share = {}
    for name, x in {"clean": ecg[0], "noisy": noisy_ecg(ecg, 0.2)}.items():
        share[name] = [np.mean([q.label == "noisy" for q in process(c, x).quality[1:]]) for c in (CFG, new)]
    assert share["clean"] == [0, 0]
    assert share["noisy"][1] >= share["noisy"][0] and share["noisy"][1] > 0.8


@pytest.mark.parametrize("detector", ["improved", "baseline", "robust"])
def test_beats_come_in_order_and_never_twice(ecg, detector):
    r = [b.r for b in process(CFG, noisy_ecg(ecg, 0.4), detector=detector).beats]
    assert all(b - a > 0.1 * FS for a, b in zip(r, r[1:]))
