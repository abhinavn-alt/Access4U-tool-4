from fastapi import FastAPI, APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import Response, StreamingResponse, FileResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import io
import asyncio
import logging
import uuid
import tempfile
from pathlib import Path
from datetime import datetime, timezone

import geometry
import dxf_parser
import pdf_parser
import mapping_parser
import seed as seed_mod
import step_export
import storage_client as store

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

app = FastAPI(title="Ramp Assembler")
api_router = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

MODELS_PREFIX = f"{store.APP_NAME}/models"
UPLOADS_PREFIX = f"{store.APP_NAME}/uploads"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def _tmp(suffix: str, data: bytes = None) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    if data is not None:
        with open(path, "wb") as f:
            f.write(data)
    return path


# ---------------------------------------------------------------- resolver
async def _load_mapping_index():
    doc = await db.mappings.find_one({"active": True}, {"_id": 0})
    entries = doc["entries"] if doc else []
    return {e["description"].strip().lower(): e for e in entries}, entries


async def _load_library():
    return await db.library.find({}, {"_id": 0}).to_list(1000)


def _make_resolver(mapping_idx, library):
    lib_by_file = {l["source_filename"].strip().lower(): l for l in library if l.get("source_filename")}
    lib_by_desc = {l["description"].strip().lower(): l for l in library if l.get("description")}

    def resolve(piece):
        label = (piece.get("label") or "").strip().lower()
        m = mapping_idx.get(label)
        if m:
            fkey = (m.get("file") or "").strip().lower()
            if fkey and fkey in lib_by_file:
                piece["_resolved"] = True
                return f"/api/files/models/{lib_by_file[fkey]['glb_filename']}"
            dkey = m["description"].strip().lower()
            if dkey in lib_by_desc:
                piece["_resolved"] = True
                return f"/api/files/models/{lib_by_desc[dkey]['glb_filename']}"
        if label in lib_by_desc:
            piece["_resolved"] = True
            return f"/api/files/models/{lib_by_desc[label]['glb_filename']}"
        return None

    return resolve


def _fetch_glb_bytes(name: str) -> bytes:
    """Get a model GLB by filename: from storage, or lazily build placeholders."""
    path = f"{MODELS_PREFIX}/{name}"
    try:
        data, _ = store.get_object(path)
        return data
    except Exception:
        pass
    data = geometry.build_placeholder_glb(name)
    if data is None:
        raise HTTPException(404, "Model not found")
    try:
        store.put_object(path, data, "model/gltf-binary")
    except Exception as e:
        logger.warning(f"placeholder cache upload failed: {e}")
    return data


# ---------------------------------------------------------------- health / files
@api_router.get("/")
async def root():
    return {"message": "Ramp Assembler API", "status": "ok"}


@api_router.get("/files/models/{name}")
async def get_model(name: str):
    data = _fetch_glb_bytes(name)
    return Response(content=data, media_type="model/gltf-binary",
                    headers={"Cache-Control": "public, max-age=3600"})


# ---------------------------------------------------------------- plans
@api_router.post("/plan/upload")
async def upload_plan(file: UploadFile = File(...)):
    fn = file.filename.lower()
    if not fn.endswith((".pdf", ".dxf")):
        raise HTTPException(400, "Please upload a PDF plan (vector PDF with rectangles + size/type labels).")
    data = await file.read()
    ext = ".pdf" if fn.endswith(".pdf") else ".dxf"
    tmp = _tmp(ext, data)
    try:
        pieces = pdf_parser.parse_pdf(tmp) if ext == ".pdf" else dxf_parser.parse_dxf(tmp)
    except Exception as e:
        raise HTTPException(400, f"Could not parse plan: {e}")
    finally:
        os.unlink(tmp)
    if not pieces:
        raise HTTPException(400, "No ramp/platform pieces found (expected rectangles + text labels).")

    storage_path = f"{UPLOADS_PREFIX}/{uuid.uuid4()}{ext}"
    try:
        store.put_object(storage_path, data, "application/pdf" if ext == ".pdf" else "application/dxf")
    except Exception as e:
        logger.warning(f"plan upload store failed: {e}")
        storage_path = None

    plan = {"id": str(uuid.uuid4()), "name": file.filename, "source_filename": file.filename,
            "storage_path": storage_path, "pieces": pieces, "created_at": now_iso()}
    await db.plans.insert_one({**plan})
    plan.pop("_id", None)
    return plan


