"""Put a region's approved documents into Vertex AI Search: the document half of stage 13 (publish).

    python -m onboarding.corpus maharashtra

1. Every document with `approved: true` in sources.yaml is uploaded to a private
   bucket, gs://<project>-region-packs/<region>/raw/. Never public: the
   documents are not ours to republish.
2. One data store per region holds all three corpora; a `corpus` field tells them
   apart, so each agent searches only its own. The layout parser splits each
   document into passages of about 500 tokens, which is what the agents cite.
3. The documents are imported with their metadata (title, issuer, status,
   district, URL, hash), which the search tools filter on and the dossier shows.

Safe to run again: the bucket and data store are created only if missing, and the
import replaces the corpus with exactly the approved documents.
"""

import argparse
from pathlib import Path
import json
import sys
import time

import yaml

from app.regions import REGIONS_DIR
from app.store import REPO
from onboarding.adapters.earth_engine import PROJECT

LOCATION = "global"
COLLECTION = f"projects/{PROJECT}/locations/{LOCATION}/collections/default_collection"
METADATA = ["title", "issuer", "date", "corpus", "status", "district", "language", "url", "sha256"]


def ids(region: str) -> tuple[str, str, str]:
    """(bucket, data store id, search app id) for a region."""
    return f"{PROJECT}-region-packs", f"{region}-docs", f"{region}-search"


def ensure_bucket(name: str):
    from google.cloud import storage

    client = storage.Client(project=PROJECT)
    bucket = client.lookup_bucket(name)
    if bucket is None:
        bucket = storage.Bucket(client, name)
        bucket.iam_configuration.uniform_bucket_level_access_enabled = True
        bucket.iam_configuration.public_access_prevention = "enforced"
        bucket = client.create_bucket(bucket, location="asia-south1")
        print(f"created bucket gs://{name} (asia-south1, private)")
    return bucket


def ensure_data_store(store_id: str, label: str) -> str:
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import discoveryengine_v1 as de

    client = de.DataStoreServiceClient()
    name = f"{COLLECTION}/dataStores/{store_id}"
    data_store = de.DataStore(
        display_name=f"{label} documents",
        industry_vertical=de.IndustryVertical.GENERIC,
        solution_types=[de.SolutionType.SOLUTION_TYPE_SEARCH],
        content_config=de.DataStore.ContentConfig.CONTENT_REQUIRED,
        document_processing_config=de.DocumentProcessingConfig(
            default_parsing_config=de.DocumentProcessingConfig.ParsingConfig(
                layout_parsing_config=de.DocumentProcessingConfig.ParsingConfig.LayoutParsingConfig()
            ),
            chunking_config=de.DocumentProcessingConfig.ChunkingConfig(
                layout_based_chunking_config=de.DocumentProcessingConfig.ChunkingConfig.LayoutBasedChunkingConfig(
                    chunk_size=500, include_ancestor_headings=True
                )
            ),
        ),
    )
    try:
        client.create_data_store(parent=COLLECTION, data_store=data_store, data_store_id=store_id).result(timeout=600)
        print(f"created data store {store_id}")
    except AlreadyExists:
        pass
    return name


def ensure_schema(data_store: str) -> None:
    """Make the metadata filterable: the search tools filter on corpus, district and status."""
    from google.cloud import discoveryengine_v1 as de

    properties = {field: {"type": "string", "retrievable": True, "indexable": True} for field in METADATA}
    # Title and URL are mapped to the document's own title and link, which may not also be filters.
    properties["title"] = {"type": "string", "retrievable": True, "keyPropertyMapping": "title"}
    properties["url"] = {"type": "string", "retrievable": True, "keyPropertyMapping": "uri"}
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object", "properties": properties}
    request = de.UpdateSchemaRequest(
        schema=de.Schema(name=f"{data_store}/schemas/default_schema", json_schema=json.dumps(schema)),
        allow_missing=True,
    )
    de.SchemaServiceClient().update_schema(request=request).result(timeout=600)


