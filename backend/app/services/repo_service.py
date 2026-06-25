import os
import shutil
import hashlib
import re
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import git
from app.utils.settings import settings
from app.utils.logging_config import logger

IGNORE_FOLDERS = {
    ".git", "node_modules", "dist", "build", "venv", "__pycache__"
}

EXTENSION_MAP = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".cc": "C++",
    ".h": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust"
}

class RepoService:
    def __init__(self):
        self.base_dir = settings.clean_repos_dir

    def get_repo_id(self, repo_url: str) -> str:
        clean_url = repo_url.strip().rstrip("/").lower()
        if clean_url.endswith(".git"):
            clean_url = clean_url[:-4]
        hash_digest = hashlib.sha256(clean_url.encode("utf-8")).hexdigest()
        return hash_digest[:16]

    def get_repo_path(self, repo_url: str) -> Path:
        repo_id = self.get_repo_id(repo_url)
        match = re.search(r"github\.com/[\w\-]+/(%[\w\-]+|[\w\-]+)", repo_url)
        repo_name = match.group(1) if match else "repo"
        return self.base_dir / f"{repo_name}_{repo_id}"

    async def clone_repo(self, repo_url: str) -> Path:
        repo_path = self.get_repo_path(repo_url)
        
        if repo_path.exists():
            try:
                git.Repo(repo_path)
                logger.info(f"Repository already cloned at {repo_path}. Reusing.")
                return repo_path
            except git.exc.InvalidGitRepositoryError:
                shutil.rmtree(repo_path, ignore_errors=True)
            except Exception as e:
                shutil.rmtree(repo_path, ignore_errors=True)

        logger.info(f"Cloning repository {repo_url}...")
        try:
            git.Repo.clone_from(repo_url, repo_path, depth=1)
            return repo_path
        except git.exc.GitCommandError as e:
            logger.error(f"Git clone failed: {e}")
            raise ValueError(f"Git clone failed. Details: {str(e)}")

    def list_files(self, repo_path: Path) -> List[Path]:
        all_files = []
        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in IGNORE_FOLDERS]
            for file in files:
                file_path = Path(root) / file
                # Only include supported extension types
                if file_path.suffix.lower() in EXTENSION_MAP:
                    all_files.append(file_path)
        return all_files

    def get_relative_path(self, repo_path: Path, file_path: Path) -> str:
        try:
            return file_path.relative_to(repo_path).as_posix()
        except ValueError:
            return file_path.name

    def detect_frameworks(self, repo_path: Path) -> List[str]:
        frameworks = []
        package_json = repo_path / "package.json"
        requirements_txt = repo_path / "requirements.txt"
        go_mod = repo_path / "go.mod"
        cargo_toml = repo_path / "Cargo.toml"

        if package_json.exists():
            try:
                with open(package_json, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    if "react" in content: frameworks.append("React")
                    if "vue" in content: frameworks.append("Vue.js")
                    if "next" in content: frameworks.append("Next.js")
                    if "express" in content: frameworks.append("Express.js")
            except Exception: pass

        if requirements_txt.exists():
            try:
                with open(requirements_txt, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read().lower()
                    if "django" in content: frameworks.append("Django")
                    if "fastapi" in content: frameworks.append("FastAPI")
                    if "flask" in content: frameworks.append("Flask")
            except Exception: pass

        if go_mod.exists(): frameworks.append("Go Modules")
        if cargo_toml.exists(): frameworks.append("Cargo (Rust)")
        return list(set(frameworks))

    def get_repo_statistics(self, repo_url: str) -> Dict:
        repo_path = self.get_repo_path(repo_url)
        if not repo_path.exists():
            raise ValueError("Repository not indexed.")

        files = self.list_files(repo_path)
        total_files = len(files)
        
        language_sizes = {}
        total_size = 0

        for file_path in files:
            ext = file_path.suffix.lower()
            lang = EXTENSION_MAP.get(ext)
            if lang:
                try:
                    size = file_path.stat().st_size
                    language_sizes[lang] = language_sizes.get(lang, 0) + size
                    total_size += size
                except Exception: pass

        languages_pct = {}
        if total_size > 0:
            for lang, size in language_sizes.items():
                languages_pct[lang] = round((size / total_size) * 100, 2)
            languages_pct = dict(sorted(languages_pct.items(), key=lambda x: x[1], reverse=True))

        frameworks = self.detect_frameworks(repo_path)
        description = "A codebase containing source files."
        readme_path = next((repo_path / f for f in ["README.md", "readme.md", "README"] if (repo_path / f).exists()), None)
        if readme_path:
            try:
                with open(readme_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    match = re.search(r"^(?:#.*?\n+)?([^#\n\s].*?)(?:\n\n|\n#|$)", content, re.DOTALL | re.MULTILINE)
                    if match:
                        desc = match.group(1).replace("\n", " ").strip()
                        description = desc[:297] + "..." if len(desc) > 300 else desc
            except Exception: pass

        match = re.search(r"github\.com/[\w\-]+/(%[\w\-]+|[\w\-]+)", repo_url)
        repo_name = match.group(1) if match else "Repository"

        return {
            "repo_name": repo_name,
            "languages": languages_pct,
            "num_files": total_files,
            "frameworks": frameworks,
            "description": description
        }

    def load_file_content(self, repo_url: str, relative_path: str) -> str:
        repo_path = self.get_repo_path(repo_url)
        file_path = (repo_path / relative_path).resolve()
        
        if not str(file_path).startswith(str(repo_path.resolve())):
            raise PermissionError("Access denied.")

        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(f"File {relative_path} not found.")

        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
