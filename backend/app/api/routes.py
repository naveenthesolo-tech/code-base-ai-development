import os
import uuid
import asyncio
from typing import Dict, Any, List
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field
from app.services.repo_service import RepoService
from app.services.chat_service import ChatService
from app.rag.parser import CodeParser
from app.rag.vector_db import VectorDB

router = APIRouter()

# Services Singletons
repo_service = RepoService()
vector_db = VectorDB()
chat_service = ChatService(vector_db)
code_parser = CodeParser()

# Global task tracker
indexing_tasks: Dict[str, Dict[str, Any]] = {}
repo_to_task_map: Dict[str, str] = {}

# Pydantic Schemas
class IndexRequest(BaseModel):
    repo_url: str

class ChatRequest(BaseModel):
    query: str
    conversation_id: str
    repo_url: str

class FileResponse(BaseModel):
    name: str
    path: str
    language: str
    size: int

async def run_indexing_task(repo_url: str, repo_id: str, task_id: str):
    task_info = indexing_tasks[task_id]
    try:
        task_info["status"] = "cloning"
        task_info["progress"] = 15
        repo_path = await repo_service.clone_repo(repo_url)
        
        task_info["status"] = "parsing"
        task_info["progress"] = 30
        all_files = repo_service.list_files(repo_path)
        task_info["total_files"] = len(all_files)
        
        if len(all_files) == 0:
            task_info["status"] = "completed"
            task_info["progress"] = 100
            return

        chunks = []
        for i, file_path in enumerate(all_files):
            if task_id not in indexing_tasks: return
            try:
                file_chunks = code_parser.chunk_file(file_path, repo_path)
                chunks.extend(file_chunks)
            except Exception: pass
            task_info["processed_files"] = i + 1
            task_info["progress"] = int(30 + (i + 1) / len(all_files) * 20)
            if i % 10 == 0: await asyncio.sleep(0.01)

        if len(chunks) == 0:
            task_info["status"] = "completed"
            task_info["progress"] = 100
            return

        task_info["status"] = "embedding"
        task_info["progress"] = 55
        chunk_texts = [c["content"] for c in chunks]
        embeddings = await chat_service.get_embeddings(chunk_texts)
        
        task_info["status"] = "indexing"
        task_info["progress"] = 90
        vector_db.store_chunks(repo_id, chunks, embeddings)
        
        task_info["status"] = "completed"
        task_info["progress"] = 100

    except Exception as e:
        task_info["status"] = "failed"
        task_info["error"] = str(e)
        task_info["progress"] = 100

@router.post("/index")
async def index_repository(request: IndexRequest, background_tasks: BackgroundTasks):
    repo_url = request.repo_url.strip()
    if not repo_url:
        raise HTTPException(status_code=400, detail="Repository URL is required.")
        
    repo_id = repo_service.get_repo_id(repo_url)
    
    if repo_url in repo_to_task_map:
        existing_task_id = repo_to_task_map[repo_url]
        existing_task = indexing_tasks.get(existing_task_id)
        if existing_task and existing_task["status"] in ("cloning", "parsing", "embedding", "indexing"):
            return {"task_id": existing_task_id, "status": existing_task["status"], "message": "Indexing is already running."}

    task_id = str(uuid.uuid4())
    task_info = {
        "task_id": task_id,
        "status": "queued",
        "progress": 5,
        "total_files": 0,
        "processed_files": 0,
        "error": None
    }
    indexing_tasks[task_id] = task_info
    repo_to_task_map[repo_url] = task_id
    
    background_tasks.add_task(run_indexing_task, repo_url, repo_id, task_id)
    return {"task_id": task_id, "status": "queued", "message": "Indexing started in background."}

@router.get("/index/status/{task_id}")
async def get_index_status(task_id: str):
    if task_id in indexing_tasks:
        return indexing_tasks[task_id]
    raise HTTPException(status_code=404, detail="Task not found.")

@router.post("/chat")
async def chat_with_codebase(request: ChatRequest):
    repo_url = request.repo_url.strip()
    repo_id = repo_service.get_repo_id(repo_url)
    repo_path = repo_service.get_repo_path(repo_url)

    if not repo_path.exists():
        raise HTTPException(status_code=400, detail="Repository not indexed yet.")

    try:
        answer, citations = await chat_service.generate_answer(repo_id, request.query, request.conversation_id)
        return {
            "answer": answer,
            "citations": citations
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/summary")
async def get_repository_summary(repo_url: str = Query(...)):
    repo_id = repo_service.get_repo_id(repo_url)
    repo_path = repo_service.get_repo_path(repo_url)

    if not repo_path.exists():
        raise HTTPException(status_code=404, detail="Repository not found.")

    stats = repo_service.get_repo_statistics(repo_url)
    
    # Query Qdrant for counts
    collection_name = vector_db._get_collection_name(repo_id)
    classes_count = 0
    functions_count = 0
    try:
        classes_count = vector_db.client.count(
            collection_name=collection_name,
            count_filter={"must": [{"key": "chunk_type", "match": {"value": "class"}}]}
        ).count
        functions_count = vector_db.client.count(
            collection_name=collection_name,
            count_filter={"must": [{"key": "chunk_type", "match": {"any": ["function", "method"]}}]}
        ).count
    except Exception: pass

    return {
        "repo_name": stats["repo_name"],
        "num_files": stats["num_files"],
        "languages": stats["languages"],
        "classes_count": classes_count,
        "functions_count": functions_count,
        "frameworks": stats["frameworks"],
        "description": stats["description"]
    }

@router.get("/files")
async def list_files(repo_url: str = Query(...)):
    repo_path = repo_service.get_repo_path(repo_url)
    if not repo_path.exists():
        raise HTTPException(status_code=404, detail="Repository not cloned.")
    
    try:
        files = repo_service.list_files(repo_path)
        file_items = []
        for f in files:
            rel_path = repo_service.get_relative_path(repo_path, f)
            ext = f.suffix.lower()
            from app.services.repo_service import EXTENSION_MAP
            lang = EXTENSION_MAP.get(ext, "text")
            file_items.append({
                "name": f.name,
                "path": rel_path,
                "language": lang,
                "size": f.stat().st_size
            })
        return file_items
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/file/{path:path}")
async def get_file_content(repo_url: str = Query(...), path: str = None):
    try:
        content = repo_service.load_file_content(repo_url, path)
        ext = os.path.splitext(path)[1].lower()
        from app.services.repo_service import EXTENSION_MAP
        lang = EXTENSION_MAP.get(ext, "text").lower()
        return {
            "content": content,
            "path": path,
            "language": lang
        }
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
