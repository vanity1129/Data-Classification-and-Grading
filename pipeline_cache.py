"""基于文件内容指纹复用大纲解析与文档文本提取产物。"""
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List

from extract_text import SUPPORTED_EXTENSIONS, extract_document, save_metadata, save_text
from parse_outline import process_single_outline


OUTLINE_PROCESSOR_VERSION = "outline-v1"
EXTRACTION_PROCESSOR_VERSION = "extract-v1"


def file_sha256(path: Path) -> str:
    """流式计算文件内容哈希，避免将大文件一次性读入内存。"""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_key(content_hash: str, processor_version: str, variant: str = "") -> str:
    value = f"{content_hash}\0{processor_version}\0{variant}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _copy_outline_entry(entry_dir: Path, source: Path, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    txt_output = output_dir / f"{source.stem}.txt"
    json_output = output_dir / f"{source.stem}_structured.json"
    shutil.copy2(entry_dir / "outline.txt", txt_output)
    shutil.copy2(entry_dir / "outline_structured.json", json_output)
    return txt_output, json_output


def prepare_outline(source: Path, output_dir: Path, cache_root: Path,
                    force: bool = False) -> Dict:
    """解析新大纲或按内容哈希复用已有解析结果。"""
    content_hash = file_sha256(source)
    key = _cache_key(content_hash, OUTLINE_PROCESSOR_VERSION, source.suffix.lower())
    entry_dir = cache_root / "outlines" / key
    cached_txt = entry_dir / "outline.txt"
    cached_json = entry_dir / "outline_structured.json"
    cache_hit = not force and cached_txt.is_file() and cached_json.is_file()

    if not cache_hit:
        build_dir = cache_root / ".build" / f"outline-{key}"
        if build_dir.exists():
            shutil.rmtree(build_dir)
        build_dir.mkdir(parents=True, exist_ok=True)
        result = process_single_outline(source, build_dir)
        if not result.get("success"):
            raise RuntimeError(f"大纲解析失败: {source}")
        generated_txt = build_dir / f"{source.stem}.txt"
        generated_json = build_dir / f"{source.stem}_structured.json"
        entry_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(generated_txt, cached_txt)
        shutil.copy2(generated_json, cached_json)
        _write_json(entry_dir / "manifest.json", {
            "cache_key": key,
            "content_sha256": content_hash,
            "processor_version": OUTLINE_PROCESSOR_VERSION,
            "source_name": source.name,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        shutil.rmtree(build_dir)

    txt_output, json_output = _copy_outline_entry(entry_dir, source, output_dir)
    return {
        "cache_hit": cache_hit,
        "cache_key": key,
        "content_sha256": content_hash,
        "text_path": str(txt_output),
        "json_path": str(json_output),
    }


def _document_sources(input_path: Path) -> Iterable[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"不支持的文件格式: {input_path.suffix.lower()}")
        return [input_path]
    return sorted(
        path for path in input_path.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def _materialize_document(entry_dir: Path, source: Path, input_root: Path,
                          output_dir: Path) -> Path:
    relative = Path(source.name) if input_root.is_file() else source.relative_to(input_root)
    output_file = output_dir / relative.parent / f"{source.stem}.txt"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(entry_dir / "extracted.txt", output_file)

    metadata = json.loads((entry_dir / "metadata.json").read_text(encoding="utf-8"))
    metadata["source_file"] = str(source)
    metadata["file_name"] = source.name
    _write_json(output_file.with_suffix(".meta.json"), metadata)
    return output_file


def prepare_documents(input_path: Path, output_dir: Path, cache_root: Path,
                      force: bool = False) -> Dict:
    """逐文件提取新内容，对完全相同的文件复用缓存。"""
    sources = list(_document_sources(input_path))
    if not sources:
        raise ValueError(f"未找到支持的文档文件: {input_path}")

    records: List[dict] = []
    hits = 0
    misses = 0
    for source in sources:
        content_hash = file_sha256(source)
        variant = source.suffix.lower()
        key = _cache_key(content_hash, EXTRACTION_PROCESSOR_VERSION, variant)
        entry_dir = cache_root / "documents" / key
        cache_hit = (
            not force
            and (entry_dir / "extracted.txt").is_file()
            and (entry_dir / "metadata.json").is_file()
        )
        if cache_hit:
            hits += 1
        else:
            document = extract_document(str(source))
            entry_dir.mkdir(parents=True, exist_ok=True)
            save_text(document["full_text"], entry_dir / "extracted.txt")
            metadata = {key: value for key, value in document.items() if key != "full_text"}
            _write_json(entry_dir / "metadata.json", metadata)
            _write_json(entry_dir / "manifest.json", {
                "cache_key": key,
                "content_sha256": content_hash,
                "processor_version": EXTRACTION_PROCESSOR_VERSION,
                "source_name": source.name,
                "source_suffix": variant,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            misses += 1

        output_file = _materialize_document(entry_dir, source, input_path, output_dir)
        records.append({
            "source": str(source),
            "content_sha256": content_hash,
            "cache_key": key,
            "cache_hit": cache_hit,
            "output": str(output_file),
        })

    return {"total": len(records), "cache_hits": hits, "cache_misses": misses,
            "documents": records}


def write_run_manifest(work_dir: Path, outline: Dict, documents: Dict,
                       cache_root: Path, force: bool):
    _write_json(work_dir / "cache_manifest.json", {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "cache_root": str(cache_root),
        "force_rebuild": force,
        "outline": outline,
        "document_summary": {
            key: documents[key] for key in ("total", "cache_hits", "cache_misses")
        },
        "documents": documents["documents"],
    })
