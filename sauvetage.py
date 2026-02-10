import pathlib

from parsing_logs.load_csv import load_polyselect_csv
from parsing_logs.parse_polyselect import (
    parse_log_polyselect,
    reexport_logs,
    write_csv_polyselect,
)
from parsing_logs.parse_ropt import (
    parse_log_ropt,
    write_csv_ropt,
)


def sauvetage_1():
    d = 5
    for num_digits in range(30, 321):
        path_root = f"/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/data/experiment_with_parameters_cado_NFS/degree_{d}/{num_digits}_digits/"
        path_log_original = path_root + "polyselect.log.original"
        path_log_abridged = path_root + "polyselect.log"
        path_csv_polyselect = path_root + "polyselect.log.csv"
        path_csv_ropt = path_root + "polyselect_ropt.log.csv"
        if pathlib.Path(path_log_original).exists():
            print(num_digits)
            # 1. Retrieve the hashs of the selected records
            hashs = load_polyselect_csv(path_csv_ropt)["hash"]

            # 2. parse the polyselect original
            _, records_original = parse_log_polyselect(path_log_original)

            records_filtered = {}
            for idx, record in records_original.items():
                if record.hash in hashs.values:
                    records_filtered[idx] = record
            print(len(records_filtered))

            # 3. rewrite the filtered logs iin in polyselect.log
            reexport_logs(records_filtered, path_log_abridged)

            # 4. regenerer un csv
            write_csv_polyselect(path_csv_polyselect, d, records_filtered)


def sauvetage_2():
    for d in [4, 5, 6]:
        for num_digits in range(30, 321):
            path_root = f"/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/data/experiment_with_parameters_cado_NFS/degree_{d}/{num_digits}_digits/"
            path_log_original = path_root + "polyselect.log.original"
            path_log_abridged = path_root + "polyselect.log"
            path_csv_polyselect = path_root + "polyselect.log.csv"
            path_csv_ropt = path_root + "polyselect_ropt.log.csv"

            if pathlib.Path(path_log_abridged).exists():
                _, records = parse_log_polyselect(path_log_abridged)

                write_csv_polyselect(path_csv_polyselect, d, records)


def sauvetage_3():
    d = 4
    for num_digits in range(30, 321):
        path_root = f"/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/data/experiment_with_parameters_cado_NFS/degree_{d}/{num_digits}_digits/"
        path_log_original = path_root + "polyselect.log.original"
        path_log_abridged = path_root + "polyselect.log"
        path_csv_polyselect = path_root + "polyselect.log.csv"
        path_log_ropt = path_root + "polyselect_ropt.log"
        path_csv_ropt = path_root + "polyselect_ropt.log.csv"

        if pathlib.Path(path_log_ropt).exists():
            print(num_digits)
            _, records = parse_log_ropt(path_log_ropt)

            write_csv_ropt(path_csv_ropt, d, records)


if __name__ == "__main__":
    sauvetage_2()