@api_router.post("/plan/create")
async def create_plan(payload: dict = None):
    payload = payload or {}
    plan = {"id": str(uuid.uuid4()), "name": (payload.get("name") or "My Ramp").strip(),
            "source_filename": "builder", "storage_path": None,
            "pieces": [], "created_at": now_iso()}
    await db.plans.insert_one({**plan})
    plan.pop("_id", None)
    return plan


@api_router.get("/plans")
async def list_plans():
    return await db.plans.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api_router.get("/plan/{plan_id}")
async def get_plan(plan_id: str):
    plan = await db.plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(404, "Plan not found")
    return plan


@api_router.delete("/plan/{plan_id}")
async def delete_plan(plan_id: str):
    await db.plans.delete_one({"id": plan_id})
    return {"deleted": plan_id}


@api_router.put("/plan/{plan_id}/pieces")
async def update_pieces(plan_id: str, payload: dict):
    pieces = payload.get("pieces")
    if pieces is None:
        raise HTTPException(400, "pieces required")
    res = await db.plans.update_one({"id": plan_id}, {"$set": {"pieces": pieces}})
    if res.matched_count == 0:
        raise HTTPException(404, "Plan not found")
    return await db.plans.find_one({"id": plan_id}, {"_id": 0})


@api_router.get("/plan/{plan_id}/assembly")
async def get_assembly(plan_id: str):
    plan = await db.plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(404, "Plan not found")
    mapping_idx, _ = await _load_mapping_index()
    library = await _load_library()
    resolver = _make_resolver(mapping_idx, library)
    placed = geometry.compute_assembly(plan["pieces"], resolver)
    return {"plan_id": plan_id, "name": plan["name"], "pieces": placed,
            "summary": geometry.assembly_summary(placed)}


EXPORT_DIR = os.path.join(tempfile.gettempdir(), "ramp_exports")
os.makedirs(EXPORT_DIR, exist_ok=True)
export_jobs = {}  # job_id -> {status, filename, size, error, path}


def _sanitize_fname(name: str, fallback: str) -> str:
    name = (name or "").strip() or fallback
    name = "".join(c for c in name if c.isalnum() or c in " ._-").strip() or fallback
    if not name.lower().endswith(".step"):
        name += ".step"
    return name


def _prune_exports(max_age_s: int = 1800):
    try:
        now = datetime.now(timezone.utc).timestamp()
        for fn in os.listdir(EXPORT_DIR):
            fp = os.path.join(EXPORT_DIR, fn)
            if os.path.isfile(fp) and now - os.path.getmtime(fp) > max_age_s:
                os.unlink(fp)
    except Exception as e:
        logger.warning(f"export prune failed: {e}")


def _build_export_to_disk(placed, library, path):
    glb_to_step = {l["glb_filename"]: l.get("step_filename") for l in library if l.get("glb_filename")}
    cache = {}

    def shape_resolver(piece):
        if not piece.get("resolved"):
            return None
        name = piece["model_url"].split("/")[-1]
        step_name = glb_to_step.get(name)
        if not step_name:
            return None
        if step_name not in cache:
            data, _ = store.get_object(f"{MODELS_PREFIX}/{step_name}")
            cache[step_name] = step_export.read_step_from_bytes(data)
        return cache[step_name]

    step_export.build_step_to_file(placed, shape_resolver, path)
    return os.path.getsize(path)


@api_router.post("/plan/{plan_id}/export")
async def start_export(plan_id: str, payload: dict = None):
    plan = await db.plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(404, "Plan not found")
    mapping_idx, _ = await _load_mapping_index()
    library = await _load_library()
    resolver = _make_resolver(mapping_idx, library)
    placed = geometry.compute_assembly(plan["pieces"], resolver)

    fname = _sanitize_fname((payload or {}).get("filename"), f"{Path(plan['name']).stem}_assembly")
    job_id = str(uuid.uuid4())
    path = os.path.join(EXPORT_DIR, f"{job_id}.step")
    export_jobs[job_id] = {"status": "running", "filename": fname, "size": 0, "error": None, "path": path}
    _prune_exports()

    async def run():
        try:
            loop = asyncio.get_event_loop()
            size = await loop.run_in_executor(None, _build_export_to_disk, placed, library, path)
            export_jobs[job_id].update(status="done", size=size)
        except Exception as e:
            logger.exception("export build failed")
            export_jobs[job_id].update(status="error", error=str(e))

    asyncio.create_task(run())
    return {"job_id": job_id, "filename": fname}


@api_router.get("/export/{job_id}/status")
async def export_status(job_id: str):
    j = export_jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Export job not found")
    return {"status": j["status"], "size": j["size"], "filename": j["filename"], "error": j["error"]}


