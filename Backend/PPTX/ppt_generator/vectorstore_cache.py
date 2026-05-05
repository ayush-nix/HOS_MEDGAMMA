# #!/usr/bin/env python3
# """
# Global Vectorstore Cache for PPT Generator
# Maintains a single vectorstore in memory across API requests
# Replaces vectorstore when new documents are processed
# """

# import os
# import hashlib
# import gc
# from typing import Optional, Tuple, Any, Dict, List
# from datetime import datetime
# import pickle
# from pathlib import Path


# class GlobalVectorstoreCache:
#     """
#     Singleton-like cache that lives at module level
#     Survives across multiple API requests within the same server session
#     One presentation at a time - new generation replaces old
#     """
    
#     def __init__(self, cache_dir: str = "./cache"):
#         """
#         Initialize the global cache

#         Args:
#             cache_dir: Directory for optional disk persistence
#         """
#         # Core vectorstore storage
#         self.current_vectorstore: Optional[Any] = None
#         """Stores the actual Chroma/FAISS vectorstore object with embeddings"""

#         self.current_splits: Optional[List] = None
#         """Stores processed document chunks for BM25 keyword search"""

#         # Metadata
#         self.current_file_hash: Optional[str] = None
#         """SHA256 hash of file paths + sizes for identification"""

#         self.created_at: Optional[datetime] = None
#         """Timestamp when vectorstore was created"""

#         self.topic: Optional[str] = None
#         """Original topic used for generation"""

#         self.original_params: Dict = {}
#         """All original generation parameters (tone, num_slides, etc.)"""

#         # Optional disk persistence
#         self.cache_dir = cache_dir
#         self.enable_disk_persistence = False  # Set to True to enable disk saves

#         # Statistics (optional, for debugging)
#         self.stats = {
#             "cache_hits": 0,
#             "cache_misses": 0,
#             "total_replacements": 0,
#             "auto_clears": 0
#         }

#         # Create cache directory if disk persistence is enabled
#         if self.enable_disk_persistence and self.cache_dir:
#             Path(self.cache_dir).mkdir(parents=True, exist_ok=True)

#     def _compute_files_hash(self, file_paths: List[str]) -> str:
#         """Create unique hash from file size and contents (not path/time)"""
#         print(f"[CACHE_HASH] Starting hash computation for {len(file_paths)} files")
#         h = hashlib.sha256()
#         processed_files = 0
#         failed_files = 0

#         # Sort paths to ensure consistent hashing regardless of order
#         sorted_paths = sorted(set(fp for fp in file_paths if fp))
#         print(f"[CACHE_HASH] Processing files in sorted order: {sorted_paths}")

#         for i, path in enumerate(sorted_paths, 1):
#             print(f"[CACHE_HASH] Processing file {i}/{len(sorted_paths)}: {path}")
#             try:
#                 # DON'T include file path - causes cache misses with temp files
#                 # h.update(path.encode("utf-8"))  # REMOVED
#                 # print(f"[CACHE_HASH]   Skipping path in hash (temp file issue)")

#                 # Include file size but NOT modification time
#                 stat = os.stat(path)
#                 file_size = stat.st_size
#                 # mod_time = int(stat.st_mtime)  # REMOVED
#                 print(f"[CACHE_HASH]   File size: {file_size}")

#                 h.update(str(file_size).encode("utf-8"))
#                 # h.update(str(mod_time).encode("utf-8"))  # REMOVED
#                 print(f"[CACHE_HASH]   Added size to hash (not mtime)")

#                 # Include first 1KB of file content for better uniqueness
#                 with open(path, 'rb') as f:
#                     content_sample = f.read(1024)
#                     h.update(content_sample)
#                     print(f"[CACHE_HASH]   Added {len(content_sample)} bytes of content to hash")

#                 processed_files += 1
#                 print(f"[CACHE_HASH]   Successfully processed file {i}")

#             except Exception as e:
#                 print(f"[CACHE_HASH]   Error hashing file {path}: {e}")
#                 # Even if file reading fails, include the path
#                 h.update(path.encode("utf-8"))
#                 failed_files += 1
#                 print(f"[CACHE_HASH]   Added path only due to error")

#         final_hash = h.hexdigest()
#         print(f"[CACHE_HASH] Hash computation complete:")
#         print(f"[CACHE_HASH]   Processed files: {processed_files}")
#         print(f"[CACHE_HASH]   Failed files: {failed_files}")
#         print(f"[CACHE_HASH]   Final hash: {final_hash}")
#         return final_hash

#     def should_clear_cache(self, new_file_hash: str) -> bool:
#         """Check if cache should be cleared based on file changes"""
#         print(f"[CACHE_DECISION] Checking if cache should be cleared")
#         print(f"[CACHE_DECISION] New file hash: {new_file_hash}")
#         print(f"[CACHE_DECISION] Current cache hash: {self.current_file_hash}")

#         # If no existing cache, nothing to clear
#         if self.current_file_hash is None:
#             print(f"[CACHE_DECISION] No existing cache found - no need to clear")
#             return False

#         # If hashes are different, we need to clear
#         if new_file_hash != self.current_file_hash:
#             print(f"[CACHE_DECISION] Different documents detected - cache will be cleared")
#             print(f"[CACHE_DECISION]   Old hash: {self.current_file_hash[:16]}...")
#             print(f"[CACHE_DECISION]   New hash: {new_file_hash[:16]}...")
#             print(f"[CACHE_DECISION]   Hash comparison: DIFFERENT")
#             return True

#         # Same files, no need to clear
#         print(f"[CACHE_DECISION] Same documents detected - keeping existing cache")
#         print(f"[CACHE_DECISION] Hash comparison: IDENTICAL")
#         return False

