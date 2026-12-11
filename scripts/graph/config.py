"""Constants of the graph layer. No logic, configuration only."""
from pathlib import Path
import os

# The vault is the repository root (two levels above this file), unless SECOND_BRAIN_VAULT says otherwise.
VAULT_ROOT = Path(os.environ.get("SECOND_BRAIN_VAULT", Path(__file__).resolve().parents[2]))
DB_PATH = VAULT_ROOT / "scripts" / "graph" / "graph.db"

# Embeddings (Ollama). Change both lines together if you pick another embedding model.
EMBED_MODEL = os.environ.get("SECOND_BRAIN_EMBED_MODEL", "mxbai-embed-large")
EMBED_DIM = int(os.environ.get("SECOND_BRAIN_EMBED_DIM", "1024"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
# mxbai-embed-large has a ~512-token context window (~2000 chars): truncate well below it so
# long notes do not make Ollama fail (and stay without an embedding).
EMBED_MAX_CHARS = 1000

# What to index (globs relative to VAULT_ROOT)
INDEX_GLOBS = ["wiki/**/*.md", "Research/**/*.md", "docs/**/*.md"]

# Ranking
RRF_K = 60                       # standard RRF constant
RRF_WEIGHTS = {"lexical": 1.0, "semantic": 1.0}
DEWEIGHT_PREFIXES = ("wiki/daily/", "wiki/logs/")
DEWEIGHT_FACTOR = 0.3            # RRF score multiplier for de-weighted paths
SEARCH_K = 10
HOPS_DEFAULT = 1

# Compact graph_search hits: never the whole body (a few full notes exceed the tool output limit).
# For the whole note: Read the id.
HIT_SNIPPET_CHARS = 300          # text window around the match
HIT_TITLE_MAX_CHARS = 160        # board tasks have the whole line as title
HIT_FM_MAX_CHARS = 120           # truncate string values of the frontmatter
HIT_FM_DROP = ("type", "ai-first")
HIT_FM_LISTS = ("tags", "aliases")  # other lists (sources, related-*) stay out: they are graph edges or URLs
NEIGHBORS_LIMIT = 15             # hub nodes (a big project) can have hundreds of neighbors at 1 hop
NEIGHBORS_SNIPPET_CHARS = 200    # without a query the snippet is just the preamble: shorter is enough
# at equal distance these go last, in this order: board tasks (ids with '#', use graph_query with
# in_project for those), docs, daily notes, logs
NEIGHBORS_LAST_PREFIXES = ("docs/", "wiki/daily/", "wiki/logs/")

# Safety bounds (MCP)
MAX_FILE_BYTES = 200_000
MAX_FILES = 3000