def ensure_search_app(app_id: str, store_id: str, label: str) -> None:
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import discoveryengine_v1 as de

    engine = de.Engine(
        display_name=f"{label} search",
        solution_type=de.SolutionType.SOLUTION_TYPE_SEARCH,
        # Enterprise tier, because returning whole passages (chunks) needs it. The
        # first 10,000 searches a month are free either way.
        search_engine_config=de.Engine.SearchEngineConfig(search_tier=de.SearchTier.SEARCH_TIER_ENTERPRISE),
        data_store_ids=[store_id],
    )
    try:
        de.EngineServiceClient().create_engine(parent=COLLECTION, engine=engine, engine_id=app_id).result(timeout=600)
        print(f"created search app {app_id}")
    except AlreadyExists:
        pass


def load(region: str, pack_dir: Path, documents_dir: Path, say=print) -> dict:
    """Load a pack's approved documents into its search index. Returns what was loaded."""
    from google.cloud import discoveryengine_v1 as de

    entries = yaml.safe_load((pack_dir / "sources.yaml").read_text(encoding="utf-8")) or []
    approved = [e for e in entries if e.get("approved") and e.get("file") and (documents_dir / e["file"]).exists()]
    missing = [e["id"] for e in entries if e.get("approved") and e.get("file") and not (documents_dir / e["file"]).exists()]
    label = yaml.safe_load((pack_dir / "region.yaml").read_text(encoding="utf-8"))["label"]
    bucket_name, store_id, app_id = ids(region)
    say(f"{len(approved)} approved documents of {len(entries)}" + (f"; {len(missing)} approved but not downloaded" if missing else ""))
    if not approved:
        return {"documents": 0, "missing_files": missing, "data_store": None}

    bucket = ensure_bucket(bucket_name)
    lines = []
    for entry in approved:
        blob = bucket.blob(f"{region}/raw/{entry['file']}")
        blob.upload_from_filename(str(documents_dir / entry["file"]), content_type=entry.get("mime_type") or "application/pdf")
        lines.append({
            "id": entry["id"],
            "structData": {field: str(entry.get(field) or "") for field in METADATA},
            "content": {"mimeType": entry.get("mime_type") or "application/pdf", "uri": f"gs://{bucket_name}/{blob.name}"},
        })
    manifest = bucket.blob(f"{region}/corpus/manifest.jsonl")
    manifest.upload_from_string("\n".join(json.dumps(line) for line in lines), content_type="application/json")
    say(f"uploaded {len(lines)} documents and the manifest to gs://{bucket_name}/{region}/")

    data_store = ensure_data_store(store_id, label)
    ensure_schema(data_store)
    ensure_search_app(app_id, store_id, label)

    started = time.monotonic()
    operation = de.DocumentServiceClient().import_documents(
        request=de.ImportDocumentsRequest(
            parent=f"{data_store}/branches/default_branch",
            gcs_source=de.GcsSource(input_uris=[f"gs://{bucket_name}/{manifest.name}"], data_schema="document"),
            reconciliation_mode=de.ImportDocumentsRequest.ReconciliationMode.FULL,
        )
    )
    say("importing (parsing and splitting into passages takes a few minutes)...")
    result = operation.result(timeout=3600)
    errors = [e.message[:200] for e in result.error_samples]
    seconds = round(time.monotonic() - started)
    say(f"import finished in {seconds} s; errors: {len(errors)}")
    return {"documents": len(lines), "errors": errors, "seconds": seconds, "data_store": store_id, "search_app": app_id,
            "missing_files": missing}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.corpus")
    parser.add_argument("region")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    result = load(args.region, REGIONS_DIR / args.region, REPO / ".build" / args.region / "documents")
    for error in result.get("errors", [])[:5]:
        print("  ", error)
    return 1 if result.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
