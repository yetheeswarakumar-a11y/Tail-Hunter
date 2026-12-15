import pathlib
import shutil
import subprocess

import pytest


ROOT = pathlib.Path(__file__).resolve().parents[1]
QNX_GATE = ROOT / "qnx_gate"


@pytest.fixture(scope="module")
def parser_harness(tmp_path_factory):
    compiler = next((shutil.which(name) for name in ("cc", "gcc", "clang") if shutil.which(name)), None)
    if compiler is None:
        pytest.skip("no host C compiler available")

    build_dir = tmp_path_factory.mktemp("c-argparse")
    source = build_dir / "parse_args_test.c"
    executable = build_dir / "parse_args_test"
    source.write_text(
        """#include <limits.h>
#include <stdio.h>
#include "parse_args.h"
int main(int argc, char **argv) {
    long value = -1;
    if (argc != 2) return 2;
    if (parse_long_option("test", 'n', argv[1], 1, INT_MAX, &value) != 0) return 1;
    printf("%ld\\n", value);
    return 0;
}
""",
        encoding="utf-8",
    )
    subprocess.run(
        [compiler, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(QNX_GATE),
         str(source), "-o", str(executable)],
        check=True,
        capture_output=True,
        text=True,
    )
    return executable


@pytest.mark.parametrize("text, expected", [("1", 1), ("+01", 1), (str(2**31 - 1), 2**31 - 1)])
def test_strict_parser_accepts_valid_values_and_boundaries(parser_harness, text, expected):
    result = subprocess.run([str(parser_harness), text], capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.strip() == str(expected)


@pytest.mark.parametrize(
    "text",
    ["", " ", "-1", "0", "12x", "1.5", str(2**31), "9" * 100],
)
def test_strict_parser_rejects_malformed_overflow_and_out_of_range_values(parser_harness, text):
    result = subprocess.run([str(parser_harness), text], capture_output=True, text=True)
    assert result.returncode == 1
    assert "invalid value for -n" in result.stderr
