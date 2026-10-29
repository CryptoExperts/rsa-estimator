from collections import Counter
from pathlib import Path

import pytest

from rsa_estimator.polynomial_generation import crt


@pytest.fixture
def generation(monkeypatch):
    state = {"paths": [], "raw": [], "leveled": [], "linear": []}

    def configure(
        path_ids=(0,), raw_count=1, leveled_count=1, linear_count=1, empty_paths=()
    ):
        def paths(*_):
            for identifier in path_ids:
                state["paths"].append(identifier)
                yield [identifier], 0
            # Catch requesting another path after satisfying n_paths.
            raise AssertionError("Requested a path after the productive-path limit")

        def raw(path, *_):
            identifier = path[0]
            if identifier in empty_paths:
                return
            for index in range(raw_count):
                state["raw"].append((identifier, index))
                yield [1, 1, 2]

        def leveled(*_):
            for index in range(leveled_count):
                state["leveled"].append(index)
                yield (1, [1, 1], 1)

        def linear(*_):
            for index in range(linear_count):
                state["linear"].append(index)
                yield [index + 1, 1]

        for name, replacement in {
            "projective_alpha": lambda *_: 0,
            "knapsack_primes": lambda *_: ([2], 2),
            "all_paths": paths,
            "gen_candidate_polynomials": raw,
            "level_coeffs_low_degree": leveled,
            "compute_alpha_beyond_bound": lambda *_: 0,
            "generate_linear_polynomial": linear,
            "linear_resultant_in_Z": lambda *_: 101,
        }.items():
            monkeypatch.setattr(crt, name, replacement)
        return state

    return configure


def generate(n_paths, cap):
    return list(
        crt.gen_candidate_polynomials_main(
            degree=2,
            target_alpha=0,
            target_lognorm=1,
            g_coeffs=[1, 1],
            precomputed_coeffs=[2],
            skew=1,
            original_low_degree_coeffs=[1, 1],
            n_paths=n_paths,
            n_max_candidates_per_path=cap,
            alpha_tolerance=1,
            bound_p=3,
        )
    )


def test_cap_stops_nested_generators_without_fetching_more_candidates(generation):
    state = generation(raw_count=3, leveled_count=3, linear_count=3)
    assert len(generate(1, 5)) == 5
    assert state["raw"] == [(0, 0)]
    assert state["leveled"] == [0, 1]
    assert state["linear"] == [0, 1, 2, 0, 1]
    assert state["paths"] == [0]


def test_keeps_exploring_same_path_after_first_success(generation):
    state = generation(raw_count=8)
    assert len(generate(1, 5)) == 5
    assert state["raw"] == [(0, i) for i in range(5)]


def test_counts_productive_paths_once_and_resets_cap(generation):
    state = generation(path_ids=(0, 1, 2), empty_paths=(0,), raw_count=8)
    assert len(generate(2, 3)) == 6
    assert state["paths"] == [0, 1, 2]
    assert Counter(path for path, _ in state["raw"]) == {1: 3, 2: 3}


def test_path_can_finish_below_cap_when_candidates_exhausted(generation):
    state = generation(raw_count=2)
    assert len(generate(1, 5)) == 2
    assert len(state["raw"]) == 2


@pytest.mark.parametrize("n_paths,cap", [(0, 5), (2, 0), (-1, 2), (True, 5), (1, 1.5)])
def test_invalid_limits_fail_before_searching(n_paths, cap):
    with pytest.raises(ValueError, match="must be a positive integer"):
        generate(n_paths, cap)


def test_saves_only_highest_murphy_e_winner_per_path(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from rsa_estimator.pipeline import forging

    class Polynomial:
        def __init__(self, name, value):
            self.name = name
            self.value = value
            self.stats = None
            self.calls = 0

        def compute_score(self):
            self.calls += 1
            self.stats = SimpleNamespace(MurphyE=self.value)

        def to_string(self):
            return self.name + "\n"

        def export_to_file(self, path, header=""):
            path.write_text(self.name)

    entries = [
        (0, Polynomial("a", 1)),
        (0, Polynomial("b", 4)),
        (0, Polynomial("c", 2)),
        (1, Polynomial("d", 3)),
        (1, Polynomial("e", 3)),
    ]
    stream = [
        {
            "polynomial": polynomial,
            "target_alpha": -8,
            "alpha_beyond": 0,
            "signs": [1, 1],
            "resultant": 101,
            "path_id": path,
            "path_primes": [2, 3],
            "path_roots": [0, path],
            "path_alpha": -8,
        }
        for path, polynomial in entries
    ]
    monkeypatch.setattr(crt, "gen_candidate_polynomials_main", lambda *_: iter(stream))
    monkeypatch.setattr(
        crt.galois, "trial_division", lambda *_args, **_kwargs: ([], [], 101)
    )
    count = crt.forge_polynomial(
        2, -8, 10, [1, 1], [2], 1, [1, 1], str(tmp_path), 2, 50, 0.1, 3, None
    )
    assert count == 2
    files = sorted(tmp_path.glob("*/forged.poly"))
    assert len(files) == 2
    assert "\nb\n" in files[0].read_text()
    assert "\nd\n" in files[1].read_text()  # First wins equal-score ties.
    assert all(polynomial.calls == 1 for _, polynomial in entries)
    metadata = json.loads((tmp_path / "0/path.json").read_text())
    assert metadata["n_candidates_tested"] == 3
    assert metadata["winner_candidate_index"] == 1
    assert metadata["path_roots"] == [0, 0]
    assert metadata["MurphyE"] == 4

    winners = {"0": entries[1][1], "1": entries[3][1]}
    monkeypatch.setattr(
        forging, "import_from_cado_file", lambda path: winners[Path(path).parent.name]
    )
    selected = tmp_path / "selected.poly"
    forging.find_and_store_best_candidate(str(tmp_path), count, 2.9, selected)
    assert selected.read_text() == "d"  # Closest reference score, among winners.
    forging.find_and_store_best_candidate(str(tmp_path), count, None, selected)
    assert selected.read_text() == "b"  # Highest score when no reference exists.


def test_path_metadata_matches_candidate_bound(generation):
    generation(path_ids=(0, 1), raw_count=8)
    output = generate(2, 3)
    assert [entry["path_id"] for entry in output] == [0, 0, 0, 1, 1, 1]
    assert [entry["path_roots"] for entry in output] == [[0]] * 3 + [[1]] * 3
    assert all(entry["path_primes"] == [2] for entry in output)
