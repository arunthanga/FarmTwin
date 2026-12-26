"""Package the batch deployment from an allowlist, excluding state and credentials."""

from io import BytesIO
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = (
    "pyproject.toml",
    "requirements.md",
    "engine/README.md",
    "engine/FarmTwin/**/*.py",
    "engine/FarmTwin/schemas/*.json",
    "engine/examples/predict_sequence.py",
    "engine/docs/17-weather-data-integration.md",
    "engine/tests/test_prediction.py",
    "engine/tests/test_fao_guide.py",
    "docs/guides/*.md",
    "docs/guides/*.docx",
    "engine/tests/test_storage.py",
    "infra/cloud/README.md",
    "infra/cloud/install.sh",
    "infra/cloud/farmtwin-*.service",
    "infra/cloud/farmtwin-*.timer",
    "infra/cloud/*.example.json",
)


def bundle(destination):
    with tarfile.open(destination, "w:gz") as archive:
        for pattern in PATTERNS:
            files = sorted(ROOT.glob(pattern))
            if not files:
                raise FileNotFoundError(pattern)
            for path in files:
                if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                    raise ValueError(path)
                content = path.read_bytes()
                if path.suffix != ".docx":
                    content = content.replace(b"\r\n", b"\n")
                entry = tarfile.TarInfo("FarmTwin/" + path.relative_to(ROOT).as_posix())
                entry.size = len(content)
                entry.mode = 0o755 if path.suffix == ".sh" else 0o644
                archive.addfile(entry, BytesIO(content))


if __name__ == "__main__":
    output = ROOT / "dist" / "FarmTwin-linux.tar.gz"
    output.parent.mkdir(exist_ok=True)
    bundle(output)
