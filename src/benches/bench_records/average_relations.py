import re
from pathlib import Path
from numpy._core.defchararray import count
from rsa_estimator.time.estimation_las import prime_count

_LINE_RE = re.compile(
    r"^\s*(\d+)M\s*-\s*(\d+)M\s*:\s*(\d+)\s*$"
)

def average_relations(path_file, bound, type='small'):
    triples = []
    with open(path_file, "r") as f:
        for line_number, line in enumerate(f):
            if not line.strip():
                continue

            match = _LINE_RE.fullmatch(line)
            if match is None:
                raise ValueError(
                    f"Invalid line {line_number}: {line.rstrip()!r}"
                )

            lower_millions, upper_millions, value = map(
                int, match.groups()
            )

            triples.append(
                (
                    lower_millions * 1_000_000,
                    upper_millions * 1_000_000,
                    value,
                )
            )

        if type == 'small':
            counter_primes = 0
            counter_rels = 0
            current_prime = 0
            idx = 0
            while current_prime < bound:
                counter_rels += triples[idx][2]
                counter_primes += prime_count(triples[idx][0], triples[idx][1])
                current_prime = triples[idx][1]
                idx += 1
        elif type == 'large':
            current_prime = 0
            idx = 0
            while current_prime < bound:
                current_prime = triples[idx][1]
                idx += 1
            counter_primes = 0
            counter_rels = 0
            while idx < len(triples):
                counter_rels += triples[idx][2]
                counter_primes += prime_count(triples[idx][0], triples[idx][1])
                idx += 1
        return counter_rels / counter_primes


def print_average_relations_records():
    path_file_rsa240 = Path("/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/benches/bench_records/reference_polynomials/rsa240-rel_count")
    path_file_rsa250 = Path("/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/benches/bench_records/reference_polynomials/rsa250-rel_count")

    bound_rsa240 = 2.1e9
    bound_rsa250 = 4.0e9

    print("RSA-240:")

    print("\t small:")
    print(average_relations(path_file_rsa240, bound_rsa240, type='small'))

    print("\t large:")
    print(average_relations(path_file_rsa240, bound_rsa240, type='large'))

    print("RSA-250:")

    print("\t small:")
    print(average_relations(path_file_rsa250, bound_rsa250, type='small'))

    print("\t large:")
    print(average_relations(path_file_rsa250, bound_rsa250, type='large'))