#     def set(self, 
#             vectorstore: Any, 
#             splits: List, 
#             file_hash: str, 
#             topic: str = None, 
#             params: Dict = None) -> None:
#         """
#         Replace any existing cache with new vectorstore data
        
#         Args:
#             vectorstore: The vectorstore object (Chroma, FAISS, etc.)
#             splits: Document chunks/splits used to create the vectorstore
#             file_hash: Unique identifier for the source files
#             topic: The presentation topic
#             params: Generation parameters (tone, num_slides, model_role, etc.)
        
#         Note: This REPLACES any existing vectorstore - one presentation at a time
#         """
#         # Clear old vectorstore (garbage collection will free memory)
#         old_vectorstore = self.current_vectorstore
        
#         # Set new data
#         self.current_vectorstore = vectorstore
#         self.current_splits = splits
#         self.current_file_hash = file_hash
#         self.created_at = datetime.now()
#         self.topic = topic or self.topic  # Keep old topic if not provided
#         self.original_params = params or self.original_params
        
#         # Update statistics
#         self.stats["total_replacements"] += 1
        
#         print(f" Global vectorstore updated at {self.created_at}")
#         print(f"   Topic: {self.topic}")
#         print(f"   Chunks: {len(splits) if splits else 0}")
#         print(f"   File hash: {file_hash[:8]}...")
        
#         # Optional: Save to disk for persistence across restarts
#         if self.enable_disk_persistence:
#             self._save_to_disk()
        
#         # Old vectorstore will be garbage collected
#         del old_vectorstore
    
#     def get(self) -> Tuple[Optional[Any], Optional[List]]:
#         """
#         Retrieve the existing vectorstore and splits
        
#         Returns:
#             Tuple of (vectorstore, splits) or (None, None) if cache is empty
#         """
#         if self.current_vectorstore is not None:
#             self.stats["cache_hits"] += 1
#             print(f" Using existing vectorstore from {self.created_at}")
#             print(f"   Cache hits: {self.stats['cache_hits']}")
#             return self.current_vectorstore, self.current_splits
#         else:
#             self.stats["cache_misses"] += 1
            
#             # Optional: Try to load from disk if cache is empty
#             if self.enable_disk_persistence and self._load_from_disk():
#                 return self.current_vectorstore, self.current_splits
            
#             print(" No vectorstore in cache")
#             return None, None
    
#     def exists(self) -> bool:
#         """
#         Check if a vectorstore exists in cache
        
#         Returns:
#             True if vectorstore exists, False otherwise
#         """
#         return self.current_vectorstore is not None
    
#     def clear(self) -> None:
#         """
#         Completely clear the cache and free memory
#         """
#         print(f"[CACHE_CLEAR] Starting cache clearing process")
#         print(f"[CACHE_CLEAR] Current cache state: {'EXISTS' if self.current_vectorstore else 'EMPTY'}")
#         print(f"[CACHE_CLEAR] Current hash: {self.current_file_hash[:16] if self.current_file_hash else 'None'}")
#         print(f"[CACHE_CLEAR] Current splits: {len(self.current_splits) if self.current_splits else 0}")

#         # Explicitly cleanup vectorstore
#         if self.current_vectorstore is not None:
#             print(f"[CACHE_CLEAR] Attempting to cleanup vectorstore: {type(self.current_vectorstore).__name__}")
#             try:
#                 # Some vectorstores have cleanup methods
#                 if hasattr(self.current_vectorstore, 'delete'):
#                     self.current_vectorstore.delete()
#                     print(f"[CACHE_CLEAR] Called vectorstore.delete()")
#                 elif hasattr(self.current_vectorstore, 'clear'):
#                     self.current_vectorstore.clear()
#                     print(f"[CACHE_CLEAR] Called vectorstore.clear()")
#                 elif hasattr(self.current_vectorstore, 'close'):
#                     self.current_vectorstore.close()
#                     print(f"[CACHE_CLEAR] Called vectorstore.close()")
#                 else:
#                     print(f"[CACHE_CLEAR] No cleanup methods found on vectorstore")
#             except Exception as e:
#                 print(f"[CACHE_CLEAR] Error during vectorstore cleanup: {e}")
#         else:
#             print(f"[CACHE_CLEAR] No vectorstore to cleanup")

#         # Clear all references
#         old_hash = self.current_file_hash
#         old_splits_count = len(self.current_splits) if self.current_splits else 0
#         old_created_at = self.created_at

#         print(f"[CACHE_CLEAR] Clearing all cache references...")
#         self.current_vectorstore = None
#         self.current_splits = None
#         self.current_file_hash = None
#         self.created_at = None
#         # Note: We keep topic and params for UI reference
#         print(f"[CACHE_CLEAR] All references cleared")

#         # Force garbage collection
#         print(f"[CACHE_CLEAR] Running garbage collection...")
#         collected = gc.collect()
#         print(f"[CACHE_CLEAR] Garbage collection freed {collected} objects")

#         # Update statistics
#         self.stats["auto_clears"] = self.stats.get("auto_clears", 0) + 1
#         print(f"[CACHE_CLEAR] Statistics updated - total clears: {self.stats['auto_clears']}")

#         print(f"[CACHE_CLEAR] Cache clearing complete:")
#         print(f"[CACHE_CLEAR]   Previous hash: {old_hash[:16] if old_hash else 'empty'}")
#         print(f"[CACHE_CLEAR]   Previous splits: {old_splits_count}")
#         print(f"[CACHE_CLEAR]   Previous created: {old_created_at}")
#         print(f"[CACHE_CLEAR]   Objects freed: {collected}")

