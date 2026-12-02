# SPDX-License-Identifier: Apache-2.0
"""``python -m citefilm`` runs the command line."""

from __future__ import annotations

import sys

from .cli import main

sys.exit(main())
