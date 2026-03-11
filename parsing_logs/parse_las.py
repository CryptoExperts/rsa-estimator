import re
import sys


def parse_log_las(log_file):
    numbers = []
    special_qs = []
    with open(log_file, "r") as f:
        for line in f:
            m = re.match(r"#\s+(\d+)\s+relation\(s\)", line)
            if m:
                numbers.append(int(m.group(1)))
                continue
            m = re.match(r"for special-q: (\d+)", line)
            if m:
                special_qs.append(int(m.group(1)))
    assert len(special_qs) == len(numbers)
    return {"special_q": special_qs, "relations": numbers}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <log_file>")
        sys.exit(1)

    log_file = sys.argv[1]
    parse_log_las(log_file)