#         # Optional: Clear disk cache
#         if self.enable_disk_persistence:
#             print(f"[CACHE_CLEAR] Disk persistence enabled - clearing disk cache...")
#             self._clear_disk_cache()
#             print(f"[CACHE_CLEAR] Disk cache cleared")
#         else:
#             print(f"[CACHE_CLEAR] Disk persistence disabled - skipping disk clear")
    
#     def set_with_auto_clear(self,
#                             vectorstore: Any,
#                             splits: List,
#                             file_paths: List[str],
#                             topic: str = None,
#                             params: Dict = None) -> None:
#         """
#         Set new cache, automatically clearing if documents changed

#         This is the KEY METHOD that handles auto-clearing
#         """
#         print(f"[CACHE_SET] Starting auto-clear cache set for {len(file_paths)} file(s)")
#         print(f"[CACHE_SET] Files to cache:")
#         for i, fp in enumerate(file_paths, 1):
#             print(f"[CACHE_SET]   File {i}: {fp}")
#         print(f"[CACHE_SET] Topic: {topic}")
#         print(f"[CACHE_SET] Params: {params}")
#         print(f"[CACHE_SET] Splits count: {len(splits) if splits else 0}")
#         print(f"[CACHE_SET] Vectorstore type: {type(vectorstore).__name__}")

#         # Step 1: Compute hash of new files
#         print(f"[CACHE_SET] Step 1: Computing hash for new files...")
#         new_file_hash = self._compute_files_hash(file_paths)
#         print(f"[CACHE_SET] New files hash computed: {new_file_hash[:16]}...")

#         # Step 2: Check if we should clear existing cache
#         print(f"[CACHE_SET] Step 2: Checking if cache should be cleared...")
#         if self.should_clear_cache(new_file_hash):
#             print(f"[CACHE_SET] Auto-clearing previous cache due to document change")
#             self.clear()
#             print(f"[CACHE_SET] Previous cache cleared successfully")
#         else:
#             print(f"[CACHE_SET] Keeping existing cache (same documents)")

#         # Step 3: Now set the new cache
#         print(f"[CACHE_SET] Step 3: Setting new cache data...")
#         self.current_vectorstore = vectorstore
#         self.current_splits = splits
#         self.current_file_hash = new_file_hash
#         self.created_at = datetime.now()
#         self.topic = topic or self.topic
#         self.original_params = params or self.original_params
#         print(f"[CACHE_SET] Cache data updated in memory")

#         # Update statistics
#         self.stats["total_replacements"] = self.stats.get("total_replacements", 0) + 1
#         print(f"[CACHE_SET] Statistics updated - total replacements: {self.stats['total_replacements']}")

#         print(f"[CACHE_SET] Cache setting complete:")
#         print(f"[CACHE_SET]   Created at: {self.created_at}")
#         print(f"[CACHE_SET]   Topic: {self.topic}")
#         print(f"[CACHE_SET]   Documents hash: {new_file_hash[:16]}...")
#         print(f"[CACHE_SET]   Chunks: {len(splits) if splits else 0}")
#         print(f"[CACHE_SET]   Cache hits: {self.stats.get('cache_hits', 0)}")
#         print(f"[CACHE_SET]   Cache misses: {self.stats.get('cache_misses', 0)}")

#     def get_if_valid(self, file_paths: List[str]) -> Tuple[Optional[Any], Optional[List]]:
#         """
#         Get cache only if it matches the current files
#         Returns (None, None) if files have changed
#         """
#         print(f"[CACHE_GET] Checking cache validity for {len(file_paths)} files")
#         print(f"[CACHE_GET] Current cache state: {'EXISTS' if self.current_vectorstore else 'EMPTY'}")

#         # No cache exists
#         if self.current_vectorstore is None:
#             self.stats["cache_misses"] = self.stats.get("cache_misses", 0) + 1
#             print(f"[CACHE_GET] No cache exists - cache miss #{self.stats['cache_misses']}")
#             return None, None

#         print(f"[CACHE_GET] Cache exists - checking if files match...")
#         # Check if requested files match cached files
#         print(f"[CACHE_GET] Computing hash for requested files...")
#         requested_hash = self._compute_files_hash(file_paths)
#         print(f"[CACHE_GET] Requested hash: {requested_hash}")
#         print(f"[CACHE_GET] Cached hash: {self.current_file_hash}")

#         if requested_hash == self.current_file_hash:
#             self.stats["cache_hits"] = self.stats.get("cache_hits", 0) + 1
#             print(f"[CACHE_GET] Cache hit! Hashes match - returning cached data")
#             print(f"[CACHE_GET] Cache hit #{self.stats['cache_hits']} - Hash: {requested_hash[:16]}...")
#             print(f"[CACHE_GET] Returning vectorstore with {len(self.current_splits) if self.current_splits else 0} splits")
#             return self.current_vectorstore, self.current_splits
#         else:
#             self.stats["cache_misses"] = self.stats.get("cache_misses", 0) + 1
#             print(f"[CACHE_GET] Cache miss - documents have changed")
#             print(f"[CACHE_GET] Cache miss #{self.stats['cache_misses']}")
#             print(f"[CACHE_GET]   Cached hash: {self.current_file_hash[:16] if self.current_file_hash else 'None'}...")
#             print(f"[CACHE_GET]   Requested hash: {requested_hash[:16]}...")
#             print(f"[CACHE_GET] Returning None to trigger new cache creation")
#             return None, None

#     def get_info(self) -> Dict:
#         """
#         Get information about the current cache state
        
