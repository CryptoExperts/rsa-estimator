"""Submit estimation, baseline, or combined comparison jobs to Grid'5000."""

import argparse
import getpass
import json
import shlex
import sys

import requests

PROSPECTIVE_MIN_DIGITS = 280


def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("num_digits", type=positive_int)
    parser.add_argument(
        "--workflow",
        choices=("estimation", "baseline", "comparison"),
        required=True,
        help="comparison runs estimation and baseline, then compares their reports",
    )
    parser.add_argument(
        "--mode",
        choices=("sizes", "timings", "all"),
        required=True,
        help="sizes: duplicate removal, filtering, and linalg; timings: benchmark saved polynomials (all saved candidates) and regenerate reports; all: sizes followed by timings",
    )
    parser.add_argument("--cluster", choices=("grdix", "grvingt"), required=True)
    parser.add_argument(
        "--n-candidates",
        type=positive_int,
        default=1,
        help="Number of forged candidates (estimation or comparison workflow, sizes or all mode)",
    )
    parser.add_argument(
        "--candidate-ranking",
        choices=("reference", "highest"),
        default=None,
        help="Ranking for multi-candidate runs (highest for prospective runs; reference otherwise)",
    )
    parser.add_argument("--username", default="nbon")
    parser.add_argument(
        "--n-special-q",
        type=positive_int,
        help="Override the prospective sample count and create a fresh workdir",
    )
    parser.add_argument("--directory", help="Remote directory containing run_grid5k.sh")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the job payload without submitting",
    )
    args = parser.parse_args(argv)
    prospective = args.num_digits >= PROSPECTIVE_MIN_DIGITS
    if args.n_special_q is not None and not prospective:
        parser.error("--n-special-q is only supported for prospective runs")
    if prospective and (args.workflow, args.mode) != ("estimation", "sizes"):
        parser.error(
            f"{args.num_digits}-digit prospective runs support only --workflow estimation --mode sizes"
        )
    if prospective and args.candidate_ranking == "reference":
        parser.error(
            "Prospective runs have no reference polynomial; use highest ranking"
        )
    if args.candidate_ranking is None:
        args.candidate_ranking = "highest" if prospective else "reference"
    if args.n_candidates != 1 and (
        args.workflow not in ("estimation", "comparison") or args.mode not in ("sizes", "all")
    ):
        parser.error(
            "--n-candidates requires --workflow estimation or comparison and --mode sizes or all"
        )
    if (
        args.candidate_ranking != "reference"
        and args.n_candidates == 1
        and not prospective
    ):
        parser.error("--candidate-ranking requires --n-candidates greater than 1")
    return args


def build_payload(args):
    label = f"{args.num_digits}_{args.workflow}_{args.mode}_{args.cluster}"
    command = [
        "bash",
        "./run_grid5k.sh",
        str(args.num_digits),
        args.workflow,
        args.mode,
    ]
    if args.n_candidates > 1:
        command += [str(args.n_candidates), args.candidate_ranking]
        label += f"_top{args.n_candidates}_{args.candidate_ranking}"
    if args.n_special_q is not None:
        command[1] = "./run_grid5k_isolated.sh"
        command = ["env", f"PROSPECTIVE_SPECIAL_Q={args.n_special_q}", *command]
        label += f"_sq{args.n_special_q}"
    return {
        "resources": "nodes=1,walltime=24:00",
        "directory": args.directory or f"/home/{args.username}/rsa_estimator",
        "command": shlex.join(command),
        # Write in the existing job directory: OAR opens logs before the script runs.
        "stderr": f"OAR_logs/OAR.%jobid%_{label}.stderr",
        "stdout": f"OAR_logs/OAR.%jobid%_{label}.stdout",
        "properties": f"(cluster='{args.cluster}')",
        "project": "cryptanalyse",
        "name": f"est_{label}",
        "queue": "abaca",
        "notify": "mail:nicolas.bon@cryptoexperts.com",
    }


def main(argv=None):
    args = parse_args(argv)
    payload = build_payload(args)
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return 0

    password = getpass.getpass("Enter Grid5k password: ")
    try:
        response = requests.post(
            "https://api.grid5000.fr/stable/sites/nancy/jobs",
            data=payload,
            auth=(args.username, password),
            timeout=(10, 60),
        )
    except requests.RequestException as exc:
        print(
            f"Submission failed: {exc}. Check your Grid'5000 jobs before retrying.",
            file=sys.stderr,
        )
        return 1
    try:
        response.raise_for_status()
        job = response.json()
        if not isinstance(job, dict) or "uid" not in job:
            raise ValueError("Response has no job uid")
    except (requests.RequestException, ValueError) as exc:
        print(
            f"Unexpected API response (HTTP {response.status_code}): {exc}\n{response.text[:1000]}\nCheck your Grid'5000 jobs before retrying.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Job submitted ({job['uid']}): {args.num_digits} digits, {args.workflow}, {args.mode}, {args.cluster}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
