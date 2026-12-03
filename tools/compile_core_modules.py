"""
核心算法模块原生二进制编译工具 (Native Binary Compiler for Core IP Modules)
将 4 个核心算法模块编译为原生 C 扩展 (.pyd / .so)，彻底消除 PyInstaller 分发包中的 .pyc 源码暴露：
- core/face_analyzer.py
- core/portrait_quality.py
- core/burst_cluster.py
- core/ranker.py

优先使用 Nuitka (--module)，若未安装则自动回退到 Cython。
用法：
    python tools/compile_core_modules.py --output-dir build/release/compiled_core
"""

import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

CORE_PROTECTED_MODULES = [
    Path("core/face_analyzer.py"),
    Path("core/portrait_quality.py"),
    Path("core/burst_cluster.py"),
    Path("core/ranker.py"),
]


def detect_backend() -> str:
    """检测可用的原生编译后端: 'nuitka' / 'cython' / 'none'"""
    if importlib.util.find_spec("nuitka") is not None:
        return "nuitka"
    if importlib.util.find_spec("Cython") is not None:
        return "cython"
    return "none"


def _prepare_ascii_python_libs_env() -> dict:
    """
    Windows 下若 Python 安装目录含中文字符 (如 C:\\Users\\嘉木\\...)，
    MinGW64 的 ld.exe 在解析 -L 路径时会因多字节编码找不到 -lpython312。
    自动将 python3xx.lib / python3xx.dll 镜像至纯 ASCII 目录并通过 LIBRARY_PATH 注入。
    """
    env = dict(os.environ)
    if sys.platform != "win32":
        return env
    try:
        sys.base_prefix.encode("ascii")
        return env
    except UnicodeEncodeError:
        pass

    ver = f"{sys.version_info.major}{sys.version_info.minor}"
    src_libs = Path(sys.base_prefix) / "libs"
    src_dll = Path(sys.base_prefix) / f"python{ver}.dll"
    ascii_dir = Path("D:/Temp/keepcut_pylibs") if Path("D:/Temp").exists() else Path("C:/ProgramData/keepcut_pylibs")
    ascii_dir.mkdir(parents=True, exist_ok=True)
    for cand in (src_libs / f"python{ver}.lib", src_libs / f"libpython{ver}.a", src_dll):
        if cand.exists():
            dst = ascii_dir / cand.name
            if not dst.exists() or dst.stat().st_size != cand.stat().st_size:
                shutil.copy2(cand, dst)
    existing = env.get("LIBRARY_PATH", "")
    env["LIBRARY_PATH"] = f"{ascii_dir.as_posix()}{os.pathsep}{existing}" if existing else ascii_dir.as_posix()
    return env


def compile_with_nuitka(src: Path, output_dir: Path) -> Path:
    cmd = [
        sys.executable, "-m", "nuitka",
        "--module",
        "--nofollow-imports",
        "--assume-yes-for-downloads",
        "--remove-output",
        f"--output-dir={output_dir}",
        str(src),
    ]
    subprocess.run(cmd, cwd=ROOT, env=_prepare_ascii_python_libs_env(), check=True)
    ext = ".pyd" if sys.platform == "win32" else ".so"
    matches = sorted(output_dir.glob(f"{src.stem}*{ext}"))
    if not matches:
        raise RuntimeError(f"Nuitka compiled {src} but no {ext} artifact was found in {output_dir}")
    return matches[0]


def compile_with_cython(src: Path, output_dir: Path) -> Path:
    from Cython.Build import cythonize
    from setuptools import Distribution, Extension

    work_dir = Path(tempfile.mkdtemp(prefix="keepcut-cython-"))
    try:
        copied = work_dir / src.name
        shutil.copy2(src, copied)
        ext_modules = cythonize(
            [Extension(src.stem, [str(copied)])],
            compiler_directives={"language_level": "3"},
            build_dir=str(work_dir),
            quiet=True,
        )
        dist = Distribution({"name": src.stem, "ext_modules": ext_modules})
        cmd = dist.get_command_obj("build_ext")
        cmd.build_lib = str(output_dir)
        cmd.build_temp = str(work_dir / "temp")
        cmd.ensure_finalized()
        cmd.run()
        ext = ".pyd" if sys.platform == "win32" else ".so"
        matches = sorted(output_dir.glob(f"{src.stem}*{ext}"))
        if not matches:
            raise RuntimeError(f"Cython compiled {src} but no {ext} artifact was found in {output_dir}")
        return matches[0]
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def compile_core_modules(output_dir: Path, backend: str = "auto") -> list[Path]:
    """将核心算法模块编译至 output_dir/core/"""
    chosen = detect_backend() if backend == "auto" else backend
    if chosen == "none":
        raise RuntimeError(
            "未检测到 Nuitka 或 Cython。请先安装编译依赖：\n"
            "  pip install nuitka  (推荐)\n"
            "或：\n"
            "  pip install cython setuptools"
        )

    core_out = Path(output_dir) / "core"
    core_out.mkdir(parents=True, exist_ok=True)
    protected_names = {rel.name for rel in CORE_PROTECTED_MODULES}

    # 复制 core/ 下其余非加密辅助 .py 文件，使 output_dir/core 成为完整可被 PyInstaller 优先解析的包
    for sibling in (ROOT / "core").glob("*.py"):
        if sibling.name not in protected_names:
            shutil.copy2(sibling, core_out / sibling.name)

    artifacts: list[Path] = []

    for rel in CORE_PROTECTED_MODULES:
        src = ROOT / rel
        if not src.exists():
            raise FileNotFoundError(f"找不到核心模块源码: {src}")
        print(f"[compile_core] ({chosen}) compiling {rel} ...", flush=True)
        if chosen == "nuitka":
            art = compile_with_nuitka(src, core_out)
        elif chosen == "cython":
            art = compile_with_cython(src, core_out)
        else:
            raise ValueError(f"Unsupported backend: {chosen}")
        artifacts.append(art)
        print(f"[compile_core] OK -> {art.name}", flush=True)

    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/release/compiled_core")
    parser.add_argument("--backend", choices=("auto", "nuitka", "cython"), default="auto")
    args = parser.parse_args()
    artifacts = compile_core_modules(args.output_dir, backend=args.backend)
    print(f"Compiled {len(artifacts)} core native modules into {args.output_dir / 'core'}")


if __name__ == "__main__":
    main()