#         Returns:
#             Dictionary with cache metadata and statistics
#         """
#         return {
#             "exists": self.exists(),
#             "created_at": self.created_at.isoformat() if self.created_at else None,
#             "topic": self.topic,
#             "original_params": self.original_params,
#             "file_hash": self.current_file_hash,
#             "chunks_count": len(self.current_splits) if self.current_splits else 0,
#             "stats": self.stats,
#             "disk_persistence": self.enable_disk_persistence
#         }
    
#     # ========== Optional Disk Persistence Methods ==========
#     # These can be enabled by setting enable_disk_persistence = True
    
#     def _save_to_disk(self) -> bool:
#         """
#         Save vectorstore to disk (for persistence across server restarts)
#         Note: This uses pickle which has security implications - only for trusted environments
        
#         Returns:
#             True if save successful, False otherwise
#         """
#         if not self.cache_dir or not self.current_vectorstore:
#             return False
        
#         try:
#             # Save metadata
#             metadata = {
#                 "created_at": self.created_at,
#                 "topic": self.topic,
#                 "original_params": self.original_params,
#                 "file_hash": self.current_file_hash,
#                 "stats": self.stats
#             }
            
#             metadata_path = Path(self.cache_dir) / "cache_metadata.pkl"
#             with open(metadata_path, 'wb') as f:
#                 pickle.dump(metadata, f)
            
#             # For FAISS vectorstore, use native save method
#             if hasattr(self.current_vectorstore, 'save_local'):
#                 vectorstore_path = Path(self.cache_dir) / "vectorstore"
#                 self.current_vectorstore.save_local(str(vectorstore_path))
#                 print(f" Vectorstore saved to disk: {vectorstore_path}")
#             else:
#                 # For other vectorstores, attempt pickle (less reliable)
#                 vectorstore_path = Path(self.cache_dir) / "vectorstore.pkl"
#                 with open(vectorstore_path, 'wb') as f:
#                     pickle.dump(self.current_vectorstore, f)
            
#             # Save splits
#             splits_path = Path(self.cache_dir) / "splits.pkl"
#             with open(splits_path, 'wb') as f:
#                 pickle.dump(self.current_splits, f)
            
#             return True
            
#         except Exception as e:
#             print(f"⚠️ Failed to save cache to disk: {e}")
#             return False
    
#     def _load_from_disk(self) -> bool:
#         """
#         Load vectorstore from disk if available
        
#         Returns:
#             True if load successful, False otherwise
#         """
#         if not self.cache_dir:
#             return False
        
#         try:
#             # Load metadata
#             metadata_path = Path(self.cache_dir) / "cache_metadata.pkl"
#             if not metadata_path.exists():
#                 return False
            
#             with open(metadata_path, 'rb') as f:
#                 metadata = pickle.load(f)
            
#             # Restore metadata
#             self.created_at = metadata.get("created_at")
#             self.topic = metadata.get("topic")
#             self.original_params = metadata.get("original_params", {})
#             self.current_file_hash = metadata.get("file_hash")
#             self.stats = metadata.get("stats", self.stats)
            
#             # Load splits
#             splits_path = Path(self.cache_dir) / "splits.pkl"
#             if splits_path.exists():
#                 with open(splits_path, 'rb') as f:
#                     self.current_splits = pickle.load(f)
            
#             # Load vectorstore (implementation depends on vectorstore type)
#             # This is a placeholder - actual implementation needs to handle specific vectorstore types
#             vectorstore_path = Path(self.cache_dir) / "vectorstore"
#             if vectorstore_path.exists():
#                 # For FAISS, you'd use FAISS.load_local()
#                 # This requires passing embeddings function which we don't have here
#                 print(" Disk loading requires embeddings function - skipping")
#                 return False
            
#             print(f"💾 Cache loaded from disk (created at {self.created_at})")
#             return True
            
#         except Exception as e:
#             print(f" Failed to load cache from disk: {e}")
#             return False
    
#     def _clear_disk_cache(self) -> None:
#         """Clear all cached files from disk"""
#         if not self.cache_dir:
#             return
        
#         try:
#             cache_path = Path(self.cache_dir)
#             if cache_path.exists():
#                 for file in cache_path.glob("*"):
#                     if file.is_file():
#                         file.unlink()
#                     elif file.is_dir():
#                         import shutil
#                         shutil.rmtree(file)
#                 print("💾 Disk cache cleared")
#         except Exception as e:
#             print(f"⚠️ Failed to clear disk cache: {e}")
    
#     def enable_persistence(self, enable: bool = True) -> None:
#         """
#         Enable or disable disk persistence
        
#         Args:
#             enable: True to enable disk persistence, False to disable
#         """
#         self.enable_disk_persistence = enable
#         if enable:
#             Path(self.cache_dir).mkdir(parents=True, exist_ok=True)
#             print(f"💾 Disk persistence enabled: {self.cache_dir}")
#         else:
#             print("💾 Disk persistence disabled")


# # ========== Create Single Global Instance ==========
# # This is the singleton that persists across all API requests
# GLOBAL_VS_CACHE = GlobalVectorstoreCache()

# # Optional: Enable disk persistence by uncommenting the line below
# # GLOBAL_VS_CACHE.enable_persistence(True)

# print("✅ Global Vectorstore Cache initialized with auto-clear support")
# print(f"   Cache directory: {GLOBAL_VS_CACHE.cache_dir}")
# print(f"   Disk persistence: {GLOBAL_VS_CACHE.enable_disk_persistence}")

#!/usr/bin/env python3
"""
Global Vectorstore Cache for PPT Generator
Maintains a single vectorstore in memory across API requests
Replaces vectorstore when new documents are processed
"""

import os
import hashlib
import gc
from typing import Optional, Tuple, Any, Dict, List, TYPE_CHECKING
from datetime import datetime, timezone
import pickle
from pathlib import Path

