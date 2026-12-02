"""Stream deterministic customer rows into a new CSV file."""
import argparse
import csv
import random
from pathlib import Path


def generate(path: Path, rows: int, seed: int) -> None:
    if rows < 1:
        raise ValueError("rows must be positive")
    rng = random.Random(seed)
    with path.open("x",encoding="utf8",newline="") as stream:
        out = csv.writer(stream)
        out.writerow(["id","email","age"])
        for i in range(1,rows+1):
            email = "" if i % 37 == 0 else f"customer{i}@example.org"
            out.writerow([i,email,rng.randint(12,99)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--rows",type=int,default=1000)
    parser.add_argument("--seed",type=int,default=42)
    args = parser.parse_args()
    generate(args.output,args.rows,args.seed)
