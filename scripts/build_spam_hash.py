"""Build the optional spam feature accelerator for the active Python runtime."""

from pathlib import Path
import shlex
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

from local_data import data_root


def main():
    output = data_root() / "runtime" / "spam-native"
    output.mkdir(parents=True, exist_ok=True)
    name = "_spam_char_hash" + sysconfig.get_config_var("EXT_SUFFIX")
    compiler = shlex.split(sysconfig.get_config_var("CXX"))
    link = ["-bundle", "-undefined", "dynamic_lookup"] if sys.platform == "darwin" else ["-shared"]
    source = Path(__file__).with_name("spam_char_hash.cpp")
    with TemporaryDirectory(dir=output) as directory:
        binary = Path(directory) / name
        subprocess.run([*compiler, "-O3", "-std=c++17", "-fPIC", *link,
                        "-I", sysconfig.get_path("include"), str(source), "-o", str(binary)], check=True)
        binary.replace(output / name)
    print(output / name)


if __name__ == "__main__":
    main()