@api_router.get("/export/{job_id}/download")
async def export_download(job_id: str, filename: str = None):
    j = export_jobs.get(job_id)
    if not j or j["status"] != "done" or not os.path.exists(j["path"]):
        raise HTTPException(404, "Export not ready")
    fname = _sanitize_fname(filename or j["filename"], "assembly")
    return FileResponse(j["path"], media_type="application/step", filename=fname)


# ---------------------------------------------------------------- library (STEP)
@api_router.post("/library/upload")
async def upload_step(
    file: UploadFile = File(...),
    description: str = Form(...),
    type: str = Form("ramp"),
    length_ft: float = Form(...),
    width_ft: float = Form(4.0),
):
    if not file.filename.lower().endswith((".step", ".stp")):
        raise HTTPException(400, "Please upload a STEP (.step/.stp) file.")
    piece_id = str(uuid.uuid4())
    data = await file.read()
    try:
        glb_bytes, step_bytes = step_export.process_uploaded_step(data, float(length_ft), type.lower())
    except Exception as e:
        raise HTTPException(400, f"STEP processing failed: {e}")

    glb_name = f"lib_{piece_id}.glb"
    step_name = f"lib_{piece_id}.step"
    store.put_object(f"{MODELS_PREFIX}/{glb_name}", glb_bytes, "model/gltf-binary")
    store.put_object(f"{MODELS_PREFIX}/{step_name}", step_bytes, "application/step")

    doc = {"id": piece_id, "description": description.strip(), "type": type.lower(),
           "length_ft": float(length_ft), "width_ft": float(width_ft),
           "source_filename": file.filename, "glb_filename": glb_name,
           "step_filename": step_name, "created_at": now_iso()}
    await db.library.insert_one({**doc})
    doc.pop("_id", None)
    return doc


@api_router.get("/library")
async def list_library():
    return await _load_library()


@api_router.delete("/library/{piece_id}")
async def delete_library(piece_id: str):
    await db.library.delete_one({"id": piece_id})
    return {"deleted": piece_id}


# ---------------------------------------------------------------- mapping
@api_router.post("/mapping/upload")
async def upload_mapping(file: UploadFile = File(...)):
    content = await file.read()
    try:
        entries = mapping_parser.parse_mapping(file.filename, content)
    except Exception as e:
        raise HTTPException(400, f"Could not parse mapping sheet: {e}")
    if not entries:
        raise HTTPException(400, "No rows found in the mapping sheet.")
    await db.mappings.update_many({"active": True}, {"$set": {"active": False}})
    doc = {"id": str(uuid.uuid4()), "name": file.filename, "entries": entries,
           "active": True, "created_at": now_iso()}
    await db.mappings.insert_one({**doc})
    doc.pop("_id", None)
    return doc


@api_router.get("/mapping")
async def get_mapping():
    _, entries = await _load_mapping_index()
    return {"entries": entries}


# ---------------------------------------------------------------- seed / samples
@api_router.post("/seed")
async def seed_demo():
    await db.plans.delete_many({"name": "Sample Ramp Plan (demo)"})
    pdf_bytes = seed_mod.sample_pdf_bytes()
    tmp = _tmp(".pdf", pdf_bytes)
    try:
        pieces = pdf_parser.parse_pdf(tmp)
    finally:
        os.unlink(tmp)

    plan = {"id": str(uuid.uuid4()), "name": "Sample Ramp Plan (demo)",
            "source_filename": "sample_plan.pdf", "storage_path": None,
            "pieces": pieces, "created_at": now_iso()}
    await db.plans.insert_one({**plan})
    plan.pop("_id", None)

    csv_bytes = seed_mod.sample_mapping_csv().encode()
    entries = mapping_parser.parse_mapping("sample_mapping.csv", csv_bytes)
    await db.mappings.update_many({"active": True}, {"$set": {"active": False}})
    await db.mappings.insert_one({"id": str(uuid.uuid4()), "name": "sample_mapping.csv",
                                  "entries": entries, "active": True, "created_at": now_iso()})
    return {"plan": plan, "mapping_entries": len(entries)}


@api_router.get("/samples/pdf")
async def download_sample_pdf():
    return Response(content=seed_mod.sample_pdf_bytes(), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="sample_plan.pdf"'})


@api_router.get("/samples/mapping")
async def download_sample_mapping():
    return Response(content=seed_mod.sample_mapping_csv().encode(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="sample_mapping.csv"'})


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    try:
        store.init_storage()
        logger.info("Object storage initialized")
    except Exception as e:
        logger.error(f"Storage init failed: {e}")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