# TYPE_CHECKING prevents circular imports
if TYPE_CHECKING:
    from .models import DocumentIndex


class GlobalVectorstoreCache:
    """
    Singleton-like cache that lives at module level
    Survives across multiple API requests within the same server session
    One presentation at a time - new generation replaces old
    """
    
    def __init__(self, cache_dir: str = "./cache"):
        """
        Initialize the global cache

        Args:
            cache_dir: Directory for optional disk persistence
        """
        # Core vectorstore storage
        self.current_vectorstore: Optional[Any] = None
        """Stores the actual Chroma/FAISS vectorstore object with embeddings"""

        self.current_splits: Optional[List] = None
        """Stores processed document chunks for BM25 keyword search"""

        # Metadata
        self.current_file_hash: Optional[str] = None
        """SHA256 hash of file paths + sizes for identification"""

        self.created_at: Optional[datetime] = None
        """Timestamp when vectorstore was created"""

        self.topic: Optional[str] = None
        """Original topic used for generation"""

        self.original_params: Dict = {}
        """All original generation parameters (tone, num_slides, etc.)"""

        self.document_insights: Optional[Dict] = None
        """Document structure analysis (4-Phase Pipeline Phase 1: UNDERSTAND - LEGACY FORMAT)

        DEPRECATED: Use document_index for new code.
        Maintained for backward compatibility with existing Phase 2/3 code.
        """

        # NEW: Document Intelligence (Enhanced Phase 1)
        self.document_index: Optional['DocumentIndex'] = None
        """Complete document intelligence index (sections + chunks + semantic index)

        Output of enhanced Phase 1 (UNDERSTAND).
        Replaces/extends document_insights with richer structure.
        """

        self.document_strategy: Optional[str] = None
        """Document context strategy (AI_ONLY|FULL|SECTION|HIERARCHICAL|SEMANTIC)

        Determines how Phases 2, 3, 4 should handle context:
        - AI_ONLY: No documents, skip grounding
        - FULL: Small docs (≤50 pages), use full context
        - SECTION: Medium docs (51-150 pages), use section summaries
        - HIERARCHICAL: Large docs (151-300 pages), use hierarchical summaries
        - SEMANTIC: Very large docs (301+ pages), use semantic index only
        """

        self.page_count: Optional[int] = None
        """Total page count across all documents (0 if no documents)"""

        self.slide_contexts: Dict[str, Dict] = {}
        """Per-slide retrieval contexts (4-Phase Pipeline Phase 3.5: CACHE)

        Format: {
            "slide_number:title": {
                "context": str,  # Retrieved document context
                "role": str,  # Slide role (overview, explanation, etc.)
                "intent": str,  # Slide intent for retrieval
            }
        }

        Used for deterministic regeneration - same facts, different wording.
        Cleared when document changes or session ends.
        """

        # Optional disk persistence
        self.cache_dir = cache_dir
        self.enable_disk_persistence = False  # Set to True to enable disk saves

        # Statistics (optional, for debugging)
        self.stats = {
            "cache_hits": 0,
            "cache_misses": 0,
            "total_replacements": 0,
            "auto_clears": 0
        }

        # Create cache directory if disk persistence is enabled
        if self.enable_disk_persistence and self.cache_dir:
            Path(self.cache_dir).mkdir(parents=True, exist_ok=True)

    def _compute_files_hash(self, file_paths: List[str]) -> str:
        """Create unique hash from file size and contents (not path/time)"""
        print(f"[CACHE_HASH] Starting hash computation for {len(file_paths)} files")
        h = hashlib.sha256()
        processed_files = 0
        failed_files = 0

        # Sort paths to ensure consistent hashing regardless of order
        sorted_paths = sorted(set(fp for fp in file_paths if fp))
        print(f"[CACHE_HASH] Processing files in sorted order: {sorted_paths}")

        for i, path in enumerate(sorted_paths, 1):
            print(f"[CACHE_HASH] Processing file {i}/{len(sorted_paths)}: {path}")
            try:
                # DON'T include file path - causes cache misses with temp files
                # h.update(path.encode("utf-8"))  # REMOVED
                # print(f"[CACHE_HASH]   Skipping path in hash (temp file issue)")

                # Include file size but NOT modification time
                stat = os.stat(path)
                file_size = stat.st_size
                # mod_time = int(stat.st_mtime)  # REMOVED
                print(f"[CACHE_HASH]   File size: {file_size}")

                h.update(str(file_size).encode("utf-8"))
                # h.update(str(mod_time).encode("utf-8"))  # REMOVED
                print(f"[CACHE_HASH]   Added size to hash (not mtime)")

                # Include first 1KB of file content for better uniqueness
                with open(path, 'rb') as f:
                    content_sample = f.read(1024)
                    h.update(content_sample)
                    print(f"[CACHE_HASH]   Added {len(content_sample)} bytes of content to hash")

                processed_files += 1
                print(f"[CACHE_HASH]   Successfully processed file {i}")

            except Exception as e:
                print(f"[CACHE_HASH]   Error hashing file {path}: {e}")
                # Even if file reading fails, include the path
                h.update(path.encode("utf-8"))
                failed_files += 1
                print(f"[CACHE_HASH]   Added path only due to error")

        final_hash = h.hexdigest()
        print(f"[CACHE_HASH] Hash computation complete:")
        print(f"[CACHE_HASH]   Processed files: {processed_files}")
        print(f"[CACHE_HASH]   Failed files: {failed_files}")
        print(f"[CACHE_HASH]   Final hash: {final_hash}")
        return final_hash

    def should_clear_cache(self, new_file_hash: str) -> bool:
        """Check if cache should be cleared based on file changes"""
        print(f"[CACHE_DECISION] Checking if cache should be cleared")
        print(f"[CACHE_DECISION] New file hash: {new_file_hash}")
        print(f"[CACHE_DECISION] Current cache hash: {self.current_file_hash}")

        # If no existing cache, nothing to clear
        if self.current_file_hash is None:
            print(f"[CACHE_DECISION] No existing cache found - no need to clear")
            return False

        # If hashes are different, we need to clear
        if new_file_hash != self.current_file_hash:
            print(f"[CACHE_DECISION] Different documents detected - cache will be cleared")
            print(f"[CACHE_DECISION]   Old hash: {self.current_file_hash[:16]}...")
            print(f"[CACHE_DECISION]   New hash: {new_file_hash[:16]}...")
            print(f"[CACHE_DECISION]   Hash comparison: DIFFERENT")
            return True

        # Same files, no need to clear
        print(f"[CACHE_DECISION] Same documents detected - keeping existing cache")
        print(f"[CACHE_DECISION] Hash comparison: IDENTICAL")
        return False

    def set(self, 
            vectorstore: Any, 
            splits: List, 
            file_hash: str, 
            topic: str = None, 
            params: Dict = None) -> None:
        """
        Replace any existing cache with new vectorstore data
        
        Args:
            vectorstore: The vectorstore object (Chroma, FAISS, etc.)
            splits: Document chunks/splits used to create the vectorstore
            file_hash: Unique identifier for the source files
            topic: The presentation topic
            params: Generation parameters (tone, num_slides, model_role, etc.)
        
        Note: This REPLACES any existing vectorstore - one presentation at a time
        """
        # Clear old vectorstore (garbage collection will free memory)
        old_vectorstore = self.current_vectorstore
        
        # Set new data
        self.current_vectorstore = vectorstore
        self.current_splits = splits
        self.current_file_hash = file_hash
        self.created_at = datetime.now(timezone.utc)
        self.topic = topic or self.topic  # Keep old topic if not provided
        self.original_params = params or self.original_params
        
        # Update statistics
        self.stats["total_replacements"] += 1
        
        print(f" Global vectorstore updated at {self.created_at}")
        print(f"   Topic: {self.topic}")
        print(f"   Chunks: {len(splits) if splits else 0}")
        print(f"   File hash: {file_hash[:8]}...")
        
        # Optional: Save to disk for persistence across restarts
        if self.enable_disk_persistence:
            self._save_to_disk()
        
        # Old vectorstore will be garbage collected
        del old_vectorstore
    
    def get(self) -> Tuple[Optional[Any], Optional[List]]:
        """
        Retrieve the existing vectorstore and splits
        
        Returns:
            Tuple of (vectorstore, splits) or (None, None) if cache is empty
        """
        if self.current_vectorstore is not None:
            self.stats["cache_hits"] += 1
            print(f" Using existing vectorstore from {self.created_at}")
            print(f"   Cache hits: {self.stats['cache_hits']}")
            return self.current_vectorstore, self.current_splits
        else:
            self.stats["cache_misses"] += 1
            
            # Optional: Try to load from disk if cache is empty
            if self.enable_disk_persistence and self._load_from_disk():
                return self.current_vectorstore, self.current_splits
            
            print(" No vectorstore in cache")
            return None, None
    
    def exists(self) -> bool:
        """
        Check if a vectorstore exists in cache
        
        Returns:
            True if vectorstore exists, False otherwise
        """
        return self.current_vectorstore is not None
    
    def clear(self) -> None:
        """
        Completely clear the cache and free memory
        """
        print(f"[CACHE_CLEAR] Starting cache clearing process")
        print(f"[CACHE_CLEAR] Current cache state: {'EXISTS' if self.current_vectorstore else 'EMPTY'}")
        print(f"[CACHE_CLEAR] Current hash: {self.current_file_hash[:16] if self.current_file_hash else 'None'}")
        print(f"[CACHE_CLEAR] Current splits: {len(self.current_splits) if self.current_splits else 0}")

        # Explicitly cleanup vectorstore
        if self.current_vectorstore is not None:
            print(f"[CACHE_CLEAR] Attempting to cleanup vectorstore: {type(self.current_vectorstore).__name__}")
            try:
                # Some vectorstores have cleanup methods
                if hasattr(self.current_vectorstore, 'delete'):
                    self.current_vectorstore.delete()
                    print(f"[CACHE_CLEAR] Called vectorstore.delete()")
                elif hasattr(self.current_vectorstore, 'clear'):
                    self.current_vectorstore.clear()
                    print(f"[CACHE_CLEAR] Called vectorstore.clear()")
                elif hasattr(self.current_vectorstore, 'close'):
                    self.current_vectorstore.close()
                    print(f"[CACHE_CLEAR] Called vectorstore.close()")
                else:
                    print(f"[CACHE_CLEAR] No cleanup methods found on vectorstore")
            except Exception as e:
                print(f"[CACHE_CLEAR] Error during vectorstore cleanup: {e}")
        else:
            print(f"[CACHE_CLEAR] No vectorstore to cleanup")

        # Clear all references
        old_hash = self.current_file_hash
        old_splits_count = len(self.current_splits) if self.current_splits else 0
        old_created_at = self.created_at

        print(f"[CACHE_CLEAR] Clearing all cache references...")
        self.current_vectorstore = None
        self.current_splits = None
        self.current_file_hash = None
        self.created_at = None
        self.document_insights = None  # Clear legacy document analysis (Phase 1)
        self.document_index = None  # Clear document intelligence index
        self.document_strategy = None  # Clear context strategy
        self.page_count = None  # Clear page count
        self.slide_contexts = {}  # Clear slide contexts (Phase 3.5)
        # Note: We keep topic and params for UI reference
        print(f"[CACHE_CLEAR] All references cleared")

        # Force garbage collection
        print(f"[CACHE_CLEAR] Running garbage collection...")
        collected = gc.collect()
        print(f"[CACHE_CLEAR] Garbage collection freed {collected} objects")

        # Update statistics
        self.stats["auto_clears"] = self.stats.get("auto_clears", 0) + 1
        print(f"[CACHE_CLEAR] Statistics updated - total clears: {self.stats['auto_clears']}")

        print(f"[CACHE_CLEAR] Cache clearing complete:")
        print(f"[CACHE_CLEAR]   Previous hash: {old_hash[:16] if old_hash else 'empty'}")
        print(f"[CACHE_CLEAR]   Previous splits: {old_splits_count}")
        print(f"[CACHE_CLEAR]   Previous created: {old_created_at}")
        print(f"[CACHE_CLEAR]   Objects freed: {collected}")

        # Optional: Clear disk cache
        if self.enable_disk_persistence:
            print(f"[CACHE_CLEAR] Disk persistence enabled - clearing disk cache...")
            self._clear_disk_cache()
            print(f"[CACHE_CLEAR] Disk cache cleared")
        else:
            print(f"[CACHE_CLEAR] Disk persistence disabled - skipping disk clear")
    
    def set_with_auto_clear(self,
                            vectorstore: Any,
                            splits: List,
                            file_paths: List[str],
                            topic: str = None,
                            params: Dict = None) -> None:
        """
        Set new cache, automatically clearing if documents changed

        This is the KEY METHOD that handles auto-clearing
        """
        print(f"[CACHE_SET] Starting auto-clear cache set for {len(file_paths)} file(s)")
        print(f"[CACHE_SET] Files to cache:")
        for i, fp in enumerate(file_paths, 1):
            print(f"[CACHE_SET]   File {i}: {fp}")
        print(f"[CACHE_SET] Topic: {topic}")
        print(f"[CACHE_SET] Params: {params}")
        print(f"[CACHE_SET] Splits count: {len(splits) if splits else 0}")
        print(f"[CACHE_SET] Vectorstore type: {type(vectorstore).__name__}")

        # Step 1: Compute hash of new files
        print(f"[CACHE_SET] Step 1: Computing hash for new files...")
        new_file_hash = self._compute_files_hash(file_paths)
        print(f"[CACHE_SET] New files hash computed: {new_file_hash[:16]}...")

        # Step 2: Check if we should clear existing cache
        print(f"[CACHE_SET] Step 2: Checking if cache should be cleared...")
        if self.should_clear_cache(new_file_hash):
            print(f"[CACHE_SET] Auto-clearing previous cache due to document change")
            self.clear()
            print(f"[CACHE_SET] Previous cache cleared successfully")
        else:
            print(f"[CACHE_SET] Keeping existing cache (same documents)")

        # Step 3: Now set the new cache
        print(f"[CACHE_SET] Step 3: Setting new cache data...")
        self.current_vectorstore = vectorstore
        self.current_splits = splits
        self.current_file_hash = new_file_hash
        self.created_at = datetime.now(timezone.utc)
        self.topic = topic or self.topic
        self.original_params = params or self.original_params
        print(f"[CACHE_SET] Cache data updated in memory")

        # Update statistics
        self.stats["total_replacements"] = self.stats.get("total_replacements", 0) + 1
        print(f"[CACHE_SET] Statistics updated - total replacements: {self.stats['total_replacements']}")

        print(f"[CACHE_SET] Cache setting complete:")
        print(f"[CACHE_SET]   Created at: {self.created_at}")
        print(f"[CACHE_SET]   Topic: {self.topic}")
        print(f"[CACHE_SET]   Documents hash: {new_file_hash[:16]}...")
        print(f"[CACHE_SET]   Chunks: {len(splits) if splits else 0}")
        print(f"[CACHE_SET]   Cache hits: {self.stats.get('cache_hits', 0)}")
        print(f"[CACHE_SET]   Cache misses: {self.stats.get('cache_misses', 0)}")

    def get_if_valid(self, file_paths: List[str]) -> Tuple[Optional[Any], Optional[List]]:
        """
        Get cache only if it matches the current files
        Returns (None, None) if files have changed
        """
        print(f"[CACHE_GET] Checking cache validity for {len(file_paths)} files")
        print(f"[CACHE_GET] Current cache state: {'EXISTS' if self.current_vectorstore else 'EMPTY'}")

        # No cache exists
        if self.current_vectorstore is None:
            self.stats["cache_misses"] = self.stats.get("cache_misses", 0) + 1
            print(f"[CACHE_GET] No cache exists - cache miss #{self.stats['cache_misses']}")
            return None, None

        print(f"[CACHE_GET] Cache exists - checking if files match...")
        # Check if requested files match cached files
        print(f"[CACHE_GET] Computing hash for requested files...")
        requested_hash = self._compute_files_hash(file_paths)
        print(f"[CACHE_GET] Requested hash: {requested_hash}")
        print(f"[CACHE_GET] Cached hash: {self.current_file_hash}")

        if requested_hash == self.current_file_hash:
            self.stats["cache_hits"] = self.stats.get("cache_hits", 0) + 1
            print(f"[CACHE_GET] Cache hit! Hashes match - returning cached data")
            print(f"[CACHE_GET] Cache hit #{self.stats['cache_hits']} - Hash: {requested_hash[:16]}...")
            print(f"[CACHE_GET] Returning vectorstore with {len(self.current_splits) if self.current_splits else 0} splits")
            return self.current_vectorstore, self.current_splits
        else:
            self.stats["cache_misses"] = self.stats.get("cache_misses", 0) + 1
            print(f"[CACHE_GET] Cache miss - documents have changed")
            print(f"[CACHE_GET] Cache miss #{self.stats['cache_misses']}")
            print(f"[CACHE_GET]   Cached hash: {self.current_file_hash[:16] if self.current_file_hash else 'None'}...")
            print(f"[CACHE_GET]   Requested hash: {requested_hash[:16]}...")
            print(f"[CACHE_GET] Returning None to trigger new cache creation")
            return None, None

    def get_info(self) -> Dict:
        """
        Get information about the current cache state
        
        Returns:
            Dictionary with cache metadata and statistics
        """
        return {
            "exists": self.exists(),
            "created_at": self.created_at.isoformat().replace("+00:00", "Z") if self.created_at else None,
            "topic": self.topic,
            "original_params": self.original_params,
            "file_hash": self.current_file_hash,
            "chunks_count": len(self.current_splits) if self.current_splits else 0,
            "stats": self.stats,
            "disk_persistence": self.enable_disk_persistence
        }
    
    # ========== Optional Disk Persistence Methods ==========
    # These can be enabled by setting enable_disk_persistence = True
    
    def _save_to_disk(self) -> bool:
        """
        Save vectorstore to disk (for persistence across server restarts)
        Note: This uses pickle which has security implications - only for trusted environments
        
        Returns:
            True if save successful, False otherwise
        """
        if not self.cache_dir or not self.current_vectorstore:
            return False
        
        try:
            # Save metadata
            metadata = {
                "created_at": self.created_at,
                "topic": self.topic,
                "original_params": self.original_params,
                "file_hash": self.current_file_hash,
                "stats": self.stats
            }
            
            metadata_path = Path(self.cache_dir) / "cache_metadata.pkl"
            with open(metadata_path, 'wb') as f:
                pickle.dump(metadata, f)
            
            # For FAISS vectorstore, use native save method
            if hasattr(self.current_vectorstore, 'save_local'):
                vectorstore_path = Path(self.cache_dir) / "vectorstore"
                self.current_vectorstore.save_local(str(vectorstore_path))
                print(f" Vectorstore saved to disk: {vectorstore_path}")
            else:
                # For other vectorstores, attempt pickle (less reliable)
                vectorstore_path = Path(self.cache_dir) / "vectorstore.pkl"
                with open(vectorstore_path, 'wb') as f:
                    pickle.dump(self.current_vectorstore, f)
            
            # Save splits
            splits_path = Path(self.cache_dir) / "splits.pkl"
            with open(splits_path, 'wb') as f:
                pickle.dump(self.current_splits, f)
            
            return True
            
        except Exception as e:
            print(f"⚠️ Failed to save cache to disk: {e}")
            return False
    
    def _load_from_disk(self) -> bool:
        """
        Load vectorstore from disk if available
        
        Returns:
            True if load successful, False otherwise
        """
        if not self.cache_dir:
            return False
        
        try:
            # Load metadata
            metadata_path = Path(self.cache_dir) / "cache_metadata.pkl"
            if not metadata_path.exists():
                return False
            
            with open(metadata_path, 'rb') as f:
                metadata = pickle.load(f)
            
            # Restore metadata
            self.created_at = metadata.get("created_at")
            self.topic = metadata.get("topic")
            self.original_params = metadata.get("original_params", {})
            self.current_file_hash = metadata.get("file_hash")
            self.stats = metadata.get("stats", self.stats)
            
            # Load splits
            splits_path = Path(self.cache_dir) / "splits.pkl"
            if splits_path.exists():
                with open(splits_path, 'rb') as f:
                    self.current_splits = pickle.load(f)
            
            # Load vectorstore (implementation depends on vectorstore type)
            # This is a placeholder - actual implementation needs to handle specific vectorstore types
            vectorstore_path = Path(self.cache_dir) / "vectorstore"
            if vectorstore_path.exists():
                # For FAISS, you'd use FAISS.load_local()
                # This requires passing embeddings function which we don't have here
                print(" Disk loading requires embeddings function - skipping")
                return False
            
            print(f"💾 Cache loaded from disk (created at {self.created_at})")
            return True
            
        except Exception as e:
            print(f" Failed to load cache from disk: {e}")
            return False
    
    def _clear_disk_cache(self) -> None:
        """Clear all cached files from disk"""
        if not self.cache_dir:
            return
        
        try:
            cache_path = Path(self.cache_dir)
            if cache_path.exists():
                for file in cache_path.glob("*"):
                    if file.is_file():
                        file.unlink()
                    elif file.is_dir():
                        import shutil
                        shutil.rmtree(file)
                print("💾 Disk cache cleared")
        except Exception as e:
            print(f"⚠️ Failed to clear disk cache: {e}")
    
    def enable_persistence(self, enable: bool = True) -> None:
        """
        Enable or disable disk persistence
        
        Args:
            enable: True to enable disk persistence, False to disable
        """
        self.enable_disk_persistence = enable
        if enable:
            Path(self.cache_dir).mkdir(parents=True, exist_ok=True)
            print(f"💾 Disk persistence enabled: {self.cache_dir}")
        else:
            print("💾 Disk persistence disabled")


# ========== Create Single Global Instance ==========
# This is the singleton that persists across all API requests
GLOBAL_VS_CACHE = GlobalVectorstoreCache()

# Optional: Enable disk persistence by uncommenting the line below
# GLOBAL_VS_CACHE.enable_persistence(True)

print("✅ Global Vectorstore Cache initialized with auto-clear support")
print(f"   Cache directory: {GLOBAL_VS_CACHE.cache_dir}")
print(f"   Disk persistence: {GLOBAL_VS_CACHE.enable_disk_persistence}")