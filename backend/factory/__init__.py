"""ForgeBench Coding Task Factory engine."""

import os as _os

# Git exports GIT_DIR / GIT_INDEX_FILE / GIT_WORK_TREE to hooks (e.g. pre-commit -> verify.sh).
# Left set, they silently redirect every `git -C .cache/click ...` call to the outer repo, so the
# upstream guard checks 0 files and "passes". The factory only ever drives its own clones.
for _var in (
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_WORK_TREE",
    "GIT_PREFIX",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
):
    _os.environ.pop(_var, None)

from .cartographer import BASE_COMMIT, DIMENSIONS, ClickCartographer, UpstreamCheckResult
from .packager import HarborPackager
from .synthesizer import BlindDualHeadSynthesizer, FeatureContract
from .verifier import AstMutationEngine, WorktreeVerifier

__all__ = [
    "AstMutationEngine",
    "BASE_COMMIT",
    "BlindDualHeadSynthesizer",
    "ClickCartographer",
    "DIMENSIONS",
    "FeatureContract",
    "HarborPackager",
    "UpstreamCheckResult",
    "WorktreeVerifier",
]
