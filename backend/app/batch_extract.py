"""Run the production extraction pipeline from the command line."""

import argparse
import json
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .config import ALLOWED_EXTENSIONS, CPU_WORKERS, MAX_FILE_BYTES, MAX_PAGES


def collect_sources(inputs: list[Path], recursive: bool) -> list[Path]:
    sources = []
    for path in inputs:
        if path.is_dir():
            candidates = path.rglob("*") if recursive else path.iterdir()
            sources.extend(
                candidate.resolve() for candidate in sorted(candidates)
                if candidate.is_file() and candidate.suffix.lower() in ALLOWED_EXTENSIONS
            )
        else:
            # Explicit paths produce their own error JSON if missing or unsupported.
            sources.append(path.resolve())
    return list(dict.fromkeys(sources))


def write_json(path: Path, data: dict) -> None:
    temp_path = path.with_suffix(".tmp")
    with temp_path.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temp_path.replace(path)


def process_file(source: Path, destination: Path, include_previews: bool, ocr=None) -> dict:
    try:
        extension = source.suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise ValueError("Unsupported file type")

        with source.open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            raise ValueError("File exceeds configured size limit")

        from .pipeline import process_document

        result = process_document(source.name, extension, payload, MAX_PAGES, ocr=ocr)
    except Exception as exc:
        result = {"filename": source.name, "status": "error", "error": str(exc)}

    result["source_path"] = str(source)
    if not include_previews:
        for page in result.get("pages", []):
            page.pop("preview_data", None)
    write_json(destination, result)

    return {
        "source_path": str(source),
        "result_file": destination.name,
        "status": result["status"],
        **({"error": result["error"]} if result["status"] == "error" else {}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Пакетное распознавание постановлений для оценки качества")
    parser.add_argument("sources", nargs="+", type=Path, help="Файлы или папки")
    parser.add_argument("--output", required=True, type=Path, help="Папка для результатов")
    parser.add_argument("--recursive", action="store_true", help="Искать файлы во вложенных папках")
    parser.add_argument("--workers", type=int, default=CPU_WORKERS, help="Количество CPU процессов")
    parser.add_argument("--include-previews", action="store_true", help="Добавить изображения страниц в JSON")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers должен быть не меньше 1")

    sources = collect_sources(args.sources, args.recursive)
    if not sources:
        parser.error("В выбранных папках нет поддерживаемых документов")

    args.output.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path(tempfile.mkdtemp(prefix=f"run-{timestamp}-", dir=args.output)).resolve()
    destinations = [
        run_dir / f"{index:05d}-{source.name[:120]}.json"
        for index, source in enumerate(sources, start=1)
    ]

    # Workers save full OCR results directly and return only a compact summary.
    from .ocr_settings import load_settings
    ocr = load_settings()
    results = []
    with ProcessPoolExecutor(max_workers=min(args.workers, len(sources))) as pool:
        for item in pool.map(process_file, sources, destinations, [args.include_previews] * len(sources), [ocr] * len(sources)):
            results.append(item)
            print(f"{item['status']}: {item['result_file']}", flush=True)

    errors = sum(item["status"] == "error" for item in results)
    write_json(run_dir / "summary.json", {
        "total": len(results), "processed": len(results) - errors, "errors": errors, "results": results,
    })
    print(f"Результаты: {run_dir}")
    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
