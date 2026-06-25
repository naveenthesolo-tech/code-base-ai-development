import os
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from app.utils.logging_config import logger

try:
    from tree_sitter_languages import get_parser
    TS_AVAILABLE = True
except Exception as e:
    logger.warning(f"Failed to import tree-sitter-languages: {e}. Falling back to text-based chunking.")
    TS_AVAILABLE = False

LANG_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
    ".cs": "c_sharp",
    ".go": "go",
    ".rs": "rust"
}

class CodeParser:
    def __init__(self):
        self.max_chunk_lines = 60
        self.chunk_overlap_lines = 10

    def get_language(self, suffix: str) -> Optional[str]:
        return LANG_MAP.get(suffix.lower())

    def _find_identifier(self, node, content_bytes: bytes) -> Optional[str]:
        identifier_types = {"identifier", "type_identifier", "property_identifier", "field_identifier"}
        for child in node.children:
            if child.type in identifier_types:
                return content_bytes[child.start_byte:child.end_byte].decode("utf-8", errors="ignore")
        for child in node.children:
            val = self._find_identifier(child, content_bytes)
            if val: return val
        return None

    def _parse_ast_structs(self, node, content_bytes: bytes, language: str, current_class: Optional[str] = None) -> List[Dict]:
        chunks = []
        node_type = node.type
        chunk_type = None
        name = None
        new_class_context = current_class

        if language == "python":
            if node_type == "class_definition":
                chunk_type = "class"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type == "function_definition":
                chunk_type = "method" if current_class else "function"
                name = self._find_identifier(node, content_bytes)

        elif language in ("javascript", "typescript"):
            if node_type in ("class_declaration", "class"):
                chunk_type = "class"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type in ("function_declaration", "function"):
                chunk_type = "function"
                name = self._find_identifier(node, content_bytes)
            elif node_type == "method_definition":
                chunk_type = "method"
                name = self._find_identifier(node, content_bytes)
            elif node_type == "interface_declaration":
                chunk_type = "interface"
                name = self._find_identifier(node, content_bytes)

        elif language == "go":
            if node_type == "function_declaration":
                chunk_type = "function"
                name = self._find_identifier(node, content_bytes)
            elif node_type == "method_declaration":
                chunk_type = "method"
                name = self._find_identifier(node, content_bytes)
            elif node_type == "type_declaration":
                chunk_type = "class"
                name = self._find_identifier(node, content_bytes)

        elif language in ("java", "c_sharp"):
            if node_type in ("class_declaration", "interface_declaration", "struct_declaration"):
                chunk_type = "class" if "class" in node_type else "interface"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type in ("method_declaration", "constructor_declaration"):
                chunk_type = "method"
                name = self._find_identifier(node, content_bytes)

        elif language == "rust":
            if node_type in ("struct_item", "enum_item"):
                chunk_type = "class"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type == "trait_item":
                chunk_type = "interface"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type == "impl_item":
                chunk_type = "class"
                name = "impl_" + (self._find_identifier(node, content_bytes) or "block")
                new_class_context = name
            elif node_type == "fn_item":
                chunk_type = "method" if current_class else "function"
                name = self._find_identifier(node, content_bytes)

        elif language == "cpp":
            if node_type in ("class_specifier", "struct_specifier"):
                chunk_type = "class"
                name = self._find_identifier(node, content_bytes)
                new_class_context = name
            elif node_type == "function_definition":
                chunk_type = "method" if current_class else "function"
                name = self._find_identifier(node, content_bytes)

        if chunk_type:
            start_row = node.start_point[0] + 1
            end_row = node.end_point[0] + 1
            content = content_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")
            if len(content.splitlines()) >= 2 or chunk_type == "interface":
                chunks.append({
                    "content": content,
                    "chunk_type": chunk_type,
                    "class_name": current_class if chunk_type == "method" else (name if chunk_type == "class" else None),
                    "function_name": name if chunk_type in ("function", "method") else None,
                    "line_start": start_row,
                    "line_end": end_row,
                })

        for child in node.children:
            chunks.extend(self._parse_ast_structs(child, content_bytes, language, new_class_context))
        return chunks

    def _get_leftover_ranges(self, total_lines: int, parsed_ranges: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        if not parsed_ranges:
            return [(1, total_lines)]
        sorted_ranges = sorted(parsed_ranges, key=lambda r: r[0])
        leftovers = []
        current_line = 1
        for start, end in sorted_ranges:
            if start > current_line:
                leftovers.append((current_line, start - 1))
            current_line = max(current_line, end + 1)
        if current_line <= total_lines:
            leftovers.append((current_line, total_lines))
        return leftovers

    def _chunk_text_range(self, lines: List[str], start_line: int, end_line: int, chunk_type: str = "module") -> List[Dict]:
        chunks = []
        range_lines = lines[start_line - 1 : end_line]
        total_range_lines = len(range_lines)
        if total_range_lines == 0:
            return chunks

        if total_range_lines <= self.max_chunk_lines:
            content = "\n".join(range_lines)
            if content.strip():
                chunks.append({
                    "content": content,
                    "chunk_type": chunk_type,
                    "class_name": None,
                    "function_name": None,
                    "line_start": start_line,
                    "line_end": end_line
                })
            return chunks

        step = self.max_chunk_lines - self.chunk_overlap_lines
        for i in range(0, total_range_lines, step):
            chunk_end_idx = min(i + self.max_chunk_lines, total_range_lines)
            chunk_slice = range_lines[i : chunk_end_idx]
            chunk_content = "\n".join(chunk_slice)
            if chunk_content.strip():
                chunks.append({
                    "content": chunk_content,
                    "chunk_type": chunk_type,
                    "class_name": None,
                    "function_name": None,
                    "line_start": start_line + i,
                    "line_end": start_line + chunk_end_idx - 1
                })
            if chunk_end_idx == total_range_lines:
                break
        return chunks

    def chunk_file(self, file_path: Path, repo_path: Path) -> List[Dict]:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception: return []

        rel_path = file_path.relative_to(repo_path).as_posix()
        filename = file_path.name
        suffix = file_path.suffix.lower()
        language = self.get_language(suffix)
        lines = content.splitlines()
        total_lines = len(lines)
        
        if total_lines == 0: return []

        chunks = []
        parsed_ranges = []

        if TS_AVAILABLE and language:
            try:
                parser = get_parser(language)
                tree = parser.parse(bytes(content, "utf8"))
                ast_chunks = self._parse_ast_structs(tree.root_node, bytes(content, "utf8"), language)
                for ac in ast_chunks:
                    parsed_ranges.append((ac["line_start"], ac["line_end"]))
                    chunks.append(ac)
            except Exception as e:
                logger.warning(f"Tree-sitter failed parsing {rel_path}: {e}")
                parsed_ranges = []
                chunks = []

        chunk_type = "module" if language else "general"
        leftovers = self._get_leftover_ranges(total_lines, parsed_ranges)
        for start_l, end_l in leftovers:
            text_chunks = self._chunk_text_range(lines, start_l, end_l, chunk_type=chunk_type)
            chunks.extend(text_chunks)

        final_chunks = []
        for chunk in chunks:
            if not chunk["content"].strip(): continue
            chunk["filename"] = filename
            chunk["path"] = rel_path
            chunk["language"] = language or suffix[1:] if suffix else "txt"
            final_chunks.append(chunk)

        return final_chunks
