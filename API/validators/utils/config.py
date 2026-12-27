"""
Validation Configuration Constants

Defines patterns, tolerances, and thresholds used throughout validation.
This module provides centralized configuration for all database integrity checks.
"""

import re

# ============================================================================
# BLOCK_ID VALIDATION
# ============================================================================

# Expected BLOCK_ID format: SHOW_NAME_SXXEXX
# Examples: "NARUTO_S01E28", "ONE_PIECE_S11E01", "MY_HERO_ACADEMIA_S03E15", "C³_S01E01"
BLOCK_ID_PATTERN = re.compile(r'^[\w]+_S\d{2}E\d{2}$', re.UNICODE)
BLOCK_ID_DESCRIPTION = "SHOW_NAME_SXXEXX (letters/digits/underscores, Unicode-safe)"

# ============================================================================
# TIMESTAMP VALIDATION (CUTLESS MODE)
# ============================================================================

# Tolerance for floating point timestamp comparisons (in seconds)
TIMESTAMP_TOLERANCE_SEC = 0.1  # 100 milliseconds

# ============================================================================
# BUMP DURATION VALIDATION
# ============================================================================

# NOTE: Bump durations in database are stored in MILLISECONDS

# Minimum acceptable bump duration (in milliseconds)
MIN_BUMP_DURATION_MS = 1000  # 1 second

# Maximum acceptable bump duration (in milliseconds)
# Bumps longer than 5 minutes are suspicious
MAX_BUMP_DURATION_MS = 300000  # 5 minutes (300 seconds)

# Typical bump duration range for warnings (in milliseconds)
# Most Toonami bumps are 5-60 seconds
TYPICAL_BUMP_MIN_MS = 5000   # 5 seconds
TYPICAL_BUMP_MAX_MS = 60000  # 60 seconds

# ============================================================================
# EPISODE PART VALIDATION
# ============================================================================

# Minimum number of parts per episode
MIN_EPISODE_PARTS = 1

# Maximum reasonable number of parts per episode
# More than 10 parts suggests something went wrong
MAX_EPISODE_PARTS = 10

# Typical part count range
TYPICAL_PARTS_MIN = 2
TYPICAL_PARTS_MAX = 5

# ============================================================================
# VERSION CONSISTENCY VALIDATION
# ============================================================================

# Version indicators in bump filenames
# Used to detect version mixing in lineups
VERSION_INDICATORS = {
    2: ['v2', 'version 2', '2003', 'toonami 2'],
    3: ['v3', 'version 3', '2004', 'toonami 3'],
    8: ['v8', 'og', 'original', '1999', 'toonami 0'],
    9: ['v9', '2001', 'toonami 9']
}

# ============================================================================
# ORPHANED DATA THRESHOLDS
# ============================================================================

# Warn if more than 10% of data is orphaned
ORPHAN_WARNING_THRESHOLD = 0.1

# Error if more than 50% of data is orphaned
ORPHAN_ERROR_THRESHOLD = 0.5

# ============================================================================
# INTERLEAVING PATTERN VALIDATION
# ============================================================================

# Keywords that identify generic bumps
# Generic bumps are allowed anywhere in the interleaving pattern
GENERIC_BUMP_KEYWORDS = ['generic', 'clydes', 'robot']

# Required bump placement types for proper interleaving
REQUIRED_BUMP_TYPES = ['intro', 'to ads', 'back']

# ============================================================================
# PLATFORM AND MODE DETECTION
# ============================================================================

# Indicators for platform detection
PLATFORM_INDICATORS = {
    'DizqueTV': ['dizquetv'],
    'Tunarr': ['tunarr'],
    'ComBreakDirect': ['combreakdirect']
}

# Table names that indicate cutless mode
CUTLESS_TABLE_PATTERNS = [
    'lineup_v{}_cutless',  # Format string for version tables
    'bump_durations'       # Required for ComBreakDirect
]

# Column names that indicate cutless mode
CUTLESS_COLUMN_INDICATORS = [
    'ORIGINAL_FILE_PATH',  # In commercial_injector_prep
    'startTime',           # Timestamp columns
    'endTime',
    'duration'
]
